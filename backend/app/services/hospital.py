"""Стаціонар: госпіталізація за планом лікування, оплата за добу, виписка.

Стаціонар з'являється, коли в плані є призначення «у стаціонарі» (`TreatmentPlace.CLINIC`).
Ціна доби — знімок ціни активної послуги з типом HOSPITAL («Стаціонар (доба)») на момент госпіталізації.
Діб до оплати — кількість ночей: max(1, дата виписки − дата госпіталізації) у календарних днях за часом
клініки (госпіталізація й виписка в один день — 1 доба); виписка ще до госпіталізації — 0 діб.
Орієнтовна виписка за замовчуванням — 10:00 наступного дня після останньої процедури «у стаціонарі».
Сервіс робить `flush`; звістки власнику надсилає роутер після commit (`reminders.send_notices(plan_id=…)`).
"""

from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Literal

from sqlalchemy import false, select
from sqlalchemy.orm import Session

from app.models import (
    HospitalStay,
    HospitalStayStatus,
    Pet,
    ProcedureStatus,
    RecordType,
    ReminderKind,
    Service,
    TreatmentPlace,
    TreatmentPlan,
    TreatmentProcedure,
    User,
    UserRole,
)
from app.services import pets, reminders, scheduling
from app.services.common import paginate
from app.services.errors import ConflictError, ForbiddenError, InvalidDataError, NotFoundError

# госпіталізація за замовчуванням — за 30 хв до першої процедури «у стаціонарі»
ADMIT_BEFORE = timedelta(minutes=30)
# орієнтовна виписка за замовчуванням — о 10:00 наступного дня після останньої процедури «у стаціонарі»
DISCHARGE_TIME = time(10, 0)
CENT = Decimal("0.01")

Remaining = Literal["home", "cancel"]


def days_between(start: datetime, end: datetime) -> int:
    """Діб до оплати — кількість ночей: календарні дні між датами (час клініки), щонайменше одна.

    Виписка до госпіталізації (госпіталізацію скасовано) — 0.
    """
    if end < start:
        return 0
    return max(1, (scheduling.local_day(end) - scheduling.local_day(start)).days)


def charge(price_per_day: Decimal, start: datetime, end: datetime) -> tuple[int, Decimal]:
    days = days_between(start, end)
    return days, (price_per_day * days).quantize(CENT)


def current_charge(stay: HospitalStay) -> tuple[int, Decimal]:
    """Для виписаного — підсумок, для активного — як якби виписали зараз."""
    if stay.status == HospitalStayStatus.DISCHARGED:
        return stay.days, stay.total
    return charge(stay.price_per_day, stay.admitted_at, scheduling.now())


def remaining(stay: HospitalStay, after: datetime | None = None) -> list[TreatmentProcedure]:
    """Невідмічені процедури «у стаціонарі» плану, що мають відбутися після `after` (типово — зараз)."""
    moment = after or scheduling.now()
    return [
        procedure
        for procedure in stay.plan.procedures
        if procedure.status == ProcedureStatus.PLANNED
        and procedure.in_hospital
        and procedure.scheduled_at > moment
    ]


def hospital_service(db: Session) -> Service:
    service = db.scalar(
        select(Service)
        .where(Service.record_type == RecordType.HOSPITAL, Service.is_active)
        .order_by(Service.id)
        .limit(1)
    )
    if service is None:
        raise InvalidDataError(
            "Послугу «Стаціонар (доба)» вимкнено: увімкніть її в «Послугах», щоб призначити процедури «у стаціонарі»"
        )
    return service


def defaults(times: list[datetime]) -> tuple[datetime, datetime]:
    """Госпіталізація — за 30 хв до першої процедури «у стаціонарі», виписка — о 10:00 наступного дня
    після останньої (час клініки). Тоді діб = кількість днів із процедурами."""
    day = scheduling.local_day(max(times)) + timedelta(days=1)
    discharge = datetime.combine(day, DISCHARGE_TIME, scheduling.clinic_tz())
    return min(times) - ADMIT_BEFORE, discharge.astimezone(timezone.utc)


def check_period(admitted_at: datetime, planned_discharge_at: datetime) -> None:
    if planned_discharge_at <= admitted_at:
        raise InvalidDataError("Орієнтовна виписка має бути пізніше за госпіталізацію")


def period_warnings(items: list[tuple[str, datetime, TreatmentPlace | None]], admitted_at: datetime, discharge_at: datetime) -> list[str]:
    """Попередження графіка: процедура «вдома», коли тварина в стаціонарі, і «у стаціонарі» поза ним.

    Місце None — вакцинація: щеплення робить лікар, у період стаціонару воно не входить і попереджень не дає.

    Одне попередження на назву призначення: перша така процедура й скільки ще.
    """
    found: dict[tuple[str, str], list[datetime]] = {}
    for name, at, place in sorted(items, key=lambda item: item[1]):
        inside = admitted_at <= at <= discharge_at
        if place == TreatmentPlace.HOME and inside:
            found.setdefault((name, "home"), []).append(at)
        elif place == TreatmentPlace.CLINIC and at < admitted_at:
            found.setdefault((name, "before"), []).append(at)
        elif place == TreatmentPlace.CLINIC and at > discharge_at:
            found.setdefault((name, "after"), []).append(at)
    text = {
        "home": "тварина в цей час у стаціонарі",
        "before": "процедура «у стаціонарі» раніше за госпіталізацію",
        "after": "процедура «у стаціонарі» пізніше за орієнтовну виписку",
    }
    warnings = []
    for (name, reason), moments in found.items():
        day, clock = reminders.when(moments[0])
        more = f" (і ще {len(moments) - 1})" if len(moments) > 1 else ""
        warnings.append(f"«{name}» {day} о {clock}{more}: {text[reason]}")
    return warnings


def estimate(db: Session, admitted_at: datetime, planned_discharge_at: datetime) -> dict:
    """Орієнтовна кількість діб і вартість для попереднього перегляду (ціна — поточна ціна послуги)."""
    check_period(admitted_at, planned_discharge_at)
    price = hospital_service(db).price
    days, total = charge(price, admitted_at, planned_discharge_at)
    return {
        "admitted_at": admitted_at,
        "planned_discharge_at": planned_discharge_at,
        "price_per_day": price,
        "days": days,
        "total": total,
    }


def active_stay(db: Session, pet_id: int) -> HospitalStay | None:
    return db.scalar(
        select(HospitalStay).where(HospitalStay.pet_id == pet_id, HospitalStay.status == HospitalStayStatus.ACTIVE)
    )


def check_can_admit(db: Session, pet_id: int) -> None:
    current = active_stay(db, pet_id)
    if current is not None:
        raise ConflictError(
            f"Тварина вже в стаціонарі за планом «{current.plan.title}»: "
            "додайте призначення до того плану або спершу випишіть тварину"
        )


def admit(db: Session, plan: TreatmentPlan, admitted_at: datetime, planned_discharge_at: datetime) -> HospitalStay:
    """Госпіталізація за планом; ціна доби фіксується зараз і далі не змінюється."""
    check_period(admitted_at, planned_discharge_at)
    check_can_admit(db, plan.pet_id)
    service = hospital_service(db)
    stay = HospitalStay(
        plan=plan,
        pet_id=plan.pet_id,
        vet_id=plan.vet_id,
        service_id=service.id,
        price_per_day=service.price,
        admitted_at=admitted_at,
        planned_discharge_at=planned_discharge_at,
    )
    db.add(stay)
    db.flush()
    _notify_admitted(db, stay)
    return stay


def check_readmission(plan: TreatmentPlan) -> None:
    """Перед тим як додати призначення «у стаціонарі» до плану, з якого тварину вже виписали."""
    stay = plan.hospital_stay
    if stay is not None and stay.status == HospitalStayStatus.DISCHARGED:
        raise InvalidDataError(
            "Тварину вже виписано зі стаціонару за цим планом: для нового перебування створіть новий план"
        )


def sync_plan(db: Session, plan: TreatmentPlan) -> None:
    """Після зміни призначень відкритого плану.

    Жодного призначення «у стаціонарі» не лишилося — активний стаціонар виписується з підрахунком на цей момент.
    З'явилися майбутні процедури «у стаціонарі», а стаціонару ще не було — госпіталізація з типовими датами.
    """
    db.flush()
    db.refresh(plan, ["prescriptions", "procedures", "hospital_stay"])
    stay = plan.hospital_stay
    clinic = any(prescription.in_hospital for prescription in plan.prescriptions)
    if stay is not None and stay.status == HospitalStayStatus.ACTIVE and not clinic:
        discharge(db, stay, scheduling.now(), None)
    elif stay is None and clinic:
        now = scheduling.now()
        times = [
            procedure.scheduled_at
            for procedure in plan.procedures
            if procedure.in_hospital
            and procedure.status == ProcedureStatus.PLANNED
            and procedure.scheduled_at > now
        ]
        if times:
            admit(db, plan, *defaults(times))


def discharge(db: Session, stay: HospitalStay, at: datetime, choice: Remaining | None) -> HospitalStay:
    """Виписка: доби й сума на момент `at`; невідмічені процедури «у стаціонарі» після виписки —
    «вдома» (`home`) або скасовано (`cancel`). Якщо таких немає, вибір не потрібен."""
    from app.services import treatment_schedule

    if stay.status != HospitalStayStatus.ACTIVE:
        raise ConflictError("Тварину вже виписано зі стаціонару")
    plan = stay.plan
    left = remaining(stay, at)
    if left and choice is None:
        raise InvalidDataError(
            "Після виписки лишаються процедури «у стаціонарі»: оберіть, перевести їх «вдома» чи скасувати"
        )
    moved = set()
    for procedure in left:
        if choice == "home":
            procedure.place = TreatmentPlace.HOME
            moved.add(procedure.prescription_id)
        else:
            procedure.status = ProcedureStatus.CANCELLED
    # призначення, чиї майбутні процедури тепер «вдома», теж «вдома»: щоб форма й нагадування були правильні
    for prescription in plan.prescriptions:
        if prescription.id in moved:
            prescription.place = TreatmentPlace.HOME
    stay.days, stay.total = charge(stay.price_per_day, stay.admitted_at, at)
    stay.discharged_at = at
    stay.status = HospitalStayStatus.DISCHARGED
    db.flush()
    _notify_discharged(db, stay)
    treatment_schedule.sync_status(db, plan)
    reminders.sync_plan(db, plan)
    return stay


def discharge_on_close(db: Session, plan: TreatmentPlan) -> None:
    """План скасовано або завершено достроково: тварину виписано в цей момент (процедури вже скасовані)."""
    stay = plan.hospital_stay
    if stay is not None and stay.status == HospitalStayStatus.ACTIVE:
        discharge(db, stay, scheduling.now(), "cancel")


# ---- доступ і маршрути ----


def _visible(query, actor: User):
    if actor.role == UserRole.VET:
        return query.where(HospitalStay.pet_id.in_(pets.patient_ids(actor)))
    if actor.role == UserRole.OWNER:
        # власник бачить стаціонар лише в складі плану своєї тварини
        return query.where(false())
    return query


def get_stay(db: Session, actor: User, stay_id: int) -> HospitalStay:
    stay = db.scalar(_visible(select(HospitalStay).where(HospitalStay.id == stay_id), actor))
    if stay is None:
        raise NotFoundError("Стаціонар не знайдено")
    return stay


def list_stays(db: Session, actor: User, *, active: bool | None, limit: int, offset: int):
    """Лікар — стаціонар своїх пацієнтів, адміністратор — усіх. Активні: спершу ті, кого вже час виписати."""
    query = _visible(select(HospitalStay), actor)
    if active is not None:
        status = HospitalStayStatus.ACTIVE if active else HospitalStayStatus.DISCHARGED
        query = query.where(HospitalStay.status == status)
    query = query.order_by(HospitalStay.planned_discharge_at, HospitalStay.id)
    return paginate(db, query, limit, offset)


def update_stay(db: Session, actor: User, stay_id: int, planned_discharge_at: datetime) -> HospitalStay:
    stay = get_stay(db, actor, stay_id)
    if stay.vet_id != actor.id:
        raise ForbiddenError("Орієнтовну виписку змінює лише лікар, який призначив стаціонар")
    if stay.status != HospitalStayStatus.ACTIVE:
        raise ConflictError("Тварину вже виписано зі стаціонару")
    check_period(stay.admitted_at, planned_discharge_at)
    stay.planned_discharge_at = planned_discharge_at
    db.flush()
    return stay


def discharge_stay(db: Session, actor: User, stay_id: int, choice: Remaining | None) -> HospitalStay:
    """Виписати може будь-який лікар, у якого тварина пацієнт (як і змінювати план)."""
    stay = get_stay(db, actor, stay_id)
    return discharge(db, stay, scheduling.now(), choice)


# ---- звістки власнику ----


def days_word(days: int) -> str:
    if days % 10 == 1 and days % 100 != 11:
        return "доба"
    if 2 <= days % 10 <= 4 and not 12 <= days % 100 <= 14:
        return "доби"
    return "діб"


def money(value: Decimal) -> str:
    """«1 350» або «1 350,50» — як ціни в інтерфейсі."""
    whole, _, cents = f"{value.quantize(CENT):.2f}".partition(".")
    grouped = f"{int(whole):,}".replace(",", " ")
    return grouped if cents == "00" else f"{grouped},{cents}"


def _notify_admitted(db: Session, stay: HospitalStay) -> None:
    pet = db.get(Pet, stay.pet_id)
    day, clock = reminders.when(stay.planned_discharge_at)
    reminders.notice(
        db,
        pet,
        ReminderKind.HOSPITAL_ADMITTED,
        f"{pet.name} госпіталізовано",
        f"Орієнтовна виписка — {day} о {clock}",
        scheduling.now(),
        plan_id=stay.plan_id,
    )


def _notify_discharged(db: Session, stay: HospitalStay) -> None:
    pet = db.get(Pet, stay.pet_id)
    if stay.days == 0:
        title, details = f"{pet.name}: госпіталізацію скасовано", "Тварина не перебувала в стаціонарі, оплати немає"
    else:
        title = f"{pet.name} можна забрати"
        details = f"Перебування: {stay.days} {days_word(stay.days)}, {money(stay.total)} грн"
    reminders.notice(db, pet, ReminderKind.HOSPITAL_DISCHARGED, title, details, scheduling.now(), plan_id=stay.plan_id)
