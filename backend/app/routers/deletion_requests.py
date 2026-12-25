from fastapi import APIRouter

from app.core.deps import AdminUser, DbSession, PageParams, PathId
from app.schemas.account import AnonymizeConfirm, DeletionRequestRead
from app.schemas.common import Page
from app.schemas.user import UserRead
from app.services import accounts

router = APIRouter(prefix="/deletion-requests", tags=["deletion requests"])


@router.get("", response_model=Page[DeletionRequestRead])
def list_requests(db: DbSession, actor: AdminUser, page: PageParams):
    """Невиконані запити власників на видалення даних."""
    return accounts.list_requests(db, page.limit, page.offset)


@router.post("/{request_id}/anonymize", response_model=UserRead)
def anonymize(request_id: PathId, data: AnonymizeConfirm, db: DbSession, actor: AdminUser):
    """Незворотно стирає особисті дані власника; історія лікування лишається."""
    user = accounts.anonymize(db, actor, request_id, data.email)
    db.commit()
    return user
