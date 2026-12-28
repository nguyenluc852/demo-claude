"""People and bikes under a contract. Staff require a building grant; tenants reach their own."""

from fastapi import APIRouter, status

from app.common.deps import AccessDep, PaginationDep, TenantDep
from app.common.exceptions import NotFoundError
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import Route, Tag
from app.core.messages import ErrorMessage
from app.schemas.household import (
    ResidentInput,
    ResidentSchema,
    ResidentUpdate,
    VehicleInput,
    VehicleSchema,
    VehicleUpdate,
)
from app.services.contract import contract_service
from app.services.household import household_service

staff_router = APIRouter(tags=[Tag.CONTRACTS])


@staff_router.get(Route.CONTRACT_RESIDENTS, response_model=PageResponse[ResidentSchema])
async def list_residents(
    contract_id: str, pagination: PaginationDep, access: AccessDep
) -> PageResponse[ResidentSchema]:
    await contract_service.authorize(contract_id, access, write=False)
    rows, total = await household_service.list_residents(
        contract_id, pagination.offset, pagination.size
    )
    return PageResponse(
        data=rows, meta=PageMeta(page=pagination.page, size=pagination.size, total=total)
    )


@staff_router.post(
    Route.CONTRACT_RESIDENTS,
    response_model=DataResponse[ResidentSchema],
    status_code=status.HTTP_201_CREATED,
)
async def add_resident(
    contract_id: str, payload: ResidentInput, access: AccessDep
) -> DataResponse[ResidentSchema]:
    parent = await contract_service.authorize(contract_id, access, write=True)
    return DataResponse(
        data=await household_service.add_resident(contract_id, payload, parent=parent)
    )


@staff_router.patch(Route.CONTRACT_RESIDENT_DETAIL, response_model=DataResponse[ResidentSchema])
async def update_resident(
    contract_id: str, resident_id: str, payload: ResidentUpdate, access: AccessDep
) -> DataResponse[ResidentSchema]:
    await contract_service.authorize(contract_id, access, write=True)
    return DataResponse(
        data=await household_service.update_resident(contract_id, resident_id, payload)
    )


@staff_router.delete(Route.CONTRACT_RESIDENT_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_resident(contract_id: str, resident_id: str, access: AccessDep) -> None:
    parent = await contract_service.authorize(contract_id, access, write=True)
    await household_service.delete_resident(contract_id, resident_id, parent=parent)


@staff_router.get(Route.CONTRACT_VEHICLES, response_model=PageResponse[VehicleSchema])
async def list_vehicles(
    contract_id: str, pagination: PaginationDep, access: AccessDep
) -> PageResponse[VehicleSchema]:
    await contract_service.authorize(contract_id, access, write=False)
    rows, total = await household_service.list_vehicles(
        contract_id, pagination.offset, pagination.size
    )
    return PageResponse(
        data=rows, meta=PageMeta(page=pagination.page, size=pagination.size, total=total)
    )


@staff_router.post(
    Route.CONTRACT_VEHICLES,
    response_model=DataResponse[VehicleSchema],
    status_code=status.HTTP_201_CREATED,
)
async def add_vehicle(
    contract_id: str, payload: VehicleInput, access: AccessDep
) -> DataResponse[VehicleSchema]:
    await contract_service.authorize(contract_id, access, write=True)
    return DataResponse(data=await household_service.add_vehicle(contract_id, payload))


@staff_router.patch(Route.CONTRACT_VEHICLE_DETAIL, response_model=DataResponse[VehicleSchema])
async def update_vehicle(
    contract_id: str, vehicle_id: str, payload: VehicleUpdate, access: AccessDep
) -> DataResponse[VehicleSchema]:
    await contract_service.authorize(contract_id, access, write=True)
    return DataResponse(
        data=await household_service.update_vehicle(contract_id, vehicle_id, payload)
    )


@staff_router.delete(Route.CONTRACT_VEHICLE_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_vehicle(contract_id: str, vehicle_id: str, access: AccessDep) -> None:
    await contract_service.authorize(contract_id, access, write=True)
    await household_service.delete_vehicle(contract_id, vehicle_id)


tenant_router = APIRouter(tags=[Tag.TENANT])


def _own_contract(user: TenantDep) -> str:
    """The tenant's contract comes from the login, never from the request."""
    if not user.contract_id:
        raise NotFoundError(ErrorMessage.TENANT_NO_CONTRACT)
    return user.contract_id


@tenant_router.get(Route.TENANT_RESIDENTS, response_model=PageResponse[ResidentSchema])
async def my_residents(pagination: PaginationDep, user: TenantDep) -> PageResponse[ResidentSchema]:
    rows, total = await household_service.list_residents(
        _own_contract(user), pagination.offset, pagination.size
    )
    return PageResponse(
        data=rows, meta=PageMeta(page=pagination.page, size=pagination.size, total=total)
    )


@tenant_router.post(
    Route.TENANT_RESIDENTS,
    response_model=DataResponse[ResidentSchema],
    status_code=status.HTTP_201_CREATED,
)
async def add_my_resident(payload: ResidentInput, user: TenantDep) -> DataResponse[ResidentSchema]:
    contract_id = _own_contract(user)
    await contract_service.require_live(contract_id)
    return DataResponse(data=await household_service.add_resident(contract_id, payload))


@tenant_router.patch(Route.TENANT_RESIDENT_DETAIL, response_model=DataResponse[ResidentSchema])
async def update_my_resident(
    resident_id: str, payload: ResidentUpdate, user: TenantDep
) -> DataResponse[ResidentSchema]:
    contract_id = _own_contract(user)
    await contract_service.require_live(contract_id)
    return DataResponse(
        data=await household_service.update_resident(contract_id, resident_id, payload)
    )


@tenant_router.delete(Route.TENANT_RESIDENT_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_resident(resident_id: str, user: TenantDep) -> None:
    contract_id = _own_contract(user)
    await contract_service.require_live(contract_id)
    await household_service.delete_resident(contract_id, resident_id)


@tenant_router.get(Route.TENANT_VEHICLES, response_model=PageResponse[VehicleSchema])
async def my_vehicles(pagination: PaginationDep, user: TenantDep) -> PageResponse[VehicleSchema]:
    rows, total = await household_service.list_vehicles(
        _own_contract(user), pagination.offset, pagination.size
    )
    return PageResponse(
        data=rows, meta=PageMeta(page=pagination.page, size=pagination.size, total=total)
    )


@tenant_router.post(
    Route.TENANT_VEHICLES,
    response_model=DataResponse[VehicleSchema],
    status_code=status.HTTP_201_CREATED,
)
async def add_my_vehicle(payload: VehicleInput, user: TenantDep) -> DataResponse[VehicleSchema]:
    contract_id = _own_contract(user)
    await contract_service.require_live(contract_id)
    return DataResponse(data=await household_service.add_vehicle(contract_id, payload))


@tenant_router.patch(Route.TENANT_VEHICLE_DETAIL, response_model=DataResponse[VehicleSchema])
async def update_my_vehicle(
    vehicle_id: str, payload: VehicleUpdate, user: TenantDep
) -> DataResponse[VehicleSchema]:
    contract_id = _own_contract(user)
    await contract_service.require_live(contract_id)
    return DataResponse(
        data=await household_service.update_vehicle(contract_id, vehicle_id, payload)
    )


@tenant_router.delete(Route.TENANT_VEHICLE_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_vehicle(vehicle_id: str, user: TenantDep) -> None:
    contract_id = _own_contract(user)
    await contract_service.require_live(contract_id)
    await household_service.delete_vehicle(contract_id, vehicle_id)
