"""Залежності FastAPI: поточний користувач і перевірка ролей."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User, UserRole
from app.schemas.common import MAX_ID

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], db: DbSession) -> User:
    claims = decode_access_token(token)
    user = db.get(User, claims[0]) if claims is not None else None
    if user is None or not user.is_active or user.token_version != claims[1]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недійсний або прострочений токен",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: UserRole) -> Callable[[User], User]:
    """Dependency, що пропускає лише користувачів із вказаними ролями."""

    def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостатньо прав")
        return user

    return checker


class Pagination:
    def __init__(
        self,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=MAX_ID)] = 0,
    ):
        self.limit = limit
        self.offset = offset


PageParams = Annotated[Pagination, Depends()]
PathId = Annotated[int, Path(ge=1, le=MAX_ID)]
QueryId = Annotated[int | None, Query(ge=1, le=MAX_ID)]
Search = Annotated[str | None, Query(max_length=100, pattern=r"^[^\x00]*$")]

AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]
# медкартки, записи, плани лікування: адміністратор доступу не має
ClinicalUser = Annotated[User, Depends(require_roles(UserRole.VET, UserRole.OWNER))]
VetUser = Annotated[User, Depends(require_roles(UserRole.VET))]
# довідник препаратів, шаблони: лікар і адміністратор; власник — ні
StaffUser = Annotated[User, Depends(require_roles(UserRole.VET, UserRole.ADMIN))]
OwnerUser = Annotated[User, Depends(require_roles(UserRole.OWNER))]
