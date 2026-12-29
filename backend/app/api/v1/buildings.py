from fastapi import APIRouter, status

from app.common.deps import AccessDep, AdminDep
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import Pagination, Route, Tag
from app.schemas.building import (
    BuildingCreate,
    BuildingSchema,
    BuildingSettings,
    BuildingSettingsReplace,
    BuildingUpdate,
)
from app.services.building import building_service

router = APIRouter(tags=[Tag.BUILDINGS])


@router.get(Route.BUILDINGS, response_model=PageResponse[BuildingSchema])
async def list_buildings(
    access: AccessDep, building_id: str | None = None
) -> PageResponse[BuildingSchema]:
    """Accessible buildings for the CMS switcher. Capped like the room grid."""
    buildings = await building_service.list(
        Pagination.GRID_SIZE, allowed_building_ids=access.readable_ids(building_id)
    )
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


@router.put(Route.BUILDING_DETAIL, response_model=DataResponse[BuildingSchema])
async def update_building(
    building_id: str, payload: BuildingUpdate, _: AdminDep
) -> DataResponse[BuildingSchema]:
    return DataResponse(data=await building_service.update(building_id, payload))


@router.delete(Route.BUILDING_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_building(building_id: str, _: AdminDep) -> None:
    await building_service.delete(building_id)


@router.get(Route.BUILDING_SETTINGS, response_model=DataResponse[BuildingSettings])
async def get_building_settings(building_id: str, _: AdminDep) -> DataResponse[BuildingSettings]:
    return DataResponse(data=await building_service.get_settings(building_id))


@router.put(Route.BUILDING_SETTINGS, response_model=DataResponse[BuildingSettings])
async def put_building_settings(
    building_id: str, payload: BuildingSettingsReplace, _: AdminDep
) -> DataResponse[BuildingSettings]:
    return DataResponse(data=await building_service.put_settings(building_id, payload))
