"""Кабінет лікаря: запис із прийому, неявка, пацієнти, preview."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import Appointment, Pet
from app.services import scheduling

START = "2027-03-01T10:00:00+02:00"
DURING = datetime(2027, 3, 1, 8, 20, tzinfo=timezone.utc)


@pytest.fixture
def appointment(client, world):
    data = {
        "pet_id": world.pet.id,
        "vet_id": world.vet.id,
        "service_id": world.service.id,
        "starts_at": START,
    }
    return client.post("/api/appointments", json=data, headers=world.auth["vet"]).json()


@pytest.fixture
def clock(monkeypatch):
    """Переносить «зараз» у момент прийому."""

    def move(moment=DURING):
        monkeypatch.setattr(scheduling, "now", lambda: moment)

    return move


def status(client, world, appointment, value, role="vet"):
    return client.patch(
        f"/api/appointments/{appointment['id']}", json={"status": value}, headers=world.auth[role]
    )


def record(client, world, appointment, **extra):
    data = {"appointment_id": appointment["id"], "diagnosis": "Отит"}
    return client.post("/api/medical-records", json=data | extra, headers=world.auth["vet"])


def prescription(**extra):
    item = {
        "kind": "MEDICATION",
        "name": "Амоксицилін",
        "dose_mg_per_kg": 10,
        "interval_hours": 24,
        "duration_days": 2,
        "first_dose_at": START,
    }
    return item | extra


def add_plan(client, world, *items):
    # план створюється лише із медичного запису (тут — `clinical`)
    data = {
        "medical_record_id": world.record.id,
        "title": "Курс",
        "start_date": "2027-03-01",
        "prescriptions": list(items),
    }
    return client.post("/api/treatment-plans", json=data, headers=world.auth["vet"])


def test_record_completes_appointment_and_updates_weight(client, world, clinical, appointment, clock):
    add_plan(client, world, prescription(first_dose_at="2027-03-02T10:00:00+02:00"))
    clock()
    fields = {
        "complaints": "Трусить головою",
        "examination": "Почервоніння",
        "recommendations": "Повторний огляд",
        "weight_kg": 6,
    }
    body = record(client, world, appointment, **fields).json()
    assert body["appointment_id"] == appointment["id"]
    assert (body["complaints"], body["weight_kg"]) == ("Трусить головою", "6.00")

    headers = world.auth["vet"]
    saved = client.get(f"/api/appointments/{appointment['id']}", headers=headers).json()
    assert saved["status"] == "COMPLETED"
    assert client.get(f"/api/pets/{world.pet.id}", headers=headers).json()["weight_kg"] == "6.00"
    doses = client.get("/api/treatment-procedures", headers=headers).json()["items"]
    assert {dose["dose_mg"] for dose in doses} == {"60.00"}


def test_record_needs_started_and_not_cancelled_appointment(client, world, appointment, clock):
    assert record(client, world, appointment).status_code == 422
    clock()
    assert status(client, world, appointment, "NO_SHOW").status_code == 200
    assert record(client, world, appointment).status_code == 409


def test_no_show_and_completed_only_after_start(client, world, appointment, clock):
    for value in ("NO_SHOW", "COMPLETED"):
        assert status(client, world, appointment, value).status_code == 422
    clock()
    assert status(client, world, appointment, "NO_SHOW", role="owner").status_code == 403
    assert status(client, world, appointment, "NO_SHOW").json()["status"] == "NO_SHOW"


def test_no_show_is_impossible_with_record(client, world, appointment, clock):
    clock()
    record(client, world, appointment)
    assert status(client, world, appointment, "NO_SHOW").status_code == 409


def test_patients_are_only_for_vets(client, world):
    for role in ("owner", "admin"):
        assert client.get("/api/patients", headers=world.auth[role]).status_code == 403
    assert client.get("/api/patients", headers=world.auth["vet"]).status_code == 200


def adopt_all(db, world):
    """Усі тварини стають пацієнтами `vet`."""
    at = datetime(2027, 3, 3, 8, 0, tzinfo=timezone.utc)
    for index, pet in enumerate(db.scalars(select(Pet))):
        start = at + timedelta(hours=index)
        db.add(Appointment(pet_id=pet.id, vet_id=world.vet.id, starts_at=start, ends_at=start + timedelta(minutes=30)))
    db.commit()


def patients(client, world, role="vet", **params):
    response = client.get("/api/patients", params=params, headers=world.auth[role])
    assert response.status_code == 200, response.text
    return response.json()


def names(page):
    return {item["pet"]["name"] for item in page["items"]}


def test_patient_search_and_species_filters(client, world, db):
    client.post(
        "/api/pets", json={"name": "Бобік", "species_group": "собака", "species": "Пес"}, headers=world.auth["owner"]
    )
    adopt_all(db, world)
    page = patients(client, world)
    assert page["total"] == page["pets_total"] == 5
    assert page["owners_total"] == 2
    assert names(patients(client, world, search="чуж")) == {"Чужий"}
    assert names(patients(client, world, search="other_owner")) == {"Чужий"}
    assert names(patients(client, world, filter="cats")) == {"Барсик", "Чужий"}
    assert names(patients(client, world, filter="dogs")) == {"Луна", "Бобік"}
    assert names(patients(client, world, filter="birds")) == {"Кеша"}
    assert patients(client, world, limit=2)["total"] == 5


def test_patient_search_by_phone(client, world, db):
    world.owner.phone = "+380 (67) 123-45-67"
    adopt_all(db, world)
    assert patients(client, world, search="067 123 45")["total"] == 3
    assert patients(client, world, search="999999")["total"] == 0


def test_vet_sees_only_own_patients(client, world, appointment):
    client.post("/api/pets", json={"name": "Бобік", "species_group": "собака", "species": "Пес"}, headers=world.auth["owner"])
    page = patients(client, world, "vet")
    # прийом є лише в Барсика; пошук і лічильники теж рахуються лише по пацієнтах лікаря
    assert names(page) == {"Барсик"} and page["total"] == page["pets_total"] == 1
    assert page["owners_total"] == 1
    assert names(patients(client, world, "vet", search="Бобік")) == set()
    assert names(patients(client, world, "vet", filter="dogs")) == set()
    assert patients(client, world, "other_vet")["total"] == 0


def test_patient_state(client, world, clinical, appointment, clock):
    add_plan(client, world, prescription())
    add_plan(
        client,
        world,
        {"kind": "VACCINATION", "name": "Сказ", "first_dose_at": "2027-03-10T10:00:00+02:00"},
    )
    clock()
    page = patients(client, world, "vet", filter="treatment")
    assert page["total"] == 1
    item = page["items"][0]
    assert item["on_treatment"] and item["vaccination_soon"]
    assert item["last_visit"]["service"] == "Профілактичний огляд"
    assert names(patients(client, world, "vet", filter="vaccination")) == names(page)


def test_preview_numbers_prescriptions_in_conflicts(client, world, clinical):
    body = {
        "pet_id": world.pet.id,
        "prescriptions": [prescription(), prescription(name="Краплі", dose_mg_per_kg=None)],
    }
    result = client.post("/api/treatment-plans/preview", json=body, headers=world.auth["vet"]).json()
    assert {item["prescription_index"] for item in result["procedures"]} == {0, 1}
    move = result["conflicts"][0]["move"]
    assert move["prescription_index"] == 1
