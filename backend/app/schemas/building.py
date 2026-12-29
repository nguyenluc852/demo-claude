from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.constants import BuildingTemplateId, Limits, VietQr
from app.core.messages import ErrorMessage

# Stripped before the length check, so a name of only spaces is too short.
BuildingName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=Limits.NAME_MIN, max_length=Limits.NAME_MAX
    ),
]


class BuildingCreate(BaseModel):
    name: BuildingName
    address: str | None = Field(default=None, max_length=Limits.TEXT_MAX)


class BuildingUpdate(BaseModel):
    name: BuildingName | None = None
    address: str | None = Field(default=None, max_length=Limits.TEXT_MAX)


class BuildingSchema(BaseModel):
    id: str
    name: str
    address: str | None = None
    created_at: datetime


SettingText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=Limits.TEXT_MAX)
]
ContactPhone = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=VietQr.PHONE_PATTERN)
]


class BuildingParty(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SettingText
    address: SettingText
    id_number: Annotated[
        str, StringConstraints(strip_whitespace=True, pattern=VietQr.ID_PATTERN)
    ] | None = None


class BuildingPayment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bank_name: SettingText
    bank_bin: Annotated[str, StringConstraints(strip_whitespace=True)]
    account_number: Annotated[
        str, StringConstraints(strip_whitespace=True, pattern=VietQr.ACCOUNT_PATTERN)
    ]
    account_holder: SettingText

    @field_validator("bank_bin")
    @classmethod
    def supported_bin(cls, value: str) -> str:
        if value not in VietQr.BANK_BINS:
            raise ValueError(ErrorMessage.BUILDING_BANK_BIN_INVALID)
        return value


class BuildingSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manager_id: str | None = None
    contact_phone: ContactPhone | None = None
    zalo_phone: ContactPhone | None = None
    contract_template_id: BuildingTemplateId = BuildingTemplateId.ROOM_RENTAL
    party_a: BuildingParty | None = None
    payment: BuildingPayment | None = None



class BuildingSettingsReplace(BuildingSettings):
    manager_id: str | None
    contact_phone: ContactPhone | None
    zalo_phone: ContactPhone | None
    contract_template_id: BuildingTemplateId
    party_a: BuildingParty | None
    payment: BuildingPayment | None


class ContractSettingsSnapshot(BuildingSettings):
    building_address: str | None = None
