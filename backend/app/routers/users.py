from fastapi import APIRouter, Depends

from app.core.deps import DbSession, require_roles
from app.models import User, UserRole
from app.schemas.user import UserRead
from app.services import users

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserRead], dependencies=[Depends(require_roles(UserRole.ADMIN))])
def list_users(db: DbSession) -> list[User]:
    return users.list_users(db)
