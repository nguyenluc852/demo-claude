from fastapi import APIRouter, status

from app.common.deps import AccessDep, AdminDep, PaginationDep, StaffDep
from app.common.schemas import DataResponse, PageMeta, PageResponse
from app.core.constants import Route, Tag, UserRole
from app.schemas.user import ManagerCreate, UserSchema, UserUpdate
from app.services.user import user_service

router = APIRouter(tags=[Tag.USERS])


@router.post(
    Route.USERS, response_model=DataResponse[UserSchema], status_code=status.HTTP_201_CREATED
)
async def create_manager(payload: ManagerCreate, _: AdminDep) -> DataResponse[UserSchema]:
    return DataResponse(data=await user_service.create_staff(payload, role=UserRole.MANAGER))


@router.get(Route.USERS, response_model=PageResponse[UserSchema])
async def list_users(
    pagination: PaginationDep, access: AccessDep
) -> PageResponse[UserSchema]:
    users, total = await user_service.list(pagination.offset, pagination.size, access=access)
    return PageResponse(
        data=users,
        meta=PageMeta(page=pagination.page, size=pagination.size, total=total),
    )


@router.patch(Route.USER_DETAIL, response_model=DataResponse[UserSchema])
async def update_user(
    user_id: str, payload: UserUpdate, access: AccessDep
) -> DataResponse[UserSchema]:
    return DataResponse(data=await user_service.update(user_id, payload, access=access))


@router.delete(Route.USER_DETAIL, status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: str, actor: StaffDep, access: AccessDep) -> None:
    await user_service.delete(user_id, actor.id, access=access)
