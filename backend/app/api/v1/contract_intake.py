from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.common.deps import AccessDep, PaginationDep
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import (
    Header as HeaderName,
)
from app.core.constants import QueryParam, Route, Tag
from app.core.messages import SuccessMessage
from app.schemas.auth import MessageResponse
from app.schemas.contract import ContractSchema
from app.schemas.contract_intake import (
    Intake,
    IntakeApproval,
    IntakeCreate,
    IntakeInvitation,
    IntakeRevision,
    IntakeRevisionRequest,
    IntakeSubmissionRequest,
    PublicIntake,
)
from app.services.contract_intake import contract_intake_service


def _prevent_caching(response: Response) -> None:
    response.headers[HeaderName.CACHE_CONTROL] = HeaderName.NO_STORE


staff_router = APIRouter(tags=[Tag.CONTRACT_INTAKES], dependencies=[Depends(_prevent_caching)])
public_router = APIRouter(tags=[Tag.PUBLIC], dependencies=[Depends(_prevent_caching)])
IntakeToken = Annotated[str | None, Header(alias=HeaderName.CONTRACT_INTAKE_TOKEN)]


@staff_router.get(Route.CONTRACT_INTAKES)
async def list_intakes(
    pagination: PaginationDep,
    access: AccessDep,
    status_filter: str | None = Query(default=None, alias=QueryParam.STATUS),
) -> PageResponse[Intake]:
    intakes, total = await contract_intake_service.page(
        pagination.offset, pagination.size, status_filter, access
    )
    return PageResponse(
        data=intakes,
        meta=PageMeta(page=pagination.page, size=pagination.size, total=total),
    )


@staff_router.post(Route.CONTRACT_INTAKES, status_code=status.HTTP_201_CREATED)
async def invite(payload: IntakeCreate, access: AccessDep) -> DataResponse[IntakeInvitation]:
    return DataResponse(data=await contract_intake_service.invite(payload, access))


@staff_router.get(Route.CONTRACT_INTAKE_DETAIL)
async def get_intake(intake_id: str, access: AccessDep) -> DataResponse[Intake]:
    return DataResponse(data=await contract_intake_service.get(intake_id, access))


@staff_router.post(Route.CONTRACT_INTAKE_REQUEST_REVISION)
async def request_revision(
    intake_id: str, payload: IntakeRevisionRequest, access: AccessDep
) -> DataResponse[IntakeInvitation]:
    return DataResponse(
        data=await contract_intake_service.request_revision(intake_id, payload, access)
    )


@staff_router.post(Route.CONTRACT_INTAKE_REISSUE)
async def reissue(
    intake_id: str, payload: IntakeRevision, access: AccessDep
) -> DataResponse[IntakeInvitation]:
    return DataResponse(
        data=await contract_intake_service.reissue(intake_id, payload.revision, access)
    )


@staff_router.post(Route.CONTRACT_INTAKE_CANCEL)
async def cancel(
    intake_id: str, payload: IntakeRevision, access: AccessDep
) -> DataResponse[Intake]:
    return DataResponse(
        data=await contract_intake_service.cancel(intake_id, payload.revision, access)
    )


@staff_router.post(Route.CONTRACT_INTAKE_APPROVE)
async def approve(
    intake_id: str, payload: IntakeApproval, access: AccessDep
) -> DataResponse[ContractSchema]:
    return DataResponse(data=await contract_intake_service.approve(intake_id, payload, access))


@public_router.get(Route.PUBLIC_CONTRACT_INTAKE)
async def open_form(token: IntakeToken = None) -> DataResponse[PublicIntake]:
    return DataResponse(data=await contract_intake_service.open_form(token))


@public_router.post(Route.PUBLIC_CONTRACT_INTAKE)
async def submit(
    payload: IntakeSubmissionRequest, token: IntakeToken = None
) -> DataResponse[MessageResponse]:
    await contract_intake_service.submit(token, payload)
    return DataResponse(data=MessageResponse(message=SuccessMessage.INTAKE_SUBMITTED))
