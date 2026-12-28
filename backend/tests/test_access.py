"""Без токена недоступний жоден захищений ендпоінт, з чужою роллю — жодна заборонена дія."""

import re

import pytest

from app.main import app

PUBLIC = {
    "/api/health",
    "/api/auth/login",
    "/api/auth/register",
    "/api/clinic/about",
    # відновлення пароля — для тих, хто не може увійти (захист: однакова відповідь, одноразовий токен)
    "/api/auth/password-reset/request",
    "/api/auth/password-reset/confirm",
}


def operations():
    for path, methods in app.openapi()["paths"].items():
        if path not in PUBLIC:
            for method in methods:
                yield method.upper(), re.sub(r"\{\w+\}", "1", path)


@pytest.mark.parametrize("method,path", list(operations()))
def test_anonymous_gets_401(client, method, path):
    assert client.request(method, path).status_code == 401


ADMIN_ONLY = [
    ("GET", "/api/users"),
    ("POST", "/api/users"),
    ("GET", "/api/users/1"),
    ("PATCH", "/api/users/1"),
    ("POST", "/api/services"),
    ("PATCH", "/api/services/1"),
    ("DELETE", "/api/services/1"),
    ("DELETE", "/api/appointments/1"),
]
VET_ONLY = [
    ("POST", "/api/medical-records"),
    ("PATCH", "/api/medical-records/1"),
    ("POST", "/api/treatment-plans"),
    ("PATCH", "/api/treatment-plans/1"),
    ("POST", "/api/treatment-plans/1/prescriptions"),
    ("PATCH", "/api/treatment-plans/1/prescriptions/1"),
    ("DELETE", "/api/treatment-plans/1/prescriptions/1"),
]
# медичні дані: адміністратор доступу не має
CLINICAL = [
    ("GET", "/api/medical-records"),
    ("GET", "/api/medical-records/1"),
    ("DELETE", "/api/medical-records/1"),
    ("GET", "/api/treatment-plans"),
    ("GET", "/api/treatment-plans/1"),
    ("DELETE", "/api/treatment-plans/1"),
    ("POST", "/api/treatment-plans/preview"),
    ("GET", "/api/treatment-procedures"),
    ("PATCH", "/api/treatment-procedures/1"),
    ("GET", "/api/patients"),
    ("GET", "/api/reminders"),
]
FORBIDDEN = (
    [("admin", *op) for op in CLINICAL] +
    [(role, *op) for op in ADMIN_ONLY for role in ("vet", "owner")]
    + [(role, *op) for op in VET_ONLY for role in ("admin", "owner")]
    + [
        ("owner", "DELETE", "/api/medical-records/1"),
        ("owner", "DELETE", "/api/treatment-plans/1"),
        ("vet", "DELETE", "/api/pets/1"),
    ]
)


@pytest.mark.parametrize("role,method,path", FORBIDDEN)
def test_wrong_role_gets_403(client, world, role, method, path):
    response = client.request(method, path, headers=world.auth[role], json={})
    # FastAPI перевіряє роль раніше, ніж повідомляє про помилки в тілі запиту
    assert response.status_code == 403, response.text
