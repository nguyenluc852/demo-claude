"""Leases.

Signing a contract is the event that provisions the tenant's login and flips the
room to occupied; terminating one hands the room back to the available pool.
"""

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.common.building_access import BuildingAccess, BuildingIds, building_filter, identity
from app.common.documents import serialize, to_object_id
from app.common.exceptions import (
    AppError,
    BadRequestError,
    ConflictError,
    EmailDeliveryError,
    ForbiddenError,
    NotFoundError,
)
from app.common.periods import today_utc
from app.core.config import settings
from app.core.constants import Business, Collection, ContractStatus, Field, RoomStatus, UserRole
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.building import ContractSettingsSnapshot
from app.schemas.contract import ContractCreate, ContractSchema, ContractUpdate
from app.services.auth import send_verification_email
from app.services.building import building_service, default_payment
from app.services.household import household_service
from app.services.move_out import move_out_service
from app.services.room import room_service
from app.services.user import user_service

logger = logging.getLogger(__name__)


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


async def _send_verification(email: str, token: str, *, sensitive: bool = False) -> None:
    """Mail the verification link, but never let the provider undo the signing.

    The contract, the room status and the tenant account are already written by
    the time this runs, and there is no transaction to roll them back. Failing
    the request here reported an error for work that had in fact succeeded, and
    the next attempt hit "room already occupied" with no explanation.

    The tenant stays unverified and visible as such in the contract list, where
    staff can send the link again.
    """
    try:
        await send_verification_email(email, token, sensitive=sensitive)
    except EmailDeliveryError:
        logger.warning(
            "Contract verification email was refused. Staff can resend it."
        )


class ContractService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.CONTRACTS)

    async def _decorate(self, document: dict[str, Any]) -> ContractSchema:
        """Attach the room number and the freshly derived status."""
        data = serialize(document)
        data[Field.STATUS] = derive_status(str(data[Field.STATUS]), data["end_date"])
        room_id = data.get(Field.ROOM_ID)
        room = (
            await get_collection(Collection.ROOMS).find_one(
                {Field.ID: ObjectId(str(room_id)), Field.BUILDING_ID: data.get(Field.BUILDING_ID)}
            )
            if room_id and ObjectId.is_valid(str(room_id))
            else None
        )
        data[Field.ROOM_NUMBER] = room.get(Field.ROOM_NUMBER) if room else None

        account = await user_service.get_by_email(str(data["tenant_email"]))
        data["email_verified"] = bool(
            account
            and account.get(Field.CONTRACT_ID) == data["id"]
            and account.get("email_verified")
        )
        return ContractSchema.model_validate(data)

    async def list(
        self,
        offset: int,
        limit: int,
        status: str | None = None,
        building_id: str | None = None,
        *,
        allowed_building_ids: BuildingIds = None,
    ) -> tuple[list[ContractSchema], int]:
        query: dict[str, Any] = {Field.STATUS: status} if status else {}
        query.update(building_filter(allowed_building_ids, building_id))
        total: int = await self._collection.count_documents(query)
        cursor = self._collection.find(query).sort(Field.CREATED_AT, -1).skip(offset).limit(limit)
        return [await self._decorate(doc) async for doc in cursor], total

    async def authorize(
        self, contract_id: str, access: BuildingAccess, *, write: bool
    ) -> dict[str, Any]:
        document = await self.get_document(contract_id)
        check = access.require_write if write else access.require_read
        check(document.get(Field.BUILDING_ID))
        return document

    async def get(
        self, contract_id: str, *, access: BuildingAccess | None = None
    ) -> ContractSchema:
        document = await self.get_document(contract_id)
        if access:
            access.require_read(document.get(Field.BUILDING_ID))
        return await self._decorate(document)

    async def for_export(
        self, contract_id: str, access: BuildingAccess
    ) -> tuple[ContractSchema, ContractSettingsSnapshot | None]:
        document = await self.authorize(contract_id, access, write=False)
        raw = document.get(Field.CONTRACT_SETTINGS_SNAPSHOT)
        snapshot = ContractSettingsSnapshot.model_validate(raw) if raw is not None else None
        return await self._decorate(document), snapshot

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
        if status not in ContractStatus.LIVE:
            raise ForbiddenError(ErrorMessage.CONTRACT_NOT_EDITABLE)

    async def active_for_room(self, room_id: str) -> dict[str, Any] | None:
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.ROOM_ID: room_id, Field.STATUS: {"$in": ContractStatus.LIVE}}
        )
        return document

    async def create(
        self,
        payload: ContractCreate,
        *,
        allow_past_start: bool = False,
        access: BuildingAccess | None = None,
        reserved_id: ObjectId | None = None,
        expected_building_id: str | None = None,
    ) -> ContractSchema:
        """Sign a new lease.

        A new lease may not start before today (UTC). Only creation is checked:
        editing a running lease must not trip over its own start date. The seed
        backfills history, so it alone passes `allow_past_start`; the route never does.
        """
        room = await room_service.get_document(payload.room_id)  # 404s on an unknown room
        room_id = str(room[Field.ID])
        building_id = room.get(Field.BUILDING_ID)
        if access:
            access.require_write(building_id)
        if not building_id:
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        if expected_building_id is not None and building_id != expected_building_id:
            raise ConflictError(ErrorMessage.INTAKE_ROOM_MOVED)
        if not allow_past_start and _start_day(payload.start_date) < today_utc():
            raise BadRequestError(ErrorMessage.CONTRACT_START_IN_PAST)
        if await self.active_for_room(room_id) is not None:
            raise ConflictError(ErrorMessage.ROOM_ALREADY_OCCUPIED)

        if reserved_id is not None and room[Field.STATUS] != RoomStatus.AVAILABLE:
            raise ConflictError(ErrorMessage.INTAKE_ROOM_UNAVAILABLE)

        building = await building_service.get(building_id)
        configured = await building_service.settings_for(building.id)
        address = building.address
        if not address and building.name == Business.DEFAULT_BUILDING_NAME:
            address = Business.LEGACY_BUILDING_ADDRESS
        snapshot = ContractSettingsSnapshot(**configured.model_dump(), building_address=address)
        snapshot.payment = snapshot.payment or default_payment()
        snapshot.party_a = snapshot.party_a or settings.legacy_contract_party_a
        snapshot.contact_phone = snapshot.contact_phone or settings.legacy_contract_contact_phone
        snapshot.zalo_phone = snapshot.zalo_phone or settings.legacy_contract_zalo_phone

        candidate = await user_service.tenant_candidate(payload.tenant_email, access)
        document: dict[str, Any] = {
            **payload.model_dump(),
            Field.ROOM_ID: room_id,
            Field.TENANT_EMAIL: payload.tenant_email.lower(),
            # A snapshot of the room's building, so lists and revenue can be
            # scoped without joining back to the room.
            Field.BUILDING_ID: building_id,
            Field.CONTRACT_SETTINGS_SNAPSHOT: snapshot.model_dump(),
            Field.STATUS: ContractStatus.ACTIVE,
            Field.CREATED_AT: datetime.now(UTC),
        }
        if reserved_id is not None:
            document[Field.ID] = reserved_id
            document[Field.CONTRACT_CREATION_PENDING] = True
        try:
            result = await self._collection.insert_one(document)
        except DuplicateKeyError as exc:
            if reserved_id is not None and await self._collection.find_one({Field.ID: reserved_id}):
                # An existing reserved ID is evidence for reconciliation.
                raise
            raise ConflictError(ErrorMessage.ROOM_ALREADY_OCCUPIED) from exc
        document[Field.ID] = result.inserted_id

        rooms = get_collection(Collection.ROOMS)
        claimed = await rooms.update_one(
            {**identity(room), Field.STATUS: room[Field.STATUS]},
            {"$set": {Field.STATUS: RoomStatus.OCCUPIED}},
        )
        if not claimed.matched_count:
            await self._collection.delete_one(identity(document))
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        try:
            token = await user_service.provision_tenant(
                email=payload.tenant_email,
                phone=payload.tenant_phone,
                contract_id=result.inserted_id,
                existing=candidate,
                access=access,
                building_id=building_id,
            )
        except AppError:
            # Retain the live-room index entry until the room has been restored.
            await rooms.update_one(
                {**identity(room), Field.STATUS: RoomStatus.OCCUPIED},
                {"$set": {Field.STATUS: room[Field.STATUS]}},
            )
            await self._collection.delete_one(identity(document))
            raise
        if reserved_id is not None:
            await self._release_creation(document)
        if token:
            await _send_verification(payload.tenant_email, token, sensitive=reserved_id is not None)

        return await self._decorate(document)

    async def _release_creation(self, document: dict[str, Any]) -> None:
        await self._collection.update_one(
            {**identity(document), Field.CONTRACT_CREATION_PENDING: True},
            {"$unset": {Field.CONTRACT_CREATION_PENDING: ""}},
        )

    async def recover_creation(
        self, reserved_id: ObjectId, room_id: str, building_id: str, email: str
    ) -> ContractSchema | None:
        """Read back a reserved contract only once all signing writes are present."""
        document = await self._collection.find_one({
            Field.ID: reserved_id,
            Field.ROOM_ID: room_id,
            Field.BUILDING_ID: building_id,
            Field.TENANT_EMAIL: email,
            Field.STATUS: {"$in": ContractStatus.LIVE},
        })
        if document is None:
            return None
        room = await get_collection(Collection.ROOMS).find_one({
            Field.ID: ObjectId(room_id),
            Field.BUILDING_ID: building_id,
            Field.STATUS: RoomStatus.OCCUPIED,
        })
        account = await user_service.get_by_email(email)
        if (
            room is None
            or account is None
            or account.get(Field.ROLE) != UserRole.TENANT
            or account.get(Field.CONTRACT_ID) != str(reserved_id)
        ):
            return None
        if document.get(Field.CONTRACT_CREATION_PENDING):
            await self._release_creation(document)
        return await self._decorate(document)

    async def update(
        self, contract_id: str, payload: ContractUpdate, *, access: BuildingAccess | None = None
    ) -> ContractSchema:
        existing = await self.get_document(contract_id)
        building_id = existing.get(Field.BUILDING_ID)
        if access:
            access.require_write(building_id)
        changes = payload.model_dump(exclude_none=True)

        if changes.get(Field.STATUS) == ContractStatus.TERMINATED and access and not access.admin:
            await self._check_room(existing)
        new_email = changes.get("tenant_email")
        if new_email:
            changes["tenant_email"] = str(new_email).lower()

        changing = bool(new_email and changes["tenant_email"] != existing["tenant_email"].lower())
        candidate = (
            await user_service.tenant_candidate(str(new_email), access) if changing else None
        )
        previous = None
        if changes:
            guard: dict[str, Any] = {
                **identity(existing),
                Field.TENANT_EMAIL: existing[Field.TENANT_EMAIL],
                Field.TENANT_BINDING_PENDING: {"$exists": False},
                Field.CONTRACT_CREATION_PENDING: {"$exists": False},
            }
            write_guard = dict(guard)
            if Field.OCCUPANTS in changes:
                # The holder takes one place: never fewer places than people already
                # listed. Checked in the same write that changes `occupants`, so a
                # resident added a moment earlier cannot slip past it.
                write_guard["$expr"] = {
                    "$lte": [
                        {"$ifNull": [f"${Field.RESIDENT_COUNT}", 0]},
                        changes[Field.OCCUPANTS] - 1,
                    ]
                }
            # Claim the binding in the same write that publishes the new email.
            # Another patch or delete must wait until provisioning and detach finish.
            write = {**changes, Field.TENANT_BINDING_PENDING: True} if changing else changes
            try:
                previous = await self._collection.find_one_and_update(
                    write_guard, {"$set": write}
                )
            except DuplicateKeyError as exc:
                raise ConflictError(ErrorMessage.ROOM_ALREADY_OCCUPIED) from exc
            if previous is None:
                if Field.OCCUPANTS not in changes or not await self._collection.find_one(guard):
                    raise ConflictError(ErrorMessage.RECORD_CHANGED)
                raise BadRequestError(ErrorMessage.OCCUPANTS_BELOW_RESIDENTS)

        if changing and previous is not None:
            pending = {**identity(existing), Field.TENANT_BINDING_PENDING: True}
            try:
                token = await user_service.provision_tenant(
                    email=str(new_email),
                    phone=str(changes.get(Field.TENANT_PHONE, previous[Field.TENANT_PHONE])),
                    contract_id=existing[Field.ID],
                    existing=candidate,
                    access=access,
                    building_id=building_id,
                    reset=True,
                )
            except AppError:
                # Restore the pre-write fields and release the claim together.
                await self._collection.update_one(
                    pending,
                    {
                        "$set": {k: previous[k] for k in changes if k in previous},
                        "$unset": {
                            Field.TENANT_BINDING_PENDING: "",
                            **{k: "" for k in changes if k not in previous},
                        },
                    },
                )
                raise
            await user_service.detach_tenant(
                previous[Field.TENANT_EMAIL], str(previous[Field.ID])
            )
            await self._collection.update_one(
                pending, {"$unset": {Field.TENANT_BINDING_PENDING: ""}}
            )
            if token:
                await _send_verification(str(new_email), token)
        if changes.get(Field.STATUS) == ContractStatus.TERMINATED:
            await room_service.set_status(
                ObjectId(str(existing[Field.ROOM_ID])),
                RoomStatus.AVAILABLE,
                building_id=building_id,
            )
        return await self.get(contract_id, access=access)

    async def _check_room(self, contract: dict[str, Any]) -> None:
        room = await room_service.get_document(contract[Field.ROOM_ID])
        if room.get(Field.BUILDING_ID) != contract.get(Field.BUILDING_ID):
            raise NotFoundError(ErrorMessage.ROOM_NOT_FOUND)

    async def delete(self, contract_id: str, access: BuildingAccess) -> None:
        existing = await self.authorize(contract_id, access, write=True)
        if not access.admin:
            await self._check_room(existing)
        guard = {
            **identity(existing),
            Field.STATUS: existing[Field.STATUS],
            Field.TENANT_EMAIL: existing[Field.TENANT_EMAIL],
            Field.TENANT_BINDING_PENDING: {"$exists": False},
            Field.CONTRACT_CREATION_PENDING: {"$exists": False},
        }
        result = await self._collection.delete_one(guard)
        if not result.deleted_count:
            await self.authorize(contract_id, access, write=True)
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        key = str(existing[Field.ID])
        await household_service.delete_for_contract(key)
        await move_out_service.delete_for_contract(key, existing.get(Field.BUILDING_ID))
        await user_service.detach_tenant(existing["tenant_email"], key)
        # Termination already released the room. It may be gone or re-let.
        if existing[Field.STATUS] != ContractStatus.TERMINATED:
            await room_service.set_status(
                ObjectId(str(existing[Field.ROOM_ID])),
                RoomStatus.AVAILABLE,
                building_id=existing.get(Field.BUILDING_ID),
            )


contract_service = ContractService()
