"""Звіти й дашборд адміністратора. Періоди — за місцевими датами клініки."""

import calendar
import csv
import io
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.orm import Session, aliased

from app.models import (
    CANCELLED_STATUSES,
    Appointment,
    AppointmentStatus,
    HospitalStay,
    HospitalStayStatus,
    Pet,
    Reminder,
    ReminderStatus,
    Service,
    User,
    UserRole,
)
from app.services import scheduling
from app.services.common import UK, sort_by
from app.services.errors import InvalidDataError

ZERO = Decimal("0.00")
STATUS_LABEL = {
    AppointmentStatus.SCHEDULED: "Заплановано",
    AppointmentStatus.COMPLETED: "Завершено",
    AppointmentStatus.CANCELLED: "Скасовано",
    AppointmentStatus.CANCELLED_BY_CLINIC: "Скасовано клінікою",
    AppointmentStatus.NO_SHOW: "Неявка",
}


def bounds(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    """Межі періоду в UTC: від початку першої доби до початку доби після останньої."""
    if date_to < date_from:
        raise InvalidDataError("Кінець періоду раніше за початок")
    tz = scheduling.clinic_tz()
    start = datetime.combine(date_from, time.min, tz)
    end = datetime.combine(date_to + timedelta(days=1), time.min, tz)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def percent(part: int, whole: int) -> float | None:
    return round(part * 100 / whole, 1) if whole else None


def change(current: Decimal | int, previous: Decimal | int) -> float | None:
    return round(float((current - previous) * 100 / previous), 1) if previous else None


def _in_period(start: datetime, end: datetime):
    return (Appointment.starts_at >= start) & (Appointment.starts_at < end)


def _discharged(start: datetime, end: datetime):
    """Дохід стаціонару належить до періоду за датою виписки."""
    return (
        (HospitalStay.status == HospitalStayStatus.DISCHARGED)
        & (HospitalStay.discharged_at >= start)
        & (HospitalStay.discharged_at < end)
    )


def _hospital_revenue(db: Session, start: datetime, end: datetime) -> Decimal:
    return Decimal(db.scalar(select(func.coalesce(func.sum(HospitalStay.total), 0)).where(_discharged(start, end))))


def _hospital_rows(db: Session, start: datetime, end: datetime) -> list[dict[str, Any]]:
    """Рядок «Стаціонар (доба)» у таблиці послуг: доби й сума виписаних за період (не прийоми)."""
    query = (
        select(Service.id, Service.name, func.sum(HospitalStay.days), func.sum(HospitalStay.total))
        .join(Service, Service.id == HospitalStay.service_id)
        .where(_discharged(start, end))
        .group_by(Service.id, Service.name)
    )
    return [
        {"service_id": service_id, "name": name, "appointments": 0, "share": 0.0, "days": int(days), "revenue": Decimal(money)}
        for service_id, name, days, money in db.execute(query)
    ]


def hospital_now(db: Session) -> int:
    return db.scalar(select(func.count(HospitalStay.id)).where(HospitalStay.status == HospitalStayStatus.ACTIVE))


def _totals(db: Session, start: datetime, end: datetime) -> dict[str, Any]:
    query = (
        select(Appointment.status, func.count(), func.coalesce(func.sum(Service.price), 0))
        .select_from(Appointment)
        .outerjoin(Service, Service.id == Appointment.service_id)
        .where(_in_period(start, end))
        .group_by(Appointment.status)
    )
    count = {status: 0 for status in AppointmentStatus}
    revenue = ZERO
    for status, number, money in db.execute(query):
        count[status] = number
        if status == AppointmentStatus.COMPLETED:
            revenue = Decimal(money)
    done = count[AppointmentStatus.COMPLETED] + count[AppointmentStatus.NO_SHOW]
    hospital = _hospital_revenue(db, start, end)
    return {
        "appointments": sum(count.values()) - sum(count[status] for status in CANCELLED_STATUSES),
        "scheduled": count[AppointmentStatus.SCHEDULED],
        "completed": count[AppointmentStatus.COMPLETED],
        "no_show": count[AppointmentStatus.NO_SHOW],
        "cancelled": sum(count[status] for status in CANCELLED_STATUSES),
        # прийоми (завершені) + стаціонар (виписані за період)
        "revenue": revenue + hospital,
        "hospital_revenue": hospital,
        "no_show_rate": percent(count[AppointmentStatus.NO_SHOW], done),
    }


def _vets(db: Session, start: datetime, end: datetime) -> list[dict[str, Any]]:
    rows = {
        vet.id: {"vet_id": vet.id, "full_name": vet.full_name, "appointments": 0, "completed": 0, "no_show": 0, "revenue": ZERO}
        for vet in db.scalars(select(User).where(User.role == UserRole.VET, User.is_active).order_by(User.full_name))
    }
    query = (
        select(Appointment.vet_id, User.full_name, Appointment.status, func.count(), func.coalesce(func.sum(Service.price), 0))
        .select_from(Appointment)
        .join(User, User.id == Appointment.vet_id)
        .outerjoin(Service, Service.id == Appointment.service_id)
        .where(_in_period(start, end), Appointment.status.not_in(CANCELLED_STATUSES))
        .group_by(Appointment.vet_id, User.full_name, Appointment.status)
    )
    for vet_id, name, status, number, money in db.execute(query):
        row = rows.setdefault(
            vet_id, {"vet_id": vet_id, "full_name": name, "appointments": 0, "completed": 0, "no_show": 0, "revenue": ZERO}
        )
        row["appointments"] += number
        if status == AppointmentStatus.COMPLETED:
            row["completed"] += number
            row["revenue"] += Decimal(money)
        elif status == AppointmentStatus.NO_SHOW:
            row["no_show"] += number
    for row in rows.values():
        row["no_show_rate"] = percent(row["no_show"], row["completed"] + row["no_show"])
    return sorted(rows.values(), key=lambda row: (-row["appointments"], row["full_name"]))


def _services(db: Session, start: datetime, end: datetime) -> list[dict[str, Any]]:
    query = (
        select(Service.id, Service.name, Appointment.status, func.count(), func.coalesce(func.sum(Service.price), 0))
        .select_from(Appointment)
        .outerjoin(Service, Service.id == Appointment.service_id)
        .where(_in_period(start, end), Appointment.status.not_in(CANCELLED_STATUSES))
        .group_by(Service.id, Service.name, Appointment.status)
    )
    rows: dict[int | None, dict[str, Any]] = {}
    for service_id, name, status, number, money in db.execute(query):
        row = rows.setdefault(
            service_id, {"service_id": service_id, "name": name or "Без послуги", "appointments": 0, "revenue": ZERO}
        )
        row["appointments"] += number
        if status == AppointmentStatus.COMPLETED:
            row["revenue"] += Decimal(money)
    total = sum(row["appointments"] for row in rows.values())
    for row in rows.values():
        row["share"] = percent(row["appointments"], total) or 0.0
    return sorted(rows.values(), key=lambda row: (-row["appointments"], row["name"]))


def summary(db: Session, date_from: date, date_to: date) -> dict[str, Any]:
    start, end = bounds(date_from, date_to)
    return {
        "date_from": date_from,
        "date_to": date_to,
        "totals": _totals(db, start, end),
        "vets": _vets(db, start, end),
        # послуги прийомів, а в кінці — стаціонар (доби й сума)
        "services": _services(db, start, end) + _hospital_rows(db, start, end),
    }


# статус — за українською назвою, як в інтерфейсі: Завершено, Заплановано, Неявка, Скасовано, Скасовано клінікою
_STATUS_ORDER = case(
    (Appointment.status == AppointmentStatus.COMPLETED, 0),
    (Appointment.status == AppointmentStatus.SCHEDULED, 1),
    (Appointment.status == AppointmentStatus.NO_SHOW, 2),
    (Appointment.status == AppointmentStatus.CANCELLED, 3),
    else_=4,
)


def list_appointments(
    db: Session,
    *,
    date_from: date | None,
    date_to: date | None,
    vet_id: int | None,
    status: AppointmentStatus | None,
    before: datetime | None = None,
    limit: int,
    offset: int,
    sort: str | None = None,
    order: str = "asc",
) -> dict[str, Any]:
    """Усі прийоми з іменами тварини, власника, лікаря й послуги; без `sort` — новіші першими (так і на дашборді)."""
    if date_from and date_to:
        bounds(date_from, date_to)  # лише перевірка, що початок не пізніше за кінець
    owner = aliased(User)
    vet = aliased(User)
    query = (
        select(
            Appointment,
            Pet.name,
            owner.full_name,
            vet.full_name,
            Service.name,
        )
        .join(Pet, Pet.id == Appointment.pet_id)
        .join(owner, owner.id == Pet.owner_id)
        .join(vet, vet.id == Appointment.vet_id)
        .outerjoin(Service, Service.id == Appointment.service_id)
        .order_by(Appointment.starts_at.desc(), Appointment.id.desc())
    )
    if date_from is not None:
        query = query.where(Appointment.starts_at >= bounds(date_from, date_from)[0])
    if date_to is not None:
        query = query.where(Appointment.starts_at < bounds(date_to, date_to)[1])
    if vet_id is not None:
        query = query.where(Appointment.vet_id == vet_id)
    if status is not None:
        query = query.where(Appointment.status == status)
    if before is not None:
        query = query.where(Appointment.starts_at < before)
    if sort is not None:
        key, nulls_last = {
            "date": (Appointment.starts_at, False),
            "pet": (Pet.name.collate(UK), False),
            "owner": (owner.full_name.collate(UK), False),
            "vet": (vet.full_name.collate(UK), False),
            "service": (Service.name.collate(UK), True),  # прийом без послуги — у кінці
            "status": (_STATUS_ORDER, False),
        }[sort]
        query = sort_by(query, key, order, Appointment.id, nulls_last=nulls_last)
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    items = [
        {
            "id": appointment.id,
            "starts_at": appointment.starts_at,
            "ends_at": appointment.ends_at,
            "status": appointment.status,
            "reason": appointment.reason,
            "pet_id": appointment.pet_id,
            "pet_name": pet_name,
            "owner_name": owner_name,
            "vet_id": appointment.vet_id,
            "vet_name": vet_name,
            "service_id": appointment.service_id,
            "service_name": service_name,
        }
        for appointment, pet_name, owner_name, vet_name, service_name in db.execute(query.limit(limit).offset(offset))
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def _period(period: str, today: date) -> tuple[date, date, date, date]:
    """Поточний і попередній періоди: (початок, кінець, початок попереднього, кінець попереднього)."""
    if period == "week":
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6), start - timedelta(days=7), start - timedelta(days=1)
    if period == "month":
        start = today.replace(day=1)
        end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
        previous_end = start - timedelta(days=1)
        return start, end, previous_end.replace(day=1), previous_end
    return (
        date(today.year, 1, 1),
        date(today.year, 12, 31),
        date(today.year - 1, 1, 1),
        date(today.year - 1, 12, 31),
    )


def _series(db: Session, start_day: date, end_day: date, start: datetime, end: datetime, monthly: bool):
    local = cast(func.timezone(scheduling.clinic_tz().key, Appointment.starts_at), Date)
    query = (
        select(local, func.count())
        .where(_in_period(start, end), Appointment.status.not_in(CANCELLED_STATUSES))
        .group_by(local)
    )
    per_day = {day: number for day, number in db.execute(query)}
    if not monthly:
        days = (end_day - start_day).days + 1
        return [{"date": day, "appointments": per_day.get(day, 0)} for day in (start_day + timedelta(days=i) for i in range(days))]
    months = [date(start_day.year, number, 1) for number in range(1, 13)]
    return [
        {"date": month, "appointments": sum(n for day, n in per_day.items() if day.month == month.month)}
        for month in months
    ]


def _reminder_counts(db: Session, start: datetime, end: datetime) -> tuple[int, int]:
    """Надіслані нагадування (за часом відправлення) і помилки доставки (за запланованим часом)."""
    sent = db.scalar(
        select(func.count())
        .select_from(Reminder)
        .where(Reminder.status == ReminderStatus.SENT, Reminder.sent_at >= start, Reminder.sent_at < end)
    )
    failed = db.scalar(
        select(func.count())
        .select_from(Reminder)
        .where(Reminder.status == ReminderStatus.FAILED, Reminder.remind_at >= start, Reminder.remind_at < end)
    )
    return sent, failed


def dashboard(db: Session, period: str) -> dict[str, Any]:
    tz = scheduling.clinic_tz()
    today = scheduling.now().astimezone(tz).date()
    date_from, date_to, previous_from, previous_to = _period(period, today)
    start, end = bounds(date_from, date_to)
    totals = _totals(db, start, end)
    before = _totals(db, *bounds(previous_from, previous_to))
    today_start, today_end = bounds(today, today)
    new_patients = db.scalar(
        select(func.count()).select_from(Pet).where(Pet.created_at >= start, Pet.created_at < end)
    )
    today_count = db.scalar(
        select(func.count()).where(_in_period(today_start, today_end), Appointment.status.not_in(CANCELLED_STATUSES))
    )
    sent, failed = _reminder_counts(db, start, end)
    sent_before, _ = _reminder_counts(db, *bounds(previous_from, previous_to))
    return {
        "period": period,
        "date_from": date_from,
        "date_to": date_to,
        "today_appointments": today_count,
        "totals": totals,
        "appointments_change": change(totals["appointments"], before["appointments"]),
        "revenue_change": change(totals["revenue"], before["revenue"]),
        "new_patients": new_patients,
        "hospital_now": hospital_now(db),
        "reminders_sent": sent,
        "reminders_failed": failed,
        "reminders_change": change(sent, sent_before),
        "granularity": "month" if period == "year" else "day",
        "series": _series(db, date_from, date_to, start, end, period == "year"),
        "services": _services(db, start, end)[:5],
        "vets": _vets(db, start, end),
        "recent": list_appointments(
            db, date_from=None, date_to=None, vet_id=None, status=None, before=today_end, limit=6, offset=0
        )["items"],
    }


def _safe(value: object) -> object:
    """Комірки, що починаються з «=», «+», «-», «@», Excel сприймає як формули."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_csv(data: dict[str, Any]) -> str:
    """Звіт у CSV з роздільником «;» (так його відкриває Excel з українською локаллю)."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    totals = data["totals"]

    def number(value: object) -> object:
        return str(value).replace(".", ",") if isinstance(value, (Decimal, float)) else value

    writer.writerow(["Звіт за період", data["date_from"].isoformat(), data["date_to"].isoformat()])
    writer.writerow([])
    for label, value in (
        ("Прийоми (без скасованих)", totals["appointments"]),
        ("Заплановано", totals["scheduled"]),
        ("Завершено", totals["completed"]),
        ("Неявки", totals["no_show"]),
        ("Скасовано", totals["cancelled"]),
        ("Дохід, грн", totals["revenue"]),
        ("  з них стаціонар, грн", totals["hospital_revenue"]),
        ("Частка неявок, %", "" if totals["no_show_rate"] is None else totals["no_show_rate"]),
    ):
        writer.writerow([label, number(value)])
    writer.writerow([])
    writer.writerow(["Лікар", "Прийоми", "Завершено", "Неявки", "Неявки, %", "Дохід, грн"])
    for vet in data["vets"]:
        rate = "" if vet["no_show_rate"] is None else vet["no_show_rate"]
        writer.writerow([_safe(vet["full_name"]), vet["appointments"], vet["completed"], vet["no_show"], number(rate), number(vet["revenue"])])
    writer.writerow([])
    writer.writerow(["Послуга", "Прийоми", "Частка, %", "Дохід, грн", "Діб (стаціонар)"])
    for service in data["services"]:
        days = service.get("days")
        if days is None:
            writer.writerow([_safe(service["name"]), service["appointments"], number(service["share"]), number(service["revenue"]), ""])
        else:
            writer.writerow([_safe(service["name"]), "", "", number(service["revenue"]), days])
    return out.getvalue()
