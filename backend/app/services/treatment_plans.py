"""Плани лікування та призначення. Графік процедур — у treatment_schedule.py."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    MedicalRecord,
    Prescription,
    TreatmentPlan,
    TreatmentPlanStatus,
    TreatmentProcedure,
    User,
    UserRole,
)
from app.schemas.treatment import (
    PrescriptionCreate,
    PrescriptionUpdate,
    TreatmentPlanCreate,
    TreatmentPlanUpdate,
)
from app.services import medical_records, pets, reminders, treatment_schedule
from app.services.common import apply_changes, paginate
from app.services.errors import ConflictError, ForbiddenError, InvalidDataError, NotFoundError

SCHEDULE_FIELDS = {"name", "interval_hours", "duration_days", "first_dose_at", "dose_mg_per_kg"}


def get_plan(db: Session, actor: User, plan_id: int) -> TreatmentPlan:
    query = (
        select(TreatmentPlan)
        .where(TreatmentPlan.id == plan_id)
        .options(selectinload(TreatmentPlan.prescriptions))
    )
    plan = db.scalar(pets.limit_to_owner(query, TreatmentPlan, actor))
    if plan is None:
        raise NotFoundError("План лікування не знайдено")
    return plan


def list_plans(
    db: Session,
    actor: User,
    *,
    pet_id: int | None,
    vet_id: int | None,
    status: TreatmentPlanStatus | None,
    limit: int,
    offset: int,
):
    query = (
        select(TreatmentPlan)
        .options(selectinload(TreatmentPlan.prescriptions))
        .order_by(TreatmentPlan.start_date.desc(), TreatmentPlan.id.desc())
    )
    query = pets.limit_to_owner(query, TreatmentPlan, actor)
    if pet_id is not None:
        query = query.where(TreatmentPlan.pet_id == pet_id)
    if vet_id is not None:
        query = query.where(TreatmentPlan.vet_id == vet_id)
    if status is not None:
        query = query.where(TreatmentPlan.status == status)
    return paginate(db, query, limit, offset)


def _check_dates(start: date, end: date | None) -> None:
    if end is not None and end < start:
        raise InvalidDataError("Дата завершення раніша за дату початку")


def _own_plan(db: Session, actor: User, plan_id: int) -> TreatmentPlan:
    """План, який може змінювати актор: будь-який лікар, у якого тварина пацієнт. Адмін лише переглядає."""
    plan = get_plan(db, actor, plan_id)  # чужого пацієнта лікар не бачить: 404
    if actor.role != UserRole.VET:
        raise ForbiddenError("Адміністратор лише переглядає плани лікування")
    return plan


def create_plan(db: Session, actor: User, data: TreatmentPlanCreate) -> TreatmentPlan:
    record = medical_records.get_record(db, actor, data.medical_record_id)  # чужого пацієнта: 404
    if record.vet_id != actor.id:
        raise ForbiddenError("План можна створити лише з власного медичного запису")
    _check_dates(data.start_date, data.end_date)
    plan = TreatmentPlan(
        **data.model_dump(exclude={"prescriptions"}),
        pet_id=record.pet_id,
        vet_id=actor.id,
        prescriptions=[Prescription(**item.model_dump()) for item in data.prescriptions],
    )
    db.add(plan)
    db.flush()
    for prescription in plan.prescriptions:
        treatment_schedule.generate(db, plan, prescription)
    return plan


def update_plan(
    db: Session, actor: User, plan_id: int, data: TreatmentPlanUpdate
) -> TreatmentPlan:
    plan = _own_plan(db, actor, plan_id)
    end_date = data.end_date if "end_date" in data.model_fields_set else plan.end_date
    _check_dates(data.start_date or plan.start_date, end_date)
    apply_changes(plan, data)
    db.flush()
    # завершений чи скасований план більше не нагадує
    reminders.sync_plan(db, plan)
    return plan


def delete_plan(db: Session, actor: User, plan_id: int) -> None:
    plan = _own_plan(db, actor, plan_id)
    if treatment_schedule.has_history(db, TreatmentProcedure.plan_id == plan.id):
        raise ConflictError("У плані є виконані або пропущені процедури, видалення неможливе")
    db.delete(plan)
    db.flush()


def _get_prescription(plan: TreatmentPlan, prescription_id: int) -> Prescription:
    for prescription in plan.prescriptions:
        if prescription.id == prescription_id:
            return prescription
    raise NotFoundError("Призначення не знайдено")


def add_prescription(
    db: Session, actor: User, plan_id: int, data: PrescriptionCreate
) -> Prescription:
    plan = _own_plan(db, actor, plan_id)
    prescription = Prescription(**data.model_dump())
    plan.prescriptions.append(prescription)
    db.flush()
    treatment_schedule.generate(db, plan, prescription)
    return prescription


def update_prescription(
    db: Session, actor: User, plan_id: int, prescription_id: int, data: PrescriptionUpdate
) -> Prescription:
    plan = _own_plan(db, actor, plan_id)
    prescription = _get_prescription(plan, prescription_id)
    moves = data.place is not None and data.place != prescription.place
    if moves and not treatment_schedule.has_unmarked_future(db, prescription):
        raise InvalidDataError(
            "Місце виконання змінити не можна: невідмічених майбутніх процедур немає"
        )
    apply_changes(prescription, data)
    db.flush()
    if data.model_fields_set & SCHEDULE_FIELDS:
        treatment_schedule.regenerate(db, plan, prescription)
    if moves:
        treatment_schedule.move_unmarked(db, prescription)
    return prescription


def delete_prescription(db: Session, actor: User, plan_id: int, prescription_id: int) -> None:
    plan = _own_plan(db, actor, plan_id)
    prescription = _get_prescription(plan, prescription_id)
    if treatment_schedule.has_history(db, TreatmentProcedure.prescription_id == prescription.id):
        raise ConflictError("Є виконані або пропущені процедури, видалення неможливе")
    plan.prescriptions.remove(prescription)
    db.flush()
