from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.common.validators import matches_format, one_of
from app.core.constants import Business, Limits, NoticeStatus
from app.core.messages import ErrorMessage


class MoveOutInput(BaseModel):
    """What the tenant tells staff: the day they plan to leave, and optionally why.

    The day may be later than the contract's end date; it may not be in the past.
    """

    move_out_date: str
    reason: str | None = Field(default=None, max_length=Limits.TEXT_MAX)

    @field_validator("move_out_date")
    @classmethod
    def _valid_date(cls, value: str) -> str:
        if not matches_format(value, Business.DATE_FORMAT):
            raise ValueError(ErrorMessage.DATE_FORMAT_INVALID)
        # Local "today", the same clock the rest of the app reads dates from.
        if datetime.strptime(value, Business.DATE_FORMAT).date() < datetime.now().date():
            raise ValueError(ErrorMessage.MOVE_OUT_DATE_IN_PAST)
        return value


class MoveOutStatusUpdate(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def _valid_status(cls, value: str) -> str:
        return one_of(value, NoticeStatus.ALL)


class MoveOutNoticeSchema(BaseModel):
    id: str
    contract_id: str
    # Copied from the contract and room when the notice is written.
    room_number: str | None = None
    building_id: str | None = None
    tenant_name: str | None = None
    tenant_phone: str | None = None
    move_out_date: str
    reason: str | None = None
    status: str
    # Less than `Limits.SHORT_NOTICE_DAYS` between the notice and the move-out.
    short_notice: bool
    created_at: datetime
    updated_at: datetime
