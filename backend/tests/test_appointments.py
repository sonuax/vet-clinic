from datetime import datetime

import pytest

START = "2027-01-10T10:00:00Z"


def payload(world, **changes):
    data = {
        "pet_id": world.pet.id,
        "vet_id": world.vet.id,
        "service_id": world.service.id,
        "starts_at": START,
    }
    return data | changes


def create(client, world, role="owner", **changes):
    return client.post("/api/appointments", json=payload(world, **changes), headers=world.auth[role])


def minutes(body):
    parse = datetime.fromisoformat
    return (parse(body["ends_at"]) - parse(body["starts_at"])).total_seconds() / 60


def test_end_is_computed_from_service(client, world):
    body = create(client, world).json()
    assert body["status"] == "SCHEDULED"
    assert minutes(body) == 30


def test_owner_books_only_own_pet(client, world):
    assert create(client, world, pet_id=world.other_pet.id).status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"vet_id": 999999},
        {"service_id": 999999},
        {"service_id": None},
        {"ends_at": START},
        {"starts_at": "2027-01-10T10:00:00"},
        {"status": "COMPLETED"},
    ],
)
def test_bad_data(client, world, changes):
    assert create(client, world, **changes).status_code == 422


def test_visibility_and_filters(client, world):
    create(client, world)
    create(client, world, "admin", pet_id=world.other_pet.id, starts_at="2027-02-01T10:00:00Z")

    def total(role, **params):
        response = client.get("/api/appointments", params=params, headers=world.auth[role])
        return response.json()["total"]

    assert (total("owner"), total("vet"), total("admin")) == (1, 2, 2)
    assert total("other_owner") == 1
    assert total("vet", pet_id=world.other_pet.id) == 1
    assert total("vet", vet_id=world.other_vet.id) == 0
    assert total("vet", status="CANCELLED") == 0
    assert total("vet", date_from="2027-01-20T00:00:00Z") == 1
    assert total("vet", date_to="2027-01-20T00:00:00Z") == 1


def test_owner_can_only_cancel(client, world):
    url = f"/api/appointments/{create(client, world).json()['id']}"
    owner = world.auth["owner"]
    assert client.patch(url, json={"reason": "інше"}, headers=owner).status_code == 403
    assert client.patch(url, json={"status": "COMPLETED"}, headers=owner).status_code == 403
    cancel = {"status": "CANCELLED"}
    assert client.patch(url, json=cancel, headers=world.auth["other_owner"]).status_code == 404
    assert client.patch(url, json=cancel, headers=owner).json()["status"] == "CANCELLED"
    assert client.patch(url, json=cancel, headers=owner).status_code == 409


def test_staff_updates_and_admin_deletes(client, world):
    url = f"/api/appointments/{create(client, world).json()['id']}"
    moved = client.patch(url, json={"starts_at": "2027-03-01T09:00:00Z"}, headers=world.auth["vet"])
    assert minutes(moved.json()) == 30
    bad = {"ends_at": "2027-01-01T00:00:00Z"}
    assert client.patch(url, json=bad, headers=world.auth["vet"]).status_code == 422
    assert client.delete(url, headers=world.auth["admin"]).status_code == 204
    assert client.get(url, headers=world.auth["admin"]).status_code == 404


def test_pet_with_appointment_cannot_be_deleted(client, world):
    create(client, world)
    response = client.delete(f"/api/pets/{world.pet.id}", headers=world.auth["owner"])
    assert response.status_code == 409
