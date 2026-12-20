from datetime import datetime

import pytest

from app.services import scheduling


@pytest.fixture
def record(client, world):
    data = {"pet_id": world.pet.id, "diagnosis": "Отит", "notes": "Краплі"}
    response = client.post("/api/medical-records", json=data, headers=world.auth["vet"])
    assert response.status_code == 201
    assert response.json()["vet_id"] == world.vet.id
    return response.json()


def test_visibility(client, world, record):
    url = f"/api/medical-records/{record['id']}"
    for role in ("owner", "vet", "other_vet", "admin"):
        assert client.get(url, headers=world.auth[role]).status_code == 200
    assert client.get(url, headers=world.auth["other_owner"]).status_code == 404
    listing = client.get("/api/medical-records", headers=world.auth["other_owner"])
    assert listing.json()["total"] == 0
    found = client.get("/api/medical-records?search=отит", headers=world.auth["owner"])
    assert found.json()["total"] == 1


def test_only_author_edits(client, world, record):
    url = f"/api/medical-records/{record['id']}"
    change = {"diagnosis": "Дерматит"}
    assert client.patch(url, json=change, headers=world.auth["other_vet"]).status_code == 403
    assert client.delete(url, headers=world.auth["other_vet"]).status_code == 403
    assert client.patch(url, json=change, headers=world.auth["vet"]).json()["diagnosis"] == "Дерматит"
    assert client.delete(url, headers=world.auth["admin"]).status_code == 204


def test_appointment_link(client, world, monkeypatch):
    booking = {
        "pet_id": world.pet.id,
        "vet_id": world.vet.id,
        "service_id": world.service.id,
        "starts_at": "2027-01-11T10:00:00Z",
    }
    headers = world.auth["vet"]
    appointment_id = client.post("/api/appointments", json=booking, headers=headers).json()["id"]
    monkeypatch.setattr(scheduling, "now", lambda: datetime.fromisoformat("2027-01-11T10:05:00+00:00"))
    data = {"pet_id": world.pet.id, "appointment_id": appointment_id, "diagnosis": "Здоровий"}
    wrong_pet = data | {"pet_id": world.other_pet.id}
    assert client.post("/api/medical-records", json=wrong_pet, headers=headers).status_code == 422
    assert client.post("/api/medical-records", json=data, headers=headers).status_code == 201
    assert client.post("/api/medical-records", json=data, headers=headers).status_code == 409
    url = f"/api/appointments/{appointment_id}"
    assert client.delete(url, headers=world.auth["admin"]).status_code == 409
