from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import CurrentUser, DbSession, PageParams, PathId, Search, require_roles
from app.models import UserRole
from app.schemas.patient import Attention, AttentionItems, PatientPage
from app.services import patients

router = APIRouter(
    prefix="/patients",
    tags=["patients"],
    dependencies=[Depends(require_roles(UserRole.VET))],
)


@router.get("", response_model=PatientPage)
def list_patients(
    db: DbSession,
    actor: CurrentUser,
    page: PageParams,
    search: Search = None,
    only: Annotated[patients.PatientFilter | None, Query(alias="filter")] = None,
    status: patients.PatientStatus | None = None,
):
    return patients.list_patients(
        db, actor, search=search, only=only, status=status, limit=page.limit, offset=page.offset
    )


@router.get("/attention", response_model=Attention)
def attention(db: DbSession, actor: CurrentUser):
    """Лічильники для лікаря."""
    return patients.attention(db, actor)


@router.get("/attention/items", response_model=AttentionItems)
def attention_items(db: DbSession, actor: CurrentUser):
    """Список справ, що стоять за лічильниками: куди йти й що робити."""
    return patients.attention_items(db, actor)


@router.post("/attention/cancelled/{appointment_id}/ack", status_code=204)
def acknowledge_cancelled(appointment_id: PathId, db: DbSession, actor: CurrentUser) -> None:
    """Лікар побачив, що прийом скасовано через деактивацію акаунта власника."""
    patients.acknowledge_cancelled(db, actor, appointment_id)
    db.commit()
