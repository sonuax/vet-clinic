"""Список пацієнтів клініки для лікаря: пошук, фільтри та стан кожної тварини."""

from datetime import timedelta
from enum import StrEnum

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    Appointment,
    AppointmentStatus,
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
from app.services import pets as pet_access
from app.services import scheduling
from app.services.common import paginate

VACCINATION_SOON = timedelta(days=30)


class PatientFilter(StrEnum):
    TREATMENT = "treatment"
    VACCINATION = "vaccination"
    CATS = "cats"
    DOGS = "dogs"
    BIRDS = "birds"


# вид тварини — вільний текст, тому шукаємо за коренем слова
SPECIES = {
    PatientFilter.CATS: "к[іи]т|к[іи]шк|кот",
    PatientFilter.DOGS: "соб|пес",
    PatientFilter.BIRDS: "папуг|птах",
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
    db: Session, actor: User, *, search: str | None, only: PatientFilter | None, limit: int, offset: int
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
        query = query.where(Pet.species.op("~*")(SPECIES[only]))
    page = paginate(db, query.order_by(Pet.name, Pet.id), limit, offset)

    pets = page["items"]
    ids = [pet.id for pet in pets]
    visits = db.execute(
        select(Appointment.pet_id, Appointment.starts_at, Service.name)
        .outerjoin(Service, Appointment.service_id == Service.id)
        .where(
            Appointment.pet_id.in_(ids),
            Appointment.starts_at <= scheduling.now(),
            Appointment.status.not_in((AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW)),
        )
        # DISTINCT ON: по одному (останньому) візиту на тварину
        .distinct(Appointment.pet_id)
        .order_by(Appointment.pet_id, Appointment.starts_at.desc())
    )
    last = {pet_id: {"starts_at": at, "service": name} for pet_id, at, name in visits}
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
            }
            for pet in pets
        ],
        "pets_total": pets_total,
        "owners_total": owners_total,
    }
