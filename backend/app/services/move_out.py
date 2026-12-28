"""Move-out notices: the tenant says when they plan to leave, staff prepare.

A notice is information only. It never ends the contract or frees the room, and
a notice shorter than `Limits.SHORT_NOTICE_DAYS` is flagged, not refused.

Contracts and rooms are read straight from their collections rather than
through `contract_service`, which imports this module for its delete cascade.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.common.building_access import BuildingAccess, BuildingIds, building_filter, identity
from app.common.documents import canonical_id, serialize, to_object_id
from app.common.exceptions import NotFoundError
from app.core.constants import Business, Collection, ContractStatus, Field, Limits, NoticeStatus
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.move_out import MoveOutInput, MoveOutNoticeSchema

# `list` is a method on this service; spell the return type out where the name
# still means the builtin.
NoticeList = list[MoveOutNoticeSchema]


def _is_short(move_out_date: str, updated_at: datetime) -> bool:
    """Measured from the day the notice was last given, on the local calendar."""
    given = updated_at if updated_at.tzinfo else updated_at.replace(tzinfo=UTC)
    move_out = datetime.strptime(move_out_date, Business.DATE_FORMAT).date()
    return (move_out - given.astimezone().date()).days < Limits.SHORT_NOTICE_DAYS


class MoveOutService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.MOVE_OUT_NOTICES)

    def _decorate(self, document: dict[str, Any]) -> MoveOutNoticeSchema:
        data = serialize(document)
        data["short_notice"] = _is_short(str(data[Field.MOVE_OUT_DATE]), data[Field.UPDATED_AT])
        return MoveOutNoticeSchema.model_validate(data)

    async def get_for_contract(self, contract_id: str) -> MoveOutNoticeSchema | None:
        document = await self._collection.find_one({Field.CONTRACT_ID: canonical_id(contract_id)})
        return self._decorate(document) if document else None

    async def submit(self, contract_id: str, payload: MoveOutInput) -> MoveOutNoticeSchema:
        """Give or change the contract's notice. Either way staff see it as new."""
        contract = await get_collection(Collection.CONTRACTS).find_one(
            {Field.ID: to_object_id(contract_id, ErrorMessage.CONTRACT_NOT_FOUND)}
        )
        if contract is None:
            raise NotFoundError(ErrorMessage.CONTRACT_NOT_FOUND)
        room = await get_collection(Collection.ROOMS).find_one(
            {Field.ID: ObjectId(str(contract[Field.ROOM_ID]))}
        )

        key = {Field.CONTRACT_ID: str(contract[Field.ID])}
        now = datetime.now(UTC)
        update = {
            "$set": {
                Field.ROOM_ID: str(contract[Field.ROOM_ID]),
                Field.ROOM_NUMBER: room.get(Field.ROOM_NUMBER) if room else None,
                Field.BUILDING_ID: contract.get(Field.BUILDING_ID),
                Field.TENANT_NAME: contract.get(Field.TENANT_NAME),
                Field.TENANT_PHONE: contract.get(Field.TENANT_PHONE),
                Field.MOVE_OUT_DATE: payload.move_out_date,
                Field.REASON: payload.reason,
                Field.STATUS: NoticeStatus.NEW,
                Field.UPDATED_AT: now,
            },
            "$setOnInsert": {Field.CREATED_AT: now},
        }
        try:
            document = await self._collection.find_one_and_update(
                key, update, upsert=True, return_document=ReturnDocument.AFTER
            )
        except DuplicateKeyError:
            # Two submits raced to insert; the loser updates the winner's row instead.
            document = await self._collection.find_one_and_update(
                key, update, return_document=ReturnDocument.AFTER
            )
        return self._decorate(document)

    async def upcoming_vacancies(self) -> dict[str, str]:
        """Rooms whose tenant leaves in under `Limits.SHORT_NOTICE_DAYS` days:
        room id → the planned move-out day.

        The notice must belong to the room's live contract. A terminated
        contract keeps its notice for reading, and its room may by now be let to
        someone else, so that notice says nothing about the room.
        """
        cutoff = (datetime.now().date() + timedelta(days=Limits.SHORT_NOTICE_DAYS)).strftime(
            Business.DATE_FORMAT
        )
        # Days compare as text because the format is year-month-day. Strictly
        # before the cutoff, as a notice is "short" under the same limit.
        notices = {
            str(doc[Field.CONTRACT_ID]): str(doc[Field.MOVE_OUT_DATE])
            async for doc in self._collection.find({Field.MOVE_OUT_DATE: {"$lt": cutoff}})
        }
        if not notices:
            return {}
        live = get_collection(Collection.CONTRACTS).find(
            {
                Field.ID: {"$in": [ObjectId(contract_id) for contract_id in notices]},
                Field.STATUS: {"$ne": ContractStatus.TERMINATED},
            }
        )
        return {
            str(contract[Field.ROOM_ID]): notices[str(contract[Field.ID])]
            async for contract in live
        }

    async def withdraw(self, contract_id: str) -> None:
        """Idempotent: with no notice left, withdrawing has nothing more to do."""
        await self._collection.delete_one({Field.CONTRACT_ID: canonical_id(contract_id)})

    async def delete_for_contract(self, contract_id: str, building_id: str | None) -> None:
        await self._collection.delete_many(
            {Field.CONTRACT_ID: canonical_id(contract_id), Field.BUILDING_ID: building_id}
        )

    async def list(
        self,
        offset: int,
        limit: int,
        building_id: str | None = None,
        status: str | None = None,
        *,
        allowed_building_ids: BuildingIds = None,
    ) -> tuple[NoticeList, int]:
        query: dict[str, Any] = {}
        query.update(building_filter(allowed_building_ids, building_id))
        if status:
            query[Field.STATUS] = status

        total: int = await self._collection.count_documents(query)
        # Most recently given or changed first: an edited notice is news again.
        cursor = (
            self._collection.find(query)
            .sort([(Field.UPDATED_AT, -1), (Field.ID, -1)])
            .skip(offset)
            .limit(limit)
        )
        return [self._decorate(doc) async for doc in cursor], total

    async def set_status(
        self, notice_id: str, status: str, access: BuildingAccess
    ) -> MoveOutNoticeSchema:
        existing = await self._collection.find_one(
            {Field.ID: to_object_id(notice_id, ErrorMessage.MOVE_OUT_NOTICE_NOT_FOUND)}
        )
        if existing is None:
            raise NotFoundError(ErrorMessage.MOVE_OUT_NOTICE_NOT_FOUND)
        access.require_write(existing.get(Field.BUILDING_ID))
        document = await self._collection.find_one_and_update(
            identity(existing),
            {"$set": {Field.STATUS: status}},
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise NotFoundError(ErrorMessage.MOVE_OUT_NOTICE_NOT_FOUND)
        return self._decorate(document)


move_out_service = MoveOutService()
