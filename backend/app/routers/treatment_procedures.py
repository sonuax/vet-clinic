from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import ClinicalUser, DbSession, OwnerUser, PageParams, PathId, QueryId
from app.models import TreatmentPlanStatus
from app.schemas.common import Page
from app.schemas.procedure import ProcedureMark, ProcedureRead, UnmarkedAlert
from app.services import reminders, treatment_schedule, unmarked_alerts

router = APIRouter(prefix="/treatment-procedures", tags=["treatment-procedures"])

# межі років не дають переповнити дату під час переведення в інший пояс
Day = Annotated[date | None, Query(alias="date", ge=date(2000, 1, 1), le=date(2100, 1, 1))]


@router.get("", response_model=Page[ProcedureRead])
def list_procedures(
    db: DbSession,
    actor: ClinicalUser,
    page: PageParams,
    day: Day = None,
    pet_id: QueryId = None,
    plan_id: QueryId = None,
    plan_status: Annotated[list[TreatmentPlanStatus] | None, Query()] = None,
):
    return treatment_schedule.list_procedures(
        db,
        actor,
        day=day,
        pet_id=pet_id,
        plan_id=plan_id,
        plan_status=plan_status,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/unmarked-alerts", response_model=list[UnmarkedAlert])
def list_unmarked_alerts(db: DbSession, actor: OwnerUser):
    """Власник: призначення, де невідмічених доз поспіль стільки, скільки задав лікар (банер на головній)."""
    return unmarked_alerts.owner_alerts(db, actor)


@router.patch("/{procedure_id}", response_model=ProcedureRead)
def mark_procedure(
    procedure_id: PathId, data: ProcedureMark, db: DbSession, actor: ClinicalUser
):
    procedure = treatment_schedule.mark(db, actor, procedure_id, data.status, data.completed_at)
    db.commit()
    # остання відмітка завершує план: власник отримує звістку одразу
    reminders.send_notices(db, plan_id=procedure.plan_id)
    return procedure
