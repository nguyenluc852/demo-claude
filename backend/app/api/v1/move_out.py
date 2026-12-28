"""Move-out notices. Tenants give their own; staff act within their buildings."""

from fastapi import APIRouter, Query, status

from app.common.deps import AccessDep, PaginationDep, TenantDep
from app.common.exceptions import NotFoundError
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import QueryParam, Route, Tag
from app.core.messages import ErrorMessage
from app.schemas.move_out import MoveOutInput, MoveOutNoticeSchema, MoveOutStatusUpdate
from app.services.contract import contract_service
from app.services.move_out import move_out_service

tenant_router = APIRouter(tags=[Tag.MOVE_OUT])


def _own_contract(user: TenantDep) -> str:
    """The tenant's contract comes from the login, never from the request."""
    if not user.contract_id:
        raise NotFoundError(ErrorMessage.TENANT_NO_CONTRACT)
    return user.contract_id


@tenant_router.get(Route.TENANT_MOVE_OUT, response_model=DataResponse[MoveOutNoticeSchema | None])
async def my_notice(user: TenantDep) -> DataResponse[MoveOutNoticeSchema | None]:
    return DataResponse(data=await move_out_service.get_for_contract(_own_contract(user)))


@tenant_router.put(Route.TENANT_MOVE_OUT, response_model=DataResponse[MoveOutNoticeSchema])
async def give_notice(payload: MoveOutInput, user: TenantDep) -> DataResponse[MoveOutNoticeSchema]:
    contract_id = _own_contract(user)
    await contract_service.require_live(contract_id)
    return DataResponse(data=await move_out_service.submit(contract_id, payload))


@tenant_router.delete(Route.TENANT_MOVE_OUT, status_code=status.HTTP_204_NO_CONTENT)
async def withdraw_notice(user: TenantDep) -> None:
    contract_id = _own_contract(user)
    await contract_service.require_live(contract_id)
    await move_out_service.withdraw(contract_id)


staff_router = APIRouter(tags=[Tag.MOVE_OUT])


@staff_router.get(Route.MOVE_OUT_NOTICES, response_model=PageResponse[MoveOutNoticeSchema])
async def list_notices(
    pagination: PaginationDep,
    access: AccessDep,
    building_id: str | None = Query(default=None, alias=QueryParam.BUILDING_ID),
    status_filter: str | None = Query(default=None, alias=QueryParam.STATUS),
) -> PageResponse[MoveOutNoticeSchema]:
    rows, total = await move_out_service.list(
        pagination.offset,
        pagination.size,
        status=status_filter,
        allowed_building_ids=access.readable_ids(building_id),
    )
    return PageResponse(
        data=rows, meta=PageMeta(page=pagination.page, size=pagination.size, total=total)
    )


@staff_router.patch(Route.MOVE_OUT_NOTICE_DETAIL, response_model=DataResponse[MoveOutNoticeSchema])
async def set_notice_status(
    notice_id: str, payload: MoveOutStatusUpdate, access: AccessDep
) -> DataResponse[MoveOutNoticeSchema]:
    return DataResponse(
        data=await move_out_service.set_status(notice_id, payload.status, access=access)
    )
