"""Закриті дати клініки, відсутність лікарів і прийоми, які вони зачіпають."""

from datetime import date, datetime, timedelta

from sqlalchemy import Date, and_, cast, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import (
    CANCELLED_STATUSES,
    Appointment,
    AppointmentStatus,
    ClinicClosure,
    Pet,
    User,
    UserRole,
    VetAbsence,
)
from app.schemas.closure import AbsenceCreate, ClosureCreate
from app.services import scheduling, specialization
from app.services.common import paginate
from app.services.errors import ConflictError, ForbiddenError, InvalidDataError, NotFoundError


def _today() -> date:
    return scheduling.local_day(scheduling.now())


def opening(db: Session, days: int = 60) -> tuple[datetime | None, datetime | None]:
    """(до котрої працює зараз, коли відчиниться): заповнене щонайбільше одне значення.

    Враховує робочі години, постійні вихідні й закриті дати на `days` днів уперед.
    """
    current, today = scheduling.now(), _today()
    closed = set(db.scalars(select(ClinicClosure.date).where(ClinicClosure.date >= today)))
    for offset in range(days):
        day = today + timedelta(days=offset)
        if scheduling.is_day_off(day) or day in closed:
            continue
        opens, closes = scheduling.working_day(day)
        if current < opens:
            return None, opens
        if current < closes:
            return closes, None
    return None, None


def next_free_slot(db: Session, days: int = 14) -> datetime | None:
    """Найраніший вільний час для запису: будь-який активний лікар і будь-яка його активна послуга.

    Ті самі правила, що й у формі запису (`scheduling.available_slots`): робочі години, постійні вихідні,
    закриті дати, відсутність лікаря, зайнятий час і минулий час. None — вільного часу на `days` днів немає.
    """
    current, today = scheduling.now(), _today()
    step = timedelta(minutes=scheduling.get_settings().slot_step_minutes)
    vets = [
        (vet.id, sorted({timedelta(minutes=service.duration_minutes) for service in vet.provided_services if service.is_active}))
        for vet in db.scalars(
            select(User).where(User.role == UserRole.VET, User.is_active).options(selectinload(User.provided_services))
        )
    ]
    vets = [(vet_id, durations) for vet_id, durations in vets if durations]
    closed = set(db.scalars(select(ClinicClosure.date).where(ClinicClosure.date >= today)))
    for offset in range(days):
        day = today + timedelta(days=offset)
        if scheduling.is_day_off(day) or day in closed:
            continue
        opens, closes = scheduling.working_day(day)
        found = []
        for vet_id, durations in vets:
            if scheduling.is_absent(db, vet_id, day):
                continue
            busy = scheduling.busy_intervals(db, Appointment.vet_id, vet_id, opens, closes)
            # найкоротша послуга вміщається найраніше
            duration, start = durations[0], opens
            while start + duration <= closes:
                end = start + duration
                if start > current and not any(s < end and e > start for s, e in busy):
                    found.append(start)
                    break
                start += step
        if found:
            return min(found)
    return None


# ---- закриті дати ----


def list_closures(db: Session, limit: int, offset: int):
    """Сьогоднішні й майбутні."""
    query = select(ClinicClosure).where(ClinicClosure.date >= _today()).order_by(ClinicClosure.date)
    return paginate(db, query, limit, offset)


def create_closure(db: Session, data: ClosureCreate) -> ClinicClosure:
    if data.date < _today():
        raise InvalidDataError("Не можна закрити дату, що вже минула")
    if scheduling.is_day_off(data.date):
        raise InvalidDataError("Це постійний вихідний клініки")
    if scheduling.closure_on(db, data.date) is not None:
        raise ConflictError("Цю дату вже закрито")
    closure = ClinicClosure(**data.model_dump())
    db.add(closure)
    db.flush()
    return closure


def delete_closure(db: Session, closure_id: int) -> None:
    closure = db.get(ClinicClosure, closure_id)
    if closure is None:
        raise NotFoundError("Закриту дату не знайдено")
    db.delete(closure)
    db.flush()


# ---- відсутність лікаря ----


def list_absences(db: Session, actor: User, limit: int, offset: int):
    """Поточні й майбутні: адміністратору всі, лікарю лише власні."""
    query = (
        select(VetAbsence)
        .where(VetAbsence.date_to >= _today())
        .options(joinedload(VetAbsence.vet))
        .order_by(VetAbsence.date_from, VetAbsence.id)
    )
    if actor.role == UserRole.VET:
        query = query.where(VetAbsence.vet_id == actor.id)
    return paginate(db, query, limit, offset)


def create_absence(db: Session, actor: User, data: AbsenceCreate) -> VetAbsence:
    vet_id = data.vet_id
    if actor.role == UserRole.VET:
        if vet_id not in (None, actor.id):
            raise ForbiddenError("Лікар може вказати лише власну відсутність")
        vet_id = actor.id
    elif vet_id is None:
        raise InvalidDataError("Оберіть лікаря")
    if data.date_from < _today():
        raise InvalidDataError("Відсутність не може починатися в минулому")
    # блокування лікаря: одночасний запис до нього дочекається або побачить відсутність
    scheduling.get_active_vet(db, vet_id, lock=True)
    overlap = db.scalar(
        select(VetAbsence).where(
            VetAbsence.vet_id == vet_id,
            VetAbsence.date_from <= data.date_to,
            VetAbsence.date_to >= data.date_from,
        ).limit(1)
    )
    if overlap is not None:
        raise ConflictError(
            f"На ці дні відсутність уже вказано: {overlap.date_from:%d.%m.%Y}–{overlap.date_to:%d.%m.%Y}"
        )
    absence = VetAbsence(**data.model_dump(exclude={"vet_id"}), vet_id=vet_id)
    db.add(absence)
    db.flush()
    return absence


def delete_absence(db: Session, actor: User, absence_id: int) -> None:
    absence = db.get(VetAbsence, absence_id)
    if absence is None or (actor.role == UserRole.VET and absence.vet_id != actor.id):
        raise NotFoundError("Відсутність не знайдено")
    db.delete(absence)
    db.flush()


# ---- зачеплені прийоми ----


def _candidates(db: Session, appointment: Appointment, vets: list[User]) -> list[User]:
    """Лікарі, які надають послугу, приймають вид, не відсутні й вільні в цей час."""
    day = scheduling.local_day(appointment.starts_at)
    if scheduling.closure_on(db, day) is not None:
        return []
    absent = set(
        db.scalars(select(VetAbsence.vet_id).where(VetAbsence.date_from <= day, VetAbsence.date_to >= day))
    )
    busy = set(
        db.scalars(
            select(Appointment.vet_id).where(
                Appointment.status.not_in(CANCELLED_STATUSES),
                Appointment.starts_at < appointment.ends_at,
                Appointment.ends_at > appointment.starts_at,
            )
        )
    )
    return [
        vet
        for vet in vets
        if vet.id != appointment.vet_id
        and vet.id not in absent | busy
        and specialization.fits(vet, appointment.pet, appointment.service)
    ]


def _cause(appointment: Appointment, closed: str | None, absent: str | None) -> dict[str, str]:
    if closed is not None:
        return {"cause": "CLOSURE", "cause_reason": closed}
    if not appointment.vet.is_active:
        return {"cause": "BLOCKED", "cause_reason": "акаунт заблоковано"}
    return {"cause": "ABSENCE", "cause_reason": absent}


def list_affected(db: Session, actor: User, limit: int, offset: int, *, vet_id: int | None = None) -> dict:
    """Майбутні SCHEDULED на закриту дату, відсутність лікаря чи до заблокованого лікаря, поки їх не передали або не скасували.

    Обчислюється щоразу, тож прийом, записаний одночасно зі створенням відсутності, теж потрапить сюди.
    """
    tz = scheduling.clinic_tz().key
    day = cast(func.timezone(tz, Appointment.starts_at), Date)
    query = (
        select(Appointment, ClinicClosure.reason, VetAbsence.reason)
        .join(User, User.id == Appointment.vet_id)
        .outerjoin(ClinicClosure, ClinicClosure.date == day)
        .outerjoin(
            VetAbsence,
            and_(VetAbsence.vet_id == Appointment.vet_id, VetAbsence.date_from <= day, VetAbsence.date_to >= day),
        )
        .where(
            Appointment.status == AppointmentStatus.SCHEDULED,
            Appointment.starts_at > scheduling.now(),
            or_(ClinicClosure.id.is_not(None), VetAbsence.id.is_not(None), User.is_active.is_(False)),
        )
    )
    if actor.role == UserRole.VET:
        query = query.where(Appointment.vet_id == actor.id)
    if vet_id is not None:
        query = query.where(Appointment.vet_id == vet_id)
    total = db.scalar(select(func.count()).select_from(query.with_only_columns(Appointment.id).subquery()))
    rows = db.execute(
        query.options(
            joinedload(Appointment.pet).joinedload(Pet.owner),
            joinedload(Appointment.vet),
            joinedload(Appointment.service),
        )
        .order_by(Appointment.starts_at, Appointment.id)
        .limit(limit)
        .offset(offset)
    ).all()
    vets = list(
        db.scalars(
            select(User)
            .where(User.role == UserRole.VET, User.is_active)
            .options(selectinload(User.provided_services))
            .order_by(User.full_name)
        )
    ) if rows else []
    items = [
        {
            "id": item.id,
            "starts_at": item.starts_at,
            "ends_at": item.ends_at,
            "pet_id": item.pet_id,
            "pet_name": item.pet.name,
            "pet_species": item.pet.species,
            "owner_name": item.pet.owner.full_name,
            "owner_phone": item.pet.owner.phone,
            "vet_id": item.vet_id,
            "vet_name": item.vet.full_name,
            "service_name": item.service.name if item.service else None,
            **_cause(item, closed, absent),
            "candidates": _candidates(db, item, vets),
        }
        for item, closed, absent in rows
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}
