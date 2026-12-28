"""Leases.

Signing a contract is the event that provisions the tenant's login and flips the
room to occupied; terminating one hands the room back to the available pool.
"""

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

from bson import ObjectId

from app.common.building_access import BuildingIds, building_filter
from app.common.documents import serialize, to_object_id
from app.common.exceptions import (
    BadRequestError,
    ConflictError,
    EmailDeliveryError,
    ForbiddenError,
    NotFoundError,
)
from app.common.periods import today_utc
from app.core.constants import Business, Collection, ContractStatus, Field, RoomStatus
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.contract import ContractCreate, ContractSchema, ContractUpdate
from app.services.auth import send_verification_email
from app.services.household import household_service
from app.services.move_out import move_out_service
from app.services.room import room_service
from app.services.user import user_service

logger = logging.getLogger(__name__)

_LIVE_STATUSES = (ContractStatus.ACTIVE, ContractStatus.EXPIRING, ContractStatus.OVERDUE)


def derive_status(current: str, end_date: datetime) -> str:
    """Expiry is a function of the clock, so it is recomputed rather than stored."""
    if current == ContractStatus.TERMINATED:
        return current
    now = datetime.now(UTC)
    deadline = end_date if end_date.tzinfo else end_date.replace(tzinfo=UTC)
    if deadline <= now:
        return ContractStatus.OVERDUE
    if deadline - now <= timedelta(days=Business.EXPIRING_WINDOW_DAYS):
        return ContractStatus.EXPIRING
    return current if current == ContractStatus.OVERDUE else ContractStatus.ACTIVE


def _start_day(start: datetime) -> date:
    """The UTC calendar day a lease starts on; a naive value is taken as UTC."""
    return start.astimezone(UTC).date() if start.tzinfo else start.date()


async def _send_verification(email: str, token: str) -> None:
    """Mail the verification link, but never let the provider undo the signing.

    The contract, the room status and the tenant account are already written by
    the time this runs, and there is no transaction to roll them back. Failing
    the request here reported an error for work that had in fact succeeded, and
    the next attempt hit "room already occupied" with no explanation.

    The tenant stays unverified and visible as such in the contract list, where
    staff can send the link again.
    """
    try:
        await send_verification_email(email, token)
    except EmailDeliveryError:
        logger.warning(
            "Contract signed for %s but the verification email was refused; "
            "the tenant stays unverified until it is sent again.",
            email,
        )


class ContractService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.CONTRACTS)

    async def _decorate(self, document: dict[str, Any]) -> ContractSchema:
        """Attach the room number and the freshly derived status."""
        data = serialize(document)
        data[Field.STATUS] = derive_status(str(data[Field.STATUS]), data["end_date"])
        room = await get_collection(Collection.ROOMS).find_one(
            {Field.ID: ObjectId(str(data[Field.ROOM_ID]))}
        )
        data[Field.ROOM_NUMBER] = room.get(Field.ROOM_NUMBER) if room else None

        account = await user_service.get_by_email(str(data["tenant_email"]))
        data["email_verified"] = bool(account and account.get("email_verified"))
        return ContractSchema.model_validate(data)

    async def list(
        self,
        offset: int,
        limit: int,
        status: str | None = None,
        building_id: str | None = None, *, allowed_building_ids: BuildingIds = None) -> tuple[list[ContractSchema], int]:
        query: dict[str, Any] = {Field.STATUS: status} if status else {}
        query.update(building_filter(allowed_building_ids, building_id))
        total: int = await self._collection.count_documents(query)
        cursor = self._collection.find(query).sort(Field.CREATED_AT, -1).skip(offset).limit(limit)
        return [await self._decorate(doc) async for doc in cursor], total

    async def get(self, contract_id: str) -> ContractSchema:
        return await self._decorate(await self.get_document(contract_id))

    async def get_document(self, contract_id: str) -> dict[str, Any]:
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.ID: to_object_id(contract_id, ErrorMessage.CONTRACT_NOT_FOUND)}
        )
        if document is None:
            raise NotFoundError(ErrorMessage.CONTRACT_NOT_FOUND)
        return document

    async def require_live(self, contract_id: str) -> None:
        """Tenants may only edit while the lease runs; an ended one is read-only."""
        document = await self.get_document(contract_id)
        status = derive_status(str(document[Field.STATUS]), document["end_date"])
        if status not in _LIVE_STATUSES:
            raise ForbiddenError(ErrorMessage.CONTRACT_NOT_EDITABLE)

    async def active_for_room(self, room_id: str) -> dict[str, Any] | None:
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.ROOM_ID: room_id, Field.STATUS: {"$in": _LIVE_STATUSES}}
        )
        return document

    async def create(
        self, payload: ContractCreate, *, allow_past_start: bool = False
    ) -> ContractSchema:
        """Sign a new lease.

        A new lease may not start before today (UTC). Only creation is checked:
        editing a running lease must not trip over its own start date. The seed
        backfills history, so it alone passes `allow_past_start`; the route never does.
        """
        room = await room_service.get_document(payload.room_id)  # 404s on an unknown room
        if not allow_past_start and _start_day(payload.start_date) < today_utc():
            raise BadRequestError(ErrorMessage.CONTRACT_START_IN_PAST)
        if await self.active_for_room(payload.room_id) is not None:
            raise ConflictError(ErrorMessage.ROOM_ALREADY_OCCUPIED)

        document: dict[str, Any] = {
            **payload.model_dump(),
            "tenant_email": payload.tenant_email.lower(),
            # A snapshot of the room's building, so lists and revenue can be
            # scoped without joining back to the room.
            Field.BUILDING_ID: room.get(Field.BUILDING_ID),
            Field.STATUS: ContractStatus.ACTIVE,
            Field.CREATED_AT: datetime.now(UTC),
        }
        result = await self._collection.insert_one(document)
        document[Field.ID] = result.inserted_id

        await room_service.set_status(
            ObjectId(payload.room_id), RoomStatus.OCCUPIED
        )

        token = await user_service.provision_tenant(
            email=payload.tenant_email,
            phone=payload.tenant_phone,
            contract_id=result.inserted_id,
        )
        if token:
            await _send_verification(payload.tenant_email, token)

        return await self._decorate(document)

    async def update(self, contract_id: str, payload: ContractUpdate) -> ContractSchema:
        existing = await self.get_document(contract_id)
        changes = payload.model_dump(exclude_none=True)

        new_email = changes.get("tenant_email")
        if new_email:
            changes["tenant_email"] = str(new_email).lower()

        if changes:
            guard: dict[str, Any] = {Field.ID: existing[Field.ID]}
            if Field.OCCUPANTS in changes:
                # The holder takes one place: never fewer places than people already
                # listed. Checked in the same write that changes `occupants`, so a
                # resident added a moment earlier cannot slip past it.
                guard["$expr"] = {
                    "$lte": [
                        {"$ifNull": [f"${Field.RESIDENT_COUNT}", 0]},
                        changes[Field.OCCUPANTS] - 1,
                    ]
                }
            updated = await self._collection.update_one(guard, {"$set": changes})
            if updated.matched_count == 0:
                raise BadRequestError(ErrorMessage.OCCUPANTS_BELOW_RESIDENTS)

        # A changed address is unproven until the new owner clicks the link.
        if new_email and str(new_email).lower() != str(existing["tenant_email"]).lower():
            token = await user_service.provision_tenant(
                email=str(new_email),
                phone=str(changes.get("tenant_phone", existing["tenant_phone"])),
                contract_id=existing[Field.ID],
            ) or await user_service.reset_verification(str(new_email), existing[Field.ID])
            await _send_verification(str(new_email), token)

        if changes.get(Field.STATUS) == ContractStatus.TERMINATED:
            await room_service.set_status(
                ObjectId(str(existing[Field.ROOM_ID])), RoomStatus.AVAILABLE
            )

        return await self.get(contract_id)

    async def delete(self, contract_id: str) -> None:
        existing = await self.get_document(contract_id)
        await household_service.delete_for_contract(str(existing[Field.ID]))
        await move_out_service.delete_for_contract(str(existing[Field.ID]))
        await self._collection.delete_one({Field.ID: existing[Field.ID]})
        # The room must not stay marked occupied by a contract that no longer exists.
        await room_service.set_status(
            ObjectId(str(existing[Field.ROOM_ID])), RoomStatus.AVAILABLE
        )


contract_service = ContractService()
