"""Single-use invitations and approval of tenant-submitted contract details."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from typing import Any
from urllib.parse import urlencode

from bson import ObjectId
from bson.datetime_ms import DatetimeMS
from motor.motor_asyncio import AsyncIOMotorCollection
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError

from app.common.building_access import BuildingAccess, building_filter
from app.common.documents import serialize, to_object_id
from app.common.exceptions import (
    AppError,
    ConflictError,
    EmailDeliveryError,
    NotFoundError,
    ValidationError,
)
from app.core.config import settings
from app.core.constants import Business, Collection, Field, IntakeStatus, QueryParam, Route
from app.core.intake_policy import INTAKE_POLICY
from app.core.messages import EmailTemplate, ErrorMessage
from app.db.mongo import get_collection
from app.schemas.contract import ContractCreate, ContractSchema
from app.schemas.contract_intake import (
    Intake,
    IntakeApproval,
    IntakeCreate,
    IntakeInvitation,
    IntakeRevisionRequest,
    IntakeSubmissionRequest,
    PublicIntake,
)
from app.services.building import building_service
from app.services.contract import contract_service
from app.services.email import render_intake_email, send_email
from app.services.room import room_service


def _digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def _issue_token(now: datetime) -> tuple[str, dict[str, Any]]:
    token = token_urlsafe(Business.INTAKE_TOKEN_BYTES)
    return token, {
        Field.TOKEN_DIGEST: _digest(token),
        Field.EXPIRES_AT: now + timedelta(days=Business.INTAKE_TOKEN_DAYS),
    }


class ContractIntakeService:
    @property
    def _collection(self) -> AsyncIOMotorCollection[dict[str, Any]]:
        return get_collection(Collection.CONTRACT_INTAKES)

    async def page(
        self, offset: int, size: int, status: str | None, access: BuildingAccess
    ) -> tuple[list[Intake], int]:
        if status is not None and status not in IntakeStatus.ALL:
            raise ValidationError(ErrorMessage.VALIDATION_FAILED)
        writable = None if access.admin else tuple(
            key for key, grant in access.grants.items() if grant == "edit"
        )
        query = building_filter(writable)
        if status is not None:
            query[Field.STATUS] = status
        total = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query, {"consent_history": 0})
            .sort([(Field.UPDATED_AT, -1), (Field.ID, -1)])
            .skip(offset)
            .limit(size)
        )
        return [Intake.model_validate(serialize(doc)) async for doc in cursor], total

    async def _get_document(self, intake_id: str) -> dict[str, Any]:
        document = await self._collection.find_one(
            {Field.ID: to_object_id(intake_id, ErrorMessage.INTAKE_NOT_FOUND)}
        )
        if document is None:
            raise NotFoundError(ErrorMessage.INTAKE_NOT_FOUND)
        return document

    async def _get_writable(self, intake_id: str, access: BuildingAccess) -> dict[str, Any]:
        document = await self._get_document(intake_id)
        access.require_write(document[Field.BUILDING_ID])
        return document

    async def get(self, intake_id: str, access: BuildingAccess) -> Intake:
        return Intake.model_validate(serialize(await self._get_writable(intake_id, access)))

    async def _invitation(self, document: dict[str, Any], token: str) -> IntakeInvitation:
        intake = Intake.model_validate(serialize(document))
        fragment = urlencode({QueryParam.TOKEN: token})
        link = f"{settings.public_base_url.rstrip('/')}{Route.CONTRACT_INTAKE_FORM}#{fragment}"
        email_sent = False
        if settings.email_enabled:
            try:
                await send_email(
                    intake.email, EmailTemplate.INTAKE_SUBJECT, render_intake_email(link),
                    sensitive=True,
                )
            except EmailDeliveryError:
                pass
            else:
                email_sent = True
        return IntakeInvitation(intake=intake, link=link, email_sent=email_sent)

    async def invite(self, payload: IntakeCreate, access: BuildingAccess) -> IntakeInvitation:
        room = await room_service.get_document(payload.room_id)
        building_id = room.get(Field.BUILDING_ID)
        access.require_write(building_id)
        if not building_id:
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        await building_service.get(building_id)
        # Match BSON's millisecond precision in the first response and later reads.
        now = DatetimeMS(datetime.now(UTC)).as_datetime().replace(tzinfo=UTC)
        token, token_fields = _issue_token(now)
        document: dict[str, Any] = {
            **token_fields,
            Field.ROOM_ID: str(room[Field.ID]),
            Field.ROOM_NUMBER: room[Field.ROOM_NUMBER],
            Field.BUILDING_ID: building_id,
            Field.EMAIL: payload.email.lower(),
            Field.STATUS: IntakeStatus.INVITED,
            Field.REVISION: Business.INTAKE_INITIAL_REVISION,
            Field.CREATED_AT: now,
            Field.UPDATED_AT: now,
        }
        await self._collection.insert_one(document)
        return await self._invitation(document, token)

    @staticmethod
    def _active_token(token: str | None, now: datetime) -> dict[str, Any]:
        if not token:
            raise NotFoundError(ErrorMessage.INTAKE_LINK_INVALID)
        return {
            Field.TOKEN_DIGEST: _digest(token),
            Field.STATUS: {"$in": IntakeStatus.OPEN},
            Field.EXPIRES_AT: {"$gt": now},
        }

    async def open_form(self, token: str | None) -> PublicIntake:
        document = await self._collection.find_one(
            self._active_token(token, datetime.now(UTC)),
            {Field.ID: 0, Field.ROOM_NUMBER: 1, Field.REASON: 1, Field.EXPIRES_AT: 1},
        )
        if document is None:
            raise NotFoundError(ErrorMessage.INTAKE_LINK_INVALID)
        return PublicIntake.model_validate({**document, "policy": INTAKE_POLICY})

    async def submit(self, token: str | None, payload: IntakeSubmissionRequest) -> None:
        if payload.policy_version != INTAKE_POLICY.version:
            raise ConflictError(ErrorMessage.INTAKE_POLICY_CHANGED)

        query = self._active_token(token, datetime.now(UTC))
        intake = await self._collection.find_one(query, {Field.EMAIL: 1, Field.REVISION: 1})
        if intake is None:
            raise NotFoundError(ErrorMessage.INTAKE_LINK_INVALID)

        now = datetime.now(UTC)
        revision = intake[Field.REVISION]
        result = await self._collection.update_one(
            {
                **self._active_token(token, now),
                Field.ID: intake[Field.ID],
                Field.REVISION: revision,
            },
            {
                "$set": {
                    Field.STATUS: IntakeStatus.SUBMITTED,
                    Field.SUBMISSION: payload.model_dump(
                        exclude={"consent_accepted", "policy_version"}
                    ),
                    Field.UPDATED_AT: now,
                },
                "$inc": {Field.REVISION: 1},
                "$unset": {Field.TOKEN_DIGEST: ""},
                "$push": {
                    "consent_history": {
                        "submission_revision": revision + 1,
                        "tenant_name": payload.tenant_name,
                        "email": intake[Field.EMAIL],
                        "accepted_at": now,
                        "policy": INTAKE_POLICY.model_dump(),
                    }
                },
            },
        )
        if not result.matched_count:
            raise NotFoundError(ErrorMessage.INTAKE_LINK_INVALID)

    async def _transition(
        self, intake_id: str, revision: int, statuses: tuple[str, ...], update: dict[str, Any]
    ) -> dict[str, Any]:
        document = await self._collection.find_one_and_update(
            {
                Field.ID: to_object_id(intake_id, ErrorMessage.INTAKE_NOT_FOUND),
                Field.REVISION: revision,
                Field.STATUS: {"$in": statuses},
            },
            update,
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            await self._get_document(intake_id)
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        return document

    async def request_revision(
        self, intake_id: str, payload: IntakeRevisionRequest, access: BuildingAccess
    ) -> IntakeInvitation:
        await self._get_writable(intake_id, access)
        now = datetime.now(UTC)
        token, token_fields = _issue_token(now)
        document = await self._transition(
            intake_id, payload.revision, (IntakeStatus.SUBMITTED,),
            {
                "$set": {
                    **token_fields,
                    Field.STATUS: IntakeStatus.NEEDS_REVISION,
                    Field.REASON: payload.reason,
                    Field.UPDATED_AT: now,
                },
                "$inc": {Field.REVISION: 1},
            },
        )
        return await self._invitation(document, token)

    async def reissue(
        self, intake_id: str, revision: int, access: BuildingAccess
    ) -> IntakeInvitation:
        await self._get_writable(intake_id, access)
        now = datetime.now(UTC)
        token, token_fields = _issue_token(now)
        document = await self._transition(
            intake_id, revision, IntakeStatus.OPEN,
            {
                "$set": {**token_fields, Field.UPDATED_AT: now},
                "$inc": {Field.REVISION: 1},
            },
        )
        return await self._invitation(document, token)

    async def cancel(self, intake_id: str, revision: int, access: BuildingAccess) -> Intake:
        await self._get_writable(intake_id, access)
        document = await self._transition(
            intake_id, revision, IntakeStatus.CANCELLABLE,
            {
                "$set": {Field.STATUS: IntakeStatus.CANCELLED, Field.UPDATED_AT: datetime.now(UTC)},
                "$inc": {Field.REVISION: 1},
                "$unset": {Field.TOKEN_DIGEST: ""},
            },
        )
        return Intake.model_validate(serialize(document))

    async def _finish(self, claim: dict[str, Any], contract: ContractSchema) -> ContractSchema:
        result = await self._collection.update_one(
            {
                Field.ID: claim[Field.ID],
                Field.STATUS: IntakeStatus.APPROVING,
                Field.REVISION: claim[Field.REVISION],
                Field.CONTRACT_ID: contract.id,
            },
            {
                "$set": {Field.STATUS: IntakeStatus.APPROVED, Field.UPDATED_AT: datetime.now(UTC)},
                "$inc": {Field.REVISION: 1},
            },
        )
        if not result.matched_count:
            current = await self._get_document(str(claim[Field.ID]))
            if (
                current[Field.STATUS] != IntakeStatus.APPROVED
                or current[Field.CONTRACT_ID] != contract.id
            ):
                raise ConflictError(ErrorMessage.RECORD_CHANGED)
        return contract

    async def _retry(self, document: dict[str, Any], revision: int) -> ContractSchema:
        # Accept the original approval request as well as a retry from a refreshed CMS.
        if not document[Field.APPROVAL_REVISION] <= revision <= document[Field.REVISION]:
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        if document[Field.STATUS] == IntakeStatus.APPROVED:
            return await contract_service.get(document[Field.CONTRACT_ID])
        contract = await contract_service.recover_creation(
            ObjectId(document[Field.CONTRACT_ID]), document[Field.ROOM_ID],
            document[Field.BUILDING_ID], document[Field.EMAIL],
        )
        if contract is None:
            # The first request may still be writing, or stopped between writes.
            # In neither case is it safe to issue another contract or account.
            raise ConflictError(ErrorMessage.INTAKE_APPROVAL_PENDING)
        return await self._finish(document, contract)

    async def approve(
        self, intake_id: str, payload: IntakeApproval, access: BuildingAccess
    ) -> ContractSchema:
        try:
            return await self._approve(intake_id, payload, access)
        except PyMongoError as exc:
            # An interrupted write can have committed. Keep the reservation for read-back.
            raise ConflictError(ErrorMessage.INTAKE_APPROVAL_PENDING) from exc

    async def _approve(
        self, intake_id: str, payload: IntakeApproval, access: BuildingAccess
    ) -> ContractSchema:
        document = await self._get_writable(intake_id, access)
        if document[Field.STATUS] in (IntakeStatus.APPROVING, IntakeStatus.APPROVED):
            return await self._retry(document, payload.revision)
        if (
            document[Field.STATUS] != IntakeStatus.SUBMITTED
            or document[Field.REVISION] != payload.revision
        ):
            raise ConflictError(ErrorMessage.RECORD_CHANGED)

        contract_input = ContractCreate(
            room_id=document[Field.ROOM_ID],
            tenant_email=document[Field.EMAIL],
            **document[Field.SUBMISSION],
            **payload.model_dump(exclude={Field.REVISION}),
        )
        building_id = document[Field.BUILDING_ID]
        await building_service.get(building_id)
        now = datetime.now(UTC)
        reserved_id = ObjectId()
        claim = await self._collection.find_one_and_update(
            {
                Field.ID: document[Field.ID],
                Field.STATUS: IntakeStatus.SUBMITTED,
                Field.REVISION: payload.revision,
            },
            {
                "$set": {
                    Field.STATUS: IntakeStatus.APPROVING,
                    Field.CONTRACT_ID: str(reserved_id),
                    Field.APPROVAL_STARTED_AT: now,
                    Field.APPROVAL_REVISION: payload.revision,
                    Field.UPDATED_AT: now,
                },
                "$inc": {Field.REVISION: 1},
            },
            return_document=ReturnDocument.AFTER,
        )
        if claim is None:
            current = await self._get_document(intake_id)
            if current[Field.STATUS] in (IntakeStatus.APPROVING, IntakeStatus.APPROVED):
                return await self._retry(current, payload.revision)
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        try:
            contract = await contract_service.create(
                contract_input, access=access, reserved_id=reserved_id,
                expected_building_id=building_id,
            )
        except AppError:
            # Contract business rejections either precede the writes or complete rollback.
            await self._transition(
                intake_id, claim[Field.REVISION], (IntakeStatus.APPROVING,),
                {
                    "$set": {
                        Field.STATUS: IntakeStatus.SUBMITTED,
                        Field.UPDATED_AT: datetime.now(UTC),
                    },
                    "$inc": {Field.REVISION: 1},
                    "$unset": {
                        Field.CONTRACT_ID: "",
                        Field.APPROVAL_STARTED_AT: "",
                        Field.APPROVAL_REVISION: "",
                    },
                },
            )
            raise
        return await self._finish(claim, contract)


contract_intake_service = ContractIntakeService()
