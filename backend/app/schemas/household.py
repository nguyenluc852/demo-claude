from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.common.plates import is_valid_plate, normalize_plate
from app.core.constants import Limits
from app.core.messages import ErrorMessage


def _clean_plate(value: str) -> str:
    plate = normalize_plate(value)
    if not is_valid_plate(plate):
        raise ValueError(ErrorMessage.PLATE_INVALID)
    return plate


class ResidentInput(BaseModel):
    full_name: str = Field(min_length=Limits.NAME_MIN, max_length=Limits.NAME_MAX)
    id_card: str = Field(min_length=Limits.NAME_MIN, max_length=Limits.ID_CARD_MAX)
    phone: str | None = Field(default=None, max_length=Limits.PHONE_MAX)


class ResidentUpdate(BaseModel):
    full_name: str | None = Field(
        default=None, min_length=Limits.NAME_MIN, max_length=Limits.NAME_MAX
    )
    id_card: str | None = Field(
        default=None, min_length=Limits.NAME_MIN, max_length=Limits.ID_CARD_MAX
    )
    phone: str | None = Field(default=None, max_length=Limits.PHONE_MAX)


class ResidentSchema(ResidentInput):
    id: str
    contract_id: str
    created_at: datetime


class VehicleInput(BaseModel):
    plate: str
    # None means the contract holder.
    owner_resident_id: str | None = None

    @field_validator("plate")
    @classmethod
    def _valid_plate(cls, value: str) -> str:
        return _clean_plate(value)


class VehicleUpdate(BaseModel):
    plate: str | None = None
    owner_resident_id: str | None = None

    @field_validator("plate")
    @classmethod
    def _valid_plate(cls, value: str | None) -> str | None:
        return None if value is None else _clean_plate(value)


class VehicleSchema(VehicleInput):
    id: str
    contract_id: str
    created_at: datetime
