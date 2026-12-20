from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import DbSession, PageParams, Search, require_roles
from app.models import UserRole
from app.schemas.patient import PatientPage
from app.services import patients

router = APIRouter(
    prefix="/patients",
    tags=["patients"],
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.VET))],
)


@router.get("", response_model=PatientPage)
def list_patients(
    db: DbSession,
    page: PageParams,
    search: Search = None,
    only: Annotated[patients.PatientFilter | None, Query(alias="filter")] = None,
):
    return patients.list_patients(
        db, search=search, only=only, limit=page.limit, offset=page.offset
    )
