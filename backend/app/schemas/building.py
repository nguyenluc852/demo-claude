from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.core.constants import Limits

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
