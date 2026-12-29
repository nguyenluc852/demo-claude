"""Building catalogue and startup reconciliation of historical building links."""

import logging
import re
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId

from app.common.building_access import BuildingIds
from app.common.documents import canonical_id, serialize, to_object_id
from app.common.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.constants import Business, Collection, Field, UserRole, VietQr
from app.core.messages import EmailTemplate, ErrorMessage
from app.db.mongo import get_collection
from app.schemas.building import (
    BuildingCreate,
    BuildingPayment,
    BuildingSchema,
    BuildingSettings,
    BuildingUpdate,
)
from app.services.service_setting import service_setting_service

# `list` is a method on this service and shadows the builtin inside the class
# body, so the return type is spelled out here, as services/room.py does.
Buildings = list[BuildingSchema]

logger = logging.getLogger(__name__)


def default_payment() -> BuildingPayment:
    return BuildingPayment(
        bank_name=EmailTemplate.LEGACY_BANK_NAME,
        bank_bin=VietQr.LEGACY_BANK_BIN,
        account_number=EmailTemplate.LEGACY_ACCOUNT_NUMBER,
        account_holder=EmailTemplate.LEGACY_ACCOUNT_HOLDER,
    )


async def reconcile_history() -> None:
    """Resolve parents before children. Keep contradictory snapshots for manual review."""
    valid = {
        str(b[Field.ID]) async for b in get_collection(Collection.BUILDINGS).find({}, {Field.ID: 1})
    }
    rooms: dict[str, str] = {}
    for name in (Collection.ROOMS, Collection.SERVICES):
        async for row in get_collection(name).find({}, {Field.BUILDING_ID: 1}):
            key = row.get(Field.BUILDING_ID)
            if not isinstance(key, str) or key not in valid:
                logger.warning("Unresolved building: %s %s", name, row[Field.ID])
            elif name == Collection.ROOMS:
                rooms[str(row[Field.ID])] = key

    contracts: dict[str, tuple[str, str | None]] = {}
    fields = {
        Field.ROOM_ID: 1,
        Field.CONTRACT_ID: 1,
        Field.BUILDING_ID: 1,
        Field.UNVERIFIED_BUILDING_ID: 1,
    }
    for name in (
        Collection.CONTRACTS,
        Collection.METER_READINGS,
        Collection.INVOICES,
        Collection.MOVE_OUT_NOTICES,
    ):
        collection = get_collection(name)
        async for row in collection.find({}, fields):
            room_id = canonical_id(str(row.get(Field.ROOM_ID) or ""))
            contract_id = canonical_id(str(row.get(Field.CONTRACT_ID) or ""))
            stored = row.get(Field.BUILDING_ID)
            current = canonical_id(str(stored)) if stored else None
            source = rooms.get(room_id)
            inconsistent = False
            if name != Collection.CONTRACTS and contract_id in contracts:
                parent_room, parent_key = contracts[contract_id]
                inconsistent = bool(
                    (room_id and room_id != parent_room)
                    or not parent_key
                    or (source and source != parent_key)
                )
                source = parent_key
            if current and (current not in valid or (source and current != source)):
                inconsistent = True
            resolved = current or source
            if inconsistent or (not current and Field.UNVERIFIED_BUILDING_ID in row):
                resolved = None
            guard = {
                Field.ID: row[Field.ID],
                Field.BUILDING_ID: stored,
                Field.ROOM_ID: row.get(Field.ROOM_ID),
                Field.CONTRACT_ID: row.get(Field.CONTRACT_ID),
            }
            if resolved != stored:
                changes: dict[str, Any] = {Field.BUILDING_ID: resolved}
                if not resolved:
                    changes[Field.UNVERIFIED_BUILDING_ID] = stored
                result = await collection.update_one(guard, {"$set": changes})
                if not result.matched_count:
                    resolved = None
            if not resolved:
                logger.warning("Unresolved building: %s %s", name, row[Field.ID])
            if name == Collection.CONTRACTS:
                contracts[str(row[Field.ID])] = (room_id, resolved)


class BuildingService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.BUILDINGS)

    async def list(self, limit: int, *, allowed_building_ids: BuildingIds = None) -> Buildings:
        query = (
            {}
            if allowed_building_ids is None
            else {
                Field.ID: {
                    "$in": [ObjectId(i) for i in allowed_building_ids if ObjectId.is_valid(i)]
                }
            }
        )
        cursor = self._collection.find(query).sort(Field.ID, 1).limit(limit)
        return [BuildingSchema.model_validate(serialize(doc)) async for doc in cursor]

    async def names(self) -> dict[str, str]:
        """Building id -> name, for labelling rows without a lookup per row."""
        cursor = self._collection.find({}, {Field.NAME: 1})
        return {str(doc[Field.ID]): str(doc[Field.NAME]) async for doc in cursor}

    async def public_room_contacts(self) -> dict[str, dict[str, Any]]:
        settings_field = Field.BUILDING_SETTINGS
        projection = {
            Field.NAME: 1,
            f"{settings_field}.contact_phone": 1,
            f"{settings_field}.zalo_phone": 1,
        }
        return {
            str(row[Field.ID]): {
                "building_name": row[Field.NAME],
                "contact_phone": row.get(settings_field, {}).get("contact_phone"),
                "zalo_phone": row.get(settings_field, {}).get("zalo_phone"),
            }
            async for row in self._collection.find({}, projection)
        }

    async def get(self, building_id: str) -> BuildingSchema:
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.ID: to_object_id(building_id, ErrorMessage.BUILDING_NOT_FOUND)}
        )
        if document is None:
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        return BuildingSchema.model_validate(serialize(document))

    async def settings_for(self, building_id: str | None) -> BuildingSettings:
        if building_id is None or not ObjectId.is_valid(building_id):
            return BuildingSettings()
        return await self._read_settings(ObjectId(building_id), require_building=False)

    async def get_settings(self, building_id: str) -> BuildingSettings:
        object_id = to_object_id(building_id, ErrorMessage.BUILDING_NOT_FOUND)
        return await self._read_settings(object_id, require_building=True)

    async def _read_settings(
        self, building_id: ObjectId, *, require_building: bool
    ) -> BuildingSettings:
        row = await self._collection.find_one({Field.ID: building_id}, {Field.BUILDING_SETTINGS: 1})
        if row is None and require_building:
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        payload = BuildingSettings.model_validate((row or {}).get(Field.BUILDING_SETTINGS, {}))
        if payload.manager_id and not await self._is_manager(payload.manager_id, building_id):
            # A role/grant may have changed since the designation was saved.
            payload.manager_id = None
        return payload

    async def _is_manager(self, manager_id: str, building_id: ObjectId) -> bool:
        if not ObjectId.is_valid(manager_id):
            return False
        manager = await get_collection(Collection.USERS).find_one(
            {
                Field.ID: ObjectId(manager_id),
                Field.ROLE: UserRole.MANAGER,
                f"{Field.BUILDING_ACCESS}.{Field.BUILDING_ID}": str(building_id),
            },
            {Field.ID: 1},
        )
        return manager is not None

    async def put_settings(self, building_id: str, payload: BuildingSettings) -> BuildingSettings:
        object_id = to_object_id(building_id, ErrorMessage.BUILDING_NOT_FOUND)
        await self.get(building_id)
        if payload.manager_id is not None:
            if not await self._is_manager(payload.manager_id, object_id):
                raise BadRequestError(ErrorMessage.BUILDING_MANAGER_NOT_ASSIGNED)
            payload = payload.model_copy(update={"manager_id": canonical_id(payload.manager_id)})
        result = await self._collection.update_one(
            {Field.ID: object_id}, {"$set": {Field.BUILDING_SETTINGS: payload.model_dump()}}
        )
        if not result.matched_count:
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        return payload

    async def _insert(self, payload: BuildingCreate) -> BuildingSchema:
        document: dict[str, Any] = {**payload.model_dump(), Field.CREATED_AT: datetime.now(UTC)}
        result = await self._collection.insert_one(document)
        document[Field.ID] = result.inserted_id
        return BuildingSchema.model_validate(serialize(document))

    async def _require_free_name(self, name: str, exclude: ObjectId | None = None) -> None:
        """Names are unique ignoring case; the schema has already stripped them.

        Checked here rather than by an index: a case-insensitive unique index
        needs a collation, and an existing database may already hold clashes
        that would stop the API from starting.
        """
        query: dict[str, Any] = {Field.NAME: re.compile(f"^{re.escape(name)}$", re.IGNORECASE)}
        if exclude is not None:
            query[Field.ID] = {"$ne": exclude}
        if await self._collection.find_one(query) is not None:
            raise ConflictError(ErrorMessage.BUILDING_NAME_TAKEN)

    async def create(self, payload: BuildingCreate) -> BuildingSchema:
        """A new building can bill at once: it starts with the standard prices."""
        await self._require_free_name(payload.name)
        building = await self._insert(payload)
        await service_setting_service.ensure_defaults(building.id)
        return building

    async def update(self, building_id: str, payload: BuildingUpdate) -> BuildingSchema:
        object_id = to_object_id(building_id, ErrorMessage.BUILDING_NOT_FOUND)
        changes = payload.model_dump(exclude_none=True)
        if Field.NAME in changes:
            await self._require_free_name(changes[Field.NAME], exclude=object_id)
        if changes:
            result = await self._collection.update_one({Field.ID: object_id}, {"$set": changes})
            if result.matched_count == 0:
                raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        return await self.get(building_id)

    async def delete(self, building_id: str) -> None:
        object_id = to_object_id(building_id, ErrorMessage.BUILDING_NOT_FOUND)
        building_id = str(object_id)  # rooms store the canonical spelling
        rooms = get_collection(Collection.ROOMS)
        if await rooms.find_one({Field.BUILDING_ID: building_id}) is not None:
            raise ConflictError(ErrorMessage.BUILDING_HAS_ROOMS)
        result = await self._collection.delete_one({Field.ID: object_id})
        if result.deleted_count == 0:
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        # No room left means no invoice can still be priced from this list, and
        # issued invoices carry their own copy of every price.
        await service_setting_service.delete_for_building(building_id)
        await get_collection(Collection.USERS).update_many(
            {f"{Field.BUILDING_ACCESS}.{Field.BUILDING_ID}": building_id},
            {"$pull": {Field.BUILDING_ACCESS: {Field.BUILDING_ID: building_id}}},
        )

    async def ensure_default(self) -> str:
        """Only a pre-building database can adopt unassigned rooms and prices."""
        oldest: dict[str, Any] | None = await self._collection.find_one({}, sort=[(Field.ID, 1)])
        if oldest is None:
            # Inserted without seeding prices: a database from before buildings
            # still has its price list, unscoped, and adopting it below would
            # collide on (building_id, code) with a freshly seeded copy. The
            # lifespan fills in any missing defaults after adoption.
            created = await self._insert(BuildingCreate(name=Business.DEFAULT_BUILDING_NAME))
            default_id = created.id
            for name in (Collection.ROOMS, Collection.SERVICES):
                await get_collection(name).update_many(
                    {Field.BUILDING_ID: None}, {"$set": {Field.BUILDING_ID: default_id}}
                )
        else:
            default_id = str(oldest[Field.ID])
        await reconcile_history()
        return default_id


building_service = BuildingService()
