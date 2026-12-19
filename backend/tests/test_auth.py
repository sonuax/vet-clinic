from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.deps import require_roles
from app.db.seed import DEMO_USERS
from app.models import User, UserRole
from app.services import users


def login(client, email, password):
    return client.post("/api/auth/login", data={"username": email, "password": password})


def auth_header(client, email, password):
    token = login(client, email, password).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("email,password,full_name,role", DEMO_USERS)
def test_login_and_me(client, email, password, full_name, role):
    response = client.get("/api/auth/me", headers=auth_header(client, email, password))
    assert response.status_code == 200
    assert response.json()["role"] == role
    assert "hashed_password" not in response.json()


def test_email_is_case_insensitive(client):
    assert login(client, "  Admin@Example.com ", "Admin123!").status_code == 200


@pytest.mark.parametrize(
    "email,password",
    [
        ("admin@example.com", "wrong"),
        ("nobody@example.com", "Admin123!"),
        ("admin@example.com", "x" * 100),
    ],
)
def test_bad_credentials(client, email, password):
    assert login(client, email, password).status_code == 401


def test_inactive_user_is_rejected(client, db):
    headers = auth_header(client, "vet@example.com", "Vet12345!")
    users.get_by_email(db, "vet@example.com").is_active = False
    db.commit()
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert login(client, "vet@example.com", "Vet12345!").status_code == 401


def test_invalid_and_expired_tokens(client):
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    expired = jwt.encode({"sub": "1", "exp": past}, get_settings().jwt_secret, "HS256")
    foreign = jwt.encode(
        {"sub": "1", "exp": past + timedelta(hours=1)}, "another-secret-" * 4, "HS256"
    )
    assert client.get("/api/auth/me").status_code == 401
    for token in ("garbage", expired, foreign):
        response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


@pytest.mark.parametrize(
    "email,password,expected",
    [
        ("admin@example.com", "Admin123!", 200),
        ("vet@example.com", "Vet12345!", 403),
        ("owner@example.com", "Owner123!", 403),
    ],
)
def test_users_list_is_admin_only(client, email, password, expected):
    response = client.get("/api/users", headers=auth_header(client, email, password))
    assert response.status_code == expected


def test_require_roles_accepts_any_listed_role():
    checker = require_roles(UserRole.ADMIN, UserRole.VET)
    assert checker(User(role=UserRole.VET)).role == UserRole.VET
    with pytest.raises(HTTPException):
        checker(User(role=UserRole.OWNER))


NEW_OWNER = {"email": "New@Example.com", "password": "Password1!", "full_name": "Новий власник"}


def test_register_creates_owner(client):
    response = client.post("/api/auth/register", json=NEW_OWNER)
    assert response.status_code == 201
    assert response.json()["role"] == "OWNER"
    assert response.json()["email"] == "new@example.com"
    assert login(client, "new@example.com", "Password1!").status_code == 200
    assert client.post("/api/auth/register", json=NEW_OWNER).status_code == 409


@pytest.mark.parametrize(
    "change",
    [
        {"role": "ADMIN"},
        {"is_active": True},
        {"password": "short"},
        {"password": "я" * 40},
        {"email": "not-an-email"},
        {"full_name": "   "},
    ],
)
def test_register_rejects_bad_input(client, change):
    assert client.post("/api/auth/register", json=NEW_OWNER | change).status_code == 422
