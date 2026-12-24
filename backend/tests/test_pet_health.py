from decimal import Decimal

from sqlalchemy import select

from app.db.seed import seed
from app.models import Service

START = "2027-03-01T10:00:00+02:00"


def illness(db):
    return db.scalar(select(Service).where(Service.name == "Прийом при захворюванні"))


def test_health_fields_are_saved_and_deduplicated(client, world):
    url = f"/api/pets/{world.pet.id}"
    data = {
        "allergies": ["Пеніцилін", " курятина ", "пеніцилін"],
        "chronic_conditions": "Гастрит",
        "notes": "Нервує",
    }
    body = client.patch(url, json=data, headers=world.auth["owner"]).json()
    assert body["allergies"] == ["Пеніцилін", "курятина"]
    assert (body["chronic_conditions"], body["notes"]) == ("Гастрит", "Нервує")
    assert body["owner"]["email"] == "owner@example.com"
    assert client.patch(url, json={"allergies": None}, headers=world.auth["owner"]).status_code == 422
    assert client.patch(url, json={"notes": None}, headers=world.auth["owner"]).json()["notes"] is None


def test_new_pet_has_no_allergies(client, world):
    response = client.post("/api/pets", json={"name": "Нова", "species_group": "кіт"}, headers=world.auth["owner"])
    assert response.json()["allergies"] == []


def test_preview_warns_about_allergy(client, world, clinical):
    client.patch(f"/api/pets/{world.pet.id}", json={"allergies": ["пеніцилін"]}, headers=world.auth["owner"])

    def warnings(name):
        item = {"kind": "MEDICATION", "name": name, "first_dose_at": START, "duration_days": 1, "interval_hours": 24}
        response = client.post(
            "/api/treatment-plans/preview",
            json={"pet_id": world.pet.id, "prescriptions": [item]},
            headers=world.auth["vet"],
        )
        assert response.status_code == 200, response.text
        return [w for w in response.json()["warnings"] if w.startswith("Алергія")]

    assert len(warnings("ПЕНІЦИЛІН")) == 1
    assert len(warnings("Пеніцилін G")) == 1
    assert warnings("Амоксицилін") == []
    assert warnings("Пеніцилінамін") == []


def test_reason_is_required_for_illness_visit(client, world, db):
    data = {"pet_id": world.pet.id, "vet_id": world.vet.id, "service_id": illness(db).id, "starts_at": START}
    post = lambda **extra: client.post("/api/appointments", json=data | extra, headers=world.auth["owner"])
    assert post().status_code == 422
    assert post(reason="   ").status_code == 422
    created = post(reason="Чухає вухо")
    assert created.status_code == 201, created.text

    url = f"/api/appointments/{created.json()['id']}"
    assert client.patch(url, json={"reason": None}, headers=world.auth["vet"]).status_code == 422
    assert client.patch(url, json={"status": "CANCELLED"}, headers=world.auth["owner"]).status_code == 200


def test_switching_service_to_illness_needs_reason(client, world, db):
    data = {"pet_id": world.pet.id, "vet_id": world.vet.id, "service_id": world.service.id, "starts_at": START}
    created = client.post("/api/appointments", json=data, headers=world.auth["owner"])
    url = f"/api/appointments/{created.json()['id']}"
    change = {"service_id": illness(db).id}
    assert client.patch(url, json=change, headers=world.auth["vet"]).status_code == 422
    assert client.patch(url, json=change | {"reason": "Кашель"}, headers=world.auth["vet"]).status_code == 200


def test_seed_retires_old_demo_services(db):
    db.add(Service(name="Первинний огляд", price=Decimal("450"), duration_minutes=30))
    db.commit()
    seed(db)
    assert db.scalar(select(Service.is_active).where(Service.name == "Первинний огляд")) is False
