"""Invoices: automatic calculation, delivery, and payment tracking.

    total = base rent
          + electricity usage x electricity price
          + water usage x water price
          + every active fixed fee

Each line snapshots the unit price it was billed at, so later edits to master
data leave issued invoices untouched.
"""

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument

from app.common.building_access import BuildingAccess, BuildingIds, building_filter, identity
from app.common.documents import serialize, to_object_id
from app.common.exceptions import (
    BadRequestError,
    ConflictError,
    EmailDeliveryError,
    NotFoundError,
)
from app.common.money import to_vnd
from app.common.periods import Proration
from app.common.vietqr import qr_png
from app.core.config import settings
from app.core.constants import (
    Business,
    Collection,
    Field,
    InvoiceStatus,
    ServiceCategory,
    ServiceCode,
    ServiceUnit,
    VietQr,
)
from app.core.messages import EmailTemplate, ErrorMessage
from app.db.mongo import get_collection
from app.schemas.invoice import (
    InvoiceDispatchResult,
    InvoiceLine,
    InvoicePaymentSnapshot,
    InvoiceSchema,
    InvoiceSettlement,
)
from app.schemas.tenant import TenantBalance
from app.services.email import render_invoice_email, render_payment_email, send_email
from app.services.invoice_payment import payment_snapshot_for
from app.services.service_setting import service_applies, service_setting_service

logger = logging.getLogger(__name__)


# `list` is a method on this service, and inside a class body that name shadows
# the builtin for every annotation written after it. Spell the return type out
# here, where `list` still means the builtin.
InvoiceDocuments = list[dict[str, Any]]
_CLAIM_TOKEN_PATH = f"{Field.INVOICE_WRITE_CLAIM}.{Field.CLAIM_TOKEN}"
_CLAIM_EXPIRES_PATH = f"{Field.INVOICE_WRITE_CLAIM}.{Field.EXPIRES_AT}"
_PENDING_PAYMENT_PATH = f"{Field.INVOICE_WRITE_CLAIM}.{Field.PAYMENT_SNAPSHOT}"


def _unclaimed(now: datetime) -> dict[str, Any]:
    return {
        "$or": [
            {Field.INVOICE_WRITE_CLAIM: {"$exists": False}},
            {_CLAIM_EXPIRES_PATH: {"$lte": now}},
        ]
    }


def _payment_snapshot(document: dict[str, Any]) -> InvoicePaymentSnapshot | None:
    raw = document.get(Field.PAYMENT_SNAPSHOT)
    return InvoicePaymentSnapshot.model_validate(raw) if raw is not None else None


def _first_issue(invoice: InvoiceSchema, snapshot: InvoicePaymentSnapshot | None) -> bool:
    return (
        invoice.status == InvoiceStatus.DRAFT
        and snapshot is None
        and invoice.sent_at is None
        and invoice.paid_amount == 0
    )


def _remaining(doc: dict[str, Any]) -> float:
    """What is still owed on one invoice document."""
    return max(float(doc[Field.TOTAL]) - float(doc.get(Field.PAID_AMOUNT, 0.0)), 0.0)


def _fixed_quantity(unit: str, occupants: int, electric_vehicles: int) -> float:
    """Per-person fees scale with the household and per-EV fees with the
    contract's electric vehicles; per-room and per-month fees do not."""
    if unit == ServiceUnit.PER_PERSON:
        return float(occupants)
    if unit == ServiceUnit.PER_EV:
        return float(electric_vehicles)
    return 1.0


class InvoiceService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.INVOICES)

    async def _decorate(self, document: dict[str, Any]) -> InvoiceSchema:
        data = serialize(document)
        room_id = data.get(Field.ROOM_ID)
        room = (
            await get_collection(Collection.ROOMS).find_one(
                {Field.ID: ObjectId(str(room_id)), Field.BUILDING_ID: data.get(Field.BUILDING_ID)}
            )
            if room_id and ObjectId.is_valid(str(room_id))
            else None
        )
        data[Field.ROOM_NUMBER] = room.get(Field.ROOM_NUMBER) if room else None

        contract_id = data.get(Field.CONTRACT_ID)
        contract = (
            await get_collection(Collection.CONTRACTS).find_one(
                {
                    Field.ID: ObjectId(str(contract_id)),
                    Field.BUILDING_ID: data.get(Field.BUILDING_ID),
                    Field.ROOM_ID: room_id,
                }
            )
            if contract_id and ObjectId.is_valid(str(contract_id))
            else None
        )
        data["tenant_name"] = contract.get("tenant_name") if contract else None
        data["tenant_email"] = contract.get("tenant_email") if contract else None
        return InvoiceSchema.model_validate(data)

    async def build_lines(
        self,
        electric_usage: float,
        water_usage: float,
        occupants: int,
        electric_vehicles: int,
        uses_laundry: bool,
        meters: dict[str, tuple[float, float]],
        building_id: str,
        ratio: float = 1.0,
    ) -> list[InvoiceLine]:
        """Turn the room's building's price list plus this period's usage into lines.

        `ratio` is the share of the period a final invoice bills. It scales the
        amount of every fixed fee; metered lines bill what the meters measured.
        Unit price and quantity stay as they are, so the line still shows the
        full-month figures it was prorated from.
        """
        prices = await service_setting_service.active_map(building_id)
        lines: list[InvoiceLine] = []

        usage_by_code = {
            ServiceCode.ELECTRICITY: electric_usage,
            ServiceCode.WATER: water_usage,
        }

        for code, price in sorted(prices.items()):
            unit_price = float(price.get("unit_price", 0))
            unit = str(price.get("unit", ServiceUnit.PER_MONTH))
            category = str(price.get("category", ServiceCategory.FIXED))

            if category == ServiceCategory.METERED:
                if code not in usage_by_code:
                    # A metered service with no reading has nothing to bill this period.
                    continue
                quantity = usage_by_code[code]
                old_new = meters.get(code)
                meter_old, meter_new = old_new if old_new else (None, None)
            else:
                if not service_applies(
                    code, unit, electric_vehicles=electric_vehicles, uses_laundry=uses_laundry
                ):
                    # No electric vehicle or no washing machine, no charge — and
                    # no zero line either.
                    continue
                quantity = _fixed_quantity(unit, occupants, electric_vehicles)
                meter_old = meter_new = None

            share = ratio if category != ServiceCategory.METERED else 1.0
            lines.append(
                InvoiceLine(
                    code=code,
                    name=str(price.get("name", code)),
                    unit=unit,
                    unit_price=to_vnd(unit_price),
                    quantity=quantity,
                    amount=to_vnd(unit_price * quantity * share),
                    meter_old=meter_old,
                    meter_new=meter_new,
                )
            )
        return lines

    async def upsert_for_period(
        self,
        room: dict[str, Any],
        contract: dict[str, Any],
        period: str,
        electric_usage: float,
        water_usage: float,
        meters: dict[str, tuple[float, float]],
        proration: Proration | None = None,
        *,
        claim: ObjectId | None = None,
    ) -> InvoiceSchema:
        """Create or refresh the draft invoice a meter reading implies.

        Re-saving a reading recalculates the same period rather than duplicating
        it. Only a draft is recalculated: an invoice that has been issued is
        refused outright (see `ensure_rebuildable`), never rewritten.

        With `proration` this is a final invoice: rent and fixed fees are billed
        for the days stayed only, and the two day counts are kept on the invoice.
        """
        existing = await self.find_for_period(str(room[Field.ID]), period)
        self.ensure_rebuildable(existing, str(contract[Field.ID]))

        ratio = proration.ratio if proration else 1.0
        room_charge = to_vnd(float(room.get("base_price", 0)) * ratio)
        occupants = int(contract.get("occupants", 1))
        lines = await self.build_lines(
            electric_usage=electric_usage,
            water_usage=water_usage,
            occupants=occupants,
            # Contracts signed before the field existed have no EVs.
            electric_vehicles=int(contract.get(Field.ELECTRIC_VEHICLES, 0)),
            # Likewise, contracts from before the flag never use the washing machine.
            uses_laundry=bool(contract.get(Field.USES_LAUNDRY, False)),
            meters=meters,
            building_id=str(room[Field.BUILDING_ID]),
            ratio=ratio,
        )
        total = to_vnd(room_charge + sum(line.amount for line in lines))

        payload: dict[str, Any] = {
            Field.ROOM_ID: str(room[Field.ID]),
            Field.CONTRACT_ID: str(contract[Field.ID]),
            Field.BUILDING_ID: room.get(Field.BUILDING_ID),
            Field.PERIOD: period,
            "room_charge": room_charge,
            "lines": [line.model_dump() for line in lines],
            Field.TOTAL: total,
            Field.DUE_DATE: datetime.now(UTC) + timedelta(days=settings.payment_due_days),
            Field.DAYS_STAYED: proration.days_stayed if proration else None,
            Field.DAYS_IN_PERIOD: proration.days_in_period if proration else None,
        }

        if existing is None:
            payload.update(
                {
                    Field.PAID_AMOUNT: 0.0,
                    Field.STATUS: InvoiceStatus.DRAFT,
                    Field.SENT_AT: None,
                    Field.CREATED_AT: datetime.now(UTC),
                }
            )
            result = await self._collection.insert_one(payload)
            payload[Field.ID] = result.inserted_id
            return await self._decorate(payload)

        result = await self._collection.update_one(
            {
                Field.ID: existing[Field.ID],
                Field.BUILDING_ID: room[Field.BUILDING_ID],
                Field.CONTRACT_ID: str(contract[Field.ID]),
                Field.STATUS: InvoiceStatus.DRAFT,
                **({_CLAIM_TOKEN_PATH: claim} if claim else _unclaimed(datetime.now(UTC))),
            },
            {"$set": payload},
        )
        if not result.matched_count:
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        return await self._decorate({**existing, **payload})

    @staticmethod
    def ensure_rebuildable(existing: dict[str, Any] | None, contract_id: str) -> None:
        """Refuse to recalculate a period that is not this contract's open draft.

        One period of one room belongs to exactly one contract: when a tenant
        moves out mid-month and the next moves in, the period stays with the
        invoice already made for it, whatever its status, and the newcomer's
        readings must not overwrite it. Once sent, the amount on an invoice is
        what the tenant was told, so its lines, total and due date are frozen.

        Callers check this *before* writing anything (the readings included);
        `upsert_for_period` checks it again in case one forgets.
        """
        if existing is None:
            return
        owner = existing.get(Field.CONTRACT_ID)
        if owner is not None and str(owner) != contract_id:
            raise ConflictError(ErrorMessage.INVOICE_PERIOD_OTHER_CONTRACT)
        if (
            existing[Field.STATUS] != InvoiceStatus.DRAFT
            or existing.get(Field.SENT_AT)
            or existing.get(Field.PAID_AMOUNT)
            or existing.get(Field.PAYMENT_SNAPSHOT)
        ):
            raise ConflictError(ErrorMessage.INVOICE_PERIOD_ISSUED)

    async def find_for_period(self, room_id: str, period: str) -> dict[str, Any] | None:
        """The one invoice a room can have for a period, if it exists yet."""
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.ROOM_ID: room_id, Field.PERIOD: period}
        )
        return document

    async def list(
        self,
        offset: int,
        limit: int,
        status: str | None = None,
        period: str | None = None,
        contract_id: str | None = None,
        statuses: tuple[str, ...] | None = None,
        building_id: str | None = None,
        *,
        allowed_building_ids: BuildingIds = None,
    ) -> tuple[list[InvoiceSchema], int]:
        query: dict[str, Any] = {}
        if status:
            query[Field.STATUS] = status
        elif statuses:
            query[Field.STATUS] = {"$in": list(statuses)}
        if period:
            query[Field.PERIOD] = period
        if contract_id:
            query[Field.CONTRACT_ID] = contract_id
        query.update(building_filter(allowed_building_ids, building_id))

        total: int = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query)
            .sort([(Field.PERIOD, -1), (Field.CREATED_AT, -1)])
            .skip(offset)
            .limit(limit)
        )
        return [await self._decorate(doc) async for doc in cursor], total

    async def _authorized_document(
        self, invoice_id: str, access: BuildingAccess | None, *, write: bool = False
    ) -> dict[str, Any]:
        document = await self.get_document(invoice_id)
        if access:
            check = access.require_write if write else access.require_read
            check(document.get(Field.BUILDING_ID))
        return document

    async def get(
        self, invoice_id: str, *, access: BuildingAccess | None = None, write: bool = False
    ) -> InvoiceSchema:
        document = await self._authorized_document(invoice_id, access, write=write)
        return await self._decorate(document)

    async def for_export(
        self, invoice_id: str, access: BuildingAccess
    ) -> tuple[InvoiceSchema, InvoicePaymentSnapshot | None]:
        document = await self._authorized_document(invoice_id, access)
        return await self._decorate(document), _payment_snapshot(document)

    @asynccontextmanager
    async def _write_claim(
        self, document: dict[str, Any], *, draft_only: bool = False
    ) -> AsyncIterator[tuple[dict[str, Any], ObjectId]]:
        """Serialize draft rebuilds, issue, payments and resends across workers."""
        token = ObjectId()
        now = datetime.now(UTC)
        scope = {**identity(document), Field.CONTRACT_ID: document[Field.CONTRACT_ID]}
        query = {**scope, **_unclaimed(now)}
        if draft_only:
            query[Field.STATUS] = InvoiceStatus.DRAFT
        updated = await self._collection.find_one_and_update(
            query,
            {
                "$set": {
                    _CLAIM_TOKEN_PATH: token,
                    _CLAIM_EXPIRES_PATH: now + timedelta(seconds=Business.INVOICE_CLAIM_SECONDS),
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if updated is None:
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        try:
            yield updated, token
        finally:
            await self._collection.update_one(
                {**scope, _CLAIM_TOKEN_PATH: token}, {"$unset": {Field.INVOICE_WRITE_CLAIM: ""}}
            )

    @asynccontextmanager
    async def draft_write(
        self, document: dict[str, Any] | None, contract_id: str
    ) -> AsyncIterator[ObjectId | None]:
        self.ensure_rebuildable(document, contract_id)
        if document is None:
            yield None
        else:
            async with self._write_claim(document, draft_only=True) as (_, token):
                yield token

    async def _apply(
        self, document: dict[str, Any], token: ObjectId, changes: dict[str, Any]
    ) -> InvoiceSchema:
        updated = await self._collection.find_one_and_update(
            {**identity(document), _CLAIM_TOKEN_PATH: token},
            {"$set": changes, "$unset": {Field.INVOICE_WRITE_CLAIM: ""}},
            return_document=ReturnDocument.AFTER,
        )
        if updated is None:
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        return await self._decorate(updated)

    async def public_qr(self, invoice_id: str, token: str) -> bytes:
        if not re.fullmatch(VietQr.TOKEN_PATTERN, token):
            raise NotFoundError(ErrorMessage.INVOICE_NOT_FOUND)
        invoice_key = to_object_id(invoice_id, ErrorMessage.INVOICE_NOT_FOUND)
        # The email client may fetch the image before its provider acknowledges
        # delivery. Only the unguessable token in that email can read its candidate.
        issued = Field.PAYMENT_SNAPSHOT
        paths = (issued, _PENDING_PAYMENT_PATH)
        token_field = Field.QR_TOKEN
        payload_field = Field.QR_PAYLOAD
        row = await self._collection.find_one(
            {
                Field.ID: invoice_key,
                "$or": [
                    {f"{issued}.{token_field}": token},
                    {
                        f"{_PENDING_PAYMENT_PATH}.{token_field}": token,
                        _CLAIM_EXPIRES_PATH: {"$gt": datetime.now(UTC)},
                    },
                ],
            },
            {f"{path}.{field}": 1 for path in paths for field in (token_field, payload_field)},
        )
        if row is not None:
            for source in (row, row.get(Field.INVOICE_WRITE_CLAIM, {})):
                snapshot = source.get(Field.PAYMENT_SNAPSHOT, {})
                payload = snapshot.get(payload_field)
                if snapshot.get(token_field) == token and isinstance(payload, str):
                    return qr_png(payload)
        raise NotFoundError(ErrorMessage.INVOICE_NOT_FOUND)

    async def _outstanding_documents(
        self, contract_id: str, before_period: str | None = None, building_id: str | None = None
    ) -> InvoiceDocuments:
        """Issued-but-unsettled invoices for a contract, newest period first."""
        query: dict[str, Any] = {
            Field.CONTRACT_ID: contract_id,
            Field.STATUS: {"$in": list(InvoiceStatus.OUTSTANDING)},
        }
        if building_id is not None:
            query[Field.BUILDING_ID] = building_id
        if before_period is not None:
            query[Field.PERIOD] = {"$lt": before_period}
        cursor = self._collection.find(query).sort(Field.PERIOD, -1)
        return [doc async for doc in cursor]

    async def settlement_for(self, invoice: InvoiceSchema) -> InvoiceSettlement:
        """What to actually transfer for this invoice, arrears included.

        Earlier periods are selected by comparing `period`, not by excluding this
        invoice's id. That keeps the answer identical whether the invoice is
        still a draft being sent for the first time or an unpaid one being
        resent — `send()` mails before it flips the status, so an id-based rule
        would depend on that ordering. It also stops a *later* period's debt from
        being reported as arrears when staff resend an older invoice.
        """
        documents = await self._outstanding_documents(
            invoice.contract_id, before_period=invoice.period, building_id=invoice.building_id
        )
        previous_due = sum(_remaining(doc) for doc in documents)
        invoice_due = max(invoice.total - invoice.paid_amount, 0.0)
        due_dates = [doc[Field.DUE_DATE] for doc in documents if doc.get(Field.DUE_DATE)]

        return InvoiceSettlement(
            invoice_total=to_vnd(invoice.total),
            paid_amount=to_vnd(invoice.paid_amount),
            invoice_due=to_vnd(invoice_due),
            previous_due=to_vnd(previous_due),
            amount_due=to_vnd(invoice_due + previous_due),
            earliest_due_date=min(due_dates) if due_dates else None,
        )

    async def balance_for(self, contract_id: str) -> TenantBalance:
        """Sum what a contract still owes across every issued invoice.

        Computed here rather than in the client because the invoice list is
        paginated: adding up one page would quietly under-report a tenant who
        has been here longer than a page.
        """
        documents = await self._outstanding_documents(contract_id)

        if not documents:
            return TenantBalance(
                outstanding=0.0,
                current_due=0.0,
                previous_due=0.0,
                unpaid_count=0,
            )

        # Sorted newest first, so the head is the period being billed now and the
        # tail is whatever was left unsettled before it.
        newest = documents[0]
        current_due = _remaining(newest)
        previous_due = sum(_remaining(doc) for doc in documents[1:])

        due_dates = [doc[Field.DUE_DATE] for doc in documents if doc.get(Field.DUE_DATE)]

        return TenantBalance(
            outstanding=to_vnd(current_due + previous_due),
            current_due=to_vnd(current_due),
            previous_due=to_vnd(previous_due),
            current_period=str(newest[Field.PERIOD]),
            due_date=min(due_dates) if due_dates else None,
            unpaid_count=len(documents),
        )

    async def get_document(self, invoice_id: str) -> dict[str, Any]:
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.ID: to_object_id(invoice_id, ErrorMessage.INVOICE_NOT_FOUND)}
        )
        if document is None:
            raise NotFoundError(ErrorMessage.INVOICE_NOT_FOUND)
        return document

    async def send(
        self, invoice_id: str, *, access: BuildingAccess | None = None, draft_only: bool = False
    ) -> InvoiceSchema:
        """Mail a stable copy, then commit the first issue after delivery succeeds."""
        document = await self._authorized_document(invoice_id, access, write=True)
        async with self._write_claim(document, draft_only=draft_only) as (claimed, token):
            invoice = await self._decorate(claimed)
            if not invoice.tenant_email:
                raise BadRequestError(ErrorMessage.INVOICE_NO_EMAIL)

            snapshot = _payment_snapshot(claimed)
            changes: dict[str, Any] = {}
            if _first_issue(invoice, snapshot):
                pending = claimed[Field.INVOICE_WRITE_CLAIM].get(Field.PAYMENT_SNAPSHOT)
                snapshot = (
                    InvoicePaymentSnapshot.model_validate(pending)
                    if pending is not None
                    else await payment_snapshot_for(invoice.building_id)
                )
                changes[Field.PAYMENT_SNAPSHOT] = snapshot.model_dump()
                staged = await self._collection.update_one(
                    {**identity(claimed), _CLAIM_TOKEN_PATH: token},
                    {"$set": {_PENDING_PAYMENT_PATH: changes[Field.PAYMENT_SNAPSHOT]}},
                )
                if not staged.matched_count:
                    raise ConflictError(ErrorMessage.RECORD_CHANGED)

            settlement = await self.settlement_for(invoice)
            await send_email(
                invoice.tenant_email,
                EmailTemplate.INVOICE_SUBJECT.format(
                    room_number=invoice.room_number or "", period=invoice.period
                ),
                render_invoice_email(invoice, settlement, snapshot),
                sensitive=True,
            )

            changes[Field.SENT_AT] = datetime.now(UTC)
            if invoice.status not in InvoiceStatus.PAYMENT_LOCKED:
                changes[Field.STATUS] = InvoiceStatus.UNPAID
            return await self._apply(claimed, token, changes)

    async def _capture_on_issue(
        self, document: dict[str, Any], invoice: InvoiceSchema, changes: dict[str, Any]
    ) -> None:
        if (
            changes[Field.STATUS] != InvoiceStatus.DRAFT
            and _first_issue(invoice, _payment_snapshot(document))
        ):
            snapshot = await payment_snapshot_for(invoice.building_id)
            changes[Field.PAYMENT_SNAPSHOT] = snapshot.model_dump()

    async def record_payment(
        self,
        invoice_id: str,
        paid_amount: float,
        *,
        notify: bool = True,
        access: BuildingAccess | None = None,
    ) -> InvoiceSchema:
        document = await self._authorized_document(invoice_id, access, write=True)
        async with self._write_claim(document) as (claimed, token):
            invoice = await self._decorate(claimed)
            if paid_amount < 0:
                raise BadRequestError(ErrorMessage.PAYMENT_NEGATIVE)
            if paid_amount > invoice.total:
                raise BadRequestError(ErrorMessage.PAYMENT_EXCEEDS_TOTAL)

            amount = to_vnd(paid_amount)
            if amount >= invoice.total:
                status = InvoiceStatus.PAID
            elif amount > 0:
                status = InvoiceStatus.PARTIALLY_PAID
            else:
                status = (
                    InvoiceStatus.DRAFT
                    if _first_issue(invoice, _payment_snapshot(claimed))
                    else InvoiceStatus.SENT
                )

            previous = to_vnd(invoice.paid_amount)
            changes: dict[str, Any] = {Field.PAID_AMOUNT: amount, Field.STATUS: status}
            await self._capture_on_issue(claimed, invoice, changes)
            updated = await self._apply(claimed, token, changes)
        # Corrections and repeat clicks do not send a payment notification.
        paid_now = status in (InvoiceStatus.PAID, InvoiceStatus.PARTIALLY_PAID)
        if notify and amount > previous and paid_now:
            await self._notify_payment(updated)
        return updated

    async def _notify_payment(self, invoice: InvoiceSchema) -> None:
        """Mail the payment confirmation, best-effort.

        The payment is already written and there is no transaction to undo it,
        so a missing address or a refused message is logged, never raised.
        """
        if not invoice.tenant_email:
            logger.info("Invoice %s has no tenant email; payment not mailed.", invoice.id)
            return

        settlement = await self.settlement_for(invoice)
        subject = (
            EmailTemplate.PAYMENT_SUBJECT_PAID
            if invoice.status == InvoiceStatus.PAID
            else EmailTemplate.PAYMENT_SUBJECT_PARTIAL
        )
        try:
            await send_email(
                invoice.tenant_email,
                subject.format(room_number=invoice.room_number or "", period=invoice.period),
                render_payment_email(invoice, settlement),
            )
        except EmailDeliveryError:
            logger.warning("Payment confirmation for invoice %s could not be mailed.", invoice.id)

    async def set_status(
        self, invoice_id: str, status: str, *, access: BuildingAccess | None = None
    ) -> InvoiceSchema:
        document = await self._authorized_document(invoice_id, access, write=True)
        async with self._write_claim(document) as (claimed, token):
            invoice = await self._decorate(claimed)
            if invoice.status != InvoiceStatus.DRAFT and status == InvoiceStatus.DRAFT:
                raise ConflictError(ErrorMessage.INVOICE_PERIOD_ISSUED)
            changes: dict[str, Any] = {Field.STATUS: status}
            await self._capture_on_issue(claimed, invoice, changes)
            return await self._apply(claimed, token, changes)

    async def send_pending(self) -> InvoiceDispatchResult:
        """Dispatch every draft invoice. Driven by the monthly scheduler.

        Counts both outcomes: a run that fails every send reports failed > 0
        rather than passing for an empty run.
        """
        cursor = self._collection.find({Field.STATUS: InvoiceStatus.DRAFT})
        ids = [str(doc[Field.ID]) async for doc in cursor]
        sent = 0
        failed = 0
        for invoice_id in ids:
            try:
                await self.send(invoice_id, draft_only=True)
            except (ConflictError, NotFoundError):
                # A concurrent sender, payment or draft rebuild won the claim.
                continue
            except BadRequestError:
                # A contract with no address cannot be mailed; the rest still go.
                logger.warning("Invoice %s has no tenant email; left as draft.", invoice_id)
                failed += 1
                continue
            except EmailDeliveryError:
                # One rejected address must not abort the batch, and the monthly
                # cron must not go red over it — send() leaves the invoice in
                # DRAFT, so the next run picks it up again.
                logger.warning("Invoice %s could not be mailed; left as draft.", invoice_id)
                failed += 1
                continue
            sent += 1
        return InvoiceDispatchResult(sent=sent, failed=failed)


invoice_service = InvoiceService()
