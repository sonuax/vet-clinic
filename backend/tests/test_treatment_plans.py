import pytest

PRESCRIPTION = {
    "kind": "MEDICATION",
    "name": "Амоксицилін",
    "dosage": "50 мг",
    "interval_hours": 12,
    "duration_days": 7,
    "first_dose_at": "2027-01-10T08:00:00Z",
}


@pytest.fixture
def plan(client, world):
    data = {
        "pet_id": world.pet.id,
        "title": "Лікування отиту",
        "start_date": "2027-01-10",
        "prescriptions": [PRESCRIPTION],
    }
    response = client.post("/api/treatment-plans", json=data, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "ACTIVE" and len(body["prescriptions"]) == 1
    return body


def test_visibility_and_filters(client, world, plan):
    url = f"/api/treatment-plans/{plan['id']}"
    for role in ("owner", "other_vet", "admin"):
        assert client.get(url, headers=world.auth[role]).status_code == 200
    assert client.get(url, headers=world.auth["other_owner"]).status_code == 404

    def total(role, query=""):
        return client.get(f"/api/treatment-plans{query}", headers=world.auth[role]).json()["total"]

    assert total("owner") == 1
    assert total("other_owner") == 0
    assert total("vet", "?status=COMPLETED") == 0
    assert total("vet", f"?pet_id={world.pet.id}&vet_id={world.vet.id}") == 1


def test_only_author_edits(client, world, plan):
    url = f"/api/treatment-plans/{plan['id']}"
    other = world.auth["other_vet"]
    assert client.patch(url, json={"title": "X"}, headers=other).status_code == 403
    assert client.delete(url, headers=other).status_code == 403
    assert client.post(f"{url}/prescriptions", json=PRESCRIPTION, headers=other).status_code == 403
    author = world.auth["vet"]
    response = client.patch(url, json={"status": "COMPLETED"}, headers=author)
    assert response.json()["status"] == "COMPLETED"
    bad = {"end_date": "2027-01-01"}
    assert client.patch(url, json=bad, headers=author).status_code == 422
    assert client.delete(url, headers=world.auth["admin"]).status_code == 204
    assert client.get(url, headers=author).status_code == 404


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


def test_bad_data(client, world):
    base = {"pet_id": world.pet.id, "title": "План", "start_date": "2027-01-10"}
    for change in (
        {"end_date": "2027-01-01"},
        {"medical_record_id": 999999},
        {"prescriptions": [PRESCRIPTION | {"interval_hours": 0}]},
    ):
        response = client.post("/api/treatment-plans", json=base | change, headers=world.auth["vet"])
        assert response.status_code == 422
    missing = base | {"pet_id": 999999}
    response = client.post("/api/treatment-plans", json=missing, headers=world.auth["vet"])
    assert response.status_code == 404


def test_linked_record_cannot_be_deleted(client, world):
    vet = world.auth["vet"]
    record = {"pet_id": world.pet.id, "diagnosis": "Отит"}
    record_id = client.post("/api/medical-records", json=record, headers=vet).json()["id"]
    plan = {
        "pet_id": world.pet.id,
        "medical_record_id": record_id,
        "title": "План",
        "start_date": "2027-01-10",
    }
    assert client.post("/api/treatment-plans", json=plan, headers=vet).status_code == 201
    assert client.delete(f"/api/medical-records/{record_id}", headers=vet).status_code == 409
