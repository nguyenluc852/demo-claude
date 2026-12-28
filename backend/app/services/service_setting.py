"""Master data: the unit prices every invoice is calculated from.

Each building keeps its own price list, unique by `(building_id, code)`, and an
invoice is priced from the list of the building its room sits in. Prices are
read at invoice time and copied onto the invoice line, so changing a price here
never rewrites an invoice that was already issued.

Buildings are read straight from their collection rather than through
`building_service`: that service seeds a new building's prices through this
one, and importing it back would be circular.
"""

from datetime import UTC, datetime
from typing import Any

from app.common.building_access import BuildingAccess, BuildingIds, building_filter, identity
from app.common.documents import canonical_id, serialize, to_object_id
from app.common.exceptions import ConflictError, NotFoundError
from app.core.constants import (
    Collection,
    Field,
    ServiceCategory,
    ServiceCode,
    ServiceUnit,
)
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.service import (
    PublicServiceSchema,
    ServiceCreate,
    ServiceSchema,
    ServiceUpdate,
    TenantServiceSchema,
)

# `list` is a method on this service and shadows the builtin inside the class
# body, so the return type is spelled out here, as services/room.py does.
PublicServices = list[PublicServiceSchema]
TenantServices = list[TenantServiceSchema]

DEFAULT_SERVICES: tuple[dict[str, Any], ...] = (
    {
        Field.CODE: ServiceCode.ELECTRICITY,
        "name": "Tiền điện",
        "unit_price": 3500.0,
        "unit": ServiceUnit.PER_KWH,
        "category": ServiceCategory.METERED,
        "active": True,
    },
    {
        Field.CODE: ServiceCode.WATER,
        "name": "Tiền nước",
        "unit_price": 25000.0,
        "unit": ServiceUnit.PER_CUBIC_METER,
        "category": ServiceCategory.METERED,
        "active": True,
    },
    {
        Field.CODE: "internet",
        "name": "Phí Internet/Wifi",
        "unit_price": 100000.0,
        "unit": ServiceUnit.PER_ROOM,
        "category": ServiceCategory.FIXED,
        "active": True,
    },
    {
        Field.CODE: "security",
        "name": "Phí an ninh & PCCC",
        "unit_price": 50000.0,
        "unit": ServiceUnit.PER_MONTH,
        "category": ServiceCategory.FIXED,
        "active": True,
    },
    {
        Field.CODE: ServiceCode.SANITATION,
        "name": "Phí vệ sinh & rác thải",
        "unit_price": 30000.0,
        "unit": ServiceUnit.PER_MONTH,
        "category": ServiceCategory.FIXED,
        "active": True,
    },
    {
        # Charged once per electric vehicle on the contract; a contract with
        # none gets no line at all.
        Field.CODE: ServiceCode.EV_CHARGING,
        "name": "Phí xe điện",
        "unit_price": 100000.0,
        "unit": ServiceUnit.PER_EV,
        "category": ServiceCategory.FIXED,
        "active": True,
    },
    {
        # Per room per month, billed only to contracts that tick `uses_laundry`.
        Field.CODE: ServiceCode.LAUNDRY,
        "name": "Phí máy giặt chung",
        "unit_price": 100000.0,
        "unit": ServiceUnit.PER_ROOM,
        "category": ServiceCategory.FIXED,
        "active": True,
    },
)


def service_applies(code: str, unit: str, *, electric_vehicles: int, uses_laundry: bool) -> bool:
    """Whether a price-list row concerns one contract at all.

    The single rule invoices, the tenant's price list and the printed contract
    share: the EV fee only with an electric vehicle, the washing machine only
    when the contract ticks it, every other service always.
    """
    if unit == ServiceUnit.PER_EV and electric_vehicles == 0:
        return False
    return code != ServiceCode.LAUNDRY or uses_laundry


class ServiceSettingService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.SERVICES)

    async def _building_names(self) -> dict[str, str]:
        cursor = get_collection(Collection.BUILDINGS).find({}, {Field.NAME: 1})
        return {str(doc[Field.ID]): str(doc[Field.NAME]) async for doc in cursor}

    async def _require_building(self, building_id: str) -> None:
        building = await get_collection(Collection.BUILDINGS).find_one(
            {Field.ID: to_object_id(building_id, ErrorMessage.BUILDING_NOT_FOUND)}
        )
        if building is None:
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)

    async def ensure_defaults(self, building_id: str | None = None) -> None:
        """Fill in the standard price list for one building, or for every one.

        Only missing codes are inserted (`$setOnInsert`), so a price an operator
        already changed is kept and a default added later reaches every building
        on the next start.
        """
        targets = [building_id] if building_id else list(await self._building_names())
        for target in targets:
            for entry in DEFAULT_SERVICES:
                await self._collection.update_one(
                    {Field.BUILDING_ID: target, Field.CODE: entry[Field.CODE]},
                    {"$setOnInsert": {**entry, Field.CREATED_AT: datetime.now(UTC)}},
                    upsert=True,
                )

    async def list(
        self,
        offset: int,
        limit: int,
        building_id: str | None = None,
        *,
        allowed_building_ids: BuildingIds = None,
    ) -> tuple[list[ServiceSchema], int]:
        query: dict[str, Any] = {}
        query.update(building_filter(allowed_building_ids, building_id))
        total: int = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query)
            .sort([(Field.BUILDING_ID, 1), (Field.CODE, 1)])
            .skip(offset)
            .limit(limit)
        )
        return [ServiceSchema.model_validate(serialize(doc)) async for doc in cursor], total

    async def active_map(self, building_id: str) -> dict[str, dict[str, Any]]:
        """One building's active prices keyed by code — what its invoices use."""
        cursor = self._collection.find({Field.ACTIVE: True, Field.BUILDING_ID: building_id})
        return {str(doc[Field.CODE]): doc async for doc in cursor}

    async def delete_for_building(self, building_id: str) -> None:
        """Drop a removed building's price list, so no row points at nothing."""
        await self._collection.delete_many({Field.BUILDING_ID: building_id})

    async def list_public(self, limit: int) -> PublicServices:
        """Switched-on prices for visitors, grouped by building.

        Within a building, category order follows `ServiceCategory.ALL` rather
        than the alphabet, so electricity and water lead, then by name.
        """
        names = await self._building_names()
        cursor = self._collection.find({Field.ACTIVE: True}).sort(Field.NAME, 1).limit(limit)
        services = [
            PublicServiceSchema.model_validate(
                {**doc, "building_name": names.get(str(doc.get(Field.BUILDING_ID)), "")}
            )
            async for doc in cursor
        ]
        return sorted(
            services,
            key=lambda s: (s.building_name, ServiceCategory.ALL.index(s.category), s.name),
        )

    async def for_contract(
        self, building_id: str, *, electric_vehicles: int, uses_laundry: bool
    ) -> TenantServices:
        """One building's switched-on prices that concern one contract.

        Ordered like the homepage list: by `ServiceCategory.ALL`, then by name.
        """
        prices = await self.active_map(building_id)
        services = [
            TenantServiceSchema.model_validate(row)
            for row in prices.values()
            if service_applies(
                str(row.get(Field.CODE)),
                str(row.get(Field.UNIT)),
                electric_vehicles=electric_vehicles,
                uses_laundry=uses_laundry,
            )
        ]
        return sorted(services, key=lambda s: (ServiceCategory.ALL.index(s.category), s.name))

    async def get(self, service_id: str) -> ServiceSchema:
        document = await self._collection.find_one(
            {Field.ID: to_object_id(service_id, ErrorMessage.SERVICE_NOT_FOUND)}
        )
        if document is None:
            raise NotFoundError(ErrorMessage.SERVICE_NOT_FOUND)
        return ServiceSchema.model_validate(serialize(document))

    async def create(self, payload: ServiceCreate) -> ServiceSchema:
        await self._require_building(payload.building_id)
        building_id = canonical_id(payload.building_id)
        if await self._collection.find_one(
            {Field.BUILDING_ID: building_id, Field.CODE: payload.code}
        ):
            raise ConflictError(ErrorMessage.SERVICE_CODE_TAKEN)
        document: dict[str, Any] = {
            **payload.model_dump(),
            Field.BUILDING_ID: building_id,
            Field.CREATED_AT: datetime.now(UTC),
        }
        result = await self._collection.insert_one(document)
        document[Field.ID] = result.inserted_id
        return ServiceSchema.model_validate(serialize(document))

    async def update(
        self, service_id: str, payload: ServiceUpdate, access: BuildingAccess
    ) -> ServiceSchema:
        existing = await self.get(service_id)
        access.require_write(existing.building_id)
        changes = payload.model_dump(exclude_none=True)
        if changes:
            result = await self._collection.update_one(
                {
                    Field.ID: to_object_id(service_id, ErrorMessage.SERVICE_NOT_FOUND),
                    Field.BUILDING_ID: existing.building_id,
                },
                {"$set": changes},
            )
            if result.matched_count == 0:
                raise NotFoundError(ErrorMessage.SERVICE_NOT_FOUND)
        updated = await self.get(service_id)
        access.require_write(updated.building_id)
        return updated

    async def delete(self, service_id: str, access: BuildingAccess) -> None:
        """Delete one price row, but only once it is paused.

        An active row is what the next invoice will bill, so deleting it by
        mistake silently drops a charge; staff pause it first. Deleting a whole
        building goes through `delete_for_building`, which skips this check.
        """
        object_id = to_object_id(service_id, ErrorMessage.SERVICE_NOT_FOUND)
        document = await self._collection.find_one({Field.ID: object_id})
        if document is None:
            raise NotFoundError(ErrorMessage.SERVICE_NOT_FOUND)
        access.require_write(document.get(Field.BUILDING_ID))
        if document.get(Field.ACTIVE):
            raise ConflictError(ErrorMessage.SERVICE_ACTIVE_CANNOT_DELETE)
        result = await self._collection.delete_one(identity(document))
        if result.deleted_count == 0:
            raise NotFoundError(ErrorMessage.SERVICE_NOT_FOUND)


service_setting_service = ServiceSettingService()
