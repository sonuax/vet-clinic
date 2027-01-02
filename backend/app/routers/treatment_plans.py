from fastapi import APIRouter

from app.core.deps import (
    ClinicalUser,
    DbSession,
    PageParams,
    PathId,
    QueryId,
    VetUser,
)
from app.models import TreatmentPlanStatus
from app.schemas.common import Page
from app.schemas.procedure import PreviewRequest, PreviewResponse
from app.schemas.treatment import (
    PrescriptionAdd,
    PrescriptionRead,
    PrescriptionUpdate,
    TreatmentPlanCreate,
    TreatmentPlanRead,
    TreatmentPlanUpdate,
)
from app.services import reminders, treatment_plans, treatment_schedule

router = APIRouter(prefix="/treatment-plans", tags=["treatment-plans"])

@router.get("", response_model=Page[TreatmentPlanRead])
def list_plans(
    db: DbSession,
    actor: ClinicalUser,
    page: PageParams,
    pet_id: QueryId = None,
    vet_id: QueryId = None,
    status: TreatmentPlanStatus | None = None,
):
    return treatment_plans.list_plans(
        db,
        actor,
        pet_id=pet_id,
        vet_id=vet_id,
        status=status,
        limit=page.limit,
        offset=page.offset,
    )


@router.post("", response_model=TreatmentPlanRead, status_code=201)
def create_plan(data: TreatmentPlanCreate, db: DbSession, actor: VetUser):
    plan = treatment_plans.create_plan(db, actor, data)
    db.commit()
    # звістка «госпіталізовано», якщо є призначення «у стаціонарі»
    reminders.send_notices(db, plan_id=plan.id)
    return plan


@router.post("/preview", response_model=PreviewResponse)
def preview_schedule(data: PreviewRequest, db: DbSession, actor: VetUser):
    """Графік без збереження."""
    return treatment_schedule.preview(db, actor, data.pet_id, data.prescriptions, data.hospital)


@router.get("/{plan_id}", response_model=TreatmentPlanRead)
def get_plan(plan_id: PathId, db: DbSession, actor: ClinicalUser):
    return treatment_plans.get_plan(db, actor, plan_id)


@router.patch("/{plan_id}", response_model=TreatmentPlanRead)
def update_plan(plan_id: PathId, data: TreatmentPlanUpdate, db: DbSession, actor: VetUser):
    plan = treatment_plans.update_plan(db, actor, plan_id, data)
    db.commit()
    reminders.send_notices(db, plan_id=plan.id)
    return plan


@router.delete("/{plan_id}", status_code=204)
def delete_plan(plan_id: PathId, db: DbSession, actor: VetUser) -> None:
    treatment_plans.delete_plan(db, actor, plan_id)
    db.commit()


@router.post("/{plan_id}/prescriptions", response_model=PrescriptionRead, status_code=201)
def add_prescription(plan_id: PathId, data: PrescriptionAdd, db: DbSession, actor: VetUser):
    prescription = treatment_plans.add_prescription(db, actor, plan_id, data)
    db.commit()
    reminders.send_notices(db, plan_id=plan_id)
    return prescription


@router.patch("/{plan_id}/prescriptions/{prescription_id}", response_model=PrescriptionRead)
def update_prescription(
    plan_id: PathId,
    prescription_id: PathId,
    data: PrescriptionUpdate,
    db: DbSession,
    actor: VetUser,
):
    prescription = treatment_plans.update_prescription(db, actor, plan_id, prescription_id, data)
    db.commit()
    reminders.send_notices(db, plan_id=plan_id)
    return prescription


@router.delete("/{plan_id}/prescriptions/{prescription_id}", status_code=204)
def delete_prescription(
    plan_id: PathId, prescription_id: PathId, db: DbSession, actor: VetUser
) -> None:
    treatment_plans.delete_prescription(db, actor, plan_id, prescription_id)
    db.commit()
    reminders.send_notices(db, plan_id=plan_id)
