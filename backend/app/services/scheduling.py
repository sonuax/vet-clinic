"""Правила розкладу: минуле, вихідні, робочі години, крок сітки, накладки, вільні слоти.

Час у базі — timestamptz; робочі години задані за місцевим часом клініки (CLINIC_TIMEZONE).
"""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import CANCELLED_STATUSES, Appointment, ClinicClosure, Pet, RecordType, Service, User, UserRole, VetAbsence
from app.services.errors import ConflictError, InvalidDataError


def now() -> datetime:
    """Окрема функція, щоб тести могли зафіксувати поточний час."""
    return datetime.now(timezone.utc)


def clinic_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().clinic_timezone)


def local_day(moment: datetime) -> date:
    """Календарна дата за часом клініки."""
    return moment.astimezone(clinic_tz()).date()


def working_day(day: date) -> tuple[datetime, datetime]:
    """Початок і кінець робочого дня клініки."""
    settings = get_settings()
    tz = clinic_tz()
    return (
        datetime.combine(day, settings.clinic_open, tzinfo=tz),
        datetime.combine(day, settings.clinic_close, tzinfo=tz),
    )


def get_active_vet(db: Session, vet_id: int, *, lock: bool = False) -> User:
    # lock: FOR NO KEY UPDATE змушує одночасні записи до одного лікаря виконуватись по черзі,
    # інакше обидва могли б пройти перевірку накладок
    vet = db.get(User, vet_id, with_for_update={"key_share": True} if lock else None)
    if vet is None or vet.role != UserRole.VET or not vet.is_active:
        raise InvalidDataError("vet_id має вказувати на активного лікаря")
    return vet


def is_day_off(day: date) -> bool:
    return day.isoweekday() in get_settings().clinic_days_off


def closure_on(db: Session, day: date) -> ClinicClosure | None:
    return db.scalar(select(ClinicClosure).where(ClinicClosure.date == day))


def is_absent(db: Session, vet_id: int, day: date) -> bool:
    query = select(VetAbsence.id).where(
        VetAbsence.vet_id == vet_id, VetAbsence.date_from <= day, VetAbsence.date_to >= day
    )
    return db.scalar(query.limit(1)) is not None


def check_available_day(db: Session, vet_id: int, starts_at: datetime) -> None:
    """Клініка працює, і лікар у цей день не відсутній. Викликати після блокування лікаря."""
    day = local_day(starts_at)
    closure = closure_on(db, day)
    if closure is not None:
        raise InvalidDataError(f"У цей день клініка не працює: {closure.reason}")
    if is_absent(db, vet_id, day):
        raise InvalidDataError("Лікар відсутній у цей день")


def lock_pet(db: Session, pet_id: int) -> None:
    """Одночасні записи тієї самої тварини виконуються по черзі.

    Порядок блокувань завжди «тварина, потім лікар», щоб не було взаємних блокувань.
    """
    db.get(Pet, pet_id, with_for_update={"key_share": True})


def lock_vet(db: Session, vet_id: int) -> None:
    db.get(User, vet_id, with_for_update={"key_share": True})


def get_active_service(db: Session, service_id: int) -> Service:
    service = db.get(Service, service_id)
    if service is None or not service.is_active:
        raise InvalidDataError("service_id має вказувати на активну послугу")
    if service.record_type == RecordType.HOSPITAL:
        raise InvalidDataError("Стаціонар не записується як прийом: його призначає лікар у плані лікування")
    return service


def check_not_past(starts_at: datetime) -> None:
    if starts_at <= now():
        raise InvalidDataError("Не можна записатись на час, що вже минув")


def check_working_time(starts_at: datetime, ends_at: datetime) -> None:
    """Прийом цілком у межах одного робочого дня, початок — на сітці слотів."""
    settings = get_settings()
    local_start = starts_at.astimezone(clinic_tz())
    if is_day_off(local_start.date()):
        raise InvalidDataError("У цей день клініка не працює (вихідний)")
    opens, closes = working_day(local_start.date())
    # закінчитися рівно о годині закриття можна
    if local_start < opens or ends_at > closes:
        raise InvalidDataError(
            f"Прийом має вкладатися в робочі години "
            f"{settings.clinic_open:%H:%M}–{settings.clinic_close:%H:%M}"
        )
    if (local_start - opens) % timedelta(minutes=settings.slot_step_minutes):
        raise InvalidDataError(
            f"Час початку має бути кратним {settings.slot_step_minutes} хв від відкриття"
        )


def busy_intervals(
    db: Session,
    owner_column,
    owner_id: int,
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_id: int | None = None,
) -> list[tuple[datetime, datetime]]:
    """Прийоми лікаря або тварини (owner_column), що перетинаються з [starts_at, ends_at).

    Дотик кінцями — не накладка.
    """
    query = (
        select(Appointment.starts_at, Appointment.ends_at)
        .where(
            owner_column == owner_id,
            Appointment.status.not_in(CANCELLED_STATUSES),
            Appointment.starts_at < ends_at,
            Appointment.ends_at > starts_at,
        )
        .order_by(Appointment.starts_at)
    )
    if exclude_id is not None:
        query = query.where(Appointment.id != exclude_id)
    return [(row.starts_at, row.ends_at) for row in db.execute(query)]


def _raise_if_busy(busy: list[tuple[datetime, datetime]], who: str) -> None:
    if not busy:
        return
    tz = clinic_tz()
    taken = ", ".join(
        f"{start.astimezone(tz):%d.%m.%Y %H:%M}–{end.astimezone(tz):%H:%M}" for start, end in busy
    )
    raise ConflictError(f"{who} вже має прийом у цей час: {taken}. Оберіть інший час")


def ensure_vet_free(
    db: Session,
    vet_id: int,
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_id: int | None = None,
) -> None:
    busy = busy_intervals(
        db, Appointment.vet_id, vet_id, starts_at, ends_at, exclude_id=exclude_id
    )
    _raise_if_busy(busy, "Лікар")


def ensure_pet_free(
    db: Session,
    pet_id: int,
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_id: int | None = None,
) -> None:
    busy = busy_intervals(
        db, Appointment.pet_id, pet_id, starts_at, ends_at, exclude_id=exclude_id
    )
    _raise_if_busy(busy, "Тварина")


def available_slots(db: Session, vet_id: int, day: date, service_id: int) -> dict:
    get_active_vet(db, vet_id)
    service = get_active_service(db, service_id)
    duration = timedelta(minutes=service.duration_minutes)
    step = timedelta(minutes=get_settings().slot_step_minutes)

    opens, closes = working_day(day)
    busy = busy_intervals(db, Appointment.vet_id, vet_id, opens, closes)
    current = now()

    closure = closure_on(db, day)
    note = None
    if closure is not None:
        note = f"Клініка не працює: {closure.reason}"
    elif is_absent(db, vet_id, day):
        # причину відсутності власнику не показуємо
        note = "Лікар відсутній у цей день"

    slots = []
    start = opens
    while note is None and not is_day_off(day) and start + duration <= closes:
        end = start + duration
        if start > current and not any(s < end and e > start for s, e in busy):
            slots.append({"starts_at": start, "ends_at": end})
        start += step
    return {
        "vet_id": vet_id,
        "service_id": service_id,
        "date": day,
        "duration_minutes": service.duration_minutes,
        "slots": slots,
        "note": note,
    }
