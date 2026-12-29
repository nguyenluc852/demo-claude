"""Electricity and water readings.

Saving a room's readings is what triggers its invoice for that period, so the
two stay in step without a separate "generate invoices" step.
"""

from datetime import UTC, datetime
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.common.building_access import BuildingAccess, BuildingIds, building_filter
from app.common.documents import serialize
from app.common.exceptions import BadRequestError, ConflictError, NotFoundError
from app.common.periods import Proration, current_period, previous_period
from app.core.constants import (
    Collection,
    ContractStatus,
    Field,
    MeterFilter,
    Pagination,
    ServiceCode,
)
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.meter import MeterReadingSave, MeterRow
from app.services.invoice import invoice_service
from app.services.room import room_service

_LIVE_STATUSES = (ContractStatus.ACTIVE, ContractStatus.EXPIRING, ContractStatus.OVERDUE)


def _matches_filter(row: MeterRow, tab: str) -> bool:
    if tab == MeterFilter.MISSING_ELECTRIC:
        return row.electric_new is None
    if tab == MeterFilter.MISSING_WATER:
        return row.water_new is None
    if tab == MeterFilter.COMPLETE:
        return row.electric_new is not None and row.water_new is not None
    return True


def _matches_search(row: MeterRow, search: str) -> bool:
    needle = search.strip().lower()
    if not needle:
        return True
    return needle in row.room_number.lower() or needle in (row.tenant_name or "").lower()


class MeterService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.METER_READINGS)

    async def _reading(self, room_id: str, period: str, building_id: str) -> dict[str, Any] | None:
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.ROOM_ID: room_id, Field.PERIOD: period, Field.BUILDING_ID: building_id}
        )
        return document

    async def _carried_forward(
        self, room_id: str, period: str, building_id: str
    ) -> tuple[float, float]:
        """Last period's closing numbers become this period's opening numbers."""
        previous = await self._reading(room_id, previous_period(period), building_id)
        if previous is None:
            return 0.0, 0.0
        return (
            float(previous.get("electric_new") or previous.get("electric_old") or 0),
            float(previous.get("water_new") or previous.get("water_old") or 0),
        )

    async def grid(
        self,
        period: str | None = None,
        tab: str = MeterFilter.ALL,
        search: str = "",
        building_id: str | None = None,
        *,
        allowed_building_ids: BuildingIds = None,
    ) -> list[MeterRow]:
        """One row per occupied room, both meters side by side."""
        target = period or current_period()

        rooms, _ = await room_service.list(
            0,
            Pagination.GRID_SIZE,
            building_id=building_id,
            allowed_building_ids=allowed_building_ids,
        )
        query = building_filter(allowed_building_ids, building_id)
        query.update(
            {
                Field.ROOM_ID: {"$in": [room.id for room in rooms]},
                Field.STATUS: {"$in": _LIVE_STATUSES},
            }
        )
        contracts = get_collection(Collection.CONTRACTS)
        by_room = {str(doc[Field.ROOM_ID]): doc async for doc in contracts.find(query)}
        invoices = get_collection(Collection.INVOICES)

        rows: list[MeterRow] = []
        for room in rooms:
            contract = by_room.get(room.id)
            if (
                not room.building_id
                or contract is None
                or contract.get(Field.BUILDING_ID) != room.building_id
            ):
                continue

            reading = await self._reading(room.id, target, room.building_id)
            if reading is None:
                electric_old, water_old = await self._carried_forward(
                    room.id, target, room.building_id
                )
                electric_new = water_new = None
            else:
                electric_old = float(reading.get("electric_old", 0))
                water_old = float(reading.get("water_old", 0))
                electric_new = reading.get("electric_new")
                water_new = reading.get("water_new")

            invoice = await invoices.find_one(
                {Field.ROOM_ID: room.id, Field.PERIOD: target, Field.BUILDING_ID: room.building_id}
            )

            row = MeterRow(
                building_id=room.building_id,
                room_id=room.id,
                room_number=room.room_number,
                floor=room.floor,
                contract_id=str(contract[Field.ID]),
                tenant_name=contract.get("tenant_name"),
                period=target,
                electric_old=electric_old,
                electric_new=None if electric_new is None else float(electric_new),
                water_old=water_old,
                water_new=None if water_new is None else float(water_new),
                invoice_id=str(invoice[Field.ID]) if invoice else None,
            )
            if _matches_filter(row, tab) and _matches_search(row, search):
                rows.append(row)
        return rows

    async def save(
        self,
        room_id: str,
        payload: MeterReadingSave,
        proration: Proration | None = None,
        *,
        access: BuildingAccess | None = None,
        expected_contract_id: str | None = None,
    ) -> MeterRow:
        """Persist one room's readings and rebuild that period's invoice.

        Refused with a 409 once that invoice has been issued (anything but a
        draft), or when it belongs to another contract (the previous tenant of
        a room re-let mid-month): nothing is written, not even the readings.

        Without `proration`, a period already billed as a final invoice keeps the
        proration stored on it: re-saving its meters must not quietly turn it
        back into a full month.
        """
        room = await room_service.get_document(room_id)
        if access:
            access.require_write(room.get(Field.BUILDING_ID))
        room_id = str(room[Field.ID])
        building_id = room.get(Field.BUILDING_ID)
        if not building_id:
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        contract = await get_collection(Collection.CONTRACTS).find_one(
            {
                Field.ROOM_ID: room_id,
                Field.BUILDING_ID: building_id,
                Field.STATUS: {"$in": _LIVE_STATUSES},
            }
        )
        if contract is None or (
            expected_contract_id and str(contract[Field.ID]) != expected_contract_id
        ):
            raise NotFoundError(ErrorMessage.METER_NO_ACTIVE_CONTRACT)

        period = payload.period
        contract_id = str(contract[Field.ID])
        # Before any write, readings included: an issued invoice, or one that
        # belongs to the previous tenant, stays with the readings it was billed
        # from.
        invoice = await invoice_service.find_for_period(room_id, period)
        if invoice and invoice.get(Field.BUILDING_ID) != building_id:
            raise NotFoundError(ErrorMessage.INVOICE_NOT_FOUND)
        invoice_service.ensure_rebuildable(invoice, contract_id)
        existing = await self._collection.find_one({Field.ROOM_ID: room_id, Field.PERIOD: period})
        if existing and existing.get(Field.BUILDING_ID) != building_id:
            raise NotFoundError(ErrorMessage.METER_NOT_FOUND)
        if existing is None:
            electric_old, water_old = await self._carried_forward(room_id, period, building_id)
        else:
            electric_old = float(existing.get("electric_old", 0))
            water_old = float(existing.get("water_old", 0))

        # A meter never runs backwards; catching it here keeps a bad reading out
        # of the invoice rather than producing a negative charge.
        if payload.electric_new is not None and payload.electric_new < electric_old:
            raise BadRequestError(ErrorMessage.METER_BELOW_PREVIOUS)
        if payload.water_new is not None and payload.water_new < water_old:
            raise BadRequestError(ErrorMessage.METER_BELOW_PREVIOUS)

        document: dict[str, Any] = {
            Field.ROOM_ID: room_id,
            Field.CONTRACT_ID: contract_id,
            Field.BUILDING_ID: room.get(Field.BUILDING_ID),
            Field.PERIOD: period,
            "electric_old": electric_old,
            "electric_new": payload.electric_new,
            "water_old": water_old,
            "water_new": payload.water_new,
            "recorded_at": datetime.now(UTC),
        }
        async with invoice_service.draft_write(invoice, contract_id) as claim:
            try:
                await self._collection.update_one(
                    {Field.ROOM_ID: room_id, Field.PERIOD: period, Field.BUILDING_ID: building_id},
                    {"$set": document},
                    upsert=True,
                )
            except DuplicateKeyError as exc:
                raise ConflictError(ErrorMessage.RECORD_CHANGED) from exc

            # Only a period with both meters closed can be billed.
            if payload.electric_new is not None and payload.water_new is not None:
                if proration is None:
                    proration = await self._stored_proration(room_id, period, contract_id)
                await invoice_service.upsert_for_period(
                    room=room,
                    contract=contract,
                    period=period,
                    electric_usage=payload.electric_new - electric_old,
                    water_usage=payload.water_new - water_old,
                    meters={
                        ServiceCode.ELECTRICITY: (electric_old, payload.electric_new),
                        ServiceCode.WATER: (water_old, payload.water_new),
                    },
                    proration=proration,
                    claim=claim,
                )

        invoice = await get_collection(Collection.INVOICES).find_one(
            {Field.ROOM_ID: room_id, Field.PERIOD: period, Field.BUILDING_ID: building_id}
        )
        return MeterRow(
            building_id=building_id,
            room_id=room_id,
            room_number=str(room[Field.ROOM_NUMBER]),
            floor=int(room[Field.FLOOR]),
            contract_id=str(contract[Field.ID]),
            tenant_name=contract.get("tenant_name"),
            period=period,
            electric_old=electric_old,
            electric_new=payload.electric_new,
            water_old=water_old,
            water_new=payload.water_new,
            invoice_id=str(invoice[Field.ID]) if invoice else None,
        )

    async def _stored_proration(
        self, room_id: str, period: str, contract_id: str
    ) -> Proration | None:
        """The day counts of this contract's own final invoice for the period.

        Another contract's proration is never inherited: those days were the
        previous tenant's stay, not this one's.
        """
        invoice = await invoice_service.find_for_period(room_id, period)
        if invoice is None or str(invoice.get(Field.CONTRACT_ID)) != contract_id:
            return None
        days_stayed = invoice.get(Field.DAYS_STAYED)
        days_in_period = invoice.get(Field.DAYS_IN_PERIOD)
        if days_stayed is None or days_in_period is None:
            return None
        return Proration(days_stayed=int(days_stayed), days_in_period=int(days_in_period))

    async def history(self, room_id: str, limit: int) -> list[dict[str, Any]]:
        cursor = self._collection.find({Field.ROOM_ID: room_id}).sort(Field.PERIOD, -1).limit(limit)
        return [serialize(doc) async for doc in cursor]


meter_service = MeterService()
