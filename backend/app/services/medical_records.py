from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CANCELLED_STATUSES,
    Appointment,
    AppointmentStatus,
    MedicalRecord,
    Pet,
    RecordType,
    TreatmentPlan,
    User,
)
from app.schemas.medical_record import MedicalRecordCreate, MedicalRecordUpdate
from app.services import pets, reminders, scheduling, treatment_schedule
from app.services.common import apply_changes, paginate
from app.services.errors import ConflictError, ForbiddenError, InvalidDataError, NotFoundError


def get_record(db: Session, actor: User, record_id: int) -> MedicalRecord:
    query = select(MedicalRecord).where(MedicalRecord.id == record_id)
    record = db.scalar(pets.limit_to_owner(query, MedicalRecord, actor))
    if record is None:
        raise NotFoundError("Медичний запис не знайдено")
    return record


def list_records(
    db: Session,
    actor: User,
    *,
    pet_id: int | None,
    vet_id: int | None,
    search: str | None,
    limit: int,
    offset: int,
):
    query = select(MedicalRecord).order_by(
        MedicalRecord.created_at.desc(), MedicalRecord.id.desc()
    )
    query = pets.limit_to_owner(query, MedicalRecord, actor)
    if pet_id is not None:
        query = query.where(MedicalRecord.pet_id == pet_id)
    if vet_id is not None:
        query = query.where(MedicalRecord.vet_id == vet_id)
    if search:
        query = query.where(MedicalRecord.diagnosis.icontains(search, autoescape=True))
    return paginate(db, query, limit, offset)


# які поля має кожен тип форми «Завершити прийом»
FIELDS = {
    RecordType.EXAM: {"complaints", "examination", "diagnosis", "weight_kg", "recommendations", "notes", "needs_treatment_plan", "follow_up_date"},
    RecordType.VACCINATION: {"vaccine_name", "vaccine_batch", "weight_kg", "notes", "next_vaccination_date"},
    RecordType.PROCEDURE: {"diagnosis", "weight_kg", "recommendations", "notes", "needs_treatment_plan", "follow_up_date"},
}
LABELS = {
    "complaints": "Скарги",
    "examination": "Огляд",
    "diagnosis": "Діагноз",
    "weight_kg": "Вага",
    "recommendations": "Рекомендації",
    "notes": "Примітки",
    "needs_treatment_plan": "Подальші дії",
    "vaccine_name": "Вакцина",
    "vaccine_batch": "Серія",
    "next_vaccination_date": "Дата наступного щеплення",
    "follow_up_date": "Дата повторного огляду",
}
ALL_FIELDS = set(LABELS)


def validate_fields(appointment: Appointment, values: dict, previous: MedicalRecord | None = None) -> None:
    """Обов'язкові й дозволені поля залежать від типу послуги прийому.

    EXAM: діагноз обов'язковий лише для послуг із `requires_reason` («Прийом при захворюванні»);
    VACCINATION: вакцина; PROCEDURE: результат (поле `diagnosis`).
    `previous` — запис, який редагують: незмінені дати повторно не перевіряються.
    """
    service = appointment.service
    kind = service.record_type if service else RecordType.EXAM
    for name in ALL_FIELDS - FIELDS[kind]:
        if values.get(name) not in (None, False, ""):
            raise InvalidDataError(f"Поле «{LABELS[name]}» не використовується для цього типу прийому")
    if kind == RecordType.VACCINATION and not values.get("vaccine_name"):
        raise InvalidDataError("Вкажіть вакцину")
    if kind == RecordType.PROCEDURE and not values.get("diagnosis"):
        raise InvalidDataError("Вкажіть результат або висновок")
    if kind == RecordType.EXAM and (service is None or service.requires_reason) and not values.get("diagnosis"):
        raise InvalidDataError("Вкажіть діагноз")
    for name in ("next_vaccination_date", "follow_up_date"):
        value = values.get(name)
        if value is None or (previous is not None and value == getattr(previous, name)):
            continue
        today = scheduling.now().astimezone(scheduling.clinic_tz()).date()
        if value <= today:
            raise InvalidDataError(f"{LABELS[name]} має бути не раніше завтрашнього дня")
        if value <= appointment.starts_at.astimezone(scheduling.clinic_tz()).date():
            raise InvalidDataError(f"{LABELS[name]} має бути пізнішою за дату прийому")


def create_record(db: Session, actor: User, data: MedicalRecordCreate) -> MedicalRecord:
    appointment = db.get(Appointment, data.appointment_id)
    if appointment is None:
        raise NotFoundError("Прийом не знайдено")
    if appointment.vet_id != actor.id:
        raise ForbiddenError("Запис створює лише лікар цього прийому")
    pet = db.get(Pet, appointment.pet_id)
    validate_fields(appointment, data.model_dump())
    used = select(MedicalRecord.id).where(MedicalRecord.appointment_id == appointment.id)
    if db.scalar(used) is not None:
        raise ConflictError("Для цього прийому вже є медичний запис")
    if appointment.status in (*CANCELLED_STATUSES, AppointmentStatus.NO_SHOW):
        raise ConflictError("Прийом скасовано або тварина не з’явилася")
    if appointment.starts_at > scheduling.now():
        raise InvalidDataError("Прийом ще не почався")
    # запис із прийому одночасно завершує його
    appointment.status = AppointmentStatus.COMPLETED
    db.flush()
    reminders.sync_appointment(db, appointment)
    record = MedicalRecord(**data.model_dump(), pet_id=pet.id, vet_id=actor.id, created_at=scheduling.now())
    db.add(record)
    if data.weight_kg is not None and data.weight_kg != pet.weight_kg:
        pet.weight_kg = data.weight_kg
        db.flush()
        treatment_schedule.recalculate_doses(db, pet)
    db.flush()
    reminders.sync_record(db, record)
    return record


def _check_editable(record: MedicalRecord) -> None:
    """Автор змінює запис до 23:59 наступного дня після створення (за часом клініки)."""
    tz = scheduling.clinic_tz()
    last_day = record.created_at.astimezone(tz).date() + timedelta(days=1)
    if scheduling.now().astimezone(tz).date() > last_day:
        raise InvalidDataError("Медичний запис уже не можна змінити: минув наступний день після створення")


def update_record(
    db: Session, actor: User, record_id: int, data: MedicalRecordUpdate
) -> MedicalRecord:
    record = get_record(db, actor, record_id)
    if record.vet_id != actor.id:
        raise ForbiddenError("Змінити запис може лише лікар, який його створив")
    _check_editable(record)
    merged = {name: getattr(record, name) for name in ALL_FIELDS} | data.model_dump(exclude_unset=True)
    if record.appointment is not None:
        validate_fields(record.appointment, merged, record)
    previous_weight = record.weight_kg
    apply_changes(record, data)
    db.flush()
    pet = db.get(Pet, record.pet_id)
    # виправлена вага переходить і до тварини, якщо її вагу ще не змінили з іншого джерела
    if record.weight_kg is not None and record.weight_kg != previous_weight and pet.weight_kg == previous_weight:
        pet.weight_kg = record.weight_kg
        db.flush()
        treatment_schedule.recalculate_doses(db, pet)
    reminders.sync_record(db, record)
    return record


def mark_no_plan(db: Session, actor: User, record_id: int) -> MedicalRecord:
    """«План не потрібен»: автор знімає з запису `needs_treatment_plan`.

    Строк редагування запису (`_check_editable`) на цю дію не поширюється: лікар може
    закрити справу з «Потребують дій» і пізніше. Чужий запис — 404, як і неіснуючий.
    """
    record = db.scalar(select(MedicalRecord).where(MedicalRecord.id == record_id, MedicalRecord.vet_id == actor.id))
    if record is None:
        raise NotFoundError("Медичний запис не знайдено")
    if not record.needs_treatment_plan:
        raise ConflictError("Запис уже позначено як такий, що не потребує плану лікування")
    planned = select(TreatmentPlan.id).where(TreatmentPlan.medical_record_id == record.id).limit(1)
    if db.scalar(planned) is not None:
        raise ConflictError("За цим записом уже створено план лікування")
    record.needs_treatment_plan = False
    db.flush()
    return record


def delete_record(db: Session, actor: User, record_id: int) -> None:
    record = get_record(db, actor, record_id)
    if record.vet_id != actor.id:
        raise ForbiddenError("Видалити запис може лише його автор")
    _check_editable(record)
    used = select(TreatmentPlan.id).where(TreatmentPlan.medical_record_id == record.id).limit(1)
    if db.scalar(used) is not None:
        raise ConflictError("На запис посилається план лікування")
    db.delete(record)
    db.flush()
