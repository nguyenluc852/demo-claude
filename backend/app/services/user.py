"""User accounts: staff registration, tenant provisioning, and administration."""

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.common.building_access import BuildingAccess
from app.common.documents import canonical_id, serialize, to_object_id
from app.common.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.common.security import generate_verification_token, hash_password
from app.core.constants import Collection, Field, UserRole
from app.core.messages import ErrorMessage
from app.db.mongo import get_collection
from app.schemas.user import UserCreate, UserSchema, UserUpdate


class UserService:
    @property
    def _collection(self) -> Any:
        return get_collection(Collection.USERS)

    async def get_by_email(self, email: str) -> dict[str, Any] | None:
        document: dict[str, Any] | None = await self._collection.find_one(
            {Field.EMAIL: email.lower()}
        )
        return document

    async def get(self, user_id: str) -> UserSchema:
        document = await self._collection.find_one(
            {Field.ID: to_object_id(user_id, ErrorMessage.USER_NOT_FOUND)}
        )
        if document is None:
            raise NotFoundError(ErrorMessage.USER_NOT_FOUND)
        return UserSchema.model_validate(serialize(document))

    async def list(self, offset: int, limit: int) -> tuple[list[UserSchema], int]:
        total: int = await self._collection.count_documents({})
        cursor = self._collection.find({}).sort(Field.CREATED_AT, -1).skip(offset).limit(limit)
        return [UserSchema.model_validate(serialize(doc)) async for doc in cursor], total

    async def _assert_unique(self, email: str, username: str) -> None:
        if await self._collection.find_one({Field.EMAIL: email.lower()}):
            raise ConflictError(ErrorMessage.EMAIL_TAKEN)
        if await self._collection.find_one({Field.USERNAME: username}):
            raise ConflictError(ErrorMessage.USERNAME_TAKEN)

    async def create_staff(self, payload: UserCreate, role: str) -> UserSchema:
        """Staff accounts skip email verification."""
        await self._assert_unique(payload.email, payload.username)
        document: dict[str, Any] = {
            Field.USERNAME: payload.username,
            Field.EMAIL: payload.email.lower(),
            Field.PASSWORD_HASH: hash_password(payload.password),
            Field.ROLE: role,
            Field.BUILDING_ACCESS: [],
            "email_verified": True,
            "phone": None,
            Field.CONTRACT_ID: None,
            Field.CREATED_AT: datetime.now(UTC),
        }
        try:
            result = await self._collection.insert_one(document)
        except DuplicateKeyError as exc:
            await self._assert_unique(payload.email, payload.username)
            raise ConflictError(ErrorMessage.RECORD_CHANGED) from exc
        document[Field.ID] = result.inserted_id
        return UserSchema.model_validate(serialize(document))

    async def tenant_candidate(
        self, email: str, access: BuildingAccess | None
    ) -> dict[str, Any] | None:
        existing = await self.get_by_email(email)
        if existing is None:
            return None
        if existing.get(Field.ROLE) != UserRole.TENANT:
            raise ConflictError(ErrorMessage.EMAIL_TAKEN)
        previous = existing.get(Field.CONTRACT_ID)
        if previous and access and not access.admin:
            old = await get_collection(Collection.CONTRACTS).find_one(
                {Field.ID: to_object_id(previous, ErrorMessage.CONTRACT_NOT_FOUND)}
            )
            if not old or access.grants.get(old.get(Field.BUILDING_ID, "")) != "edit":
                raise ForbiddenError()
        return existing

    async def provision_tenant(
        self,
        email: str,
        phone: str,
        contract_id: ObjectId,
        *,
        existing: dict[str, Any] | None,
        access: BuildingAccess | None,
        building_id: str | None,
        reset: bool = False,
    ) -> str | None:
        """Bind only the tenant observed before signing. Never adopt a concurrent insert."""
        if access:
            access.require_write(building_id)
            target = await get_collection(Collection.CONTRACTS).find_one(
                {
                    Field.ID: contract_id,
                    Field.BUILDING_ID: building_id,
                    "tenant_email": email.lower(),
                },
                {Field.ID: 1},
            )
            if target is None:
                raise ConflictError(ErrorMessage.RECORD_CHANGED)
        candidate = await self.tenant_candidate(email, access)
        if candidate != existing:
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        normalized = email.lower()
        token = generate_verification_token()
        update: dict[str, Any] = {Field.CONTRACT_ID: str(contract_id), "phone": phone}
        verify = reset or not existing or not existing.get("email_verified")
        if verify:
            update.update({"email_verified": False, Field.VERIFICATION_TOKEN: token})
        if existing is not None:
            guard = {
                Field.ID: existing[Field.ID],
                Field.EMAIL: normalized,
                Field.ROLE: UserRole.TENANT,
                Field.CONTRACT_ID: existing.get(Field.CONTRACT_ID),
            }
            result = await self._collection.update_one(guard, {"$set": update})
            if not result.matched_count:
                raise ConflictError(ErrorMessage.RECORD_CHANGED)
            return token if verify else None
        try:
            await self._collection.insert_one(
                {
                    **update,
                    Field.USERNAME: await self._unique_username(normalized),
                    Field.EMAIL: normalized,
                    Field.PASSWORD_HASH: hash_password(phone),
                    Field.ROLE: UserRole.TENANT,
                    Field.CREATED_AT: datetime.now(UTC),
                }
            )
        except DuplicateKeyError as exc:
            raise ConflictError(ErrorMessage.RECORD_CHANGED) from exc
        return token

    async def detach_tenant(self, email: str, contract_id: str) -> None:
        await self._collection.update_one(
            {
                Field.EMAIL: email.lower(),
                Field.ROLE: UserRole.TENANT,
                Field.CONTRACT_ID: contract_id,
            },
            {"$set": {Field.CONTRACT_ID: None}},
        )

    async def _unique_username(self, email: str) -> str:
        """Usernames are unique-indexed, so fall back to a suffix on collision."""
        candidate = email
        suffix = 1
        while await self._collection.find_one({Field.USERNAME: candidate}):
            candidate = f"{email}-{suffix}"
            suffix += 1
        return candidate

    async def update(self, user_id: str, payload: UserUpdate) -> UserSchema:
        changes = payload.model_dump(exclude_none=True)
        if not changes:
            return await self.get(user_id)
        object_id = to_object_id(user_id, ErrorMessage.USER_NOT_FOUND)
        current = await self.get(user_id)
        role = payload.role or current.role
        if role != UserRole.MANAGER:
            if payload.building_access:
                raise ValidationError()
            changes[Field.BUILDING_ACCESS] = []
        elif payload.building_access is not None:
            ids: set[str] = set()
            for grant in changes[Field.BUILDING_ACCESS]:
                key = canonical_id(grant[Field.BUILDING_ID])
                if key in ids:
                    raise ValidationError()
                ids.add(key)
                grant[Field.BUILDING_ID] = key
            query = {Field.ID: {"$in": [ObjectId(key) for key in ids]}}
            if await get_collection(Collection.BUILDINGS).count_documents(query) != len(ids):
                raise NotFoundError(ErrorMessage.BUILDING_NOT_FOUND)
        result = await self._collection.update_one(
            {Field.ID: object_id, Field.ROLE: current.role}, {"$set": changes}
        )
        if result.matched_count == 0:
            raise ConflictError(ErrorMessage.RECORD_CHANGED)
        return await self.get(user_id)

    async def delete(self, user_id: str, actor_id: str) -> None:
        if user_id == actor_id:
            raise BadRequestError(ErrorMessage.CANNOT_DELETE_SELF)
        result = await self._collection.delete_one(
            {Field.ID: to_object_id(user_id, ErrorMessage.USER_NOT_FOUND)}
        )
        if result.deleted_count == 0:
            raise NotFoundError(ErrorMessage.USER_NOT_FOUND)


user_service = UserService()
