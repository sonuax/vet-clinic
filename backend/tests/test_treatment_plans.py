import pytest

PRESCRIPTION = {
    "kind": "MEDICATION",
    "name": "Амоксицилін",
    "dosage": "50 мг",
    "interval_hours": 12,
    "duration_days": 7,
    "first_dose_at": "2027-01-10T08:00:00Z",
}


def body(world, **changes):
    return {
        "medical_record_id": world.record.id,
        "title": "Лікування отиту",
        "start_date": "2027-01-10",
        "prescriptions": [PRESCRIPTION],
    } | changes


@pytest.fixture
def plan(client, clinical):
    world = clinical
    response = client.post("/api/treatment-plans", json=body(world), headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["status"] == "ACTIVE" and len(created["prescriptions"]) == 1
    assert created["pet_id"] == world.pet.id and created["medical_record_id"] == world.record.id
    return created


def make_patient(client, world, vet="other_vet"):
    """Тварина стає пацієнтом ще одного лікаря: у нього є запланований прийом."""
    booking = {
        "pet_id": world.pet.id,
        "vet_id": getattr(world, vet).id,
        "service_id": world.service.id,
        "starts_at": "2027-02-01T10:00:00Z",
    }
    response = client.post("/api/appointments", json=booking, headers=world.auth["owner"])
    assert response.status_code == 201, response.text


def test_visibility_and_filters(client, world, plan):
    url = f"/api/treatment-plans/{plan['id']}"
    # чужий для лікаря пацієнт: 404, а не 403
    assert client.get(url, headers=world.auth["other_vet"]).status_code == 404
    for role in ("owner", "vet"):
        assert client.get(url, headers=world.auth[role]).status_code == 200
    assert client.get(url, headers=world.auth["admin"]).status_code == 403
    assert client.get(url, headers=world.auth["other_owner"]).status_code == 404
    make_patient(client, world)
    assert client.get(url, headers=world.auth["other_vet"]).status_code == 200

    def total(role, query=""):
        return client.get(f"/api/treatment-plans{query}", headers=world.auth[role]).json()["total"]

    assert total("owner") == 1 and total("other_owner") == 0 and total("other_vet") == 1
    assert total("vet", "?status=COMPLETED") == 0
    assert total("vet", f"?pet_id={world.pet.id}&vet_id={world.vet.id}") == 1


def test_plan_needs_medical_record(client, clinical):
    world = clinical
    vet = world.auth["vet"]
    no_record = body(world)
    del no_record["medical_record_id"]
    assert client.post("/api/treatment-plans", json=no_record, headers=vet).status_code == 422
    # тварину задавати не можна: вона береться із запису
    with_pet = body(world, pet_id=world.pet.id)
    assert client.post("/api/treatment-plans", json=with_pet, headers=vet).status_code == 422
    assert client.post("/api/treatment-plans", json=body(world, medical_record_id=999999), headers=vet).status_code == 404


def test_only_record_author_creates_plan(client, clinical):
    world = clinical
    data = body(world)
    # інший лікар без цього пацієнта запису не бачить, адмін і власник плану не створюють
    assert client.post("/api/treatment-plans", json=data, headers=world.auth["other_vet"]).status_code == 404
    make_patient(client, world)
    assert client.post("/api/treatment-plans", json=data, headers=world.auth["other_vet"]).status_code == 403
    assert client.post("/api/treatment-plans", json=data, headers=world.auth["admin"]).status_code == 403
    assert client.post("/api/treatment-plans", json=data, headers=world.auth["owner"]).status_code == 403
    assert client.post("/api/treatment-plans", json=data, headers=world.auth["vet"]).status_code == 201


def test_patients_vets_edit_admin_has_no_access(client, world, plan):
    url = f"/api/treatment-plans/{plan['id']}"
    other, admin = world.auth["other_vet"], world.auth["admin"]
    # чужий пацієнт: 404 на будь-яку зміну
    assert client.patch(url, json={"title": "X"}, headers=other).status_code == 404
    assert client.delete(url, headers=other).status_code == 404
    assert client.post(f"{url}/prescriptions", json=PRESCRIPTION, headers=other).status_code == 404
    # адміністратор доступу не має
    assert client.patch(url, json={"title": "X"}, headers=admin).status_code == 403
    assert client.post(f"{url}/prescriptions", json=PRESCRIPTION, headers=admin).status_code == 403
    assert client.delete(url, headers=admin).status_code == 403
    # лікар, у якого тварина пацієнт, змінює й скасовує план, навіть не будучи автором
    make_patient(client, world)
    assert client.patch(url, json={"title": "Нова назва"}, headers=other).json()["title"] == "Нова назва"
    assert client.post(f"{url}/prescriptions", json=PRESCRIPTION, headers=other).status_code == 201
    cancelled = client.patch(url, json={"status": "CANCELLED"}, headers=other)
    assert cancelled.json()["status"] == "CANCELLED"
    bad = {"end_date": "2027-01-01"}
    assert client.patch(url, json=bad, headers=world.auth["vet"]).status_code == 422
    assert client.delete(url, headers=world.auth["vet"]).status_code == 204
    assert client.get(url, headers=world.auth["vet"]).status_code == 404


def test_prescription_crud(client, world, plan):
    url = f"/api/treatment-plans/{plan['id']}"
    vet = world.auth["vet"]
    added = client.post(
        f"{url}/prescriptions", json=PRESCRIPTION | {"kind": "VACCINATION"}, headers=vet
    )
    assert added.status_code == 201
    item = f"{url}/prescriptions/{added.json()['id']}"
    changed = client.patch(item, json={"interval_hours": None, "name": "Нобівак"}, headers=vet)
    assert changed.json()["interval_hours"] is None and changed.json()["name"] == "Нобівак"
    assert len(client.get(url, headers=vet).json()["prescriptions"]) == 2
    assert client.delete(item, headers=vet).status_code == 204
    assert len(client.get(url, headers=vet).json()["prescriptions"]) == 1
    assert client.delete(item, headers=vet).status_code == 404


def test_bad_data(client, clinical):
    world = clinical
    for change in (
        {"end_date": "2027-01-01"},
        {"prescriptions": [PRESCRIPTION | {"interval_hours": 0}]},
    ):
        response = client.post("/api/treatment-plans", json=body(world) | change, headers=world.auth["vet"])
        assert response.status_code == 422


def test_linked_record_cannot_be_deleted(client, world, plan):
    assert client.delete(f"/api/medical-records/{world.record.id}", headers=world.auth["vet"]).status_code == 409
