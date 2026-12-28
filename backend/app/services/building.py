"""Buildings: the scope every room, price, contract, reading, and invoice sits in.

`ensure_default` is the start-up migration. A database from before buildings
existed has no building at all, so it creates one and adopts every record that
lacks a `building_id` into it. It only ever fills the field where it is missing,
so running it again changes nothing and never moves a record already placed.

Rooms are read straight from their collection rather than through
`room_service`: the room service validates against this one, and importing it
back would be circular.
"""

import re
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId

from app.common.building_access import BuildingIds
from app.common.documents import serialize, to_object_id
from app.common.exceptions import ConflictError, NotFoundError
from app.core.constants import Business, Collection, Field
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.building import BuildingCreate, BuildingSchema, BuildingUpdate
from app.services.service_setting import service_setting_service

# `list` is a method on this service and shadows the builtin inside the class
# body, so the return type is spelled out here, as services/room.py does.
Buildings = list[BuildingSchema]

# Every collection whose documents carry a copy of their building.
_SCOPED_COLLECTIONS = (
    Collection.ROOMS,
    Collection.SERVICES,
    Collection.CONTRACTS,
    Collection.METER_READINGS,
    Collection.INVOICES,
)


class BuildingService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.BUILDINGS)

    async def list(self, limit: int, *, allowed_building_ids: BuildingIds = None) -> Buildings:
        query = {} if allowed_building_ids is None else {Field.ID: {"$in":[ObjectId(i) for i in allowed_building_ids if ObjectId.is_valid(i)]}}
        cursor = self._collection.find(query).sort(Field.ID, 1).limit(limit)
        return [BuildingSchema.model_validate(serialize(doc)) async for doc in cursor]

    async def names(self) -> dict[str, str]:
        """Building id -> name, for labelling rows without a lookup per row."""
        cursor = self._collection.find({}, {Field.NAME: 1})
        return {str(doc[Field.ID]): str(doc[Field.NAME]) async for doc in cursor}

    async def get(self, building_id: str) -> BuildingSchema:
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.ID: to_object_id(building_id, ErrorMessage.BUILDING_NOT_FOUND)}
        )
        if document is None:
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        return BuildingSchema.model_validate(serialize(document))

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

    async def ensure_default(self) -> str:
        """Return the default building's id, creating it and adopting orphans.

        The default is the oldest building, so the answer is stable however many
        buildings exist. Adoption runs on every start, not only on the first, so
        a record written without a building by an older code path still lands
        somewhere the scoped lists can show it.
        """
        oldest: dict[str, Any] | None = await self._collection.find_one(
            {}, sort=[(Field.ID, 1)]
        )
        if oldest is None:
            # Inserted without seeding prices: a database from before buildings
            # still has its price list, unscoped, and adopting it below would
            # collide on (building_id, code) with a freshly seeded copy. The
            # lifespan fills in any missing defaults after adoption.
            created = await self._insert(BuildingCreate(name=Business.DEFAULT_BUILDING_NAME))
            default_id = created.id
        else:
            default_id = str(oldest[Field.ID])

        for name in _SCOPED_COLLECTIONS:
            await get_collection(name).update_many(
                {Field.BUILDING_ID: {"$exists": False}},
                {"$set": {Field.BUILDING_ID: default_id}},
            )
        return default_id


building_service = BuildingService()
