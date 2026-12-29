from fastapi import APIRouter, Query, Response

from app.common.deps import AccessDep, CronDep, PaginationDep
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import Header, MediaType, QueryParam, Route, Tag
from app.schemas.invoice import (
    InvoiceDispatchResult,
    InvoicePayment,
    InvoiceSchema,
    InvoiceStatusUpdate,
)
from app.services.invoice import invoice_service
from app.services.pdf import invoice_filename, render_invoice_pdf

router = APIRouter(tags=[Tag.INVOICES])


@router.get(Route.INVOICES, response_model=PageResponse[InvoiceSchema])
async def list_invoices(
    pagination: PaginationDep,
    access: AccessDep,
    status_filter: str | None = Query(default=None, alias=QueryParam.STATUS),
    period: str | None = Query(default=None, alias=QueryParam.PERIOD),
    building_id: str | None = Query(default=None, alias=QueryParam.BUILDING_ID),
) -> PageResponse[InvoiceSchema]:
    invoices, total = await invoice_service.list(
        pagination.offset,
        pagination.size,
        status_filter,
        period,
        allowed_building_ids=access.readable_ids(building_id),
    )
    return PageResponse(
        data=invoices,
        meta=PageMeta(page=pagination.page, size=pagination.size, total=total),
    )


@router.get(Route.INVOICE_DETAIL, response_model=DataResponse[InvoiceSchema])
async def get_invoice(invoice_id: str, access: AccessDep) -> DataResponse[InvoiceSchema]:
    return DataResponse(data=await invoice_service.get(invoice_id, access=access))


@router.post(Route.INVOICE_DISPATCH, response_model=DataResponse[InvoiceDispatchResult])
async def dispatch_invoices(_: CronDep) -> DataResponse[InvoiceDispatchResult]:
    """Mail every draft invoice. The monthly job, reachable over HTTP.

    Same call the in-process scheduler makes, so an external cron can drive the
    monthly run where the process does not stay alive long enough to hold one.
    Safe to call twice: sending moves an invoice out of draft, so a second run
    finds nothing left to send.
    """
    return DataResponse(data=await invoice_service.send_pending())


@router.post(Route.INVOICE_SEND, response_model=DataResponse[InvoiceSchema])
async def send_invoice(invoice_id: str, access: AccessDep) -> DataResponse[InvoiceSchema]:
    """Send or resend. A resend leaves an existing payment state untouched."""
    return DataResponse(data=await invoice_service.send(invoice_id, access=access))


@router.patch(Route.INVOICE_PAYMENT, response_model=DataResponse[InvoiceSchema])
async def record_payment(
    invoice_id: str, payload: InvoicePayment, access: AccessDep
) -> DataResponse[InvoiceSchema]:
    return DataResponse(
        data=await invoice_service.record_payment(invoice_id, payload.paid_amount, access=access)
    )


@router.patch(Route.INVOICE_DETAIL, response_model=DataResponse[InvoiceSchema])
async def update_status(
    invoice_id: str, payload: InvoiceStatusUpdate, access: AccessDep
) -> DataResponse[InvoiceSchema]:
    return DataResponse(
        data=await invoice_service.set_status(invoice_id, payload.status, access=access)
    )


@router.get(Route.INVOICE_PDF)
async def download_pdf(invoice_id: str, access: AccessDep) -> Response:
    invoice, snapshot = await invoice_service.for_export(invoice_id, access)
    settlement = await invoice_service.settlement_for(invoice)
    return Response(
        content=render_invoice_pdf(invoice, settlement, snapshot),
        media_type=MediaType.PDF,
        headers={
            Header.CONTENT_DISPOSITION: Header.ATTACHMENT_TEMPLATE.format(
                name=invoice_filename(invoice)
            )
        },
    )
