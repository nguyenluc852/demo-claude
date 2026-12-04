from fastapi import APIRouter, status

from app.common.deps import AdminDep, StaffDep
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import Pagination, Route, Tag
from app.schemas.building import BuildingCreate, BuildingSchema, BuildingUpdate
from app.services.building import building_service

router = APIRouter(tags=[Tag.BUILDINGS])


@router.get(Route.BUILDINGS, response_model=PageResponse[BuildingSchema])
async def list_buildings(_: StaffDep) -> PageResponse[BuildingSchema]:
    """Every building, for the CMS switcher. Capped like the room grid."""
    buildings = await building_service.list(Pagination.GRID_SIZE)
    return PageResponse(
        data=buildings,
        meta=PageMeta(
            page=Pagination.DEFAULT_PAGE, size=Pagination.GRID_SIZE, total=len(buildings)
        ),
    )


@router.post(
    Route.BUILDINGS,
    response_model=DataResponse[BuildingSchema],
    status_code=status.HTTP_201_CREATED,
)
async def create_building(payload: BuildingCreate, _: AdminDep) -> DataResponse[BuildingSchema]:
    return DataResponse(data=await building_service.create(payload))


@router.patch(Route.BUILDING_DETAIL, response_model=DataResponse[BuildingSchema])
async def update_building(
    building_id: str, payload: BuildingUpdate, _: AdminDep
) -> DataResponse[BuildingSchema]:
    return DataResponse(data=await building_service.update(building_id, payload))


@router.delete(Route.BUILDING_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_building(building_id: str, _: AdminDep) -> None:
    await building_service.delete(building_id)
