from datetime import UTC, datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
)

from app.core.constants import Business, Limits
from app.schemas.contract import ContractTenantFields, ContractTerms


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]


class IntakeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    room_id: str
    email: EmailStr


class IntakeSubmission(ContractTenantFields):
    model_config = ConfigDict(extra="forbid")


class IntakeSubmissionRequest(IntakeSubmission):
    consent_accepted: StrictBool
    policy_version: str

    @field_validator("consent_accepted")
    @classmethod
    def _require_consent(cls, accepted: bool) -> bool:
        if not accepted:
            raise ValueError("Vui lòng xác nhận đồng ý xử lý thông tin")
        return accepted


class IntakePolicy(BaseModel):
    version: str
    title: str
    paragraphs: list[str]
    consent_label: str


class IntakeConsent(BaseModel):
    submission_revision: int
    tenant_name: str
    email: EmailStr
    accepted_at: UtcDatetime
    policy: IntakePolicy


class IntakeRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(ge=Business.INTAKE_INITIAL_REVISION, strict=True)


class IntakeRevisionRequest(IntakeRevision):
    reason: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=Limits.NAME_MIN, max_length=Limits.TEXT_MAX
        ),
    ]


class IntakeApproval(IntakeRevision, ContractTerms):
    pass


class PublicIntake(BaseModel):
    policy: IntakePolicy
    room_number: str
    reason: str | None = None
    expires_at: UtcDatetime


class Intake(BaseModel):
    id: str
    room_id: str
    building_id: str
    email: EmailStr
    status: str
    revision: int
    expires_at: UtcDatetime
    room_number: str
    submission: IntakeSubmission | None = None
    consent_history: list[IntakeConsent] = Field(default_factory=list)
    reason: str | None = None
    contract_id: str | None = None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class IntakeInvitation(BaseModel):
    intake: Intake
    link: str
    email_sent: bool
