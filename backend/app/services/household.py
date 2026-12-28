"""People and bikes living under one contract.

`occupants` on the contract is the cap: the holder takes one place, so a contract
has `occupants - 1` slots for residents. There are no transactions here, so the
slot is claimed with a single conditional update on the contract's counter
*before* the resident is inserted; two requests racing for the last slot cannot
both win.
"""

from datetime import UTC, datetime
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.common.building_access import identity
from app.common.documents import serialize, to_object_id
from app.common.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.constants import Collection, Field
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.household import (
    ResidentInput,
    ResidentSchema,
    ResidentUpdate,
    VehicleInput,
    VehicleSchema,
    VehicleUpdate,
)

_FREE_SLOTS = {
    "$lt": [
        {"$ifNull": [f"${Field.RESIDENT_COUNT}", 0]},
        {"$subtract": [f"${Field.OCCUPANTS}", 1]},
    ]
}


class HouseholdService:
    @property
    def _contracts(self) -> Any:
        return get_collection(Collection.CONTRACTS)

    @property
    def _residents(self) -> Any:
        return get_collection(Collection.RESIDENTS)

    @property
    def _vehicles(self) -> Any:
        return get_collection(Collection.VEHICLES)

    @staticmethod
    def _key(contract_id: str) -> str:
        """One spelling per contract: Mongo accepts upper-case hex, a plain string
        comparison does not, and records filed under a second spelling are orphans."""
        return str(to_object_id(contract_id, ErrorMessage.CONTRACT_NOT_FOUND))

    async def _contract_guard(self, contract_id: str) -> dict[str, Any]:
        oid = to_object_id(contract_id, ErrorMessage.CONTRACT_NOT_FOUND)
        parent = await self._contracts.find_one({Field.ID: oid}, {Field.BUILDING_ID: 1})
        if parent is None:
            raise NotFoundError(ErrorMessage.CONTRACT_NOT_FOUND)
        return identity(parent)

    async def _own(
        self, collection: Any, contract_id: str, record_id: str, missing: str
    ) -> dict[str, Any]:
        """A record of another contract reads exactly like a missing one."""
        document: dict[str, Any] | None = await collection.find_one(
            {Field.ID: to_object_id(record_id, missing), Field.CONTRACT_ID: contract_id}
        )
        if document is None:
            raise NotFoundError(missing)
        return document

    async def _page(
        self, collection: Any, contract_id: str, offset: int, limit: int
    ) -> tuple[list[dict[str, Any]], int]:
        contract_id = self._key(contract_id)
        await self._contract_guard(contract_id)
        query = {Field.CONTRACT_ID: contract_id}
        total: int = await collection.count_documents(query)
        cursor = collection.find(query).sort(Field.CREATED_AT, 1).skip(offset).limit(limit)
        return [serialize(doc) async for doc in cursor], total

    # --- residents -----------------------------------------------------

    async def list_residents(
        self, contract_id: str, offset: int, limit: int
    ) -> tuple[list[ResidentSchema], int]:
        rows, total = await self._page(self._residents, contract_id, offset, limit)
        return [ResidentSchema.model_validate(row) for row in rows], total

    async def add_resident(
        self, contract_id: str, payload: ResidentInput, *, parent: dict[str, Any] | None = None
    ) -> ResidentSchema:
        contract_id = self._key(contract_id)
        guard = identity(parent) if parent else await self._contract_guard(contract_id)
        claimed = await self._contracts.update_one(
            {**guard, "$expr": _FREE_SLOTS}, {"$inc": {Field.RESIDENT_COUNT: 1}}
        )
        if claimed.matched_count == 0:
            raise ConflictError(ErrorMessage.RESIDENT_LIMIT_REACHED)
        document: dict[str, Any] = {
            **payload.model_dump(),
            Field.CONTRACT_ID: contract_id,
            Field.CREATED_AT: datetime.now(UTC),
        }
        try:
            result = await self._residents.insert_one(document)
        except Exception:
            await self._release_slot(guard)
            raise
        document[Field.ID] = result.inserted_id
        return ResidentSchema.model_validate(serialize(document))

    async def update_resident(
        self, contract_id: str, resident_id: str, payload: ResidentUpdate
    ) -> ResidentSchema:
        contract_id = self._key(contract_id)
        existing = await self._own(
            self._residents, contract_id, resident_id, ErrorMessage.RESIDENT_NOT_FOUND
        )
        # Only the phone may be blanked; a name or an ID card cannot be removed.
        changes = {
            key: value
            for key, value in payload.model_dump(exclude_unset=True).items()
            if value is not None or key == "phone"
        }
        if changes:
            result = await self._residents.update_one(
                {Field.ID: existing[Field.ID], Field.CONTRACT_ID: contract_id}, {"$set": changes}
            )
            if not result.matched_count:
                raise NotFoundError(ErrorMessage.RESIDENT_NOT_FOUND)
            existing.update(changes)
        return ResidentSchema.model_validate(serialize(existing))

    async def delete_resident(
        self, contract_id: str, resident_id: str, *, parent: dict[str, Any] | None = None
    ) -> None:
        contract_id = self._key(contract_id)
        existing = await self._own(
            self._residents, contract_id, resident_id, ErrorMessage.RESIDENT_NOT_FOUND
        )
        owns = await self._vehicles.count_documents(
            {Field.CONTRACT_ID: contract_id, Field.OWNER_RESIDENT_ID: str(existing[Field.ID])}
        )
        if owns:
            raise ConflictError(ErrorMessage.RESIDENT_OWNS_VEHICLE)
        guard = identity(parent) if parent else await self._contract_guard(contract_id)
        deleted = await self._residents.delete_one(
            {Field.ID: existing[Field.ID], Field.CONTRACT_ID: contract_id}
        )
        if not deleted.deleted_count:
            raise NotFoundError(ErrorMessage.RESIDENT_NOT_FOUND)
        await self._release_slot(guard)

    async def _release_slot(self, guard: dict[str, Any]) -> None:
        result = await self._contracts.update_one(guard, {"$inc": {Field.RESIDENT_COUNT: -1}})

        if not result.matched_count:
            raise NotFoundError(ErrorMessage.CONTRACT_NOT_FOUND)

    # --- vehicles ------------------------------------------------------

    async def _check_owner(self, contract_id: str, owner_resident_id: str | None) -> None:
        if owner_resident_id is None:
            return
        try:
            await self._own(
                self._residents, contract_id, owner_resident_id, ErrorMessage.OWNER_NOT_IN_CONTRACT
            )
        except NotFoundError as exc:
            raise BadRequestError(ErrorMessage.OWNER_NOT_IN_CONTRACT) from exc

    async def list_vehicles(
        self, contract_id: str, offset: int, limit: int
    ) -> tuple[list[VehicleSchema], int]:
        rows, total = await self._page(self._vehicles, contract_id, offset, limit)
        return [VehicleSchema.model_validate(row) for row in rows], total

    async def add_vehicle(self, contract_id: str, payload: VehicleInput) -> VehicleSchema:
        contract_id = self._key(contract_id)
        await self._contract_guard(contract_id)
        await self._check_owner(contract_id, payload.owner_resident_id)
        document: dict[str, Any] = {
            **payload.model_dump(),
            Field.CONTRACT_ID: contract_id,
            Field.CREATED_AT: datetime.now(UTC),
        }
        try:
            result = await self._vehicles.insert_one(document)
        except DuplicateKeyError as exc:
            raise ConflictError(ErrorMessage.PLATE_TAKEN) from exc
        document[Field.ID] = result.inserted_id
        return VehicleSchema.model_validate(serialize(document))

    async def update_vehicle(
        self, contract_id: str, vehicle_id: str, payload: VehicleUpdate
    ) -> VehicleSchema:
        contract_id = self._key(contract_id)
        existing = await self._own(
            self._vehicles, contract_id, vehicle_id, ErrorMessage.VEHICLE_NOT_FOUND
        )
        changes = payload.model_dump(exclude_unset=True)
        if Field.OWNER_RESIDENT_ID in changes:
            await self._check_owner(contract_id, changes[Field.OWNER_RESIDENT_ID])
        keep_null = Field.OWNER_RESIDENT_ID  # clearing the owner means "the holder"
        changes = {k: v for k, v in changes.items() if v is not None or k == keep_null}
        if changes:
            try:
                result = await self._vehicles.update_one(
                    {Field.ID: existing[Field.ID], Field.CONTRACT_ID: contract_id},
                    {"$set": changes},
                )
            except DuplicateKeyError as exc:
                raise ConflictError(ErrorMessage.PLATE_TAKEN) from exc
            if not result.matched_count:
                raise NotFoundError(ErrorMessage.VEHICLE_NOT_FOUND)
            existing.update(changes)
        return VehicleSchema.model_validate(serialize(existing))

    async def delete_vehicle(self, contract_id: str, vehicle_id: str) -> None:
        contract_id = self._key(contract_id)
        existing = await self._own(
            self._vehicles, contract_id, vehicle_id, ErrorMessage.VEHICLE_NOT_FOUND
        )
        deleted = await self._vehicles.delete_one(
            {Field.ID: existing[Field.ID], Field.CONTRACT_ID: contract_id}
        )

        if not deleted.deleted_count:
            raise NotFoundError(ErrorMessage.VEHICLE_NOT_FOUND)

    async def delete_for_contract(self, contract_id: str) -> None:
        """Remove children belonging to the deleted contract."""
        await self._vehicles.delete_many({Field.CONTRACT_ID: contract_id})
        await self._residents.delete_many({Field.CONTRACT_ID: contract_id})


household_service = HouseholdService()
