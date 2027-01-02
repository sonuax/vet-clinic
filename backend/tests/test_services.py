NEW = {"name": "Рентген", "price": "800.00", "duration_minutes": 30}


def test_admin_crud(client, world):
    headers = world.auth["admin"]
    created = client.post("/api/services", json=NEW, headers=headers)
    assert created.status_code == 201
    url = f"/api/services/{created.json()['id']}"
    assert client.post("/api/services", json=NEW, headers=headers).status_code == 409
    assert client.patch(url, json={"price": "900"}, headers=headers).json()["price"] == "900.00"
    assert client.delete(url, headers=headers).status_code == 204
    assert client.get(url, headers=headers).status_code == 404


def test_validation(client, world):
    for change in ({"price": -1}, {"duration_minutes": 0}, {"name": ""}):
        response = client.post("/api/services", json=NEW | change, headers=world.auth["admin"])
        assert response.status_code == 422


def test_inactive_is_hidden_from_owner(client, world):
    url = f"/api/services/{world.service.id}"
    client.patch(url, json={"is_active": False}, headers=world.auth["admin"])
    assert client.get(url, headers=world.auth["owner"]).status_code == 404
    assert client.get(url, headers=world.auth["vet"]).status_code == 200
    totals = {
        role: client.get("/api/services", headers=world.auth[role]).json()["total"]
        for role in ("owner", "vet", "admin")
    }
    # персонал бачить ще й «Стаціонар (доба)»; власник його не бачить (на стаціонар не записуються)
    assert totals == {"owner": 6, "vet": 8, "admin": 8}
    response = client.get("/api/services?is_active=false", headers=world.auth["owner"])
    assert response.json()["total"] == 0


def test_used_service_cannot_be_deleted(client, world):
    appointment = {
        "pet_id": world.pet.id,
        "vet_id": world.vet.id,
        "service_id": world.service.id,
        "starts_at": "2027-01-11T10:00:00Z",
    }
    client.post("/api/appointments", json=appointment, headers=world.auth["admin"])
    response = client.delete(f"/api/services/{world.service.id}", headers=world.auth["admin"])
    assert response.status_code == 409
