"""Графік лікування: процедури з призначень, дози, нічний перенос і перетини.

Окремо від scheduling.py (прийоми). Нічні години — за місцевим часом клініки.
"""

from dataclasses import dataclass
import re
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    MissedPolicy,
    Pet,
    Prescription,
    PrescriptionKind,
    ProcedureStatus,
    TreatmentPlan,
    TreatmentPlace,
    TreatmentPlanStatus,
    TreatmentProcedure,
    User,
    UserRole,
)
from app.services import drugs, pets, reminders, scheduling
from app.services.common import paginate
from app.services.errors import ConflictError, ForbiddenError, InvalidDataError, NotFoundError

MAX_PROCEDURES = 1000  # на одне призначення
MARKED = (ProcedureStatus.DONE, ProcedureStatus.SKIPPED)
# запас на розбіжність годинників і час від перегляду графіка до збереження
CLOCK_SLACK = timedelta(minutes=5)


def check_prescription(prescription) -> None:
    """Правила призначення, що залежать від часу й поєднання полів (модель або вхідна схема)."""
    if prescription.on_missed == MissedPolicy.APPEND and not prescription.interval_hours:
        raise InvalidDataError(f"«{prescription.name}»: щоб додавати пропущене в кінець курсу, вкажіть інтервал")


def check_first_dose(first_dose_at: datetime) -> None:
    if first_dose_at < scheduling.now() - CLOCK_SLACK:
        raise InvalidDataError("Дата першої процедури не може бути в минулому")


@dataclass
class Item:
    """Процедура графіка: ще не збережена або вже наявна в базі."""

    source: object  # ключ призначення: перетини шукаються лише між різними
    prescription_id: int | None
    name: str
    scheduled_at: datetime
    rescheduled: bool = False
    dose_mg: Decimal | None = None
    dose_weight_kg: Decimal | None = None
    dose_mg_per_kg: Decimal | None = None
    dosage: str | None = None

    @property
    def prescription_index(self) -> int | None:
        """Номер призначення в запиті preview; у вже збережених процедур — None."""
        kind, key = self.source if isinstance(self.source, tuple) else (None, None)
        return key if kind == "new" else None


def series(first: datetime, interval_hours: int | None, duration_days: int | None) -> list[datetime]:
    """Часи за призначенням без урахування ночі.

    Кількість = floor(duration_days × 24 / interval_hours), але не менше однієї.
    """
    first = first.astimezone(timezone.utc)
    if not interval_hours or not duration_days:
        return [first]
    count = max(1, duration_days * 24 // interval_hours)
    if count > MAX_PROCEDURES:
        raise InvalidDataError(
            f"Призначення дає понад {MAX_PROCEDURES} процедур: збільшіть інтервал або скоротіть курс"
        )
    return [first + timedelta(hours=interval_hours * k) for k in range(count)]


def night_end_for(moment: datetime) -> datetime | None:
    """Кінець нічного вікна, якщо момент у нього потрапляє; інакше None."""
    settings = get_settings()
    start, end = settings.night_start, settings.night_end
    local = moment.astimezone(scheduling.clinic_tz())
    clock: time = local.time()
    if start <= end:
        night, day = start <= clock < end, local.date()
    else:  # вікно переходить через північ
        night = clock >= start or clock < end
        day = local.date() + timedelta(days=1) if clock >= start else local.date()
    if not night:
        return None
    return datetime.combine(day, end, tzinfo=local.tzinfo).astimezone(timezone.utc)


def _number(value: Decimal) -> str:
    text = f"{value:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


def dose_formula(weight: Decimal | None, rate: Decimal | None, dose: Decimal | None) -> str | None:
    if weight is None or rate is None or dose is None:
        return None
    return f"{_number(weight)} кг × {_number(rate)} мг/кг = {_number(dose)} мг"


def dose_for(weight: Decimal | None, rate: Decimal | None) -> Decimal | None:
    """Доза в мг: менша за 1 мг — до 0,01, інакше до 0,1. None без ваги чи норми або якщо виходить 0."""
    if weight is None or rate is None:
        return None
    dose = weight * rate
    return dose.quantize(Decimal("0.01") if dose < 1 else Decimal("0.1"), ROUND_HALF_UP) or None


def build(pet: Pet, prescription, source: object) -> tuple[list[Item], list[str]]:
    """Процедури одного призначення (модель або вхідна схема) та попередження."""
    warnings: list[str] = []
    name = prescription.name
    if prescription.interval_hours and not prescription.duration_days:
        warnings.append(f"«{name}»: не вказано тривалість курсу, заплановано лише першу процедуру")

    rate = prescription.dose_mg_per_kg
    dose = dose_for(pet.weight_kg, rate)
    weight = pet.weight_kg if dose is not None else None
    if rate is not None and pet.weight_kg is None:
        warnings.append(f"«{name}»: у тварини не вказана вага, дозу не розраховано")
    elif rate is not None and dose is None:
        warnings.append(f"«{name}»: доза менша за 0,01 мг, перевірте вагу та норму")

    by_time: dict[datetime, Item] = {}
    merged = 0
    for planned in series(
        prescription.first_dose_at, prescription.interval_hours, prescription.duration_days
    ):
        moved_to = night_end_for(planned)
        at = moved_to or planned
        if at in by_time:
            merged += 1
            by_time[at].rescheduled = True
            continue
        by_time[at] = Item(
            source=source,
            prescription_id=getattr(prescription, "id", None),
            name=name,
            scheduled_at=at,
            rescheduled=moved_to is not None,
            dose_mg=dose,
            dose_weight_kg=weight,
            dose_mg_per_kg=rate if dose is not None else None,
            dosage=prescription.dosage,
        )
    if merged:
        warnings.append(
            f"«{name}»: після перенесення з нічних годин процедури збіглися, "
            f"прибрано дублікатів: {merged}"
        )
    return sorted(by_time.values(), key=lambda item: item.scheduled_at), warnings


def _free_time(item: Item, start: datetime, others: list[Item], step: timedelta) -> datetime | None:
    """Найближчий денний час від start у напрямку step без перетинів."""
    moment = start
    gap = abs(step)
    for _ in range(len(others) + 1):
        near = [
            o.scheduled_at
            for o in others
            if o.source != item.source and abs(o.scheduled_at - moment) < gap
        ]
        if not near:
            return None if night_end_for(moment) else moment
        moment = (max(near) if step > timedelta() else min(near)) + step
    return None


def find_conflicts(new: list[Item], existing: list[Item]) -> list[dict]:
    """Пари процедур різних призначень, між якими менше PROCEDURE_MIN_GAP_MINUTES.

    Час не змінюється: для пізнішої процедури лише пропонується зсув.
    """
    gap = timedelta(minutes=get_settings().procedure_min_gap_minutes)
    everything = sorted(new + existing, key=lambda item: item.scheduled_at)
    new_ids = {id(item) for item in new}
    conflicts = []
    for index, first in enumerate(everything):
        for second in everything[index + 1 :]:
            if second.scheduled_at - first.scheduled_at >= gap:
                break
            if first.source == second.source or not ({id(first), id(second)} & new_ids):
                continue
            # пропонуємо рухати нову процедуру, а не вже збережену
            moving, fixed = (second, first) if id(second) in new_ids else (first, second)
            others = [o for o in everything if o is not moving]
            suggested = _free_time(moving, fixed.scheduled_at + gap, others, gap) or _free_time(
                moving, fixed.scheduled_at - gap, others, -gap
            )
            conflicts.append(
                {
                    "first": first,
                    "second": second,
                    "gap_minutes": int((second.scheduled_at - first.scheduled_at).total_seconds() // 60),
                    "move": moving,
                    "suggested_at": suggested,
                    "shift_minutes": None
                    if suggested is None
                    else int((suggested - moving.scheduled_at).total_seconds() // 60),
                }
            )
    return conflicts


def _planned_for_pet(db: Session, pet_id: int) -> list[Item]:
    query = (
        select(TreatmentProcedure)
        .join(TreatmentPlan)
        .where(
            TreatmentPlan.pet_id == pet_id,
            TreatmentPlan.status == TreatmentPlanStatus.ACTIVE,
            TreatmentProcedure.status == ProcedureStatus.PLANNED,
            TreatmentProcedure.scheduled_at > scheduling.now() - timedelta(days=1),
        )
    )
    return [
        Item(
            source=("saved", row.prescription_id or -row.id),
            prescription_id=row.prescription_id,
            name=row.name,
            scheduled_at=row.scheduled_at,
            rescheduled=row.rescheduled,
        )
        for row in db.scalars(query)
    ]


def allergy_warnings(pet: Pet, name: str) -> list[str]:
    """Алергія збігається з назвою або є в ній окремим словом («пеніцилін G»), без урахування регістру."""
    return [
        f"Алергія: у тварини алергія на «{allergy}», а призначено «{name}»"
        for allergy in pet.allergies
        if re.search(rf"(?<!\w){re.escape(allergy.casefold())}(?!\w)", name.casefold())
    ]


def preview(db: Session, actor: User, pet_id: int, prescriptions: list, hospital_input=None) -> dict:
    """Графік без збереження: процедури, конфлікти та попередження.

    Якщо є призначення «у стаціонарі» — ще й стаціонар: дати (з форми або типові), доби й вартість;
    попередження про процедури «вдома» в період стаціонару.
    """
    from app.services import hospital

    pet = pets.get_pet(db, actor, pet_id)
    items: list[Item] = []
    warnings: list[str] = []
    linked: list[dict] = []
    for index, prescription in enumerate(prescriptions):
        check_first_dose(prescription.first_dose_at)
        check_prescription(prescription)
        warnings += allergy_warnings(pet, prescription.name)
        drug = drugs.linked_drug(db, prescription.kind, prescription.drug_id)
        if drug is not None:
            # склад з довідника й збіги з алергіями; підтвердження складу лікарем однаково потрібне
            linked.append({"prescription_index": index, "drug": drug, "matches": drugs.allergen_matches(pet, drug)})
            warnings += drugs.match_warnings(pet, drug)
        built, notes = build(pet, prescription, ("new", index))
        items += built
        warnings += notes
    items.sort(key=lambda item: item.scheduled_at)
    stay = None
    # вакцинація (місце None) не входить у стаціонар і не дає попереджень про його період
    def place(item):
        prescription = prescriptions[item.prescription_index]
        return None if prescription.kind == PrescriptionKind.VACCINATION else prescription.place

    placed = [(item.name, item.scheduled_at, place(item)) for item in items]
    clinic = [at for _, at, place in placed if place == TreatmentPlace.CLINIC]
    if clinic:
        admitted_at, discharge_at = (
            (hospital_input.admitted_at, hospital_input.planned_discharge_at) if hospital_input else hospital.defaults(clinic)
        )
        stay = hospital.estimate(db, admitted_at, discharge_at)
        warnings += hospital.period_warnings(placed, admitted_at, discharge_at)
        current = hospital.active_stay(db, pet_id)
        if current is not None:
            warnings.append(
                f"Тварина вже в стаціонарі за планом «{current.plan.title}»: такий план не збережеться, "
                "поки її не виписано"
            )
    return {
        "procedures": items,
        "conflicts": find_conflicts(items, _planned_for_pet(db, pet_id)),
        "warnings": list(dict.fromkeys(warnings)),
        "drugs": linked,
        "hospital": stay,
    }


def _procedure(plan: TreatmentPlan, prescription: Prescription, item: Item) -> TreatmentProcedure:
    return TreatmentProcedure(
        plan=plan,
        prescription=prescription,
        name=item.name,
        scheduled_at=item.scheduled_at,
        rescheduled=item.rescheduled,
        dose_mg=item.dose_mg,
        dose_weight_kg=item.dose_weight_kg,
        dose_mg_per_kg=item.dose_mg_per_kg,
        place=prescription.place,
    )


def generate(db: Session, plan: TreatmentPlan, prescription: Prescription) -> None:
    """Повний графік нового призначення."""
    items, _ = build(db.get(Pet, plan.pet_id), prescription, prescription.id)
    db.add_all(_procedure(plan, prescription, item) for item in items)
    db.flush()
    sync_status(db, plan)
    reminders.sync_plan(db, plan)


def regenerate(db: Session, plan: TreatmentPlan, prescription: Prescription) -> None:
    """Після зміни призначення замінює лише майбутні PLANNED процедури.

    DONE, SKIPPED і прострочені PLANNED лишаються як були. Процедури, додані замість пропущених,
    додаються знову — після нового кінця курсу.
    """
    current = scheduling.now()
    saved = db.scalars(
        select(TreatmentProcedure)
        .where(TreatmentProcedure.prescription_id == prescription.id)
        .with_for_update()
    ).all()
    kept_times = set()
    replaced = {row.replaces_id for row in saved if row.replaces_id is not None}
    for row in saved:
        if row.status == ProcedureStatus.PLANNED and row.scheduled_at > current:
            db.delete(row)
        else:
            kept_times.add(row.scheduled_at)
            replaced.discard(row.replaces_id)
    db.flush()
    items, _ = build(db.get(Pet, plan.pet_id), prescription, prescription.id)
    db.add_all(
        _procedure(plan, prescription, item)
        for item in items
        if item.scheduled_at > current and item.scheduled_at not in kept_times
    )
    db.flush()
    if prescription.on_missed == MissedPolicy.APPEND:
        for row in sorted(saved, key=lambda item: item.scheduled_at):
            if row.id in replaced:
                append_missed(db, row)
    sync_status(db, plan)
    reminders.sync_plan(db, plan)


def append_missed(db: Session, missed: TreatmentProcedure) -> TreatmentProcedure:
    """Одна процедура після останньої в призначенні, з тим самим інтервалом (і нічним переносом)."""
    prescription = missed.prescription
    step = timedelta(hours=prescription.interval_hours)
    last = db.scalar(
        select(func.max(TreatmentProcedure.scheduled_at)).where(
            TreatmentProcedure.prescription_id == prescription.id
        )
    )
    planned = last + step
    # пропуск останньої дози могли відмітити пізно: у минуле нічого не додаємо
    while (night_end_for(planned) or planned) <= scheduling.now():
        planned += step
    moved_to = night_end_for(planned)
    pet = db.get(Pet, missed.plan.pet_id)
    dose = dose_for(pet.weight_kg, prescription.dose_mg_per_kg)
    extra = TreatmentProcedure(
        plan=missed.plan,
        prescription=prescription,
        name=prescription.name,
        scheduled_at=moved_to or planned,
        rescheduled=moved_to is not None,
        dose_mg=dose,
        dose_weight_kg=pet.weight_kg if dose is not None else None,
        dose_mg_per_kg=prescription.dose_mg_per_kg if dose is not None else None,
        place=prescription.place,
        replaces_id=missed.id,
    )
    db.add(extra)
    db.flush()
    return extra


def remove_appended(db: Session, extra: TreatmentProcedure) -> None:
    """Прибирає додану процедуру. Щоб у курсі не лишилося проміжку, зникає найпізніша з доданих."""
    latest = db.scalar(
        select(TreatmentProcedure)
        .where(
            TreatmentProcedure.prescription_id == extra.prescription_id,
            TreatmentProcedure.replaces_id.is_not(None),
            TreatmentProcedure.status == ProcedureStatus.PLANNED,
        )
        .order_by(TreatmentProcedure.scheduled_at.desc())
        .limit(1)
    )
    inherited = latest.replaces_id
    db.delete(latest)
    db.flush()
    if latest is not extra:
        extra.replaces_id = inherited
        db.flush()


def sync_status(db: Session, plan: TreatmentPlan) -> None:
    """План завершено, коли невідмічених процедур не лишилось; з'явились знову — план активний.

    Скасованого й достроково завершеного лікарем не змінює. Після commit потрібен `reminders.send_notices`.
    """
    if plan.status == TreatmentPlanStatus.CANCELLED or plan.close_reason is not None:
        return
    db.flush()
    left = has_status(db, plan, ProcedureStatus.PLANNED)
    if plan.status == TreatmentPlanStatus.ACTIVE and not left and has_status(db, plan, *MARKED):
        plan.status = TreatmentPlanStatus.COMPLETED
        db.flush()
        reminders.notify_plan_completed(db, plan)
    elif plan.status == TreatmentPlanStatus.COMPLETED and left:
        plan.status = TreatmentPlanStatus.ACTIVE
        db.flush()
        reminders.drop_plan_notice(db, plan)


def has_status(db: Session, plan: TreatmentPlan, *statuses: ProcedureStatus) -> bool:
    query = select(TreatmentProcedure.id).where(
        TreatmentProcedure.plan_id == plan.id, TreatmentProcedure.status.in_(statuses)
    )
    return db.scalar(query.limit(1)) is not None


def cancel_unmarked(db: Session, plan: TreatmentPlan) -> None:
    """Скасований чи достроково завершений план: невідмічені процедури скасовано, відмічені лишаються в історії."""
    db.execute(
        update(TreatmentProcedure)
        .where(TreatmentProcedure.plan_id == plan.id, TreatmentProcedure.status == ProcedureStatus.PLANNED)
        .values(status=ProcedureStatus.CANCELLED)
        .execution_options(synchronize_session="fetch")
    )
    db.flush()


def has_unmarked_future(db: Session, prescription: Prescription) -> bool:
    """Чи є в призначення невідмічені (PLANNED) майбутні процедури."""
    return (
        db.scalar(
            select(TreatmentProcedure.id)
            .where(
                TreatmentProcedure.prescription_id == prescription.id,
                TreatmentProcedure.status == ProcedureStatus.PLANNED,
                TreatmentProcedure.scheduled_at > scheduling.now(),
            )
            .limit(1)
        )
        is not None
    )


def move_unmarked(db: Session, prescription: Prescription) -> None:
    """Переносить на нове місце лише невідмічені процедури; DONE і SKIPPED не змінюються."""
    db.execute(
        update(TreatmentProcedure)
        .where(
            TreatmentProcedure.prescription_id == prescription.id,
            TreatmentProcedure.status == ProcedureStatus.PLANNED,
        )
        .values(place=prescription.place)
        .execution_options(synchronize_session="fetch")
    )
    db.flush()


def recalculate_doses(db: Session, pet: Pet) -> None:
    """Після зміни ваги оновлює дози лише майбутніх PLANNED процедур тварини."""
    query = (
        select(TreatmentProcedure, Prescription.dose_mg_per_kg)
        .join(Prescription, TreatmentProcedure.prescription_id == Prescription.id)
        .join(TreatmentPlan, TreatmentProcedure.plan_id == TreatmentPlan.id)
        .where(
            TreatmentPlan.pet_id == pet.id,
            Prescription.dose_mg_per_kg.is_not(None),
            TreatmentProcedure.status == ProcedureStatus.PLANNED,
            TreatmentProcedure.scheduled_at > scheduling.now(),
        )
        # щоб одночасна відмітка DONE не отримала нову дозу
        .with_for_update(of=TreatmentProcedure)
    )
    changed = list(db.execute(query))
    for procedure, rate in changed:
        dose = dose_for(pet.weight_kg, rate)
        procedure.dose_mg = dose
        procedure.dose_weight_kg = pet.weight_kg if dose is not None else None
        procedure.dose_mg_per_kg = rate if dose is not None else None
    db.flush()
    # у тексті нагадування є доза
    for plan in {procedure.plan for procedure, _ in changed}:
        reminders.sync_plan(db, plan, [procedure for procedure, _ in changed if procedure.plan is plan])


def has_history(db: Session, *criteria) -> bool:
    """Чи є виконані або пропущені процедури за умовою."""
    query = select(TreatmentProcedure.id).where(
        TreatmentProcedure.status.in_(MARKED), *criteria
    )
    return db.scalar(query.limit(1)) is not None


def _visible(actor: User):
    query = select(TreatmentProcedure).join(TreatmentPlan)
    return pets.limit_to_owner(query, TreatmentPlan, actor)


def list_procedures(
    db: Session,
    actor: User,
    *,
    day: date | None,
    pet_id: int | None,
    plan_id: int | None,
    plan_status: list[TreatmentPlanStatus] | None,
    limit: int,
    offset: int,
):
    query = _visible(actor).order_by(TreatmentProcedure.scheduled_at, TreatmentProcedure.id)
    if day is not None:
        start = datetime.combine(day, time(), tzinfo=scheduling.clinic_tz())
        end = datetime.combine(day + timedelta(days=1), time(), tzinfo=scheduling.clinic_tz())
        query = query.where(
            TreatmentProcedure.scheduled_at >= start, TreatmentProcedure.scheduled_at < end
        )
    if pet_id is not None:
        query = query.where(TreatmentPlan.pet_id == pet_id)
    if plan_id is not None:
        query = query.where(TreatmentPlan.id == plan_id)
    if plan_status:
        query = query.where(TreatmentPlan.status.in_(plan_status))
    return paginate(db, query, limit, offset)


def _owner_can_change(procedure: TreatmentProcedure, actor: User) -> None:
    """Власник змінює свою відмітку до 23:59 наступного дня після `scheduled_at` (за часом клініки)."""
    if procedure.completed_by_id not in (None, actor.id):
        raise ForbiddenError("Відмітку поставив інший користувач")
    tz = scheduling.clinic_tz()
    last_day = procedure.scheduled_at.astimezone(tz).date() + timedelta(days=1)
    if scheduling.now().astimezone(tz).date() > last_day:
        raise InvalidDataError("Відмітку вже не можна змінити")


def _replacement(db: Session, procedure: TreatmentProcedure) -> TreatmentProcedure | None:
    """Процедура, додана в кінець курсу замість цієї пропущеної."""
    return db.scalar(select(TreatmentProcedure).where(TreatmentProcedure.replaces_id == procedure.id))


def _sync_missed(db: Session, procedure: TreatmentProcedure) -> None:
    """«Якщо пропущено: додати в кінець курсу»: пропуск додає одну процедуру, зняття пропуску її прибирає."""
    extra = _replacement(db, procedure)
    if procedure.status != ProcedureStatus.SKIPPED:
        if extra is not None:
            remove_appended(db, extra)
        return
    prescription = procedure.prescription
    if (
        extra is None
        and prescription is not None
        and prescription.on_missed == MissedPolicy.APPEND
        and prescription.interval_hours
    ):
        append_missed(db, procedure)


def mark(
    db: Session,
    actor: User,
    procedure_id: int,
    status: ProcedureStatus,
    completed_at: datetime | None,
) -> TreatmentProcedure:
    """DONE, SKIPPED або PLANNED (скасувати відмітку).

    «Вдома» відмічає й виправляє лише власник тварини (до 23:59 наступного дня після `scheduled_at`),
    «у стаціонарі» — лише лікар, у якого тварина пацієнт. Процедуру пізнішого дня відмітити не можна нікому.
    Відмітка останньої процедури завершує план, скасована відмітка знову робить його активним.
    """
    procedure = db.scalar(
        # подвійне натискання не має додати дві процедури замість однієї пропущеної
        _visible(actor).where(TreatmentProcedure.id == procedure_id).with_for_update(of=TreatmentProcedure)
    )
    if procedure is None:
        raise NotFoundError("Процедуру не знайдено")
    if actor.role == UserRole.ADMIN:
        raise ForbiddenError("Адміністратор лише переглядає процедури")
    if procedure.owner_marks:
        if actor.role != UserRole.OWNER:
            raise ForbiddenError("Процедуру, що виконується вдома, відмічає лише власник")
    elif actor.role != UserRole.VET:
        raise ForbiddenError(
            "Щеплення відмічає лише лікар" if procedure.is_vaccination else "Процедуру «у стаціонарі» відмічає лише лікар"
        )
    if procedure.plan.status == TreatmentPlanStatus.CANCELLED:
        raise ConflictError("План лікування скасовано")
    if procedure.plan.close_reason is not None:
        raise ConflictError("План лікування завершено достроково, відмітки вже не змінюються")
    marked = procedure.status != ProcedureStatus.PLANNED
    day = scheduling.local_day(procedure.scheduled_at)
    # раніше поставлену наперед відмітку скасувати можна
    if status != ProcedureStatus.PLANNED and day > scheduling.local_day(scheduling.now()):
        raise InvalidDataError(f"Процедуру заплановано на {day:%d.%m}: наперед відмічати не можна")
    if status != ProcedureStatus.SKIPPED:
        extra = _replacement(db, procedure)
        if extra is not None and extra.status in MARKED:
            raise ConflictError("Додану замість цієї процедуру вже відмічено: спершу скасуйте ту відмітку")
    if marked and actor.role == UserRole.OWNER:
        _owner_can_change(procedure, actor)
    if status == ProcedureStatus.PLANNED:
        if not marked:
            raise InvalidDataError("Процедуру ще не відмічено")
        if completed_at is not None:
            raise InvalidDataError("Скасування відмітки не має часу виконання")
        procedure.status = status
        procedure.completed_at = None
        procedure.completed_by_id = None
        db.flush()
        _sync_missed(db, procedure)
        sync_status(db, procedure.plan)
        reminders.sync_plan(db, procedure.plan)
        return procedure
    current = scheduling.now()
    # невеликий запас на розбіжність годинників клієнта й сервера
    if completed_at is not None and completed_at > current + timedelta(minutes=5):
        raise InvalidDataError("Час виконання не може бути в майбутньому")
    procedure.status = status
    procedure.completed_at = completed_at or current
    procedure.completed_by_id = actor.id
    db.flush()
    _sync_missed(db, procedure)
    sync_status(db, procedure.plan)
    reminders.sync_plan(db, procedure.plan)
    return procedure
