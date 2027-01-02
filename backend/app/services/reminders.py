"""Нагадування: створення за прийомами й процедурами, відправлення, списки.

Один рядок Reminder — одне нагадування в одному каналі. Для події (прийом, процедура)
створюється набір рядків: IN_APP завжди, EMAIL і TELEGRAM — якщо їх обрав власник
і канал налаштовано. `sync_*` приводять рядки у відповідність до стану події:
переніс оновлює час, скасування чи завершення скасовує нагадування, що ще не надійшли.
Отримують нагадування лише власники.
"""

import logging
import math
import threading
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import urlencode

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.models import (
    CANCELLED_STATUSES,
    Appointment,
    AppointmentStatus,
    MedicalRecord,
    Pet,
    PrescriptionKind,
    ProcedureStatus,
    Reminder,
    ReminderChannel,
    ReminderKind,
    ReminderStatus,
    Service,
    TreatmentPlan,
    TreatmentPlace,
    TreatmentPlanStatus,
    TreatmentProcedure,
    User,
    UserRole,
)
from app.services import delivery, pets, scheduling, telegram
from app.services.errors import ForbiddenError, NotFoundError, RateLimitError
from app.services.names import genitive

log = logging.getLogger("vetclinic.reminders")

LEAD = {
    ReminderKind.APPOINTMENT_24H: timedelta(hours=24),
    ReminderKind.APPOINTMENT_2H: timedelta(hours=2),
    ReminderKind.PROCEDURE: timedelta(minutes=30),
    ReminderKind.PROCEDURE_DUE: timedelta(0),
    ReminderKind.VACCINATION: timedelta(days=3),
    ReminderKind.NEXT_VACCINATION: timedelta(days=3),
    ReminderKind.FOLLOW_UP: timedelta(days=3),
}
VISIT_KINDS = (ReminderKind.APPOINTMENT_24H, ReminderKind.APPOINTMENT_2H)
# повідомлення, які надсилають одразу, а не за розкладом
VISIT_NOTICES = (ReminderKind.VISIT_CANCELLED, ReminderKind.VISIT_MOVED)
HOSPITAL_NOTICES = (ReminderKind.HOSPITAL_ADMITTED, ReminderKind.HOSPITAL_DISCHARGED)
NOTICE_KINDS = (*VISIT_NOTICES, ReminderKind.PLAN_COMPLETED, ReminderKind.UNMARKED_DOSES, *HOSPITAL_NOTICES)
BATCH = 500


@dataclass
class Wanted:
    user_id: int
    kind: ReminderKind
    channel: ReminderChannel
    remind_at: datetime
    event_at: datetime
    message: str
    appointment_id: int | None = None
    procedure_id: int | None = None
    record_id: int | None = None

    @property
    def key(self):
        return (self.appointment_id, self.procedure_id, self.record_id, self.kind, self.channel)


def channels_for(owner: User) -> list[ReminderChannel]:
    channels = [ReminderChannel.IN_APP]
    if owner.notify_email and delivery.email_enabled():
        channels.append(ReminderChannel.EMAIL)
    if owner.notify_telegram and owner.telegram_chat_id and delivery.telegram_enabled():
        channels.append(ReminderChannel.TELEGRAM)
    return channels


def _when(moment: datetime) -> tuple[str, str]:
    local = moment.astimezone(scheduling.clinic_tz())
    return local.strftime("%d.%m"), local.strftime("%H:%M")


when = _when


def split_message(message: str) -> tuple[str, str]:
    """Повідомлення зберігається як «заголовок\\nдеталі»."""
    title, _, details = message.partition("\n")
    return title, details


def _reconcile(db: Session, existing: list[Reminder], wanted: list[Wanted]) -> None:
    pending: dict[tuple, Reminder] = {}
    done: set[tuple] = set()
    for row in existing:
        key = (row.appointment_id, row.procedure_id, row.medical_record_id, row.kind, row.channel)
        if row.status == ReminderStatus.PENDING:
            pending[key] = row
        elif row.status in (ReminderStatus.SENT, ReminderStatus.FAILED):
            done.add((*key, row.event_at))

    kept: set[tuple] = set()
    for item in wanted:
        row = pending.get(item.key)
        if row is not None:
            if row.remind_at != item.remind_at:
                row.attempts, row.retry_at, row.error = 0, None, None
            row.user_id, row.remind_at, row.event_at, row.message = (
                item.user_id,
                item.remind_at,
                item.event_at,
                item.message,
            )
            kept.add(item.key)
        elif (*item.key, item.event_at) not in done:
            # про цей час події вже надсилали (або не вдалося) — вдруге не створюємо
            db.add(
                Reminder(
                    user_id=item.user_id,
                    appointment_id=item.appointment_id,
                    procedure_id=item.procedure_id,
                    medical_record_id=item.record_id,
                    kind=item.kind,
                    channel=item.channel,
                    remind_at=item.remind_at,
                    event_at=item.event_at,
                    message=item.message,
                )
            )
    for key, row in pending.items():
        if key not in kept:
            row.status = ReminderStatus.CANCELLED
    db.flush()


def _wanted(owner: User, now: datetime, kinds_and_events, message, **source) -> list[Wanted]:
    result = []
    for kind, event_at in kinds_and_events:
        remind_at = event_at - LEAD[kind]
        if remind_at <= now:
            continue
        for channel in channels_for(owner):
            result.append(Wanted(owner.id, kind, channel, remind_at, event_at, message, **source))
    return result


def sync_appointment(db: Session, appointment: Appointment) -> None:
    """Нагадування прийому: за 24 год і за 2 год, лише для запланованого майбутнього прийому."""
    existing = list(
        db.scalars(select(Reminder).where(Reminder.appointment_id == appointment.id, Reminder.kind.in_(VISIT_KINDS)))
    )
    wanted: list[Wanted] = []
    now = scheduling.now()
    if appointment.status == AppointmentStatus.SCHEDULED and appointment.starts_at > now:
        pet = db.get(Pet, appointment.pet_id)
        owner = db.get(User, pet.owner_id)
        if owner.is_active and owner.role == UserRole.OWNER:
            vet = db.get(User, appointment.vet_id)
            service = db.get(Service, appointment.service_id) if appointment.service_id else None
            day, clock = _when(appointment.starts_at)
            message = (
                f"{pet.name}: {service.name if service else 'прийом'}\n"
                f"прийом {day} о {clock} · {vet.full_name}"
            )
            wanted = _wanted(
                owner,
                now,
                [
                    (ReminderKind.APPOINTMENT_24H, appointment.starts_at),
                    (ReminderKind.APPOINTMENT_2H, appointment.starts_at),
                ],
                message,
                appointment_id=appointment.id,
            )
    _reconcile(db, existing, wanted)


def _drop_notices(db: Session, kinds=NOTICE_KINDS, **source: int) -> None:
    db.execute(
        update(Reminder)
        .filter_by(**source)
        .where(
            Reminder.kind.in_(kinds),
            Reminder.status == ReminderStatus.PENDING,
        )
        .values(status=ReminderStatus.CANCELLED)
        .execution_options(synchronize_session="fetch")
    )


def _notice(
    db: Session, pet: Pet, kind: ReminderKind, title: str, details: str, event_at: datetime, **source: int
) -> None:
    """Ставить у чергу звістку в усіх увімкнених каналах; надсилає `send_notices` одразу після commit."""
    owner = db.get(User, pet.owner_id)
    # попередня звістка того самого роду, яку ще не вдалося надіслати, застаріла
    # (звістка про стаціонар не гасить звістку про завершення курсу того самого плану, і навпаки)
    group = next((group for group in (VISIT_NOTICES, HOSPITAL_NOTICES) if kind in group), (kind,))
    _drop_notices(db, group, **source)
    if owner.is_active and owner.role == UserRole.OWNER:
        now = scheduling.now()
        for channel in channels_for(owner):
            db.add(
                Reminder(
                    user_id=owner.id,
                    kind=kind,
                    channel=channel,
                    remind_at=now,
                    event_at=event_at,
                    message=f"{title}\n{details}"[:500],
                    **source,
                )
            )
    db.flush()


notice = _notice


def notify_cancelled(db: Session, appointment: Appointment) -> None:
    pet = db.get(Pet, appointment.pet_id)
    day, clock = _when(appointment.starts_at)
    _notice(
        db,
        pet,
        ReminderKind.VISIT_CANCELLED,
        f"{pet.name}: прийом скасовано клінікою",
        f"прийом {day} о {clock} · причина: {appointment.cancel_reason}",
        appointment.starts_at,
        appointment_id=appointment.id,
    )


def notify_moved(db: Session, appointment: Appointment) -> None:
    pet = db.get(Pet, appointment.pet_id)
    vet = db.get(User, appointment.vet_id)
    day, clock = _when(appointment.starts_at)
    title = f", {vet.specialization}" if vet.specialization else ""
    _notice(
        db,
        pet,
        ReminderKind.VISIT_MOVED,
        f"{pet.name}: змінився лікар",
        f"Ваш прийом переведено до: {vet.full_name}{title} (час той самий: {day} о {clock})",
        appointment.starts_at,
        appointment_id=appointment.id,
    )


def notify_plan_completed(db: Session, plan: TreatmentPlan) -> None:
    """Курс завершено. План, що знову відкрився й завершився вдруге, звістку не повторює."""
    now = scheduling.now()
    if plan.close_reason is None and db.scalar(
        select(Reminder.id)
        .where(
            Reminder.plan_id == plan.id,
            Reminder.kind == ReminderKind.PLAN_COMPLETED,
            Reminder.status == ReminderStatus.SENT,
        )
        .limit(1)
    ):
        return
    pet = db.get(Pet, plan.pet_id)
    name = genitive(pet.name, pet.sex)
    # кличку, яку не вміємо відмінювати, лишаємо в називному відмінку
    title = f"Курс лікування {name} завершено" if name else f"{pet.name}: курс лікування завершено"
    details = f"«{plan.title}»" + (f" · завершено достроково, причина: {plan.close_reason}" if plan.close_reason else "")
    _notice(db, pet, ReminderKind.PLAN_COMPLETED, title, details, now, plan_id=plan.id)


def drop_plan_notice(db: Session, plan: TreatmentPlan) -> None:
    """План знову активний: ще не надіслана звістка про завершення не потрібна."""
    _drop_notices(db, (ReminderKind.PLAN_COMPLETED,), plan_id=plan.id)


def send_notices(db: Session, **source: int) -> None:
    """`appointment_id=` або `plan_id=`. Перша спроба одразу; невдалі повторить планувальник, як звичайні нагадування."""
    rows = db.scalars(
        select(Reminder)
        .filter_by(**source)
        .where(
            Reminder.kind.in_(NOTICE_KINDS),
            Reminder.status == ReminderStatus.PENDING,
            Reminder.attempts == 0,
        )
        .order_by(Reminder.id)
        .with_for_update(skip_locked=True)
    ).all()
    for row in rows:
        deliver(row, scheduling.now())
    if rows:
        db.commit()


def _opening(day: date) -> datetime:
    """Дата без часу: нагадуємо відносно початку робочого дня клініки."""
    return datetime.combine(day, get_settings().clinic_open, tzinfo=scheduling.clinic_tz()).astimezone(timezone.utc)


def sync_record(db: Session, record: MedicalRecord) -> None:
    """Нагадування за 3 дні до дат із медичного запису: наступне щеплення й повторний огляд."""
    existing = list(db.scalars(select(Reminder).where(Reminder.medical_record_id == record.id)))
    wanted: list[Wanted] = []
    now = scheduling.now()
    if record.next_vaccination_date is not None or record.follow_up_date is not None:
        pet = db.get(Pet, record.pet_id)
        owner = db.get(User, pet.owner_id)
        if owner.is_active and owner.role == UserRole.OWNER:
            vaccine = f" «{record.vaccine_name}»" if record.vaccine_name else ""
            if record.next_vaccination_date is not None:
                message = (
                    f"{pet.name}: наступне щеплення{vaccine}\n"
                    f"щеплення {record.next_vaccination_date.strftime('%d.%m')} · запишіться на прийом"
                )
                event = (ReminderKind.NEXT_VACCINATION, _opening(record.next_vaccination_date))
                wanted += _wanted(owner, now, [event], message, record_id=record.id)
            if record.follow_up_date is not None:
                vet = db.get(User, record.vet_id)
                message = (
                    f"{pet.name}: час записатися на повторний огляд\n"
                    f"рекомендована дата {record.follow_up_date.strftime('%d.%m')} · {vet.full_name}"
                )
                event = (ReminderKind.FOLLOW_UP, _opening(record.follow_up_date))
                wanted += _wanted(owner, now, [event], message, record_id=record.id)
    _reconcile(db, existing, wanted)


def _procedure_message(pet: Pet, procedure: TreatmentProcedure, vaccine: bool, lead: str | None, with_day: bool) -> str:
    """`lead` = None — нагадування в сам момент процедури."""
    dose = (
        f" {procedure.dose_mg.normalize():f} мг".replace(".", ",")
        if procedure.dose_mg is not None
        else (f" {procedure.dosage}" if procedure.dosage else "")
    )
    day, clock = _when(procedure.scheduled_at)
    when = f"{day} о {clock}" if with_day else f"о {clock}"
    if lead is None:
        return f"{pet.name}: {procedure.name}{dose}\nчас {'щеплення' if vaccine else 'процедури'} {when} · відмітьте, чи виконано"
    if vaccine:
        # щеплення робить лікар у клініці
        return f"{pet.name}: {procedure.name}{dose}\nза {lead} до щеплення {when} · приведіть тварину на щеплення в клініку"
    return f"{pet.name}: {procedure.name}{dose}\nза {lead} до процедури {when}"


def _due_wanted(
    owner: User, now: datetime, pet: Pet, procedure: TreatmentProcedure, vaccine: bool, existing: list[Reminder]
) -> list[Wanted]:
    """Нагадування в момент процедури «вдома» з кнопками відмітки. Щеплення відмічає лікар — без нього."""
    if procedure.status != ProcedureStatus.PLANNED or procedure.place != TreatmentPlace.HOME or vaccine:
        return []
    at = procedure.scheduled_at
    channels = [channel for channel in channels_for(owner) if channel != ReminderChannel.EMAIL]
    if at <= now:
        # час настав, але планувальник ще не надіслав (або повторює): не скасовувати
        waiting = {
            row.channel
            for row in existing
            if row.kind == ReminderKind.PROCEDURE_DUE and row.status == ReminderStatus.PENDING and row.event_at == at
        }
        channels = [channel for channel in channels if channel in waiting]
    message = _procedure_message(pet, procedure, vaccine, None, False)
    return [
        Wanted(owner.id, ReminderKind.PROCEDURE_DUE, channel, at, at, message, procedure_id=procedure.id)
        for channel in channels
    ]


def sync_plan(
    db: Session, plan: TreatmentPlan, only: list[TreatmentProcedure] | None = None
) -> None:
    """Нагадування процедур плану (усіх або лише `only`): процедура — за 30 хв, щеплення — ще й за 3 дні,
    «вдома» (крім щеплення: його відмічає лікар) — ще й у момент процедури (на сайті й у Telegram, з кнопками).

    Процедури «у стаціонарі» (CLINIC, крім вакцинації) не нагадуються: тварина в клініці, їх виконує лікар.
    """
    procedures = only
    if procedures is None:
        procedures = list(
            db.scalars(select(TreatmentProcedure).where(TreatmentProcedure.plan_id == plan.id))
        )
    if not procedures:
        return
    ids = [procedure.id for procedure in procedures]
    existing: dict[int, list[Reminder]] = {}
    # звістка про невідмічені дози теж прив'язана до процедури, але не за розкладом: її тут не чіпаємо
    for row in db.scalars(
        select(Reminder).where(Reminder.procedure_id.in_(ids), Reminder.kind.not_in(NOTICE_KINDS))
    ):
        existing.setdefault(row.procedure_id, []).append(row)

    pet = db.get(Pet, plan.pet_id)
    owner = db.get(User, pet.owner_id)
    vaccines = set(
        db.scalars(
            select(TreatmentProcedure.id).where(
                TreatmentProcedure.plan_id == plan.id,
                TreatmentProcedure.prescription.has(kind=PrescriptionKind.VACCINATION),
            )
        )
    )
    now = scheduling.now()
    active = (
        plan.status == TreatmentPlanStatus.ACTIVE
        and owner.is_active
        and owner.role == UserRole.OWNER
    )
    for procedure in procedures:
        wanted: list[Wanted] = []
        # «у стаціонарі» нагадувань немає; вакцинація (навіть зі старим CLINIC) — «приведіть на щеплення»
        in_hospital = procedure.place == TreatmentPlace.CLINIC and procedure.id not in vaccines
        if active and not in_hospital and procedure.status == ProcedureStatus.PLANNED and procedure.scheduled_at > now:
            vaccination = procedure.id in vaccines
            kinds = [(ReminderKind.PROCEDURE, procedure.scheduled_at)]
            if vaccination:
                kinds.append((ReminderKind.VACCINATION, procedure.scheduled_at))
            for kind, event_at in kinds:
                long_lead = kind == ReminderKind.VACCINATION
                message = _procedure_message(
                    pet, procedure, vaccination, "3 дні" if long_lead else "30 хв", long_lead
                )
                wanted += _wanted(owner, now, [(kind, event_at)], message, procedure_id=procedure.id)
        wanted += _due_wanted(owner, now, pet, procedure, procedure.id in vaccines, existing.get(procedure.id, [])) if active else []
        _reconcile(db, existing.get(procedure.id, []), wanted)


def sync_owner(db: Session, owner: User) -> None:
    """Після зміни каналів чи підключення Telegram: оновлює всі майбутні нагадування власника."""
    now = scheduling.now()
    appointments = db.scalars(
        select(Appointment)
        .join(Pet, Appointment.pet_id == Pet.id)
        .where(
            Pet.owner_id == owner.id,
            Appointment.status == AppointmentStatus.SCHEDULED,
            Appointment.starts_at > now,
        )
    )
    for appointment in appointments:
        sync_appointment(db, appointment)
    plans = db.scalars(
        select(TreatmentPlan)
        .join(Pet, TreatmentPlan.pet_id == Pet.id)
        .where(Pet.owner_id == owner.id, TreatmentPlan.status == TreatmentPlanStatus.ACTIVE)
    )
    for plan in plans:
        sync_plan(db, plan)
    records = db.scalars(
        select(MedicalRecord)
        .join(Pet, MedicalRecord.pet_id == Pet.id)
        .where(
            Pet.owner_id == owner.id,
            or_(MedicalRecord.next_vaccination_date.is_not(None), MedicalRecord.follow_up_date.is_not(None)),
        )
    )
    for record in records:
        sync_record(db, record)


# ---- відправлення ----


def _text(reminder: Reminder, link: str | None = None, label: str = "Обрати інший час") -> tuple[str, str]:
    title, details = split_message(reminder.message)
    action = f"\n\n{label}: {link}" if link else ""
    return title, f"{title}\n{details}{action}\n\nVetConnect"


def booking_url(appointment: Appointment) -> str:
    """Форма запису з тією самою твариною й послугою."""
    params = {"pet": appointment.pet_id}
    if appointment.service_id is not None:
        params["service"] = appointment.service_id
    return f"{get_settings().site_url.rstrip('/')}/owner/appointments/new?{urlencode(params)}"


def _send(reminder: Reminder, user: User) -> None:
    from app.services import unmarked_alerts

    link, label = None, "Обрати інший час"
    if reminder.kind == ReminderKind.VISIT_CANCELLED and reminder.appointment is not None:
        link = booking_url(reminder.appointment)
    unmarked = reminder.kind == ReminderKind.UNMARKED_DOSES and reminder.procedure is not None
    if unmarked:
        link, label = unmarked_alerts.pet_url(reminder.procedure.pet_id, reminder.procedure.plan_id), "Відмітити на сайті"
    if reminder.channel == ReminderChannel.EMAIL:
        subject, body = _text(reminder, link, label)
        delivery.send_email(user.email, subject if reminder.kind in NOTICE_KINDS else f"Нагадування: {subject}", body)
    elif reminder.channel == ReminderChannel.TELEGRAM:
        # Telegram не приймає кнопок із локальною адресою: тоді посилання лишається в тексті
        as_button = link is not None and telegram.is_public_url(link) and not unmarked
        _, body = _text(reminder, None if as_button else link, label)
        procedure = reminder.procedure
        # кнопки «✓ Виконано» / «Пропущено» — лише в нагадуванні в момент процедури «вдома»
        home = (
            reminder.kind == ReminderKind.PROCEDURE_DUE
            and procedure is not None
            and procedure.status == ProcedureStatus.PLANNED
            and procedure.owner_marks
        )
        buttons = telegram.procedure_buttons(procedure.id) if home else None
        if as_button:
            buttons = [("Обрати інший час", link)]
        if unmarked:
            # рядок кнопок на кожну ще невідмічену дозу (до 10)
            buttons = [
                telegram.procedure_buttons(item.id, "{} {}".format(*_when(item.scheduled_at)))
                for item in unmarked_alerts.doses_to_mark(reminder.procedure)
            ] or None
        delivery.send_telegram(user.telegram_chat_id, body, buttons)
    # IN_APP: сповіщення «надійшло» з позначкою SENT; власник бачить його на сайті


def _fail(reminder: Reminder, message: str, retry: bool, now: datetime) -> None:
    settings = get_settings()
    reminder.attempts += 1
    reminder.error = message[:1000]
    if retry and reminder.attempts <= settings.reminder_max_retries:
        reminder.retry_at = now + timedelta(minutes=settings.reminder_retry_minutes * reminder.attempts)
    else:
        reminder.status = ReminderStatus.FAILED
        reminder.retry_at = None


def _expires_at(reminder: Reminder) -> datetime:
    """Після цього моменту нагадувати вже нема сенсу."""
    if reminder.kind == ReminderKind.PROCEDURE_DUE:
        # «відмітьте» актуальне до кінця дня процедури, навіть якщо сервер запізнився
        day = scheduling.local_day(reminder.event_at) + timedelta(days=1)
        return datetime.combine(day, time(), tzinfo=scheduling.clinic_tz())
    if reminder.kind in (ReminderKind.PLAN_COMPLETED, *HOSPITAL_NOTICES):
        return reminder.event_at + timedelta(days=1)  # час на повторні спроби
    if reminder.kind == ReminderKind.UNMARKED_DOSES:
        return reminder.remind_at + timedelta(days=1)  # подія (остання доза) уже минула; час на повторні спроби
    return reminder.event_at


def deliver(reminder: Reminder, now: datetime) -> None:
    """Одна спроба відправлення; змінює рядок, commit — за викликачем."""
    user = reminder.user
    if _expires_at(reminder) <= now:
        reminder.status, reminder.error = ReminderStatus.CANCELLED, "Подія вже минула"
        return
    if not user.is_active:
        reminder.status, reminder.error = ReminderStatus.CANCELLED, "Користувача заблоковано"
        return
    if reminder.kind == ReminderKind.UNMARKED_DOSES:
        from app.services import unmarked_alerts

        if reminder.procedure is None or not unmarked_alerts.doses_to_mark(reminder.procedure):
            reminder.status, reminder.error = ReminderStatus.CANCELLED, "Дози вже відмічено"
            return
    try:
        _send(reminder, user)
    except delivery.DeliveryError as error:
        _fail(reminder, str(error), error.retry, now)
    except Exception as error:  # збій транспорту не повинен зупиняти решту нагадувань
        log.exception("Нагадування %s: несподівана помилка", reminder.id)
        _fail(reminder, f"{type(error).__name__}: {error}", True, now)
    else:
        reminder.status, reminder.sent_at, reminder.error = ReminderStatus.SENT, now, None
        reminder.retry_at = None
        reminder.attempts += 1


def process_due(db: Session) -> int:
    """Надсилає всі нагадування PENDING з часом ≤ зараз. Повертає кількість оброблених."""
    handled = 0
    while handled < BATCH:
        now = scheduling.now()
        reminder = db.scalar(
            select(Reminder)
            .where(
                Reminder.status == ReminderStatus.PENDING,
                Reminder.remind_at <= now,
                or_(Reminder.retry_at.is_(None), Reminder.retry_at <= now),
            )
            .order_by(Reminder.remind_at, Reminder.id)
            .limit(1)
            # кілька процесів не надішлють те саме нагадування двічі
            .with_for_update(skip_locked=True)
        )
        if reminder is None:
            break
        deliver(reminder, now)
        db.commit()
        handled += 1
    return handled


# ---- тестове нагадування ----

TEST_INTERVAL = timedelta(seconds=30)
_last_test: dict[int, datetime] = {}
_test_lock = threading.Lock()


def send_test(owner: User) -> dict:
    """Одразу надсилає коротке тестове повідомлення в усі ввімкнені канали власника.

    Не більше одного разу на 30 секунд (рахується навіть після помилки, щоб не засипати
    чужу скриньку). Ліміт зберігається в пам'яті процесу: сервер запускають одним процесом.
    """
    now = scheduling.now()
    with _test_lock:
        last = _last_test.get(owner.id)
        if last is not None and now - last < TEST_INTERVAL:
            wait = math.ceil((TEST_INTERVAL - (now - last)).total_seconds())
            raise RateLimitError(f"Тестове нагадування можна надсилати раз на 30 секунд, зачекайте ще {wait} с")
        _last_test[owner.id] = now

    title = "Тестове нагадування"
    body = f"{title}\nЯкщо ви це бачите, нагадування надходитимуть сюди.\n\nVetConnect"
    results = [{"channel": ReminderChannel.IN_APP, "ok": True, "error": None}]

    def attempt(channel: ReminderChannel, send) -> None:
        try:
            send()
        except delivery.DeliveryError as error:
            results.append({"channel": channel, "ok": False, "error": str(error)})
        except Exception:
            log.exception("Тестове нагадування, канал %s", channel)
            results.append({"channel": channel, "ok": False, "error": "Несподівана помилка, дивіться журнал сервера"})
        else:
            results.append({"channel": channel, "ok": True, "error": None})

    if owner.notify_email:
        attempt(ReminderChannel.EMAIL, lambda: delivery.send_email(owner.email, f"Нагадування: {title}", body))
    if owner.notify_telegram and owner.telegram_chat_id:
        attempt(ReminderChannel.TELEGRAM, lambda: delivery.send_telegram(owner.telegram_chat_id, body))
    return {"results": results, "retry_after": int(TEST_INTERVAL.total_seconds())}


# ---- списки й позначки «прочитано» ----


def _visible(query, actor: User):
    if actor.role == UserRole.OWNER:
        return query.where(Reminder.user_id == actor.id)
    if actor.role == UserRole.VET:
        # нагадування про всіх пацієнтів лікаря, зокрема про прийоми й плани інших лікарів
        patients = pets.patient_ids(actor)
        mine_appointments = select(Appointment.id).where(Appointment.pet_id.in_(patients))
        mine_procedures = (
            select(TreatmentProcedure.id)
            .join(TreatmentPlan, TreatmentProcedure.plan_id == TreatmentPlan.id)
            .where(TreatmentPlan.pet_id.in_(patients))
        )
        mine_records = select(MedicalRecord.id).where(MedicalRecord.pet_id.in_(patients))
        mine_plans = select(TreatmentPlan.id).where(TreatmentPlan.pet_id.in_(patients))
        return query.where(
            or_(
                Reminder.appointment_id.in_(mine_appointments),
                Reminder.procedure_id.in_(mine_procedures),
                Reminder.medical_record_id.in_(mine_records),
                Reminder.plan_id.in_(mine_plans),
            )
        )
    return query


def _pet_id(row: Reminder) -> int:
    if row.appointment:
        return row.appointment.pet_id
    if row.medical_record:
        return row.medical_record.pet_id
    if row.plan:
        return row.plan.pet_id
    return row.procedure.plan.pet_id


def _vet_id(row: Reminder) -> int | None:
    source = row.appointment or row.medical_record
    return source.vet_id if source else None


def list_reminders(
    db: Session,
    actor: User,
    *,
    statuses: list[ReminderStatus] | None,
    channel: ReminderChannel | None,
    pet_id: int | None,
    appointment_id: int | None = None,
    date_from: datetime | None,
    date_to: datetime | None,
    newest_first: bool,
    limit: int,
    offset: int,
) -> dict:
    from sqlalchemy import func

    query = _visible(select(Reminder), actor)
    if statuses:
        query = query.where(Reminder.status.in_(statuses))
    if channel is not None:
        query = query.where(Reminder.channel == channel)
    if pet_id is not None:
        pet_appointments = select(Appointment.id).where(Appointment.pet_id == pet_id)
        pet_procedures = (
            select(TreatmentProcedure.id)
            .join(TreatmentPlan, TreatmentProcedure.plan_id == TreatmentPlan.id)
            .where(TreatmentPlan.pet_id == pet_id)
        )
        pet_records = select(MedicalRecord.id).where(MedicalRecord.pet_id == pet_id)
        query = query.where(
            or_(
                Reminder.appointment_id.in_(pet_appointments),
                Reminder.procedure_id.in_(pet_procedures),
                Reminder.medical_record_id.in_(pet_records),
                Reminder.plan_id.in_(select(TreatmentPlan.id).where(TreatmentPlan.pet_id == pet_id)),
            )
        )
    if appointment_id is not None:
        query = query.where(Reminder.appointment_id == appointment_id)
    if date_from is not None:
        query = query.where(Reminder.remind_at >= date_from)
    if date_to is not None:
        query = query.where(Reminder.remind_at <= date_to)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = (Reminder.remind_at.desc(), Reminder.id.desc()) if newest_first else (Reminder.remind_at, Reminder.id)
    rows = list(
        db.scalars(
            query.options(
                selectinload(Reminder.appointment),
                selectinload(Reminder.medical_record),
                selectinload(Reminder.plan),
                selectinload(Reminder.procedure).selectinload(TreatmentProcedure.plan),
                selectinload(Reminder.procedure).selectinload(TreatmentProcedure.prescription),
            )
            .order_by(*order)
            .limit(limit)
            .offset(offset)
        )
    )
    pet_ids = {_pet_id(row) for row in rows}
    rebooked = _rebooked(db, rows)
    pets = {
        pet.id: pet for pet in db.scalars(select(Pet).where(Pet.id.in_(pet_ids)).options(selectinload(Pet.owner)))
    }
    items = []
    for row in rows:
        pet = pets[_pet_id(row)]
        title, details = split_message(row.message)
        items.append(
            {
                "id": row.id,
                "kind": row.kind,
                "channel": row.channel,
                "status": row.status,
                "remind_at": row.remind_at,
                "event_at": row.event_at,
                "sent_at": row.sent_at,
                "read_at": row.read_at,
                "error": row.error,
                "title": title,
                "details": details,
                "pet_id": pet.id,
                "pet_name": pet.name,
                "pet_species": pet.species,
                "pet_species_group": pet.species_group,
                "pet_photo_url": pet.photo_url,
                "owner_name": pet.owner.full_name,
                "appointment_id": row.appointment_id,
                "procedure_id": row.procedure_id,
                "medical_record_id": row.medical_record_id,
                "plan_id": row.plan_id,
                "vet_id": _vet_id(row),
                "service_id": row.appointment.service_id if row.appointment else None,
                "rebooked": row.id in rebooked,
                "procedure_place": row.procedure.place if row.procedure else None,
                "procedure_status": row.procedure.status if row.procedure else None,
            }
        )
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def _rebooked(db: Session, rows: list[Reminder]) -> set[int]:
    """Звістки про скасування клінікою, після яких власник уже записав ту саму тварину на ту саму послугу.

    Момент скасування — коли створено звістку (`created_at`, годинник бази, як і в прийому).
    Повторний запис рахується, поки його не скасовано; запис на іншу послугу не рахується.
    """
    cancelled = [
        row
        for row in rows
        if row.kind == ReminderKind.VISIT_CANCELLED and row.appointment and row.appointment.service_id is not None
    ]
    if not cancelled:
        return set()
    visits = list(
        db.scalars(
            select(Appointment).where(
                Appointment.pet_id.in_({row.appointment.pet_id for row in cancelled}),
                Appointment.service_id.in_({row.appointment.service_id for row in cancelled}),
                Appointment.status.not_in(CANCELLED_STATUSES),
            )
        )
    )
    return {
        row.id
        for row in cancelled
        if any(
            visit.id != row.appointment_id
            and (visit.pet_id, visit.service_id) == (row.appointment.pet_id, row.appointment.service_id)
            and visit.created_at > row.created_at
            for visit in visits
        )
    }


def _unread(actor: User):
    return select(Reminder).where(
        Reminder.user_id == actor.id,
        Reminder.channel == ReminderChannel.IN_APP,
        Reminder.status == ReminderStatus.SENT,
        Reminder.read_at.is_(None),
    )


def unread_count(db: Session, actor: User) -> int:
    from sqlalchemy import func

    if actor.role != UserRole.OWNER:
        return 0
    return db.scalar(select(func.count()).select_from(_unread(actor).subquery()))


def mark_read(db: Session, actor: User, reminder_id: int) -> Reminder:
    reminder = db.scalar(
        select(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == actor.id)
    )
    if reminder is None:
        raise NotFoundError("Нагадування не знайдено")
    if reminder.channel != ReminderChannel.IN_APP or reminder.status != ReminderStatus.SENT:
        raise ForbiddenError("Позначити прочитаним можна лише отримане сповіщення на сайті")
    if reminder.read_at is None:
        reminder.read_at = scheduling.now()
        db.flush()
    return reminder


def mark_all_read(db: Session, actor: User) -> int:
    now = scheduling.now()
    rows = list(db.scalars(_unread(actor)))
    for row in rows:
        row.read_at = now
    db.flush()
    return len(rows)
