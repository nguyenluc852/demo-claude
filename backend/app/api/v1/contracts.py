from fastapi import APIRouter, Query, Response, status

from app.common.deps import AccessDep, PaginationDep
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import Header, MediaType, QueryParam, Route, Tag
from app.schemas.contract import ContractCreate, ContractSchema, ContractUpdate
from app.schemas.invoice import FinalInvoiceInput, InvoiceSchema
from app.services.contract import contract_service
from app.services.contract_document import contract_document_service
from app.services.final_invoice import final_invoice_service

router = APIRouter(tags=[Tag.CONTRACTS])


@router.get(Route.CONTRACTS, response_model=PageResponse[ContractSchema])
async def list_contracts(
    pagination: PaginationDep,
    access: AccessDep,
    status_filter: str | None = Query(default=None, alias=QueryParam.STATUS),
    building_id: str | None = Query(default=None, alias=QueryParam.BUILDING_ID),
) -> PageResponse[ContractSchema]:
    contracts, total = await contract_service.list(
        pagination.offset,
        pagination.size,
        status_filter,
        allowed_building_ids=access.readable_ids(building_id),
    )
    return PageResponse(
        data=contracts,
        meta=PageMeta(page=pagination.page, size=pagination.size, total=total),
    )


@router.get(Route.CONTRACT_DETAIL, response_model=DataResponse[ContractSchema])
async def get_contract(contract_id: str, access: AccessDep) -> DataResponse[ContractSchema]:
    return DataResponse(data=await contract_service.get(contract_id, access=access))


@router.get(Route.CONTRACT_DOCUMENT)
async def download_document(contract_id: str, access: AccessDep) -> Response:
    """The contract as a Word file, filled from the owner's template. Bytes, not JSON."""
    contract, content = await contract_document_service.render(contract_id, access=access)
    return Response(
        content=content,
        media_type=MediaType.DOCX,
        headers={
            Header.CONTENT_DISPOSITION: Header.ATTACHMENT_TEMPLATE.format(
                name=contract_document_service.filename(contract)
            )
        },
    )


@router.post(
    Route.CONTRACTS,
    response_model=DataResponse[ContractSchema],
    status_code=status.HTTP_201_CREATED,
)
async def create_contract(
    payload: ContractCreate, access: AccessDep
) -> DataResponse[ContractSchema]:
    return DataResponse(data=await contract_service.create(payload, access=access))


@router.patch(Route.CONTRACT_DETAIL, response_model=DataResponse[ContractSchema])
async def update_contract(
    contract_id: str, payload: ContractUpdate, access: AccessDep
) -> DataResponse[ContractSchema]:
    return DataResponse(data=await contract_service.update(contract_id, payload, access=access))


@router.delete(Route.CONTRACT_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_contract(contract_id: str, access: AccessDep) -> None:
    await contract_service.delete(contract_id, access=access)


@router.post(
    Route.CONTRACT_FINAL_INVOICE,
    response_model=DataResponse[InvoiceSchema],
    status_code=status.HTTP_201_CREATED,
)
async def issue_final_invoice(
    contract_id: str, payload: FinalInvoiceInput, access: AccessDep
) -> DataResponse[InvoiceSchema]:
    """Bill the move-out period by the days stayed. Does not end the contract."""
    return DataResponse(data=await final_invoice_service.issue(contract_id, payload, access=access))
