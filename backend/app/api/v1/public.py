"""The unauthenticated surface the marketing homepage talks to."""

from pathlib import Path

from fastapi import APIRouter, Response, status

from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import (
    ContractDocument,
    Email,
    Header,
    MediaType,
    Pagination,
    Route,
    Tag,
)
from app.core.messages import SuccessMessage
from app.schemas.auth import MessageResponse
from app.schemas.lead import LeadCreate
from app.schemas.room import PublicRoomSchema
from app.schemas.service import PublicServiceSchema
from app.services.invoice import invoice_service
from app.services.lead import lead_service
from app.services.room import room_service
from app.services.service_setting import service_setting_service

router = APIRouter(tags=[Tag.PUBLIC])

_PAYMENT_QR = (
    Path(__file__).resolve().parents[2] / ContractDocument.TEMPLATE_DIR / Email.PAYMENT_QR_FILE
)


@router.get(Route.PUBLIC_ROOMS, response_model=PageResponse[PublicRoomSchema])
async def public_rooms() -> PageResponse[PublicRoomSchema]:
    rooms = await room_service.list_public(Pagination.GRID_SIZE)
    return PageResponse(
        data=rooms,
        meta=PageMeta(
            page=Pagination.DEFAULT_PAGE, size=Pagination.GRID_SIZE, total=len(rooms)
        ),
    )


@router.get(Route.PUBLIC_SERVICES, response_model=PageResponse[PublicServiceSchema])
async def public_services() -> PageResponse[PublicServiceSchema]:
    services = await service_setting_service.list_public(Pagination.GRID_SIZE)
    return PageResponse(
        data=services,
        meta=PageMeta(
            page=Pagination.DEFAULT_PAGE, size=Pagination.GRID_SIZE, total=len(services)
        ),
    )


@router.post(
    Route.PUBLIC_LEADS,
    response_model=DataResponse[MessageResponse],
    status_code=status.HTTP_201_CREATED,
)
async def submit_lead(payload: LeadCreate) -> DataResponse[MessageResponse]:
    await lead_service.create(payload)
    return DataResponse(data=MessageResponse(message=SuccessMessage.LEAD_RECEIVED))


@router.get(Route.PUBLIC_PAYMENT_QR)
async def payment_qr() -> Response:
    """The transfer QR the invoice email shows. Public: a mail client fetches it
    without a session, and it holds nothing the email does not already print."""
    return Response(
        content=_PAYMENT_QR.read_bytes(),
        media_type=MediaType.PNG,
        headers={Header.CACHE_CONTROL: f"public, max-age={Email.PAYMENT_QR_MAX_AGE}"},
    )



@router.get(Route.PUBLIC_INVOICE_QR)
async def invoice_payment_qr(invoice_id: str, token: str) -> Response:
    return Response(
        content=await invoice_service.public_qr(invoice_id, token),
        media_type=MediaType.PNG,
        headers={Header.CACHE_CONTROL: f"public, max-age={Email.PAYMENT_QR_MAX_AGE}"},
    )
