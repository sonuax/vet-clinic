"""Зміна пароля в профілі: усі ролі, нові токени, старі — недійсні."""

import pytest

from app.db.seed import DEMO_USERS

NEW = "NewPassw0rd!"
URL = "/api/auth/me/password"


def login(client, email, password):
    return client.post("/api/auth/login", data={"username": email, "password": password})


def header(token):
    return {"Authorization": f"Bearer {token}"}


def change(client, token, current, new=NEW):
    return client.post(URL, headers=header(token), json={"current_password": current, "new_password": new})


@pytest.mark.parametrize("email,password,full_name,role", DEMO_USERS)
def test_each_role_changes_password(client, email, password, full_name, role):
    old = login(client, email, password).json()["access_token"]
    response = change(client, old, password)
    assert response.status_code == 200
    fresh = response.json()["access_token"]

    # старий токен (і інші пристрої) більше не діє, новий — діє
    assert client.get("/api/auth/me", headers=header(old)).status_code == 401
    me = client.get("/api/auth/me", headers=header(fresh))
    assert me.status_code == 200 and me.json()["role"] == role

    # вхід лише з новим паролем
    assert login(client, email, password).status_code == 401
    assert login(client, email, NEW).status_code == 200


def test_wrong_current_password(client):
    email, password, *_ = DEMO_USERS[0]
    token = login(client, email, password).json()["access_token"]
    response = change(client, token, "не той пароль")
    # та сама відповідь, що й у деактивації (_check_password), а не 401: сесія лишається
    assert response.status_code == 422
    assert response.json()["detail"] == "Неправильний пароль"
    assert client.get("/api/auth/me", headers=header(token)).status_code == 200
    assert login(client, email, password).status_code == 200


def test_new_must_differ(client):
    email, password, *_ = DEMO_USERS[1]
    token = login(client, email, password).json()["access_token"]
    response = change(client, token, password, new=password)
    assert response.status_code == 422
    assert response.json()["detail"] == "Новий пароль має відрізнятися від поточного"
    assert client.get("/api/auth/me", headers=header(token)).status_code == 200


@pytest.mark.parametrize("new", ["short", "я" * 37, "a" * 73])
def test_invalid_new_password(client, new):
    # менше 8 символів або понад 72 байти (bcrypt) → 422, пароль не змінено
    email, password, *_ = DEMO_USERS[2]
    token = login(client, email, password).json()["access_token"]
    assert change(client, token, password, new=new).status_code == 422
    assert login(client, email, password).status_code == 200


def test_extra_fields_and_anonymous(client):
    email, password, *_ = DEMO_USERS[0]
    token = login(client, email, password).json()["access_token"]
    body = {"current_password": password, "new_password": NEW, "token_version": 0}
    assert client.post(URL, headers=header(token), json=body).status_code == 422
    assert client.post(URL, json={"current_password": password, "new_password": NEW}).status_code == 401
