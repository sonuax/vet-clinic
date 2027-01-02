"""Плани лікування та призначення. Графік процедур — у treatment_schedule.py."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    MedicalRecord,
    Pet,
    Prescription,
    PrescriptionKind,
    TreatmentPlace,
    TreatmentPlan,
    TreatmentPlanStatus,
    TreatmentProcedure,
    User,
    UserRole,
)
from app.schemas.treatment import (
    PrescriptionAdd,
    PrescriptionCreate,
    PrescriptionUpdate,
    TreatmentPlanCreate,
    TreatmentPlanUpdate,
)
from app.services import drugs, hospital, medical_records, pets, reminders, treatment_schedule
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


def _open_plan(db: Session, actor: User, plan_id: int) -> TreatmentPlan:
    """План, призначення якого можна змінювати: скасований лишається лише в історії."""
    plan = _own_plan(db, actor, plan_id)
    if plan.status == TreatmentPlanStatus.CANCELLED:
        raise ConflictError("План скасовано, змінити його вже не можна")
    if plan.close_reason is not None:
        raise ConflictError("План завершено достроково, змінити його вже не можна")
    return plan


# склад цих призначень лікар звіряє з алергіями тварини
DRUG_KINDS = frozenset({PrescriptionKind.MEDICATION, PrescriptionKind.VACCINATION})
CHECKED = {"composition_checked"}


def _check_composition(pet: Pet, kinds, checked: bool) -> None:
    """Тварина з алергіями й препарат чи вакцина в призначеннях: потрібне підтвердження перевірки складу."""
    if pet.allergies and not checked and any(kind in DRUG_KINDS for kind in kinds):
        raise InvalidDataError(
            f"У тварини алергії: {', '.join(pet.allergies)}. "
            "Підтвердьте, що перевірили склад призначених препаратів"
        )


def _check_new(prescription: PrescriptionCreate) -> None:
    treatment_schedule.check_first_dose(prescription.first_dose_at)
    treatment_schedule.check_prescription(prescription)


def create_plan(db: Session, actor: User, data: TreatmentPlanCreate) -> TreatmentPlan:
    record = medical_records.get_record(db, actor, data.medical_record_id)  # чужого пацієнта: 404
    if record.vet_id != actor.id:
        raise ForbiddenError("План можна створити лише з власного медичного запису")
    _check_dates(data.start_date, data.end_date)
    for item in data.prescriptions:
        _check_new(item)
        drugs.linked_drug(db, item.kind, item.drug_id)
    _check_composition(db.get(Pet, record.pet_id), (item.kind for item in data.prescriptions), data.composition_checked)
    # вакцинацію схема вже перевела «вдома»: стаціонар створюють лише інші призначення CLINIC
    in_hospital = any(item.place == TreatmentPlace.CLINIC for item in data.prescriptions)
    if in_hospital:
        # перевірки до створення плану: одна активна госпіталізація на тварину, послуга стаціонару є
        hospital.check_can_admit(db, record.pet_id)
        hospital.hospital_service(db)
        if data.hospital is not None:
            hospital.check_period(data.hospital.admitted_at, data.hospital.planned_discharge_at)
    plan = TreatmentPlan(
        **data.model_dump(exclude={"prescriptions", "hospital"} | CHECKED),
        pet_id=record.pet_id,
        vet_id=actor.id,
        prescriptions=[Prescription(**item.model_dump()) for item in data.prescriptions],
    )
    db.add(plan)
    db.flush()
    for prescription in plan.prescriptions:
        treatment_schedule.generate(db, plan, prescription)
    if in_hospital:
        if data.hospital is not None:
            admitted_at, discharge_at = data.hospital.admitted_at, data.hospital.planned_discharge_at
        else:
            admitted_at, discharge_at = hospital.defaults(
                [procedure.scheduled_at for procedure in plan.procedures if procedure.in_hospital]
            )
        hospital.admit(db, plan, admitted_at, discharge_at)
    return plan


def _check_status(plan: TreatmentPlan, data: TreatmentPlanUpdate) -> bool:
    """Лікар може лише закрити активний план: скасувати або достроково завершити з причиною.

    Звичайне завершення й повернення в активні — автоматичні (`treatment_schedule.sync_status`).
    Повертає True, якщо план закривається.
    """
    early = data.status == TreatmentPlanStatus.COMPLETED
    if data.close_reason is not None and not early:
        raise InvalidDataError("Причина вказується лише для дострокового завершення плану")
    if data.status is None or (data.status == plan.status and data.close_reason is None):
        return False
    if plan.status == TreatmentPlanStatus.CANCELLED:
        raise ConflictError("Скасований план не можна відновити: створіть новий")
    if plan.status == TreatmentPlanStatus.COMPLETED:
        raise ConflictError("План уже завершено")
    if early and data.close_reason is None:
        raise InvalidDataError("Вкажіть причину дострокового завершення")
    return True


def update_plan(
    db: Session, actor: User, plan_id: int, data: TreatmentPlanUpdate
) -> TreatmentPlan:
    plan = _own_plan(db, actor, plan_id)
    end_date = data.end_date if "end_date" in data.model_fields_set else plan.end_date
    _check_dates(data.start_date or plan.start_date, end_date)
    closing = _check_status(plan, data)
    apply_changes(plan, data)
    db.flush()
    if closing:
        treatment_schedule.cancel_unmarked(db, plan)
        # тварину в стаціонарі виписано в цей момент, з підрахунком діб
        hospital.discharge_on_close(db, plan)
        if plan.status == TreatmentPlanStatus.COMPLETED:
            reminders.notify_plan_completed(db, plan)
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
    db: Session, actor: User, plan_id: int, data: PrescriptionAdd
) -> Prescription:
    plan = _open_plan(db, actor, plan_id)
    _check_new(data)
    if data.place == TreatmentPlace.CLINIC:
        hospital.check_readmission(plan)
    drugs.linked_drug(db, data.kind, data.drug_id)
    _check_composition(db.get(Pet, plan.pet_id), [data.kind], data.composition_checked)
    prescription = Prescription(**data.model_dump(exclude=CHECKED))
    plan.prescriptions.append(prescription)
    db.flush()
    treatment_schedule.generate(db, plan, prescription)
    hospital.sync_plan(db, plan)
    return prescription


def update_prescription(
    db: Session, actor: User, plan_id: int, prescription_id: int, data: PrescriptionUpdate
) -> Prescription:
    plan = _open_plan(db, actor, plan_id)
    prescription = _get_prescription(plan, prescription_id)
    if data.first_dose_at is not None and data.first_dose_at != prescription.first_dose_at:
        treatment_schedule.check_first_dose(data.first_dose_at)
    # інший препарат чи тип — склад перевіряють заново (дозування, час тощо — ні)
    renamed = data.name is not None and data.name != prescription.name
    retyped = data.kind is not None and data.kind != prescription.kind
    relinked = "drug_id" in data.model_fields_set and data.drug_id != prescription.drug_id
    drug_id = data.drug_id if "drug_id" in data.model_fields_set else prescription.drug_id
    kind = data.kind or prescription.kind
    # уже прив'язаний препарат, деактивований згодом, лишається; новий — лише активний
    if drug_id is not None and (relinked or kind not in drugs.LINKABLE):
        drugs.linked_drug(db, kind, drug_id)
    if renamed or retyped or (relinked and drug_id is not None):
        _check_composition(db.get(Pet, plan.pet_id), [kind], data.composition_checked)
    if kind == PrescriptionKind.VACCINATION and data.place == TreatmentPlace.CLINIC:
        raise InvalidDataError("Вакцинація не буває «у стаціонарі»: щеплення робить і відмічає лікар")
    moves = data.place is not None and data.place != prescription.place
    if moves and not treatment_schedule.has_unmarked_future(db, prescription):
        raise InvalidDataError(
            "Місце виконання змінити не можна: невідмічених майбутніх процедур немає"
        )
    if moves and data.place == TreatmentPlace.CLINIC:
        hospital.check_readmission(plan)
    apply_changes(prescription, data, exclude=CHECKED)
    treatment_schedule.check_prescription(prescription)
    db.flush()
    if relinked:
        db.expire(prescription, ["drug"])  # щоб відповідь мала склад нового препарату
    if data.model_fields_set & SCHEDULE_FIELDS:
        treatment_schedule.regenerate(db, plan, prescription)
    if moves:
        treatment_schedule.move_unmarked(db, prescription)
        # «вдома» має ще нагадування в момент процедури, «у стаціонарі» нагадувань немає
        reminders.sync_plan(db, plan)
    # усі призначення тепер «вдома» — виписка з підрахунком; з'явилось «у стаціонарі» — госпіталізація
    hospital.sync_plan(db, plan)
    return prescription


def delete_prescription(db: Session, actor: User, plan_id: int, prescription_id: int) -> None:
    plan = _open_plan(db, actor, plan_id)
    prescription = _get_prescription(plan, prescription_id)
    if treatment_schedule.has_history(db, TreatmentProcedure.prescription_id == prescription.id):
        raise ConflictError("Є виконані або пропущені процедури, видалення неможливе")
    plan.prescriptions.remove(prescription)
    db.flush()
    treatment_schedule.sync_status(db, plan)
    hospital.sync_plan(db, plan)
