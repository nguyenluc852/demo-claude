from datetime import datetime

from pydantic import BaseModel, Field

from app.core.constants import Limits


class BuildingCreate(BaseModel):
    name: str = Field(min_length=Limits.NAME_MIN, max_length=Limits.NAME_MAX)
    address: str | None = Field(default=None, max_length=Limits.TEXT_MAX)


class BuildingUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=Limits.NAME_MIN, max_length=Limits.NAME_MAX)
    address: str | None = Field(default=None, max_length=Limits.TEXT_MAX)


class BuildingSchema(BaseModel):
    id: str
    name: str
    address: str | None = None
    created_at: datetime
