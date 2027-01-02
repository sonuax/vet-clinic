"""Список пацієнтів клініки для лікаря: пошук, фільтри та стан кожної тварини."""

from datetime import datetime, time, timedelta
from enum import StrEnum

from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    CANCELLED_STATUSES,
    Appointment,
    AppointmentStatus,
    HospitalStay,
    HospitalStayStatus,
    MedicalRecord,
    Pet,
    Prescription,
    PrescriptionKind,
    ProcedureStatus,
    Service,
    TreatmentPlan,
    TreatmentPlanStatus,
    TreatmentProcedure,
    User,
    UserRole,
)
from app.models.treatment import OWNER_MARKS, VET_MARKS
from app.services import pets as pet_access
from app.services import scheduling
from app.services.common import paginate
from app.services.errors import NotFoundError

VACCINATION_SOON = timedelta(days=30)


class PatientStatus(StrEnum):
    """Стан пацієнта за терміновістю (вищий пріоритет перемагає)."""

    ATTENTION = "ATTENTION"  # потребує дій
    AWAITING = "AWAITING"  # очікує прийому
    TREATMENT = "TREATMENT"  # на лікуванні
    DONE = "DONE"  # завершено


STATUS_ORDER = [PatientStatus.ATTENTION, PatientStatus.AWAITING, PatientStatus.TREATMENT, PatientStatus.DONE]


def _needs_plan(author_id: int | None = None):
    """Тварина має запис із «потрібен план лікування», за яким плану ще немає.

    `author_id` лишає лише записи цього лікаря: план створює тільки автор запису.
    """
    no_plan = ~exists(select(TreatmentPlan.id).where(TreatmentPlan.medical_record_id == MedicalRecord.id))
    author = [MedicalRecord.vet_id == author_id] if author_id is not None else []
    return exists(
        select(MedicalRecord.id).where(
            MedicalRecord.pet_id == Pet.id, MedicalRecord.needs_treatment_plan.is_(True), no_plan, *author
        )
    )


MISSED_AFTER = timedelta(hours=24)


def _unmarked():
    """Процедура без відмітки: «вдома» — після кінця її дня, «у стаціонарі» й щеплення — понад добу."""
    now = scheduling.now()
    today = datetime.combine(scheduling.local_day(now), time(), tzinfo=scheduling.clinic_tz())
    return (TreatmentProcedure.status == ProcedureStatus.PLANNED) & case(
        (OWNER_MARKS, TreatmentProcedure.scheduled_at < today),
        else_=TreatmentProcedure.scheduled_at < now - MISSED_AFTER,
    )


def _cancelled(actor: User):
    """Прийоми, скасовані деактивацією акаунта, які ще не минули й про які лікар не натиснув «Зрозуміло»."""
    return (
        Appointment.vet_id == actor.id,
        Appointment.vet_notice.is_(True),
        Appointment.starts_at > scheduling.now(),
    )


def acknowledge_cancelled(db: Session, actor: User, appointment_id: int) -> None:
    appointment = db.scalar(
        select(Appointment).where(Appointment.id == appointment_id, Appointment.vet_id == actor.id)
    )
    if appointment is None:
        raise NotFoundError("Прийом не знайдено")
    appointment.vet_notice = False
    db.flush()


def _overdue_stays(actor: User):
    """Стаціонар цього лікаря (автора плану), у якого минула орієнтовна виписка, а тварину не виписано."""
    return (
        HospitalStay.vet_id == actor.id,
        HospitalStay.status == HospitalStayStatus.ACTIVE,
        HospitalStay.planned_discharge_at < scheduling.now(),
    )


def attention(db: Session, actor: User) -> dict:
    """Що потребує уваги лікаря: лічильники для вкладки «Розклад» і дзвіночка.

    - незакриті прийоми: його SCHEDULED, що вже закінчились (статус автоматично не змінюється);
    - пацієнти, яким потрібен план: його пацієнти з його ж записом «потрібен план» без плану
      (записи інших лікарів сюди не потрапляють: план створює лише автор запису);
    - пропущені процедури «у стаціонарі»: у активних планах його пацієнтів — SKIPPED або не відмічені вчасно
      (`_unmarked`); домашні відмічає власник, про них йому нагадує правило призначення (`unmarked_alerts`);
    - прийоми, скасовані через деактивацію акаунта власника, поки лікар їх не переглянув (`_cancelled`);
    - стаціонар із минулою орієнтовною випискою, де тварину ще не виписано (`_overdue_stays`).
    """
    now = scheduling.now()
    unclosed = db.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.vet_id == actor.id,
            Appointment.status == AppointmentStatus.SCHEDULED,
            Appointment.ends_at < now,
        )
    )
    mine = Pet.id.in_(pet_access.patient_ids(actor))
    need_plan = db.scalar(select(func.count(Pet.id)).where(mine, _needs_plan(actor.id)))
    missed = db.scalar(
        select(func.count(TreatmentProcedure.id))
        .join(TreatmentPlan, TreatmentProcedure.plan_id == TreatmentPlan.id)
        .where(
            TreatmentPlan.pet_id.in_(pet_access.patient_ids(actor)),
            TreatmentPlan.status == TreatmentPlanStatus.ACTIVE,
            # відмічає лікар: «у стаціонарі» й щеплення
            VET_MARKS,
            or_(
                TreatmentProcedure.status == ProcedureStatus.SKIPPED,
                _unmarked(),
            ),
        )
    )
    cancelled = db.scalar(select(func.count(Appointment.id)).where(*_cancelled(actor)))
    overdue = db.scalar(select(func.count(HospitalStay.id)).where(*_overdue_stays(actor)))
    return {
        "unclosed_appointments": unclosed,
        "patients_need_plan": need_plan,
        "missed_procedures": missed,
        "cancelled_visits": cancelled,
        "overdue_stays": overdue,
        "total": unclosed + need_plan + missed + cancelled + overdue,
    }


def attention_items(db: Session, actor: User) -> dict:
    """Ті самі групи, що й у `attention`, але зі списком."""
    now = scheduling.now()
    unclosed = db.execute(
        select(Appointment.id, Pet.id, Pet.name, Service.name, Appointment.starts_at)
        .join(Pet, Appointment.pet_id == Pet.id)
        .join(Service, Appointment.service_id == Service.id, isouter=True)
        .where(
            Appointment.vet_id == actor.id,
            Appointment.status == AppointmentStatus.SCHEDULED,
            Appointment.ends_at < now,
        )
        .order_by(Appointment.starts_at)
    ).all()
    patient_ids = pet_access.patient_ids(actor)
    no_plan = ~exists(select(TreatmentPlan.id).where(TreatmentPlan.medical_record_id == MedicalRecord.id))
    records = db.execute(
        select(MedicalRecord.id, Pet.id, Pet.name)
        .join(Pet, MedicalRecord.pet_id == Pet.id)
        .where(
            Pet.id.in_(patient_ids),
            MedicalRecord.vet_id == actor.id,
            MedicalRecord.needs_treatment_plan.is_(True),
            no_plan,
        )
        .order_by(MedicalRecord.created_at.desc())
    ).all()
    # на тварину — один найновіший запис, як і в лічильнику
    need_plan: dict[int, dict] = {}
    for record_id, pet_id, pet_name in records:
        need_plan.setdefault(pet_id, {"pet_id": pet_id, "pet_name": pet_name, "record_id": record_id})
    missed = db.execute(
        select(TreatmentPlan.id, TreatmentPlan.title, Pet.id, Pet.name, func.count(TreatmentProcedure.id), func.count(TreatmentProcedure.id).filter(_unmarked()))
        .join(TreatmentPlan, TreatmentProcedure.plan_id == TreatmentPlan.id)
        .join(Pet, TreatmentPlan.pet_id == Pet.id)
        .where(
            Pet.id.in_(patient_ids),
            TreatmentPlan.status == TreatmentPlanStatus.ACTIVE,
            # відмічає лікар: «у стаціонарі» й щеплення
            VET_MARKS,
            or_(
                TreatmentProcedure.status == ProcedureStatus.SKIPPED,
                _unmarked(),
            ),
        )
        .group_by(TreatmentPlan.id, TreatmentPlan.title, Pet.id, Pet.name)
        .order_by(Pet.name)
    ).all()
    cancelled = db.execute(
        select(Appointment.id, Pet.id, Pet.name, Service.name, Appointment.starts_at)
        .join(Pet, Appointment.pet_id == Pet.id)
        .join(Service, Appointment.service_id == Service.id, isouter=True)
        .where(*_cancelled(actor))
        .order_by(Appointment.starts_at)
    ).all()
    overdue = db.scalars(
        select(HospitalStay).where(*_overdue_stays(actor)).order_by(HospitalStay.planned_discharge_at)
    ).all()
    return {
        "overdue_stays": overdue,
        "cancelled": [
            {"appointment_id": a, "pet_id": p, "pet_name": n, "service": s, "starts_at": t}
            for a, p, n, s, t in cancelled
        ],
        "unclosed": [
            {"appointment_id": a, "pet_id": p, "pet_name": n, "service": s, "starts_at": t}
            for a, p, n, s, t in unclosed
        ],
        "need_plan": list(need_plan.values()),
        "missed": [
            {"plan_id": i, "plan_title": t, "pet_id": p, "pet_name": n, "count": c, "unmarked": u}
            for i, t, p, n, c, u in missed
        ],
    }


def status_rank(actor: User):
    """SQL-вираз: 0 — потребує дій, 1 — очікує прийому, 2 — на лікуванні, 3 — завершено.

    «Потребує дій»: незакритий минулий прийом (SCHEDULED, що вже закінчився) або медичний запис
    із `needs_treatment_plan` без жодного плану. «Очікує»: прийом SCHEDULED, що ще не закінчився.
    «На лікуванні»: активний план. Прийоми й записи лікаря враховуються лише його власні
    (план створює автор запису, як і в `attention`); адмін бачить усі.
    """
    now = scheduling.now()
    own = [Appointment.vet_id == actor.id] if actor.role == UserRole.VET else []
    visits = select(Appointment.id).where(Appointment.pet_id == Pet.id, Appointment.status == AppointmentStatus.SCHEDULED, *own)
    unclosed = exists(visits.where(Appointment.ends_at < now))
    upcoming = exists(visits.where(Appointment.ends_at >= now))
    needs_plan = _needs_plan(actor.id if actor.role == UserRole.VET else None)
    active = exists(
        select(TreatmentPlan.id).where(TreatmentPlan.pet_id == Pet.id, TreatmentPlan.status == TreatmentPlanStatus.ACTIVE)
    )
    return case((or_(unclosed, needs_plan), 0), (upcoming, 1), (active, 2), else_=3)


class PatientFilter(StrEnum):
    TREATMENT = "treatment"
    VACCINATION = "vaccination"
    CATS = "cats"
    DOGS = "dogs"
    BIRDS = "birds"


SPECIES = {
    PatientFilter.CATS: "кіт",
    PatientFilter.DOGS: "собака",
    PatientFilter.BIRDS: "птах",
}


def _planned(*criteria):
    """Тварина має заплановану процедуру активного плану, що відповідає умовам."""
    return exists(
        select(TreatmentProcedure.id)
        .join(TreatmentPlan, TreatmentProcedure.plan_id == TreatmentPlan.id)
        .outerjoin(Prescription, TreatmentProcedure.prescription_id == Prescription.id)
        .where(
            TreatmentPlan.pet_id == Pet.id,
            TreatmentPlan.status == TreatmentPlanStatus.ACTIVE,
            TreatmentProcedure.status == ProcedureStatus.PLANNED,
            *criteria,
        )
    )


def _on_treatment():
    return _planned(
        or_(Prescription.kind.is_(None), Prescription.kind != PrescriptionKind.VACCINATION),
        TreatmentProcedure.scheduled_at > scheduling.now() - timedelta(days=1),
    )


def _vaccination_soon():
    # прострочені щеплення теж сюди: їх треба зробити
    return _planned(
        Prescription.kind == PrescriptionKind.VACCINATION,
        TreatmentProcedure.scheduled_at <= scheduling.now() + VACCINATION_SOON,
    )


def list_patients(
    db: Session,
    actor: User,
    *,
    search: str | None,
    only: PatientFilter | None,
    status: PatientStatus | None = None,
    limit: int,
    offset: int,
) -> dict:
    query = select(Pet).join(User, Pet.owner_id == User.id).options(joinedload(Pet.owner))
    mine = actor.role == UserRole.VET  # лікар бачить лише своїх пацієнтів, адмін — усіх
    if mine:
        query = query.where(Pet.id.in_(pet_access.patient_ids(actor)))
    if search:
        matches = [
            column.icontains(search, autoescape=True)
            for column in (Pet.name, User.full_name, Pet.microchip)
        ]
        # телефон порівнюємо лише за цифрами: пробіли й дужки пишуть по-різному
        digits = "".join(char for char in search if char.isdigit())
        if len(digits) >= 3 and not any(char.isalpha() for char in search):
            matches.append(func.regexp_replace(User.phone, r"\D", "", "g").contains(digits))
        query = query.where(or_(*matches))
    if only == PatientFilter.TREATMENT:
        query = query.where(_on_treatment())
    elif only == PatientFilter.VACCINATION:
        query = query.where(_vaccination_soon())
    elif only is not None:
        query = query.where(Pet.species_group == SPECIES[only])
    rank = status_rank(actor)
    if status is not None:
        query = query.where(rank == STATUS_ORDER.index(status))
    # найтерміновіші першими, «Завершено» внизу
    page = paginate(db, query.order_by(rank, Pet.name, Pet.id), limit, offset)

    pets = page["items"]
    ids = [pet.id for pet in pets]
    visits = db.execute(
        select(Appointment.pet_id, Appointment.starts_at, Service.name)
        .outerjoin(Service, Appointment.service_id == Service.id)
        .where(
            Appointment.pet_id.in_(ids),
            Appointment.starts_at <= scheduling.now(),
            Appointment.status.not_in((*CANCELLED_STATUSES, AppointmentStatus.NO_SHOW)),
        )
        # DISTINCT ON: по одному (останньому) візиту на тварину
        .distinct(Appointment.pet_id)
        .order_by(Appointment.pet_id, Appointment.starts_at.desc())
    )
    last = {pet_id: {"starts_at": at, "service": name} for pet_id, at, name in visits}
    # «Остання неявка»: останній минулий (не скасований) прийом тварини — NO_SHOW
    latest = db.execute(
        select(Appointment.pet_id, Appointment.status)
        .where(
            Appointment.pet_id.in_(ids),
            Appointment.starts_at <= scheduling.now(),
            Appointment.status.not_in(CANCELLED_STATUSES),
        )
        .distinct(Appointment.pet_id)
        .order_by(Appointment.pet_id, Appointment.starts_at.desc())
    )
    no_show = {pet_id for pet_id, state in latest if state == AppointmentStatus.NO_SHOW}
    # «У стаціонарі з …»
    hospital = dict(
        db.execute(
            select(HospitalStay.pet_id, HospitalStay.admitted_at).where(
                HospitalStay.pet_id.in_(ids), HospitalStay.status == HospitalStayStatus.ACTIVE
            )
        ).all()
    )
    ranks = dict(db.execute(select(Pet.id, rank).where(Pet.id.in_(ids))).all())
    treated = set(db.scalars(select(Pet.id).where(Pet.id.in_(ids), _on_treatment())))
    due = set(db.scalars(select(Pet.id).where(Pet.id.in_(ids), _vaccination_soon())))
    totals = select(func.count(Pet.id), func.count(Pet.owner_id.distinct()))
    if mine:
        totals = totals.where(Pet.id.in_(pet_access.patient_ids(actor)))
    pets_total, owners_total = db.execute(totals).one()

    return page | {
        "items": [
            {
                "pet": pet,
                "last_visit": last.get(pet.id),
                "on_treatment": pet.id in treated,
                "vaccination_soon": pet.id in due,
                "last_no_show": pet.id in no_show,
                "hospital_since": hospital.get(pet.id),
                "status": STATUS_ORDER[ranks[pet.id]],
            }
            for pet in pets
        ],
        "pets_total": pets_total,
        "owners_total": owners_total,
    }
