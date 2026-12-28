from datetime import UTC, datetime
from typing import Self

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.common.validators import one_of
from app.core.constants import ContractStatus, Limits, PaymentCycle
from app.core.messages import ErrorMessage


def _none_if_blank(value: object) -> object:
    """A form sends an empty box as "": store it as absent, not as an empty string."""
    return None if isinstance(value, str) and not value.strip() else value


class ContractTenantFields(BaseModel):
    tenant_name: str = Field(min_length=Limits.NAME_MIN, max_length=Limits.NAME_MAX)
    tenant_id_card: str = Field(min_length=Limits.NAME_MIN, max_length=Limits.ID_CARD_MAX)
    tenant_phone: str = Field(min_length=Limits.NAME_MIN, max_length=Limits.PHONE_MAX)
    # Printed on the paper contract only. Optional: contracts signed before they
    # existed have none, and the printout leaves those blanks for hand writing.
    tenant_birth_date: datetime | None = None
    tenant_occupation: str | None = Field(default=None, max_length=Limits.NAME_MAX)
    tenant_address: str | None = Field(default=None, max_length=Limits.TEXT_MAX)
    tenant_id_card_date: datetime | None = None
    tenant_id_card_place: str | None = Field(default=None, max_length=Limits.NAME_MAX)

    @field_validator(
        "tenant_occupation", "tenant_address", "tenant_id_card_place", mode="before"
    )
    @classmethod
    def _blank_is_missing(cls, value: object) -> object:
        return _none_if_blank(value)


class ContractTerms(BaseModel):
    start_date: datetime
    end_date: datetime
    deposit: float = Field(ge=0, le=Limits.MONEY_MAX)
    payment_cycle: str = PaymentCycle.MONTHLY
    occupants: int = Field(default=1, ge=1)
    # Billed per vehicle on every invoice; 0 means the contract has none. Staff
    # only, like `occupants` — no tenant route accepts it.
    electric_vehicles: int = Field(default=0, ge=0, le=Limits.EV_MAX)
    # Bills the building's `laundry` fee on every invoice. Staff only; contracts
    # stored before the flag existed read as False.
    uses_laundry: bool = False
    note: str | None = Field(default=None, max_length=Limits.TEXT_MAX)

    @field_validator("payment_cycle")
    @classmethod
    def _valid_cycle(cls, value: str) -> str:
        return one_of(value, PaymentCycle.ALL)

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        start = self.start_date if self.start_date.tzinfo else self.start_date.replace(tzinfo=UTC)
        end = self.end_date if self.end_date.tzinfo else self.end_date.replace(tzinfo=UTC)
        if end <= start:
            raise ValueError(ErrorMessage.CONTRACT_END_BEFORE_START)
        return self


class ContractBase(ContractTenantFields, ContractTerms):
    room_id: str
    tenant_email: EmailStr


class ContractCreate(ContractBase):
    pass


class ContractUpdate(BaseModel):
    tenant_name: str | None = Field(
        default=None, min_length=Limits.NAME_MIN, max_length=Limits.NAME_MAX
    )
    tenant_id_card: str | None = Field(
        default=None, min_length=Limits.NAME_MIN, max_length=Limits.ID_CARD_MAX
    )
    tenant_phone: str | None = Field(
        default=None, min_length=Limits.NAME_MIN, max_length=Limits.PHONE_MAX
    )
    tenant_email: EmailStr | None = None
    tenant_birth_date: datetime | None = None
    tenant_occupation: str | None = Field(default=None, max_length=Limits.NAME_MAX)
    tenant_address: str | None = Field(default=None, max_length=Limits.TEXT_MAX)
    tenant_id_card_date: datetime | None = None
    tenant_id_card_place: str | None = Field(default=None, max_length=Limits.NAME_MAX)
    start_date: datetime | None = None
    end_date: datetime | None = None
    deposit: float | None = Field(default=None, ge=0, le=Limits.MONEY_MAX)
    payment_cycle: str | None = None
    occupants: int | None = Field(default=None, ge=1)
    electric_vehicles: int | None = Field(default=None, ge=0, le=Limits.EV_MAX)
    # None leaves it alone; False (unticking) is kept by `exclude_none`.
    uses_laundry: bool | None = None
    note: str | None = Field(default=None, max_length=Limits.TEXT_MAX)
    status: str | None = None

    @field_validator(
        "tenant_occupation", "tenant_address", "tenant_id_card_place", mode="before"
    )
    @classmethod
    def _blank_is_missing(cls, value: object) -> object:
        return _none_if_blank(value)

    @field_validator("payment_cycle")
    @classmethod
    def _valid_cycle(cls, value: str | None) -> str | None:
        return None if value is None else one_of(value, PaymentCycle.ALL)

    @field_validator("status")
    @classmethod
    def _valid_status(cls, value: str | None) -> str | None:
        return None if value is None else one_of(value, ContractStatus.ALL)


class ContractSchema(ContractBase):
    id: str
    # Copied from the room at signing; never taken from the request.
    building_id: str | None = None
    status: str
    email_verified: bool = False
    room_number: str | None = None
    created_at: datetime
