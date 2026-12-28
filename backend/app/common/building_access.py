"""Staff permissions. Only None represents unrestricted building access."""

from typing import Any

from app.common.documents import canonical_id
from app.common.exceptions import ForbiddenError, NotFoundError
from app.core.constants import Field, UserRole
from app.core.messages import ErrorMessage
from app.schemas.user import UserSchema

BuildingIds = tuple[str, ...] | None


class BuildingAccess:
    def __init__(self, user: UserSchema) -> None:
        self.admin = user.role == UserRole.ADMIN
        self.grants = {canonical_id(g.building_id): g.access for g in user.building_access}

    def readable_ids(self, requested_id: str | None = None) -> BuildingIds:
        if requested_id is None:
            return None if self.admin else tuple(self.grants)
        key = canonical_id(requested_id)
        if not self.admin and key not in self.grants:
            raise ForbiddenError()
        return (key,)

    def require_read(self, building_id: str | None) -> None:
        if not self.admin and (not building_id or building_id not in self.grants):
            raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)

    def require_write(self, building_id: str | None) -> None:
        self.require_read(building_id)
        if not self.admin and self.grants.get(building_id or "") != "edit":
            raise ForbiddenError()

    def require_target(self, building_id: str) -> None:
        self.readable_ids(building_id)
        self.require_write(canonical_id(building_id))


def building_filter(ids: BuildingIds, requested: str | None = None) -> dict[str, Any]:
    if requested is not None:
        key = canonical_id(requested)
        ids = (key,) if ids is None or key in ids else ()
    return {} if ids is None else {Field.BUILDING_ID: {"$in": list(ids)}}


def identity(document: dict[str, Any]) -> dict[str, Any]:
    """Pin writes to the building observed when authorizing the record."""
    return {Field.ID: document[Field.ID], Field.BUILDING_ID: document.get(Field.BUILDING_ID)}
