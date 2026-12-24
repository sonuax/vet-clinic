from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.deps import AdminUser, DbSession, PageParams, PathId, require_roles
from app.models import User, UserRole
from app.schemas.closure import AbsenceCreate, AbsenceRead, AffectedAppointment, ClosureCreate, ClosureRead
from app.schemas.common import Page
from app.services import closures

router = APIRouter(prefix="/clinic", tags=["clinic schedule"])

StaffUser = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.VET))]


@router.get("/closures", response_model=Page[ClosureRead])
def list_closures(db: DbSession, actor: StaffUser, page: PageParams):
    return closures.list_closures(db, page.limit, page.offset)


@router.post("/closures", response_model=ClosureRead, status_code=201)
def create_closure(data: ClosureCreate, db: DbSession, actor: AdminUser):
    closure = closures.create_closure(db, data)
    db.commit()
    return closure


@router.delete("/closures/{closure_id}", status_code=204)
def delete_closure(closure_id: PathId, db: DbSession, actor: AdminUser) -> None:
    closures.delete_closure(db, closure_id)
    db.commit()


@router.get("/absences", response_model=Page[AbsenceRead])
def list_absences(db: DbSession, actor: StaffUser, page: PageParams):
    return closures.list_absences(db, actor, page.limit, page.offset)


@router.post("/absences", response_model=AbsenceRead, status_code=201)
def create_absence(data: AbsenceCreate, db: DbSession, actor: StaffUser):
    absence = closures.create_absence(db, actor, data)
    db.commit()
    return absence


@router.delete("/absences/{absence_id}", status_code=204)
def delete_absence(absence_id: PathId, db: DbSession, actor: StaffUser) -> None:
    closures.delete_absence(db, actor, absence_id)
    db.commit()


@router.get("/affected", response_model=Page[AffectedAppointment])
def list_affected(db: DbSession, actor: StaffUser, page: PageParams):
    """Прийоми, які треба передати іншому лікарю або скасувати."""
    return closures.list_affected(db, actor, page.limit, page.offset)
