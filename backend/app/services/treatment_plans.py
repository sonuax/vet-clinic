"""Плани лікування та призначення. Генерацію процедур ще не реалізовано."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    MedicalRecord,
    Prescription,
    TreatmentPlan,
    TreatmentPlanStatus,
    User,
    UserRole,
)
from app.schemas.treatment import (
    PrescriptionCreate,
    PrescriptionUpdate,
    TreatmentPlanCreate,
    TreatmentPlanUpdate,
)
from app.services import pets
from app.services.common import apply_changes, paginate
from app.services.errors import ForbiddenError, InvalidDataError, NotFoundError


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
    plan = get_plan(db, actor, plan_id)
    if plan.vet_id != actor.id:
        raise ForbiddenError("Змінити план може лише лікар, який його створив")
    return plan


def create_plan(db: Session, actor: User, data: TreatmentPlanCreate) -> TreatmentPlan:
    pets.get_pet(db, actor, data.pet_id)
    if data.medical_record_id is not None:
        record = db.get(MedicalRecord, data.medical_record_id)
        if record is None or record.pet_id != data.pet_id:
            raise InvalidDataError("Медичний запис не належить цій тварині")
    _check_dates(data.start_date, data.end_date)
    plan = TreatmentPlan(
        **data.model_dump(exclude={"prescriptions"}),
        vet_id=actor.id,
        prescriptions=[Prescription(**item.model_dump()) for item in data.prescriptions],
    )
    db.add(plan)
    db.flush()
    return plan


def update_plan(
    db: Session, actor: User, plan_id: int, data: TreatmentPlanUpdate
) -> TreatmentPlan:
    plan = _own_plan(db, actor, plan_id)
    end_date = data.end_date if "end_date" in data.model_fields_set else plan.end_date
    _check_dates(data.start_date or plan.start_date, end_date)
    apply_changes(plan, data)
    db.flush()
    return plan


def delete_plan(db: Session, actor: User, plan_id: int) -> None:
    plan = get_plan(db, actor, plan_id)
    if actor.role != UserRole.ADMIN and plan.vet_id != actor.id:
        raise ForbiddenError("Видалити план може лише його автор або адміністратор")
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
    return prescription


def update_prescription(
    db: Session, actor: User, plan_id: int, prescription_id: int, data: PrescriptionUpdate
) -> Prescription:
    prescription = _get_prescription(_own_plan(db, actor, plan_id), prescription_id)
    apply_changes(prescription, data)
    db.flush()
    return prescription


def delete_prescription(db: Session, actor: User, plan_id: int, prescription_id: int) -> None:
    plan = _own_plan(db, actor, plan_id)
    plan.prescriptions.remove(_get_prescription(plan, prescription_id))
    db.flush()
