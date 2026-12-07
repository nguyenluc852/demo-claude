"""The tenant's own view: their contract, their room, their invoice history."""

from fastapi import APIRouter

from app.common.deps import PaginationDep, TenantDep
from app.common.exceptions import NotFoundError
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import InvoiceStatus, Pagination, Route, Tag
from app.core.messages import ErrorMessage
from app.schemas.invoice import InvoiceSchema
from app.schemas.service import TenantServiceSchema
from app.schemas.tenant import TenantOverview
from app.services.contract import contract_service
from app.services.invoice import invoice_service
from app.services.room import room_service
from app.services.service_setting import service_setting_service

router = APIRouter(tags=[Tag.TENANT])


def _contract_id(user_contract_id: str | None) -> str:
    if not user_contract_id:
        raise NotFoundError(ErrorMessage.TENANT_NO_CONTRACT)
    return user_contract_id


@router.get(Route.TENANT_ME, response_model=DataResponse[TenantOverview])
async def my_overview(user: TenantDep) -> DataResponse[TenantOverview]:
    contract_id = _contract_id(user.contract_id)
    contract = await contract_service.get(contract_id)
    room = await room_service.get(contract.room_id)
    balance = await invoice_service.balance_for(contract_id)
    return DataResponse(data=TenantOverview(contract=contract, room=room, balance=balance))


@router.get(Route.TENANT_INVOICES, response_model=PageResponse[InvoiceSchema])
async def my_invoices(
    pagination: PaginationDep, user: TenantDep
) -> PageResponse[InvoiceSchema]:
    invoices, total = await invoice_service.list(
        pagination.offset,
        pagination.size,
        contract_id=_contract_id(user.contract_id),
        statuses=InvoiceStatus.TENANT_VISIBLE,
    )
    return PageResponse(
        data=invoices,
        meta=PageMeta(page=pagination.page, size=pagination.size, total=total),
    )


@router.get(Route.TENANT_SERVICES, response_model=PageResponse[TenantServiceSchema])
async def my_services(user: TenantDep) -> PageResponse[TenantServiceSchema]:
    """Current prices of the services billed to this contract, bounded like the
    homepage price list. Contracts from before buildings existed have none."""
    contract = await contract_service.get(_contract_id(user.contract_id))
    services = (
        await service_setting_service.for_contract(
            contract.building_id,
            electric_vehicles=contract.electric_vehicles,
            uses_laundry=contract.uses_laundry,
        )
        if contract.building_id
        else []
    )[: Pagination.GRID_SIZE]
    return PageResponse(
        data=services,
        meta=PageMeta(
            page=Pagination.DEFAULT_PAGE, size=Pagination.GRID_SIZE, total=len(services)
        ),
    )
