from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import AdminUser, CurrentUser, DbSession, PageParams, PathId, Search
from app.models import UserRole
from app.schemas.common import MAX_ID, Page, SortOrder, UserSort
from app.schemas.user import UserCreate, UserRead, UserUpdate, VetRead
from app.services import users

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/vets", response_model=Page[VetRead])
def list_vets(
    db: DbSession,
    actor: CurrentUser,
    page: PageParams,
    service_id: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None,
    pet_id: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None,
    include_blocked: bool = False,
):
    """Лікарі для запису; `service_id` + `pet_id` лишають лише тих, хто надає послугу й приймає вид тварини; `include_blocked` — для імен авторів у старих записах."""
    return users.list_vets(db, actor, service_id=service_id, pet_id=pet_id, include_blocked=include_blocked, limit=page.limit, offset=page.offset)


@router.get("", response_model=Page[UserRead])
def list_users(
    db: DbSession,
    actor: AdminUser,
    page: PageParams,
    role: UserRole | None = None,
    is_active: bool | None = None,
    search: Search = None,
    sort: UserSort | None = None,
    order: SortOrder = "asc",
):
    return users.list_users(
        db,
        role=role,
        is_active=is_active,
        search=search,
        limit=page.limit,
        offset=page.offset,
        sort=sort,
        order=order,
    )


@router.post("", response_model=UserRead, status_code=201)
def create_user(data: UserCreate, db: DbSession, actor: AdminUser):
    user = users.create_by_admin(db, data)
    db.commit()
    return user


@router.get("/{user_id}", response_model=UserRead)
def get_user(user_id: PathId, db: DbSession, actor: AdminUser):
    return users.get_user(db, user_id)


@router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: PathId, data: UserUpdate, db: DbSession, actor: AdminUser):
    user = users.update_user(db, actor, user_id, data)
    db.commit()
    return user
