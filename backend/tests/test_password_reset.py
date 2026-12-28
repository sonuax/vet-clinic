"""Відновлення пароля через email. Відправка підмінена: жодних реальних листів."""

import hashlib
import logging
from datetime import timedelta
from urllib.parse import urlsplit

import pytest

from app.core.config import get_settings
from app.models import User
from app.services import delivery, password_reset, scheduling
from tests.conftest import TEST_NOW

OWNER = "owner@example.com"
PASSWORD = "Owner123!"
NEW = "Fresh-Passw0rd"
REQUEST = "/api/auth/password-reset/request"
CONFIRM = "/api/auth/password-reset/confirm"
ANSWER = "Якщо такий акаунт є, ми надіслали лист. Посилання діє 30 хвилин"


@pytest.fixture
def mail(monkeypatch):
    sent = []
    monkeypatch.setattr(delivery, "email_enabled", lambda: True)
    monkeypatch.setattr(delivery, "send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


@pytest.fixture
def journal(monkeypatch, caplog):
    # alembic у conftest (fileConfig) вимикає вже створені логери застосунку — вмикаємо цей назад
    monkeypatch.setattr(password_reset.log, "disabled", False)
    caplog.set_level(logging.WARNING, logger=password_reset.log.name)
    return caplog


def ask(client, email=OWNER):
    return client.post(REQUEST, json={"email": email})


def token_from(letter):
    link = next(line for line in letter[2].splitlines() if "/reset-password#token=" in line)
    parts = urlsplit(link)
    assert f"{parts.scheme}://{parts.netloc}" == get_settings().site_url.rstrip("/")
    assert parts.path == "/reset-password" and not parts.query  # токен лише у фрагменті: не йде на сервер і в Referer
    return parts.fragment.removeprefix("token=")


def confirm(client, token, password=NEW):
    return client.post(CONFIRM, json={"token": token, "new_password": password})


def login(client, password, email=OWNER):
    return client.post("/api/auth/login", data={"username": email, "password": password})


def owner(db):
    db.expire_all()
    return db.query(User).filter_by(email=OWNER).one()


def later(monkeypatch, **delta):
    monkeypatch.setattr(scheduling, "now", lambda: TEST_NOW + timedelta(**delta))


def test_request_sends_link_and_stores_only_hash(client, db, mail):
    response = ask(client, " Owner@Example.com ")
    assert response.status_code == 202 and response.json()["detail"] == ANSWER
    [letter] = mail
    assert letter[0] == OWNER and "відновлення пароля" in letter[1]
    token = token_from(letter)
    assert len(token) >= 43  # secrets.token_urlsafe(32)
    user = owner(db)
    assert user.password_reset_hash == hashlib.sha256(token.encode()).hexdigest() != token
    assert user.password_reset_expires_at == TEST_NOW + timedelta(minutes=30)


@pytest.mark.parametrize("email", ["nobody@example.com", "не адреса", "x" * 255])
def test_unknown_email_same_answer_no_letter(client, mail, email):
    response = ask(client, email)
    assert response.status_code == 202 and response.json()["detail"] == ANSWER
    assert mail == []


@pytest.mark.parametrize("state", ["blocked", "deactivated", "anonymized"])
def test_closed_accounts_get_no_letter(client, db, mail, state):
    user = owner(db)
    user.is_active = False
    if state == "deactivated":
        user.deactivated_at = TEST_NOW
    if state == "anonymized":
        user.anonymized_at = TEST_NOW
    db.commit()
    assert ask(client).json()["detail"] == ANSWER
    assert mail == [] and owner(db).password_reset_hash is None


def test_once_per_minute_and_new_request_cancels_old(client, db, mail, monkeypatch):
    ask(client)
    ask(client)  # менше ніж за 60 с — листа немає, перше посилання діє
    assert len(mail) == 1
    first = token_from(mail[0])

    later(monkeypatch, seconds=61)
    ask(client)
    assert len(mail) == 2
    second = token_from(mail[1])
    assert second != first
    assert confirm(client, first).status_code == 422  # старе посилання скасовано
    assert confirm(client, second).status_code == 204


def test_confirm_changes_password_and_ends_sessions(client, db, mail):
    old_token = login(client, PASSWORD).json()["access_token"]
    ask(client)
    token = token_from(mail[0])
    assert confirm(client, token).status_code == 204

    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"}).status_code == 401
    assert login(client, PASSWORD).status_code == 401
    assert login(client, NEW).status_code == 200
    user = owner(db)
    assert user.password_reset_hash is None and user.password_reset_expires_at is None

    # посилання одноразове
    response = confirm(client, token, "Another-Passw0rd")
    assert response.status_code == 422 and "Надішліть лист ще раз" in response.json()["detail"]
    assert login(client, NEW).status_code == 200


def test_expired_link(client, mail, monkeypatch):
    ask(client)
    token = token_from(mail[0])
    later(monkeypatch, minutes=30)
    assert confirm(client, token).status_code == 422
    assert login(client, PASSWORD).status_code == 200


def test_link_dies_if_account_closed_meanwhile(client, db, mail):
    ask(client)
    token = token_from(mail[0])
    user = owner(db)
    user.is_active = False  # заблокував адміністратор
    db.commit()
    assert confirm(client, token).status_code == 422


@pytest.mark.parametrize("password", ["short", "я" * 37])
def test_confirm_validates_password(client, db, mail, password):
    ask(client)
    token = token_from(mail[0])
    assert confirm(client, token, password).status_code == 422
    # невдала спроба не витрачає посилання
    assert owner(db).password_reset_hash is not None
    assert confirm(client, token).status_code == 204


@pytest.mark.parametrize("token", ["", "x" * 201, "not-a-real-token"])
def test_confirm_bad_token(client, token):
    assert confirm(client, token).status_code == 422


def test_profile_password_change_clears_link(client, db, mail):
    ask(client)
    token = token_from(mail[0])
    session = login(client, PASSWORD).json()["access_token"]
    response = client.post(
        "/api/auth/me/password",
        headers={"Authorization": f"Bearer {session}"},
        json={"current_password": PASSWORD, "new_password": "Profile-Passw0rd"},
    )
    assert response.status_code == 200
    assert owner(db).password_reset_hash is None
    assert confirm(client, token).status_code == 422


def test_deactivation_clears_link(client, db, mail):
    ask(client)
    token = token_from(mail[0])
    session = login(client, PASSWORD).json()["access_token"]
    headers = {"Authorization": f"Bearer {session}"}
    assert client.post("/api/auth/me/deactivate", headers=headers, json={"password": PASSWORD}).status_code == 204
    assert owner(db).password_reset_hash is None
    assert confirm(client, token).status_code == 422


def test_anonymization_clears_link(client, db, world, mail):
    ask(client)
    token = token_from(mail[0])
    session = login(client, PASSWORD).json()["access_token"]
    client.post("/api/auth/me/deletion-request", headers={"Authorization": f"Bearer {session}"}, json={"password": PASSWORD})
    [item] = client.get("/api/deletion-requests", headers=world.auth["admin"]).json()["items"]
    response = client.post(f"/api/deletion-requests/{item['id']}/anonymize", headers=world.auth["admin"], json={"email": OWNER})
    assert response.status_code == 200
    user = db.get(User, item["user"]["id"])
    db.refresh(user)
    assert user.password_reset_hash is None
    assert confirm(client, token).status_code == 422


def test_without_smtp_same_answer_and_no_token_in_log(client, db, monkeypatch, journal):
    monkeypatch.setattr(delivery, "email_enabled", lambda: False)
    monkeypatch.setattr(delivery, "send_email", lambda *a: pytest.fail("лист не мав надсилатися"))
    response = ask(client)
    assert response.status_code == 202 and response.json()["detail"] == ANSWER
    assert "SMTP_HOST" in journal.text
    assert owner(db).password_reset_hash is not None
    assert "token=" not in journal.text and OWNER not in journal.text


def test_send_error_logged_without_token(client, monkeypatch, journal):
    letters = []

    def broken(to, subject, body):
        letters.append(body)
        raise delivery.DeliveryError("SMTP: ConnectionRefusedError")

    monkeypatch.setattr(delivery, "email_enabled", lambda: True)
    monkeypatch.setattr(delivery, "send_email", broken)
    assert ask(client).status_code == 202
    token = token_from(("", "", letters[0]))
    assert "ConnectionRefusedError" in journal.text
    assert token not in journal.text and OWNER not in journal.text
