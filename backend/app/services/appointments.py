"""CRUD прийомів. Правила часу й накладок — у services/scheduling.py."""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Appointment,
    AppointmentStatus,
    MedicalRecord,
    Pet,
    Service,
    User,
    UserRole,
)
from app.schemas.appointment import AppointmentCreate, AppointmentUpdate
from app.services import pets, reminders, scheduling, specialization
from app.services.common import apply_changes, paginate
from app.services.errors import ConflictError, ForbiddenError, InvalidDataError, NotFoundError


# «Не з'явився» доступно не одразу: тварина може запізнитися
NO_SHOW_AFTER = timedelta(minutes=15)


def get_appointment(db: Session, actor: User, appointment_id: int) -> Appointment:
    query = select(Appointment).where(Appointment.id == appointment_id)
    appointment = db.scalar(pets.limit_to_owner(query, Appointment, actor, own_vet=Appointment.vet_id))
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
    query = pets.limit_to_owner(query, Appointment, actor, own_vet=Appointment.vet_id)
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


def _check_times(starts_at: datetime, ends_at: datetime) -> None:
    if ends_at <= starts_at:
        raise InvalidDataError("Час завершення має бути пізніше за початок")


def _check_reason(service: Service | None, reason: str | None) -> None:
    if service is not None and service.requires_reason and not reason:
        raise InvalidDataError(f"Для послуги «{service.name}» опишіть, що турбує")


def create_appointment(db: Session, actor: User, data: AppointmentCreate) -> Appointment:
    pet = pets.get_pet(db, actor, data.pet_id, booking=True)
    # власник не задає тривалість сам, інакше міг би «втиснутися» у зайнятий час
    if actor.role == UserRole.OWNER and (data.service_id is None or data.ends_at is not None):
        raise InvalidDataError("Вкажіть service_id без ends_at: тривалість визначає послуга")
    service = scheduling.get_active_service(db, data.service_id) if data.service_id else None
    ends_at = data.ends_at
    if ends_at is None:
        if service is None:
            raise InvalidDataError("Вкажіть ends_at або service_id")
        ends_at = data.starts_at + timedelta(minutes=service.duration_minutes)
    _check_times(data.starts_at, ends_at)
    _check_reason(service, data.reason)
    scheduling.check_not_past(data.starts_at)
    scheduling.check_working_time(data.starts_at, ends_at)
    scheduling.lock_pet(db, data.pet_id)
    vet = scheduling.get_active_vet(db, data.vet_id, lock=True)
    # лікар має надавати послугу й приймати вид тварини
    specialization.check_vet_fits(vet, pet, service)
    scheduling.ensure_pet_free(db, data.pet_id, data.starts_at, ends_at)
    scheduling.ensure_vet_free(db, data.vet_id, data.starts_at, ends_at)
    scheduling.check_available_day(db, data.vet_id, data.starts_at)

    appointment = Appointment(**data.model_dump(exclude={"ends_at"}), ends_at=ends_at)
    db.add(appointment)
    db.flush()
    reminders.sync_appointment(db, appointment)
    return appointment


# переходи, які загальна гілка update_appointment дозволила б, але вони суперечать історії прийому
FORBIDDEN_TRANSITIONS = {
    (AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED): "Завершений прийом не можна скасувати",
    (AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED_BY_CLINIC): "Завершений прийом не можна скасувати",
    (AppointmentStatus.COMPLETED, AppointmentStatus.SCHEDULED): (
        "Завершений прийом не можна повернути в заплановані: створіть новий запис"
    ),
    (AppointmentStatus.CANCELLED, AppointmentStatus.COMPLETED): (
        "Скасований прийом не можна позначити завершеним"
    ),
}


def _check_transition(current: AppointmentStatus, new: AppointmentStatus | None) -> None:
    message = FORBIDDEN_TRANSITIONS.get((current, new))
    if message is not None:
        raise ConflictError(message)


def _cancel_by_clinic(db: Session, actor: User, appointment: Appointment, data: AppointmentUpdate) -> Appointment:
    """Скасування клінікою: адміністратор — будь-який, лікар — лише свій прийом; причина обов'язкова."""
    if actor.role == UserRole.VET and appointment.vet_id != actor.id:
        raise ForbiddenError("Лікар може скасувати лише свій прийом")
    if data.status != AppointmentStatus.CANCELLED_BY_CLINIC or data.cancel_reason is None:
        raise InvalidDataError("Вкажіть причину скасування")
    if data.model_fields_set != {"status", "cancel_reason"}:
        raise InvalidDataError("Разом зі скасуванням інші поля не змінюються")
    if appointment.status != AppointmentStatus.SCHEDULED:
        raise ConflictError("Скасувати можна лише запланований прийом")
    if appointment.starts_at <= scheduling.now():
        raise InvalidDataError("Прийом уже почався: завершіть його або відмітьте неявку")
    appointment.status = data.status
    appointment.cancel_reason = data.cancel_reason
    db.flush()
    reminders.sync_appointment(db, appointment)
    reminders.notify_cancelled(db, appointment)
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

    if appointment.status == AppointmentStatus.CANCELLED_BY_CLINIC:
        # власника вже повідомлено: замість відновлення створюють новий прийом
        raise ConflictError("Прийом скасовано клінікою: створіть новий запис")
    _check_transition(appointment.status, data.status)
    if data.status == AppointmentStatus.CANCELLED_BY_CLINIC or "cancel_reason" in data.model_fields_set:
        return _cancel_by_clinic(db, actor, appointment, data)
    if actor.role == UserRole.VET and data.status == AppointmentStatus.CANCELLED != appointment.status:
        raise InvalidDataError("Лікар скасовує прийом зі статусом CANCELLED_BY_CLINIC і причиною")

    service = None
    if data.service_id is not None and data.service_id != appointment.service_id:
        service = scheduling.get_active_service(db, data.service_id)

    # старі записи без опису можна закривати й переносити: перевіряємо лише зміну послуги чи опису
    if data.status != AppointmentStatus.CANCELLED and (service or "reason" in data.model_fields_set):
        final = service or (db.get(Service, appointment.service_id) if appointment.service_id else None)
        _check_reason(final, data.reason if "reason" in data.model_fields_set else appointment.reason)

    starts_at = data.starts_at or appointment.starts_at
    # нова послуга задає нову тривалість; перенесення лише початку її зберігає
    if service is not None:
        duration = timedelta(minutes=service.duration_minutes)
    else:
        duration = appointment.ends_at - appointment.starts_at
    ends_at = data.ends_at or starts_at + duration
    _check_times(starts_at, ends_at)

    status = data.status or appointment.status
    vet_id = data.vet_id or appointment.vet_id
    time_changed = (starts_at, ends_at) != (appointment.starts_at, appointment.ends_at)
    vet_changed = vet_id != appointment.vet_id
    # новий лікар чи нова послуга: лікар має її надавати й приймати вид тварини (наявні записи не чіпаємо)
    if status != AppointmentStatus.CANCELLED and (vet_changed or service is not None):
        vet = scheduling.get_active_vet(db, vet_id) if vet_changed else db.get(User, vet_id)
        final = service or (db.get(Service, appointment.service_id) if appointment.service_id else None)
        specialization.check_vet_fits(vet, db.get(Pet, appointment.pet_id), final)
    revived = appointment.status == AppointmentStatus.CANCELLED != status
    rescheduled = status == AppointmentStatus.SCHEDULED != appointment.status
    # помилкову неявку можна зняти, поки не минув день прийому: час початку вже в минулому, це не перенесення
    undo_no_show = appointment.status == AppointmentStatus.NO_SHOW and status == AppointmentStatus.SCHEDULED
    if undo_no_show:
        tz = scheduling.clinic_tz()
        if appointment.starts_at.astimezone(tz).date() < scheduling.now().astimezone(tz).date():
            raise InvalidDataError("День прийому минув: неявку вже не можна скасувати")

    # зміна лише статусу чи причини не перевіряє розклад: минулі прийоми теж треба закривати
    if status != AppointmentStatus.CANCELLED:
        if starts_at != appointment.starts_at or (rescheduled and not undo_no_show):
            scheduling.check_not_past(starts_at)
        if time_changed:
            scheduling.check_working_time(starts_at, ends_at)
        if time_changed or revived:
            scheduling.lock_pet(db, appointment.pet_id)
            scheduling.ensure_pet_free(
                db, appointment.pet_id, starts_at, ends_at, exclude_id=appointment.id
            )
        if time_changed or vet_changed or revived:
            if vet_changed:
                scheduling.get_active_vet(db, vet_id, lock=True)
            else:
                scheduling.lock_vet(db, vet_id)
            scheduling.ensure_vet_free(db, vet_id, starts_at, ends_at, exclude_id=appointment.id)
            scheduling.check_available_day(db, vet_id, starts_at)
    elif vet_changed:
        scheduling.get_active_vet(db, vet_id)

    if status != appointment.status and status in (AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW):
        if starts_at > scheduling.now():
            raise InvalidDataError("Прийом ще не почався")
        if status == AppointmentStatus.NO_SHOW:
            if starts_at + NO_SHOW_AFTER > scheduling.now():
                allowed = (starts_at + NO_SHOW_AFTER).astimezone(scheduling.clinic_tz())
                raise InvalidDataError(f"Неявку можна відмітити з {allowed:%H:%M}")
            used = select(MedicalRecord.id).where(MedicalRecord.appointment_id == appointment.id)
            if db.scalar(used) is not None:
                raise ConflictError("Для прийому є медичний запис: тварина з’являлася")

    apply_changes(appointment, data)
    if revived:
        appointment.cancel_reason = None
        appointment.vet_notice = False
    appointment.ends_at = ends_at
    db.flush()
    db.refresh(appointment)
    reminders.sync_appointment(db, appointment)
    if vet_changed and not time_changed and status == AppointmentStatus.SCHEDULED and starts_at > scheduling.now():
        reminders.notify_moved(db, appointment)
    return appointment


def delete_appointment(db: Session, actor: User, appointment_id: int) -> None:
    appointment = get_appointment(db, actor, appointment_id)
    used = select(MedicalRecord.id).where(MedicalRecord.appointment_id == appointment.id)
    if db.scalar(used) is not None:
        raise ConflictError("Для прийому є медичний запис, видалення неможливе")
    db.delete(appointment)
    db.flush()
