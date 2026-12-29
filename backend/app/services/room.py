"""Room catalogue: CRUD, the dashboard grid, and the public homepage list.

Every room belongs to exactly one building, and its number is unique within that
building only. Contracts, readings, and invoices copy the room's building when
they are written, so a room that has ever had a contract keeps its building.
"""

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId

from app.common.building_access import BuildingAccess, BuildingIds, building_filter, identity
from app.common.documents import serialize, to_object_id
from app.common.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.constants import Collection, ContractStatus, Field, RoomStatus
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.room import (
    PublicRoomSchema,
    RoomCreate,
    RoomGridItem,
    RoomOccupancy,
    RoomSchema,
    RoomUpdate,
)
from app.services.building import building_service
from app.services.move_out import move_out_service

# `list` is a method on this service, and inside a class body that name shadows
# the builtin for every annotation written after it. These aliases spell the
# return types out here, where `list` still means the builtin.
RoomPage = tuple[list[RoomSchema], int]
GridItems = list[RoomGridItem]
PublicRooms = list[PublicRoomSchema]


class RoomService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.ROOMS)

    @staticmethod
    def _query(
        status: str | None,
        search: str | None,
        building_id: str | None = None,
        *,
        allowed_building_ids: BuildingIds = None,
    ) -> dict[str, Any]:
        query: dict[str, Any] = {}
        query.update(building_filter(allowed_building_ids, building_id))
        if status:
            query[Field.STATUS] = status
        if search:
            query[Field.ROOM_NUMBER] = {"$regex": re.escape(search), "$options": "i"}
        return query

    async def list(
        self,
        offset: int,
        limit: int,
        status: str | None = None,
        search: str | None = None,
        building_id: str | None = None,
        *,
        allowed_building_ids: BuildingIds = None,
    ) -> RoomPage:
        query = self._query(status, search, building_id, allowed_building_ids=allowed_building_ids)
        total: int = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query)
            .sort([(Field.FLOOR, 1), (Field.ROOM_NUMBER, 1)])
            .skip(offset)
            .limit(limit)
        )
        return [RoomSchema.model_validate(serialize(doc)) async for doc in cursor], total

    async def grid(
        self,
        limit: int,
        building_id: str | None = None,
        *,
        allowed_building_ids: BuildingIds = None,
    ) -> GridItems:
        """Rooms plus the tenant currently in them, for the colour-coded board."""
        cursor = (
            self._collection.find(
                self._query(None, None, building_id, allowed_building_ids=allowed_building_ids)
            )
            .sort([(Field.FLOOR, 1), (Field.ROOM_NUMBER, 1)])
            .limit(limit)
        )
        rooms = [serialize(doc) async for doc in cursor]

        contracts = get_collection(Collection.CONTRACTS)
        active_cursor = contracts.find(
            {
                **building_filter(allowed_building_ids, building_id),
                Field.ROOM_ID: {"$in": [r["id"] for r in rooms]},
                Field.STATUS: {
                    "$in": [ContractStatus.ACTIVE, ContractStatus.EXPIRING, ContractStatus.OVERDUE]
                },
            }
        )
        by_room: dict[str, dict[str, Any]] = {}
        async for active in active_cursor:
            by_room[str(active[Field.ROOM_ID])] = active

        items: GridItems = []
        for room in rooms:
            contract = by_room.get(room["id"])
            if contract and contract.get(Field.BUILDING_ID) != room.get(Field.BUILDING_ID):
                contract = None
            occupancy = (
                RoomOccupancy(
                    tenant_name=contract.get("tenant_name"),
                    contract_id=str(contract[Field.ID]),
                    contract_end=contract.get("end_date"),
                )
                if contract
                else RoomOccupancy()
            )
            items.append(RoomGridItem.model_validate({**room, "occupancy": occupancy}))
        return items

    async def list_public(self, limit: int) -> PublicRooms:
        """Rooms a visitor can take: vacant now, or let to a tenant who leaves soon.

        The second kind carries `available_from`, the day it frees up. Everything
        else (let for longer, under maintenance) is not offered.
        """
        contacts = await building_service.public_room_contacts()
        leaving = await move_out_service.upcoming_vacancies()
        cursor = (
            self._collection.find(
                {
                    "$or": [
                        {Field.STATUS: RoomStatus.AVAILABLE},
                        {
                            Field.ID: {"$in": [ObjectId(room_id) for room_id in leaving]},
                            Field.STATUS: {"$ne": RoomStatus.MAINTENANCE},
                        },
                    ]
                }
            )
            .sort([(Field.FLOOR, 1), (Field.ROOM_NUMBER, 1)])
            .limit(limit)
        )
        return [
            PublicRoomSchema.model_validate(
                {
                    **serialize(doc),
                    **contacts.get(str(doc.get(Field.BUILDING_ID)), {"building_name": ""}),
                    "available_from": (
                        None
                        if doc[Field.STATUS] == RoomStatus.AVAILABLE
                        else leaving.get(str(doc[Field.ID]))
                    ),
                }
            )
            async for doc in cursor
        ]

    async def get(self, room_id: str, *, access: BuildingAccess | None = None) -> RoomSchema:
        room = await self.get_document(room_id)
        if access:
            access.require_read(room.get(Field.BUILDING_ID))
        return RoomSchema.model_validate(serialize(room))

    async def get_document(self, room_id: str) -> dict[str, Any]:
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.ID: to_object_id(room_id, ErrorMessage.ROOM_NOT_FOUND)}
        )
        if document is None:
            raise NotFoundError(ErrorMessage.ROOM_NOT_FOUND)
        return document

    @asynccontextmanager
    async def hold_building(self, room_id: str, access: BuildingAccess) -> AsyncIterator[None]:
        """Keep the authorized building stable while a linked lead is written."""
        object_id = to_object_id(room_id, ErrorMessage.BUILDING_NOT_FOUND)
        editable = tuple(key for key, grant in access.grants.items() if grant == "edit")
        collection = self._collection
        claim = await collection.update_one(
            {
                Field.ID: object_id,
                **building_filter(editable),
                Field.LEAD_WRITE_PENDING: {"$exists": False},
            },
            {"$set": {Field.LEAD_WRITE_PENDING: True}},
        )
        if not claim.matched_count:
            room = await collection.find_one({Field.ID: object_id}, {Field.BUILDING_ID: 1})
            access.require_write(room.get(Field.BUILDING_ID) if room else None)
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        try:
            yield
        finally:
            await collection.update_one(
                {Field.ID: object_id}, {"$unset": {Field.LEAD_WRITE_PENDING: ""}}
            )

    async def _number_taken(
        self, building_id: str, room_number: str, exclude: ObjectId | None = None
    ) -> bool:
        query: dict[str, Any] = {Field.BUILDING_ID: building_id, Field.ROOM_NUMBER: room_number}
        if exclude is not None:
            query[Field.ID] = {"$ne": exclude}
        return await self._collection.find_one(query) is not None

    async def create(self, payload: RoomCreate) -> RoomSchema:
        await building_service.get(payload.building_id)  # 404s on an unknown building
        # Stored in the canonical spelling, whatever case the request used.
        building_id = str(to_object_id(payload.building_id, ErrorMessage.BUILDING_NOT_FOUND))
        if await self._number_taken(building_id, payload.room_number):
            raise ConflictError(ErrorMessage.ROOM_NUMBER_TAKEN)
        document: dict[str, Any] = {
            **payload.model_dump(),
            Field.BUILDING_ID: building_id,
            Field.CREATED_AT: datetime.now(UTC),
        }
        result = await self._collection.insert_one(document)
        document[Field.ID] = result.inserted_id
        return RoomSchema.model_validate(serialize(document))

    async def update(self, room_id: str, payload: RoomUpdate, access: BuildingAccess) -> RoomSchema:
        existing = await self.get_document(room_id)
        access.require_write(existing.get(Field.BUILDING_ID))
        object_id = existing[Field.ID]
        room_id = str(object_id)
        changes = payload.model_dump(exclude_none=True)
        if Field.BUILDING_ID in changes:
            changes[Field.BUILDING_ID] = str(
                to_object_id(changes[Field.BUILDING_ID], ErrorMessage.BUILDING_NOT_FOUND)
            )

        building_id = str(changes.get(Field.BUILDING_ID, existing.get(Field.BUILDING_ID)))
        moving = building_id != str(existing.get(Field.BUILDING_ID))
        if moving:
            if not access.admin:
                raise ForbiddenError()
            await building_service.get(building_id)
            # Contracts, readings, and invoices hold a copy of the old building;
            # moving the room would split its history across two buildings.
            # Readings and invoices outlive a deleted contract, so all three count.
            for name in (Collection.CONTRACTS, Collection.METER_READINGS, Collection.INVOICES):
                if await get_collection(name).find_one({Field.ROOM_ID: room_id}) is not None:
                    raise ConflictError(ErrorMessage.ROOM_BUILDING_LOCKED)

        room_number = str(changes.get(Field.ROOM_NUMBER, existing[Field.ROOM_NUMBER]))
        if (Field.ROOM_NUMBER in changes or Field.BUILDING_ID in changes) and (
            await self._number_taken(building_id, room_number, exclude=object_id)
        ):
            raise ConflictError(ErrorMessage.ROOM_NUMBER_TAKEN)

        if changes:
            guard = identity(existing)
            if moving:
                guard[Field.LEAD_WRITE_PENDING] = {"$exists": False}
                guard[Field.STATUS] = existing[Field.STATUS]
            result = await self._collection.update_one(guard, {"$set": changes})
            if result.matched_count == 0:
                if moving and await self._collection.find_one(identity(existing)):
                    raise ConflictError(ErrorMessage.RECORD_CHANGED)
                raise NotFoundError(ErrorMessage.ROOM_NOT_FOUND)
        return await self.get(room_id, access=access)

    async def delete(self, room_id: str, access: BuildingAccess) -> None:
        existing = await self.get_document(room_id)
        access.require_write(existing.get(Field.BUILDING_ID))
        room_id = str(existing[Field.ID])
        occupied = await get_collection(Collection.CONTRACTS).find_one(
            {
                Field.ROOM_ID: room_id,
                Field.STATUS: {"$ne": ContractStatus.TERMINATED},
            }
        )
        if occupied is not None:
            raise ConflictError(ErrorMessage.ROOM_HAS_ACTIVE_CONTRACT)

        guard = {
            **identity(existing),
            Field.LEAD_WRITE_PENDING: {"$exists": False},
            Field.STATUS: existing[Field.STATUS],
        }
        result = await self._collection.delete_one(guard)
        if result.deleted_count == 0:
            if await self._collection.find_one(identity(existing)):
                raise ConflictError(ErrorMessage.RECORD_CHANGED)
            raise NotFoundError(ErrorMessage.ROOM_NOT_FOUND)

    async def set_status(
        self, room_id: ObjectId, status: str, *, building_id: str | None = None
    ) -> None:
        guard: dict[str, Any] = {Field.ID: room_id}
        if building_id is not None:
            guard[Field.BUILDING_ID] = building_id
        result = await self._collection.update_one(guard, {"$set": {Field.STATUS: status}})
        if building_id is not None and not result.matched_count:
            raise ConflictError(ErrorMessage.RECORD_CHANGED)


room_service = RoomService()
