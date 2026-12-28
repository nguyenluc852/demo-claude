from fastapi import APIRouter, Query, status

from app.common.deps import AccessDep, PaginationDep
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import QueryParam, Route, Tag
from app.schemas.lead import LeadSchema, LeadUpdate
from app.services.lead import lead_service

router = APIRouter(tags=[Tag.LEADS])


@router.get(Route.LEADS, response_model=PageResponse[LeadSchema])
async def list_leads(
    pagination: PaginationDep,
    access: AccessDep,
    building_id: str | None = Query(default=None, alias=QueryParam.BUILDING_ID),
    status_filter: str | None = Query(default=None, alias=QueryParam.STATUS),
) -> PageResponse[LeadSchema]:
    leads, total = await lead_service.list(
        pagination.offset,
        pagination.size,
        status_filter,
        allowed_building_ids=access.readable_ids(building_id),
    )
    return PageResponse(
        data=leads,
        meta=PageMeta(page=pagination.page, size=pagination.size, total=total),
    )


@router.patch(Route.LEAD_DETAIL, response_model=DataResponse[LeadSchema])
async def update_lead(
    lead_id: str, payload: LeadUpdate, access: AccessDep
) -> DataResponse[LeadSchema]:
    return DataResponse(data=await lead_service.update(lead_id, payload, access))


@router.delete(Route.LEAD_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_lead(lead_id: str, access: AccessDep) -> None:
    await lead_service.delete(lead_id, access)
