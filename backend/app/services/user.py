"""User accounts: staff registration, tenant provisioning, and administration."""

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.common.building_access import BuildingAccess, building_filter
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

    async def list(
        self, offset: int, limit: int, *, access: BuildingAccess
    ) -> tuple[list[UserSchema], int]:
        if not access.admin:
            allowed = access.readable_ids()
            if not allowed:
                return [], 0
            cursor = self._collection.aggregate([
                {"$match": {Field.ROLE: UserRole.TENANT, Field.CONTRACT_ID: {"$type": "string"}}},
                {"$set": {"contract_key": {"$convert": {
                    "input": f"${Field.CONTRACT_ID}", "to": "objectId", "onError": None,
                }}}},
                {"$lookup": {
                    "from": Collection.CONTRACTS, "localField": "contract_key",
                    "foreignField": Field.ID, "as": "contract",
                }},
                {"$unwind": "$contract"},
                {"$set": {Field.BUILDING_ID: f"$contract.{Field.BUILDING_ID}"}},
                {"$match": {
                    **building_filter(allowed),
                    "$expr": {"$eq": [f"${Field.EMAIL}", "$contract.tenant_email"]},
                }},
                {"$facet": {
                    "count": [{"$count": "total"}],
                    "users": [
                        {"$sort": {Field.CREATED_AT: -1, Field.ID: -1}},
                        {"$skip": offset},
                        {"$limit": limit},
                        {"$project": {"contract": 0, "contract_key": 0, Field.PASSWORD_HASH: 0}},
                    ],
                }},
            ])
            page = (await cursor.to_list(length=1))[0]
            return (
                [UserSchema.model_validate(serialize(doc)) for doc in page["users"]],
                page["count"][0]["total"] if page["count"] else 0,
            )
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

    async def _tenant_write_guard(
        self, user_id: str, access: BuildingAccess
    ) -> tuple[dict[str, Any], str]:
        document = await self._collection.find_one({
            Field.ID: to_object_id(user_id, ErrorMessage.USER_NOT_FOUND),
            Field.ROLE: UserRole.TENANT,
        })
        contract_id = document.get(Field.CONTRACT_ID) if document else None
        if not document or not isinstance(contract_id, str) or not ObjectId.is_valid(contract_id):
            raise NotFoundError(ErrorMessage.USER_NOT_FOUND)
        contract = await get_collection(Collection.CONTRACTS).find_one({
            Field.ID: ObjectId(contract_id),
            "tenant_email": document[Field.EMAIL],
        })
        building_id = contract.get(Field.BUILDING_ID) if contract else None
        if not isinstance(building_id, str) or building_id not in access.grants:
            raise NotFoundError(ErrorMessage.USER_NOT_FOUND)
        access.require_write(building_id)
        return {
            Field.ID: document[Field.ID],
            Field.ROLE: UserRole.TENANT,
            Field.CONTRACT_ID: contract_id,
            Field.EMAIL: document[Field.EMAIL],
        }, building_id

    async def update(
        self, user_id: str, payload: UserUpdate, *, access: BuildingAccess
    ) -> UserSchema:
        if not access.admin:
            if payload.model_fields_set != {"email_verified"} or payload.email_verified is None:
                raise ForbiddenError()
            guard, building_id = await self._tenant_write_guard(user_id, access)
            updated = await self._collection.find_one_and_update(
                guard, {"$set": {"email_verified": payload.email_verified}}, return_document=True,
            )
            if updated is None:
                raise ConflictError(ErrorMessage.RECORD_CHANGED)
            updated[Field.BUILDING_ID] = building_id
            return UserSchema.model_validate(serialize(updated))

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
        elif payload.building_access:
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

    async def delete(self, user_id: str, actor_id: str, *, access: BuildingAccess) -> None:
        if user_id == actor_id:
            raise BadRequestError(ErrorMessage.CANNOT_DELETE_SELF)
        guard = {Field.ID: to_object_id(user_id, ErrorMessage.USER_NOT_FOUND)}
        if not access.admin:
            guard, _ = await self._tenant_write_guard(user_id, access)
        result = await self._collection.delete_one(guard)
        if result.deleted_count == 0:
            raise NotFoundError(ErrorMessage.USER_NOT_FOUND)


user_service = UserService()
