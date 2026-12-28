from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.common.validators import one_of
from app.core.constants import AuthScheme, Limits, UserRole


class UserBase(BaseModel):
    username: str = Field(min_length=Limits.USERNAME_MIN, max_length=Limits.USERNAME_MAX)
    email: EmailStr


class BuildingGrant(BaseModel):
    building_id: str = Field(pattern=r"^[a-fA-F0-9]{24}$")
    access: Literal["view", "edit"]


class UserSchema(UserBase):
    """Public shape of a user — never carries the password hash."""

    building_access: list[BuildingGrant] = Field(default_factory=list)
    id: str
    role: str
    auth_version: int = Field(default=AuthScheme.INITIAL_VERSION, exclude=True)
    email_verified: bool = False
    phone: str | None = None
    contract_id: str | None = None
    building_id: str | None = None
    created_at: datetime


class UserCreate(UserBase):
    password: str = Field(min_length=Limits.PASSWORD_MIN, max_length=Limits.PASSWORD_MAX)


class ManagerCreate(UserCreate):
    model_config = ConfigDict(extra="forbid")


class UserUpdate(BaseModel):
    building_access: list[BuildingGrant] | None = None
    role: str | None = None
    email_verified: bool | None = None

    @field_validator("building_access")
    @classmethod
    def _full_access_only(cls, grants: list[BuildingGrant] | None) -> list[BuildingGrant] | None:
        if grants and any(grant.access != "edit" for grant in grants):
            raise ValueError("Manager building assignment requires edit access")
        return grants

    @field_validator("role")
    @classmethod
    def _valid_role(cls, value: str | None) -> str | None:
        return None if value is None else one_of(value, UserRole.ALL)
