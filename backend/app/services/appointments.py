"""CRUD прийомів. Перевірка накладок буде в services/scheduling.py."""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Appointment,
    AppointmentStatus,
    MedicalRecord,
    Service,
    User,
    UserRole,
)
from app.schemas.appointment import AppointmentCreate, AppointmentUpdate
from app.services import pets
from app.services.common import apply_changes, paginate
from app.services.errors import ConflictError, ForbiddenError, InvalidDataError, NotFoundError


def get_appointment(db: Session, actor: User, appointment_id: int) -> Appointment:
    query = select(Appointment).where(Appointment.id == appointment_id)
    appointment = db.scalar(pets.limit_to_owner(query, Appointment, actor))
    if appointment is None:
        raise NotFoundError("Прийом не знайдено")
    return appointment


def list_appointments(
    db: Session,
    actor: User,
    *,
    pet_id: int | None,
    vet_id: int | None,
    status: AppointmentStatus | None,
    date_from: datetime | None,
    date_to: datetime | None,
    limit: int,
    offset: int,
):
    query = select(Appointment).order_by(Appointment.starts_at, Appointment.id)
    query = pets.limit_to_owner(query, Appointment, actor)
    if pet_id is not None:
        query = query.where(Appointment.pet_id == pet_id)
    if vet_id is not None:
        query = query.where(Appointment.vet_id == vet_id)
    if status is not None:
        query = query.where(Appointment.status == status)
    if date_from is not None:
        query = query.where(Appointment.starts_at >= date_from)
    if date_to is not None:
        query = query.where(Appointment.starts_at <= date_to)
    return paginate(db, query, limit, offset)


def _check_vet(db: Session, vet_id: int) -> None:
    vet = db.get(User, vet_id)
    if vet is None or vet.role != UserRole.VET or not vet.is_active:
        raise InvalidDataError("vet_id має вказувати на активного лікаря")


def _active_service(db: Session, service_id: int) -> Service:
    service = db.get(Service, service_id)
    if service is None or not service.is_active:
        raise InvalidDataError("service_id має вказувати на активну послугу")
    return service


def _check_times(starts_at: datetime, ends_at: datetime) -> None:
    if ends_at <= starts_at:
        raise InvalidDataError("Час завершення має бути пізніше за початок")


def create_appointment(db: Session, actor: User, data: AppointmentCreate) -> Appointment:
    pets.get_pet(db, actor, data.pet_id)
    _check_vet(db, data.vet_id)
    service = _active_service(db, data.service_id) if data.service_id else None
    ends_at = data.ends_at
    if ends_at is None:
        if service is None:
            raise InvalidDataError("Вкажіть ends_at або service_id")
        ends_at = data.starts_at + timedelta(minutes=service.duration_minutes)
    _check_times(data.starts_at, ends_at)
    appointment = Appointment(**data.model_dump(exclude={"ends_at"}), ends_at=ends_at)
    db.add(appointment)
    db.flush()
    return appointment


def update_appointment(
    db: Session, actor: User, appointment_id: int, data: AppointmentUpdate
) -> Appointment:
    appointment = get_appointment(db, actor, appointment_id)
    if actor.role == UserRole.OWNER:
        # власник може лише скасувати запланований прийом
        if data.model_fields_set != {"status"} or data.status != AppointmentStatus.CANCELLED:
            raise ForbiddenError("Власник може лише скасувати прийом")
        if appointment.status != AppointmentStatus.SCHEDULED:
            raise ConflictError("Скасувати можна лише запланований прийом")
    if data.vet_id is not None and data.vet_id != appointment.vet_id:
        _check_vet(db, data.vet_id)
    if data.service_id is not None and data.service_id != appointment.service_id:
        _active_service(db, data.service_id)

    # перенесення лише початку зберігає тривалість прийому
    duration = appointment.ends_at - appointment.starts_at
    starts_at = data.starts_at or appointment.starts_at
    ends_at = data.ends_at or starts_at + duration
    _check_times(starts_at, ends_at)

    apply_changes(appointment, data)
    appointment.ends_at = ends_at
    db.flush()
    return appointment


def delete_appointment(db: Session, actor: User, appointment_id: int) -> None:
    appointment = get_appointment(db, actor, appointment_id)
    used = select(MedicalRecord.id).where(MedicalRecord.appointment_id == appointment.id)
    if db.scalar(used) is not None:
        raise ConflictError("Для прийому є медичний запис, видалення неможливе")
    db.delete(appointment)
    db.flush()
