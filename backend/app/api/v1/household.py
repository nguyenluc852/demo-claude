"""People and bikes under a contract. Staff reach any contract; tenants reach their own."""

from fastapi import APIRouter, status

from app.common.deps import PaginationDep, StaffDep
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import Route, Tag
from app.schemas.household import (
    ResidentInput,
    ResidentSchema,
    ResidentUpdate,
    VehicleInput,
    VehicleSchema,
    VehicleUpdate,
)
from app.services.household import household_service

staff_router = APIRouter(tags=[Tag.CONTRACTS])


@staff_router.get(Route.CONTRACT_RESIDENTS, response_model=PageResponse[ResidentSchema])
async def list_residents(
    contract_id: str, pagination: PaginationDep, _: StaffDep
) -> PageResponse[ResidentSchema]:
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
    contract_id: str, payload: ResidentInput, _: StaffDep
) -> DataResponse[ResidentSchema]:
    return DataResponse(data=await household_service.add_resident(contract_id, payload))


@staff_router.patch(Route.CONTRACT_RESIDENT_DETAIL, response_model=DataResponse[ResidentSchema])
async def update_resident(
    contract_id: str, resident_id: str, payload: ResidentUpdate, _: StaffDep
) -> DataResponse[ResidentSchema]:
    return DataResponse(
        data=await household_service.update_resident(contract_id, resident_id, payload)
    )


@staff_router.delete(Route.CONTRACT_RESIDENT_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_resident(contract_id: str, resident_id: str, _: StaffDep) -> None:
    await household_service.delete_resident(contract_id, resident_id)


@staff_router.get(Route.CONTRACT_VEHICLES, response_model=PageResponse[VehicleSchema])
async def list_vehicles(
    contract_id: str, pagination: PaginationDep, _: StaffDep
) -> PageResponse[VehicleSchema]:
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
    contract_id: str, payload: VehicleInput, _: StaffDep
) -> DataResponse[VehicleSchema]:
    return DataResponse(data=await household_service.add_vehicle(contract_id, payload))


@staff_router.patch(Route.CONTRACT_VEHICLE_DETAIL, response_model=DataResponse[VehicleSchema])
async def update_vehicle(
    contract_id: str, vehicle_id: str, payload: VehicleUpdate, _: StaffDep
) -> DataResponse[VehicleSchema]:
    return DataResponse(
        data=await household_service.update_vehicle(contract_id, vehicle_id, payload)
    )


@staff_router.delete(Route.CONTRACT_VEHICLE_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_vehicle(contract_id: str, vehicle_id: str, _: StaffDep) -> None:
    await household_service.delete_vehicle(contract_id, vehicle_id)
