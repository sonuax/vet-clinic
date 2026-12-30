"""Медичний запис очима власника: без приміток лікаря, лише своїх тварин; дані для виписки з прийому."""

import pytest

pytestmark = pytest.mark.usefixtures("clinical")  # `world.record` — запис лікаря `vet` про `world.pet`

FIRST = "2027-01-10T08:00:00Z"


@pytest.fixture
def record(world, db):
    world.record.notes = "Власник тривожний, пояснити дозування ще раз"
    world.record.recommendations = "Дієта 2 тижні"
    db.commit()
    return world.record


def get(client, world, role, path):
    response = client.get(path, headers=world.auth[role])
    assert response.status_code == 200, response.text
    return response.json()


def test_owner_gets_record_without_notes(client, world, record):
    one = get(client, world, "owner", f"/api/medical-records/{record.id}")
    listed = get(client, world, "owner", "/api/medical-records")["items"]
    assert [item["id"] for item in listed] == [record.id]
    for item in (one, listed[0]):
        assert "notes" not in item
        assert item["recommendations"] == "Дієта 2 тижні"


def test_vet_gets_notes(client, world, record):
    assert get(client, world, "vet", f"/api/medical-records/{record.id}")["notes"] == record.notes
    assert get(client, world, "vet", "/api/medical-records")["items"][0]["notes"] == record.notes


def test_other_owner_gets_404(client, world, record):
    response = client.get(f"/api/medical-records/{record.id}", headers=world.auth["other_owner"])
    assert response.status_code == 404
    assert get(client, world, "other_owner", "/api/medical-records")["items"] == []


def test_statement_data_includes_plan(client, world, record):
    """Виписка будується з наявних маршрутів: запис, план за ним і процедури з формулою дози."""
    body = {
        "medical_record_id": record.id,
        "title": "Лікування гастриту",
        "start_date": "2027-01-10",
        "prescriptions": [
            {"kind": "MEDICATION", "name": "Омепразол", "dose_mg_per_kg": "1", "place": "HOME",
             "interval_hours": 24, "duration_days": 3, "first_dose_at": FIRST},
        ],
    }
    created = client.post("/api/treatment-plans", json=body, headers=world.auth["vet"])
    assert created.status_code == 201, created.text

    plans = [plan for plan in get(client, world, "owner", "/api/treatment-plans")["items"] if plan["medical_record_id"] == record.id]
    assert [plan["title"] for plan in plans] == ["Лікування гастриту"]
    (prescription,) = plans[0]["prescriptions"]
    assert (prescription["name"], prescription["dose_mg_per_kg"], prescription["interval_hours"], prescription["duration_days"]) == ("Омепразол", "1.000", 24, 3)

    doses = get(client, world, "owner", f"/api/treatment-procedures?plan_id={plans[0]['id']}&limit=100")["items"]
    assert len(doses) == 3
    weight = f"{world.pet.weight_kg.normalize():f}".replace(".", ",")
    assert {dose["dose_formula"] for dose in doses} == {f"{weight} кг × 1 мг/кг = {weight} мг"}

    # чужий власник плану не бачить
    others = get(client, world, "other_owner", "/api/treatment-plans")["items"]
    assert all(plan["medical_record_id"] != record.id for plan in others)


def test_record_without_plan_has_no_plans(client, world, record):
    plans = get(client, world, "owner", "/api/treatment-plans")["items"]
    assert [plan for plan in plans if plan["medical_record_id"] == record.id] == []
