import pytest


def names(client, headers, **params):
    response = client.get("/api/pets", params=params, headers=headers)
    return [pet["name"] for pet in response.json()["items"]]


def test_owner_sees_only_own_pets(client, world):
    assert "Чужий" not in names(client, world.auth["owner"])
    assert names(client, world.auth["owner"], owner_id=world.other_owner.id) == []
    assert len(names(client, world.auth["admin"])) == 4
    # лікар бачить лише своїх пацієнтів: поки в нього немає прийомів, жодної тварини
    assert names(client, world.auth["vet"]) == []


@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
def test_foreign_pet_is_hidden_from_owner(client, world, method):
    response = client.request(
        method, f"/api/pets/{world.other_pet.id}", headers=world.auth["owner"], json={}
    )
    assert response.status_code == 404


def test_owner_creates_only_own_pet(client, world):
    data = {"name": "Мурка", "species_group": "кіт"}
    response = client.post("/api/pets", json=data, headers=world.auth["owner"])
    assert response.status_code == 201
    assert response.json()["owner_id"] == world.owner.id
    assert response.json()["sex"] == "UNKNOWN"
    foreign = data | {"owner_id": world.other_owner.id}
    assert client.post("/api/pets", json=foreign, headers=world.auth["owner"]).status_code == 403


@pytest.mark.parametrize("role", ["vet", "admin"])
def test_staff_must_name_an_owner(client, world, role):
    data = {"name": "Мурка", "species_group": "кіт"}
    headers = world.auth[role]
    assert client.post("/api/pets", json=data, headers=headers).status_code == 422
    wrong = data | {"owner_id": world.vet.id}
    assert client.post("/api/pets", json=wrong, headers=headers).status_code == 422
    good = data | {"owner_id": world.owner.id}
    assert client.post("/api/pets", json=good, headers=headers).status_code == 201


def test_update_delete_and_microchip(client, world):
    url = f"/api/pets/{world.pet.id}"
    headers = world.auth["owner"]
    response = client.patch(url, json={"weight_kg": "6.10", "breed": None}, headers=headers)
    assert response.json()["weight_kg"] == "6.10" and response.json()["breed"] is None
    for body in ({"name": None}, {"owner_id": world.other_owner.id}, {"weight_kg": 0}):
        assert client.patch(url, json=body, headers=headers).status_code == 422
    other = f"/api/pets/{world.other_pet.id}"
    taken = {"microchip": world.pet.microchip}
    assert client.patch(other, json=taken, headers=world.auth["admin"]).status_code == 409
    assert client.delete(url, headers=headers).status_code == 204
    assert client.get(url, headers=headers).status_code == 404


def test_search_filters(client, world):
    headers = world.auth["admin"]
    assert names(client, headers, search="Барс") == ["Барсик"]
    assert names(client, headers, search="000000002") == ["Луна"]
    assert names(client, headers, species="кіт", owner_id=world.other_owner.id) == ["Чужий"]


def test_vet_sees_only_own_patients(client, world, clinical):
    vet = world.auth["vet"]
    # пацієнт — тварина, у якої є прийом із цим лікарем не в статусі CANCELLED
    assert names(client, vet) == ["Барсик"]
    assert client.get(f"/api/pets/{world.pet.id}", headers=vet).status_code == 200
    # чужа тварина: 404, а не 403
    for method in ("GET", "PATCH"):
        response = client.request(method, f"/api/pets/{world.other_pet.id}", headers=vet, json={})
        assert response.status_code == 404
    assert client.get(f"/api/pets/{world.pet.id}", headers=world.auth["other_vet"]).status_code == 404
    assert names(client, world.auth["other_vet"]) == []


def test_cancelled_appointment_does_not_make_a_patient(client, world, db):
    booking = {
        "pet_id": world.pet.id,
        "vet_id": world.vet.id,
        "service_id": world.service.id,
        "starts_at": "2027-01-11T10:00:00Z",
    }
    created = client.post("/api/appointments", json=booking, headers=world.auth["owner"]).json()
    assert names(client, world.auth["vet"]) == ["Барсик"]
    cancel = client.patch(f"/api/appointments/{created['id']}", json={"status": "CANCELLED"}, headers=world.auth["owner"])
    assert cancel.status_code == 200
    assert names(client, world.auth["vet"]) == []
    assert client.get(f"/api/pets/{world.pet.id}", headers=world.auth["vet"]).status_code == 404
    # власний скасований прийом лікар усе ж бачить
    assert client.get(f"/api/appointments/{created['id']}", headers=world.auth["vet"]).status_code == 200
