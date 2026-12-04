from datetime import datetime
from typing import Self

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.common.validators import one_of
from app.core.constants import Business, LeadStatus, Limits
from app.core.messages import ErrorMessage


def _matches_format(value: str, pattern: str) -> bool:
    """True only for the exact zero-padded form, so "8:30" or "2026-1-5" fail.

    A bare strptime accepts single-digit fields; the round trip does not, and the
    zero padding is what lets visit times compare correctly as strings.
    """
    try:
        return datetime.strptime(value, pattern).strftime(pattern) == value
    except ValueError:
        return False


class LeadCreate(BaseModel):
    name: str = Field(min_length=Limits.NAME_MIN, max_length=Limits.NAME_MAX)
    phone: str = Field(min_length=Limits.NAME_MIN, max_length=Limits.PHONE_MAX)
    email: EmailStr | None = None
    message: str | None = Field(default=None, max_length=Limits.TEXT_MAX)
    room_id: str | None = None
    # A requested viewing slot, not a booking: staff still call back to confirm.
    visit_date: str | None = None
    visit_time: str | None = None

    @field_validator("visit_date")
    @classmethod
    def _valid_visit_date(cls, value: str | None) -> str | None:
        if value is not None and not _matches_format(value, Business.VISIT_DATE_FORMAT):
            raise ValueError(ErrorMessage.LEAD_VISIT_INVALID)
        return value

    @field_validator("visit_time")
    @classmethod
    def _valid_visit_time(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if not _matches_format(value, Business.VISIT_TIME_FORMAT) or not (
            Limits.VISIT_TIME_MIN <= value <= Limits.VISIT_TIME_MAX
        ):
            raise ValueError(ErrorMessage.LEAD_VISIT_INVALID)
        return value

    @model_validator(mode="after")
    def _time_needs_a_date(self) -> Self:
        if self.visit_time is not None and self.visit_date is None:
            raise ValueError(ErrorMessage.LEAD_VISIT_INVALID)
        return self


class LeadUpdate(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def _valid_status(cls, value: str) -> str:
        return one_of(value, LeadStatus.ALL)


class LeadSchema(BaseModel):
    id: str
    name: str
    phone: str
    email: str | None
    message: str | None
    room_id: str | None
    room_number: str | None = None
    # Defaults keep leads stored before the visit slot existed readable.
    visit_date: str | None = None
    visit_time: str | None = None
    status: str
    created_at: datetime
