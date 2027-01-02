"""Нагадування власнику, якщо він кілька доз поспіль не відмічає процедури «вдома».

Правило задає лікар у призначенні (`unmarked_alert`, `unmarked_threshold`), перевіряє планувальник
раз на `CHECK_MINUTES`. Доза «невідмічена», якщо вона PLANNED і минуло щонайменше `UNMARKED_GRACE`
від її часу. Серія — останні поспіль невідмічені дози від найновішої назад; DONE чи SKIPPED її обриває.
Про одну серію нагадуємо один раз: `unmarked_alert_sent_for` — найновіша доза серії, про яку вже надіслано.
"""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.models import (
    Pet,
    Prescription,
    PrescriptionKind,
    ProcedureStatus,
    ReminderKind,
    TreatmentPlace,
    TreatmentPlan,
    TreatmentPlanStatus,
    TreatmentProcedure,
    User,
)
from app.services import reminders, scheduling
from app.services.names import genitive

UNMARKED_GRACE = timedelta(hours=3)
CHECK_MINUTES = 15
# кнопок «Виконано» / «Пропущено» в Telegram і доз у тексті — не більше
MAX_DOSES = 10
MARKED = (ProcedureStatus.DONE, ProcedureStatus.SKIPPED)


def series(procedures: list[TreatmentProcedure], now: datetime) -> list[TreatmentProcedure]:
    """Невідмічені дози поспіль, від найновішої минулої. `procedures` — дози «вдома» одного призначення.

    Дози, у яких ще не минув `UNMARKED_GRACE`, не рахуються й серію не обривають; скасовані — теж.
    """
    found = []
    past = [item for item in procedures if item.scheduled_at <= now]
    for item in sorted(past, key=lambda entry: (entry.scheduled_at, entry.id), reverse=True):
        if item.status in MARKED:
            break
        if item.status == ProcedureStatus.PLANNED and now - item.scheduled_at >= UNMARKED_GRACE:
            found.append(item)
    return found


def _home_doses(db: Session, prescription_id: int) -> list[TreatmentProcedure]:
    return list(
        db.scalars(
            select(TreatmentProcedure).where(
                TreatmentProcedure.prescription_id == prescription_id,
                TreatmentProcedure.place == TreatmentPlace.HOME,
            )
        )
    )


def _due(prescription: Prescription, found: list[TreatmentProcedure]) -> bool:
    """Поріг досягнуто, і про цю серію ще не надсилали."""
    return len(found) >= prescription.unmarked_threshold and prescription.unmarked_alert_sent_for not in {
        item.id for item in found
    }


def _doses_word(count: int) -> str:
    units, tens = count % 10, count % 100
    if units == 1 and tens != 11:
        return "доза"
    if 2 <= units <= 4 and not 12 <= tens <= 14:
        return "дози"
    return "доз"


def dose_list(found: list[TreatmentProcedure]) -> str:
    """«28.12 о 08:00, 28.12 о 20:00» — від найстарішої, не більше MAX_DOSES."""
    shown = sorted(found[:MAX_DOSES], key=lambda item: item.scheduled_at)
    text = ", ".join("{} о {}".format(*reminders.when(item.scheduled_at)) for item in shown)
    return text + (f" і ще {len(found) - MAX_DOSES}" if len(found) > MAX_DOSES else "")


def message(prescription: Prescription, pet: Pet, found: list[TreatmentProcedure]) -> tuple[str, str]:
    count = len(found)
    whom = genitive(pet.name, pet.sex) or pet.name
    run = f"{count} {_doses_word(count)} поспіль" if count > 1 else "1 доза"
    title = f"{prescription.name} для {whom}: {run} без відмітки"
    details = (
        "Лікар бачить ваші відмітки — від них залежить оцінка лікування. "
        f"Без відмітки: {dose_list(found)}."
    )
    return title, details


def pet_url(pet_id: int, plan_id: int) -> str:
    """Сторінка тварини, календар курсу (так само веде кнопка «Відмітити» в банері на головній)."""
    return f"{get_settings().site_url.rstrip('/')}/owner/pets/{pet_id}#course-{plan_id}"


def run(db: Session) -> int:
    """Одна перевірка всіх правил. Повертає кількість надісланих сповіщень (серій)."""
    now = scheduling.now()
    active = select(TreatmentPlan.id).where(TreatmentPlan.status == TreatmentPlanStatus.ACTIVE)
    rule = (
        Prescription.unmarked_alert.is_(True),
        Prescription.place == TreatmentPlace.HOME,
        # щеплення відмічає лікар — власнику про нього не нагадуємо
        Prescription.kind != PrescriptionKind.VACCINATION,
        Prescription.plan_id.in_(active),
    )
    ids = list(db.scalars(select(Prescription.id).where(*rule).order_by(Prescription.id)))
    sent = 0
    for prescription_id in ids:
        # паралельний запуск пропускає призначення, яке вже перевіряють, і не надішле вдруге
        prescription = db.scalar(
            select(Prescription).where(Prescription.id == prescription_id, *rule).with_for_update(skip_locked=True)
        )
        if prescription is None:
            db.rollback()
            continue
        found = series(_home_doses(db, prescription.id), now)
        if not _due(prescription, found):
            db.rollback()
            continue
        plan = db.get(TreatmentPlan, prescription.plan_id)
        pet = db.get(Pet, plan.pet_id)
        title, details = message(prescription, pet, found)
        reminders.notice(db, pet, ReminderKind.UNMARKED_DOSES, title, details, found[0].scheduled_at, procedure_id=found[0].id)
        prescription.unmarked_alert_sent_for = found[0].id
        db.commit()
        reminders.send_notices(db, procedure_id=found[0].id)
        sent += 1
    return sent


def owner_alerts(db: Session, actor: User) -> list[dict]:
    """Банер на головній власника: правила, за якими зараз серія невідмічених доз досягла порогу."""
    now = scheduling.now()
    rows = db.scalars(
        select(Prescription)
        .join(TreatmentPlan, Prescription.plan_id == TreatmentPlan.id)
        .join(Pet, TreatmentPlan.pet_id == Pet.id)
        .where(
            Pet.owner_id == actor.id,
            TreatmentPlan.status == TreatmentPlanStatus.ACTIVE,
            Prescription.unmarked_alert.is_(True),
            Prescription.place == TreatmentPlace.HOME,
            Prescription.kind != PrescriptionKind.VACCINATION,
        )
        .options(selectinload(Prescription.plan).selectinload(TreatmentPlan.pet))
        .order_by(Prescription.id)
    )
    result = []
    for prescription in rows:
        found = series(_home_doses(db, prescription.id), now)
        if len(found) < prescription.unmarked_threshold:
            continue
        pet = prescription.plan.pet
        result.append(
            {
                "pet_id": pet.id,
                "pet_name": pet.name,
                "plan_id": prescription.plan_id,
                "prescription_id": prescription.id,
                "name": prescription.name,
                "count": len(found),
                "procedure_ids": [item.id for item in found],
            }
        )
    return result


def doses_to_mark(reminder_procedure: TreatmentProcedure) -> list[TreatmentProcedure]:
    """Для кнопок у Telegram: ще невідмічені дози призначення до дози з нагадування, найновіші перші (≤ MAX_DOSES)."""
    prescription = reminder_procedure.prescription
    if prescription is None:
        return []
    left = [
        item
        for item in prescription.procedures
        if item.place == TreatmentPlace.HOME
        and item.status == ProcedureStatus.PLANNED
        and item.scheduled_at <= reminder_procedure.scheduled_at
    ]
    left.sort(key=lambda item: item.scheduled_at, reverse=True)
    return sorted(left[:MAX_DOSES], key=lambda item: item.scheduled_at)
