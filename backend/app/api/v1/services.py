from fastapi import APIRouter, Query, status

from app.common.deps import AccessDep, PaginationDep
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import QueryParam, Route, Tag
from app.schemas.service import ServiceCreate, ServiceSchema, ServiceUpdate
from app.services.service_setting import service_setting_service

router = APIRouter(tags=[Tag.SERVICES])


@router.get(Route.SERVICES, response_model=PageResponse[ServiceSchema])
async def list_services(
    pagination: PaginationDep,
    access: AccessDep,
    building_id: str | None = Query(default=None, alias=QueryParam.BUILDING_ID),
) -> PageResponse[ServiceSchema]:
    services, total = await service_setting_service.list(
        pagination.offset, pagination.size, allowed_building_ids=access.readable_ids(building_id)
    )
    return PageResponse(
        data=services,
        meta=PageMeta(page=pagination.page, size=pagination.size, total=total),
    )


@router.post(
    Route.SERVICES,
    response_model=DataResponse[ServiceSchema],
    status_code=status.HTTP_201_CREATED,
)
async def create_service(payload: ServiceCreate, access: AccessDep) -> DataResponse[ServiceSchema]:
    access.require_target(payload.building_id)
    return DataResponse(data=await service_setting_service.create(payload))


@router.patch(Route.SERVICE_DETAIL, response_model=DataResponse[ServiceSchema])
async def update_service(
    service_id: str, payload: ServiceUpdate, access: AccessDep
) -> DataResponse[ServiceSchema]:
    return DataResponse(
        data=await service_setting_service.update(service_id, payload, access=access)
    )


@router.delete(Route.SERVICE_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_service(service_id: str, access: AccessDep) -> None:
    await service_setting_service.delete(service_id, access=access)
