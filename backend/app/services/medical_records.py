from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Appointment,
    AppointmentStatus,
    MedicalRecord,
    TreatmentPlan,
    User,
    UserRole,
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


def create_record(db: Session, actor: User, data: MedicalRecordCreate) -> MedicalRecord:
    pet = pets.get_pet(db, actor, data.pet_id)
    if data.appointment_id is not None:
        appointment = db.get(Appointment, data.appointment_id)
        if appointment is None or appointment.pet_id != data.pet_id:
            raise InvalidDataError("Прийом не належить цій тварині")
        used = select(MedicalRecord.id).where(MedicalRecord.appointment_id == appointment.id)
        if db.scalar(used) is not None:
            raise ConflictError("Для цього прийому вже є медичний запис")
        if appointment.status in (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW):
            raise ConflictError("Прийом скасовано або тварина не з’явилася")
        if appointment.starts_at > scheduling.now():
            raise InvalidDataError("Прийом ще не почався")
        # запис із прийому одночасно завершує його
        appointment.status = AppointmentStatus.COMPLETED
        db.flush()
        reminders.sync_appointment(db, appointment)
    record = MedicalRecord(**data.model_dump(), vet_id=actor.id)
    db.add(record)
    if data.weight_kg is not None and data.weight_kg != pet.weight_kg:
        pet.weight_kg = data.weight_kg
        db.flush()
        treatment_schedule.recalculate_doses(db, pet)
    db.flush()
    return record


def update_record(
    db: Session, actor: User, record_id: int, data: MedicalRecordUpdate
) -> MedicalRecord:
    record = get_record(db, actor, record_id)
    if record.vet_id != actor.id:
        raise ForbiddenError("Змінити запис може лише лікар, який його створив")
    apply_changes(record, data)
    db.flush()
    return record


def delete_record(db: Session, actor: User, record_id: int) -> None:
    record = get_record(db, actor, record_id)
    if actor.role != UserRole.ADMIN and record.vet_id != actor.id:
        raise ForbiddenError("Видалити запис може лише його автор або адміністратор")
    used = select(TreatmentPlan.id).where(TreatmentPlan.medical_record_id == record.id).limit(1)
    if db.scalar(used) is not None:
        raise ConflictError("На запис посилається план лікування")
    db.delete(record)
    db.flush()
