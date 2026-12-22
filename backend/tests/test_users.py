def test_admin_creates_vet_who_can_log_in(client, world):
    data = {"email": "doc@example.com", "password": "Password1!", "full_name": "Лікар"}
    response = client.post("/api/users", json=data, headers=world.auth["admin"])
    assert response.status_code == 201
    assert response.json()["role"] == "VET"
    login = client.post("/api/auth/login", data={"username": data["email"], "password": data["password"]})
    assert login.status_code == 200
    assert client.post("/api/users", json=data, headers=world.auth["admin"]).status_code == 409


def test_deactivation_blocks_access(client, world):
    url = f"/api/users/{world.vet.id}"
    response = client.patch(url, json={"is_active": False}, headers=world.auth["admin"])
    assert response.json()["is_active"] is False
    assert client.get("/api/auth/me", headers=world.auth["vet"]).status_code == 401


def test_admin_cannot_deactivate_self(client, world):
    url = f"/api/users/{world.admin.id}"
    response = client.patch(url, json={"is_active": False}, headers=world.auth["admin"])
    assert response.status_code == 422


def test_role_and_null_cannot_be_patched(client, world):
    url = f"/api/users/{world.vet.id}"
    for body in ({"role": "ADMIN"}, {"full_name": None}, {"is_active": None}):
        assert client.patch(url, json=body, headers=world.auth["admin"]).status_code == 422


def test_filters_and_pagination(client, world):
    def get(**params):
        return client.get("/api/users", params=params, headers=world.auth["admin"]).json()

    assert get(role="VET")["total"] == 4  # Андрій, хірург, екзотолог і vet2
    assert get(search="vet2")["total"] == 1
    assert get(search="%")["total"] == 0
    page = get(limit=2, offset=6)
    assert (page["total"], len(page["items"])) == (7, 1)
    assert client.get("/api/users/999999", headers=world.auth["admin"]).status_code == 404
    for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
        response = client.get("/api/users", params=params, headers=world.auth["admin"])
        assert response.status_code == 422


def test_owner_sees_vets_without_private_data(client, world):
    items = client.get("/api/users/vets", headers=world.auth["owner"]).json()["items"]
    assert len(items) == 4
    assert set(items[0]) == {"id", "full_name", "specialization", "vet_species", "service_ids"}
