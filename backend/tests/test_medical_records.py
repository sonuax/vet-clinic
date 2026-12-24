from datetime import datetime

import pytest

from app.services import scheduling

START = "2027-01-11T10:00:00Z"
AFTER = "2027-01-11T10:05:00+00:00"


def book(client, world, vet="vet", **changes):
    body = {
        "pet_id": world.pet.id,
        "vet_id": getattr(world, vet).id,
        "service_id": world.service.id,
        "starts_at": START,
    }
    response = client.post("/api/appointments", json=body | changes, headers=world.auth["owner"])
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def record(client, world, monkeypatch):
    """Запис, створений через «Завершити прийом» у прийомі свого лікаря."""
    appointment_id = book(client, world)
    monkeypatch.setattr(scheduling, "now", lambda: datetime.fromisoformat(AFTER))
    data = {"appointment_id": appointment_id, "diagnosis": "Отит", "notes": "Краплі"}
    response = client.post("/api/medical-records", json=data, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    assert response.json()["vet_id"] == world.vet.id and response.json()["pet_id"] == world.pet.id
    return response.json()


def test_visibility(client, world, record):
    url = f"/api/medical-records/{record['id']}"
    # інший лікар не бачить тварину, доки вона не стала його пацієнтом; адмін доступу не має
    assert client.get(url, headers=world.auth["other_vet"]).status_code == 404
    for role in ("owner", "vet"):
        assert client.get(url, headers=world.auth[role]).status_code == 200
    assert client.get(url, headers=world.auth["admin"]).status_code == 403
    assert client.get(url, headers=world.auth["other_owner"]).status_code == 404
    listing = client.get("/api/medical-records", headers=world.auth["other_owner"])
    assert listing.json()["total"] == 0
    assert client.get("/api/medical-records", headers=world.auth["other_vet"]).json()["total"] == 0
    found = client.get("/api/medical-records?search=отит", headers=world.auth["owner"])
    assert found.json()["total"] == 1


def test_only_author_edits(client, world, record, monkeypatch):
    # other_vet стає лікарем цієї тварини (запланований прийом): запис бачить, але не змінює
    book(client, world, vet="other_vet", starts_at="2027-02-01T10:00:00Z")
    url = f"/api/medical-records/{record['id']}"
    change = {"diagnosis": "Дерматит"}
    assert client.get(url, headers=world.auth["other_vet"]).status_code == 200
    assert client.patch(url, json=change, headers=world.auth["other_vet"]).status_code == 403
    assert client.delete(url, headers=world.auth["other_vet"]).status_code == 403
    assert client.patch(url, json=change, headers=world.auth["vet"]).json()["diagnosis"] == "Дерматит"
    assert client.delete(url, headers=world.auth["admin"]).status_code == 403
    assert client.delete(url, headers=world.auth["vet"]).status_code == 204


def test_record_only_from_own_appointment(client, world, monkeypatch):
    appointment_id = book(client, world)
    monkeypatch.setattr(scheduling, "now", lambda: datetime.fromisoformat(AFTER))
    data = {"appointment_id": appointment_id, "diagnosis": "Здоровий"}
    post = lambda body, role="vet": client.post("/api/medical-records", json=body, headers=world.auth[role])
    # без прийому, зі «зайвою» твариною, від чужого лікаря, адміна й власника — не створюється
    assert post({"diagnosis": "Здоровий"}).status_code == 422
    assert post(data | {"pet_id": world.pet.id}).status_code == 422
    assert post(data, "other_vet").status_code == 403
    assert post(data, "admin").status_code == 403
    assert post(data, "owner").status_code == 403
    assert post(data | {"appointment_id": 999999}).status_code == 404
    assert post(data).status_code == 201
    assert post(data).status_code == 409


def test_appointment_link(client, world, monkeypatch):
    appointment_id = book(client, world)
    headers = world.auth["vet"]
    data = {"appointment_id": appointment_id, "diagnosis": "Здоровий"}
    # прийом ще не почався
    assert client.post("/api/medical-records", json=data, headers=headers).status_code == 422
    monkeypatch.setattr(scheduling, "now", lambda: datetime.fromisoformat(AFTER))
    assert client.post("/api/medical-records", json=data, headers=headers).status_code == 201
    url = f"/api/appointments/{appointment_id}"
    assert client.delete(url, headers=world.auth["admin"]).status_code == 409
