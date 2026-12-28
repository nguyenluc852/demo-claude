"""Enquiries submitted from the public homepage contact form."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument

from app.common.building_access import BuildingAccess, BuildingIds, building_filter
from app.common.documents import canonical_id, serialize, to_object_id
from app.common.exceptions import NotFoundError
from app.core.constants import Collection, Field, LeadStatus
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.lead import LeadCreate, LeadSchema, LeadUpdate
from app.services.room import room_service


class LeadService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.LEADS)

    async def _decorate(self, document: dict[str, Any]) -> LeadSchema:
        data = serialize(document)
        room_id = data.get(Field.ROOM_ID)
        data[Field.BUILDING_ID] = None
        if room_id and ObjectId.is_valid(str(room_id)):
            room = await get_collection(Collection.ROOMS).find_one(
                {Field.ID: ObjectId(str(room_id))}
            )
            data[Field.BUILDING_ID] = room.get(Field.BUILDING_ID) if room else None
            data[Field.ROOM_NUMBER] = room.get(Field.ROOM_NUMBER) if room else None
        return LeadSchema.model_validate(data)

    async def create(self, payload: LeadCreate) -> LeadSchema:
        document: dict[str, Any] = {
            **payload.model_dump(),
            "email": payload.email.lower() if payload.email else None,
            Field.STATUS: LeadStatus.NEW,
            Field.CREATED_AT: datetime.now(UTC),
        }
        if payload.room_id:
            document[Field.ROOM_ID] = canonical_id(payload.room_id)
        result = await self._collection.insert_one(document)
        document[Field.ID] = result.inserted_id
        return await self._decorate(document)

    async def list(
        self,
        offset: int,
        limit: int,
        status: str | None = None,
        *,
        allowed_building_ids: BuildingIds = None,
    ) -> tuple[list[LeadSchema], int]:
        # Resolve even old mixed-case ids. A broken link remains visible to admins.
        pipeline = [
            {"$match": {Field.STATUS: status} if status else {}},
            {
                "$set": {
                    "room_key": {
                        "$convert": {
                            "input": "$room_id",
                            "to": "objectId",
                            "onError": None,
                            "onNull": None,
                        }
                    }
                }
            },
            {
                "$lookup": {
                    "from": Collection.ROOMS,
                    "localField": "room_key",
                    "foreignField": Field.ID,
                    "as": "room",
                }
            },
            {
                "$set": {
                    Field.BUILDING_ID: {"$first": "$room.building_id"},
                    Field.ROOM_NUMBER: {"$first": "$room.room_number"},
                }
            },
            {"$match": building_filter(allowed_building_ids)},
            {
                "$facet": {
                    "rows": [
                        {"$sort": {Field.CREATED_AT: -1, Field.ID: -1}},
                        {"$skip": offset},
                        {"$limit": limit},
                        {"$unset": ["room", "room_key"]},
                    ],
                    "counts": [{"$count": "total"}],
                }
            },
        ]
        page = (await self._collection.aggregate(pipeline).to_list(length=1))[0]
        total = page["counts"][0]["total"] if page["counts"] else 0
        return [LeadSchema.model_validate(serialize(doc)) for doc in page["rows"]], total

    @asynccontextmanager
    async def _guard(
        self, lead_id: str, access: BuildingAccess
    ) -> AsyncIterator[dict[str, Any]]:
        document = await self._collection.find_one(
            {Field.ID: to_object_id(lead_id, ErrorMessage.LEAD_NOT_FOUND)}
        )
        if document is None:
            raise NotFoundError(ErrorMessage.LEAD_NOT_FOUND)
        room_id = document.get(Field.ROOM_ID)
        guard = {Field.ID: document[Field.ID], Field.ROOM_ID: room_id}
        if access.admin:
            yield guard
        else:
            async with room_service.hold_building(str(room_id or ""), access):
                yield guard

    async def update(self, lead_id: str, payload: LeadUpdate, access: BuildingAccess) -> LeadSchema:
        async with self._guard(lead_id, access) as guard:
            document = await self._collection.find_one_and_update(
                guard, {"$set": payload.model_dump()}, return_document=ReturnDocument.AFTER
            )
            if document is None:
                raise NotFoundError(ErrorMessage.LEAD_NOT_FOUND)
            return await self._decorate(document)

    async def delete(self, lead_id: str, access: BuildingAccess) -> None:
        async with self._guard(lead_id, access) as guard:
            result = await self._collection.delete_one(guard)
            if result.deleted_count == 0:
                raise NotFoundError(ErrorMessage.LEAD_NOT_FOUND)


lead_service = LeadService()
