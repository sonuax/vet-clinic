from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.db.seed import DEMO_DRUGS, DEMO_PETS, DEMO_SERVICES, seed
from app.models import (
    Drug,
    Pet,
    Prescription,
    PrescriptionKind,
    Service,
    Sex,
    TreatmentPlan,
    TreatmentProcedure,
)
from app.services import users


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_seed_is_idempotent(db):
    assert seed(db) == {
        "users": 0, "services": 0, "pets": 0, "linked": 0, "specializations": 0, "drugs": 0, "drugs_linked": 0,
        "record_templates": 0, "plan_templates": 0,
    }
    assert count(db, Service) == len(DEMO_SERVICES)
    assert count(db, Drug) == len(DEMO_DRUGS)
    assert count(db, Pet) == len(DEMO_PETS)


def test_deleting_prescription_cascades_to_procedures(db):
    now = datetime.now(timezone.utc)
    pet = db.scalars(select(Pet)).first()
    vet = users.get_by_email(db, "vet@example.com")
    plan = TreatmentPlan(pet_id=pet.id, vet_id=vet.id, title="План", start_date=now.date())
    prescription = Prescription(
        plan=plan, kind=PrescriptionKind.MEDICATION, name="Препарат", first_dose_at=now
    )
    db.add(TreatmentProcedure(plan=plan, prescription=prescription, name="Доза", scheduled_at=now))
    db.commit()

    # видаляємо напряму в SQL, щоб перевірити саме ondelete у базі
    db.execute(text("DELETE FROM prescriptions"))
    assert count(db, TreatmentProcedure) == 0


@pytest.mark.parametrize(
    "table,column", [("pets", "sex"), ("services", "price"), ("services", "duration_minutes")]
)
def test_check_constraints(db, table, column):
    value = "'OTHER'" if column == "sex" else "-1"
    with pytest.raises(IntegrityError):
        db.execute(text(f"UPDATE {table} SET {column} = {value}"))


def test_microchip_is_unique(db):
    owner = users.get_by_email(db, "owner@example.com")
    db.add(
        Pet(
            owner_id=owner.id,
            name="Двійник",
            species_group="кіт",
            species="Кіт",
            sex=Sex.MALE,
            microchip=DEMO_PETS[0]["microchip"],
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
