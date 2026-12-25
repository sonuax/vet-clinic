"""Деактивація акаунта, запити на видалення даних, знеособлення, блокування лікаря."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from app.models import (
    Appointment,
    AppointmentStatus,
    DeletionRequest,
    MedicalRecord,
    Pet,
    Reminder,
    ReminderChannel,
    ReminderKind,
    ReminderStatus,
    TreatmentPlan,
    User,
)

PASSWORD = "Owner123!"
START = "2027-01-11T10:00:00Z"  # понеділок
PENDING = ReminderStatus.PENDING


def login(client, email="owner@example.com", password=PASSWORD):
    return client.post("/api/auth/login", data={"username": email, "password": password})


def token(client, **kwargs):
    return {"Authorization": f"Bearer {login(client, **kwargs).json()['access_token']}"}


def book(client, world, **kwargs):
    data = {"pet_id": world.pet.id, "vet_id": world.vet.id, "service_id": world.service.id, "starts_at": START}
    response = client.post("/api/appointments", json=data | kwargs, headers=world.auth["admin"])
    assert response.status_code == 201, response.text
    return response.json()["id"]


def deactivate(client, headers, password=PASSWORD):
    return client.post("/api/auth/me/deactivate", json={"password": password}, headers=headers)


def ask(client, headers, password=PASSWORD):
    return client.post("/api/auth/me/deletion-request", json={"password": password}, headers=headers)


def requests_(client, world):
    response = client.get("/api/deletion-requests", headers=world.auth["admin"])
    assert response.status_code == 200, response.text
    return response.json()["items"]


def anonymize(client, world, request_id, email="owner@example.com", role="admin"):
    url = f"/api/deletion-requests/{request_id}/anonymize"
    return client.post(url, json={"email": email}, headers=world.auth[role])


def set_active(client, world, user, value):
    return client.patch(f"/api/users/{user.id}", json={"is_active": value}, headers=world.auth["admin"])


def pending(db, user):
    db.expire_all()
    return db.scalar(select(func.count(Reminder.id)).where(Reminder.user_id == user.id, Reminder.status == PENDING))


# ---- деактивація власником ----


def test_deactivation_effects(client, world, db):
    world.owner.telegram_chat_id, world.owner.telegram_username = "42", "olena"
    db.commit()
    visit = book(client, world)
    foreign = book(client, world, pet_id=world.other_pet.id, starts_at="2027-01-11T12:00:00Z")
    sessions = [token(client), token(client)]
    assert pending(db, world.owner) > 0

    assert deactivate(client, sessions[0], "Wrong-pass1").status_code == 422
    assert client.get("/api/auth/me", headers=sessions[0]).status_code == 200
    assert deactivate(client, sessions[0]).status_code == 204

    for headers in (*sessions, world.auth["owner"]):
        assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert pending(db, world.owner) == 0
    owner = db.get(User, world.owner.id)
    assert (owner.is_active, owner.telegram_chat_id, owner.telegram_username) == (False, None, None)
    assert owner.deactivated_at is not None and owner.anonymized_at is None
    item = db.get(Appointment, visit)
    assert (item.status, item.cancel_reason) == (AppointmentStatus.CANCELLED, "акаунт деактивовано власником")
    assert db.get(Appointment, foreign).status == AppointmentStatus.SCHEDULED

    # підказка лише з правильним паролем
    assert login(client).status_code == 403 and "деактивовано" in login(client).json()["detail"]
    assert login(client, password="Wrong-pass1").status_code == 401


def test_past_visits_and_history_stay(client, clinical, db):
    assert deactivate(client, clinical.auth["owner"]).status_code == 204
    db.expire_all()
    assert db.get(Appointment, clinical.visit.id).status == AppointmentStatus.COMPLETED
    assert db.get(MedicalRecord, clinical.record.id) is not None


def test_vet_is_notified_until_acknowledged(client, world):
    visit = book(client, world)
    deactivate(client, world.auth["owner"])
    read = lambda role, path="": client.get(f"/api/patients/attention{path}", headers=world.auth[role]).json()
    counters = read("vet")
    assert counters["cancelled_visits"] == 1 and counters["total"] >= 1
    [item] = read("vet", "/items")["cancelled"]
    assert (item["appointment_id"], item["pet_name"]) == (visit, world.pet.name)
    assert read("other_vet")["cancelled_visits"] == 0

    url = f"/api/patients/attention/cancelled/{visit}/ack"
    assert client.post(url, headers=world.auth["other_vet"]).status_code == 404
    assert client.post(url, headers=world.auth["admin"]).status_code == 403
    assert client.post(url, headers=world.auth["vet"]).status_code == 204
    assert read("vet")["cancelled_visits"] == 0


def test_admin_restores_account(client, world, db):
    session = token(client)
    visit = book(client, world)
    deactivate(client, session)
    row = client.get("/api/users?role=OWNER&search=owner@", headers=world.auth["admin"]).json()["items"][0]
    assert row["is_active"] is False and row["deactivated_at"]

    restored = set_active(client, world, world.owner, True)
    assert restored.status_code == 200 and restored.json()["deactivated_at"] is None
    # старі токени не оживають, прийом лишається скасованим
    assert client.get("/api/auth/me", headers=session).status_code == 401
    assert client.get("/api/auth/me", headers=token(client)).status_code == 200
    db.expire_all()
    assert db.get(Appointment, visit).status == AppointmentStatus.CANCELLED
    # нагадування знову створюються
    book(client, world)
    assert pending(db, world.owner) > 0


def test_revived_visit_loses_cancel_reason(client, world, db):
    visit = book(client, world)
    deactivate(client, world.auth["owner"])
    set_active(client, world, world.owner, True)
    response = client.patch(f"/api/appointments/{visit}", json={"status": "SCHEDULED"}, headers=world.auth["admin"])
    assert response.status_code == 200 and response.json()["cancel_reason"] is None
    counters = client.get("/api/patients/attention", headers=world.auth["vet"]).json()
    assert counters["cancelled_visits"] == 0


def test_blocking_owner_pauses_reminders(client, world, db):
    book(client, world)
    before = pending(db, world.owner)
    set_active(client, world, world.owner, False)
    assert pending(db, world.owner) == 0
    assert login(client).status_code == 401
    set_active(client, world, world.owner, True)
    assert pending(db, world.owner) == before > 0


@pytest.mark.parametrize("role", ["admin", "vet"])
def test_only_owner_closes_account(client, world, role):
    headers = world.auth[role]
    assert deactivate(client, headers, "Admin123!").status_code == 403
    assert ask(client, headers, "Admin123!").status_code == 403


def test_admin_account_is_protected(client, world, db):
    from app.models import UserRole
    from app.services import users

    other = users.create_user(db, email="admin2@example.com", password="Password1!", full_name="A", role=UserRole.ADMIN)
    db.add(request := DeletionRequest(user_id=other.id))
    db.commit()
    for admin in (world.admin, other):
        assert set_active(client, world, admin, False).status_code == 422
    assert anonymize(client, world, request.id, "admin2@example.com").status_code == 403


# ---- запит на видалення й знеособлення ----


def test_deletion_request_flow(client, world):
    headers = world.auth["owner"]
    assert ask(client, headers, "Wrong-pass1").status_code == 422
    created = ask(client, headers)
    assert created.status_code == 201 and created.json()["deletion_requested_at"]
    assert ask(client, headers).status_code == 409
    [item] = requests_(client, world)
    assert item["user"]["id"] == world.owner.id and item["future_visits"] == 0
    for role in ("owner", "vet"):
        assert client.get("/api/deletion-requests", headers=world.auth[role]).status_code == 403
        assert anonymize(client, world, item["id"], role=role).status_code == 403

    withdrawn = client.delete("/api/auth/me/deletion-request", headers=headers)
    assert withdrawn.status_code == 200 and withdrawn.json()["deletion_requested_at"] is None
    assert client.delete("/api/auth/me/deletion-request", headers=headers).status_code == 404
    assert requests_(client, world) == []
    assert ask(client, headers).status_code == 201


def test_anonymize_erases_personal_data(client, world, db):
    owner = world.owner
    owner.phone, owner.telegram_chat_id, owner.telegram_username = "+380501112233", "42", "olena"
    db.add(
        Reminder(
            user_id=owner.id, channel=ReminderChannel.EMAIL, kind=ReminderKind.APPOINTMENT_24H, message="Прийом",
            remind_at=datetime(2026, 11, 1, tzinfo=timezone.utc), event_at=datetime(2026, 11, 2, tzinfo=timezone.utc), status=ReminderStatus.FAILED,
            error="550 owner@example.com",
        )
    )
    db.commit()
    old_hash = owner.hashed_password
    ask(client, world.auth["owner"])
    [item] = requests_(client, world)
    assert anonymize(client, world, item["id"], "someone@example.com").status_code == 422
    response = anonymize(client, world, item["id"], " Owner@Example.com ")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["full_name"] == f"Видалений користувач #{owner.id}"
    assert body["email"] == f"deleted-{owner.id}@invalid.local"
    assert body["phone"] is None and body["is_active"] is False and body["anonymized_at"]

    db.expire_all()
    fresh = db.get(User, owner.id)
    assert (fresh.telegram_chat_id, fresh.telegram_username) == (None, None)
    assert fresh.hashed_password != old_hash
    assert pending(db, fresh) == 0
    assert db.scalar(select(func.count(Reminder.id)).where(Reminder.error.contains("owner@example.com"))) == 0
    done = db.get(DeletionRequest, item["id"])
    assert done.resolved_at and done.resolved_by_id == world.admin.id

    # незворотно
    assert client.get("/api/auth/me", headers=world.auth["owner"]).status_code == 401
    assert login(client).status_code == 401
    assert set_active(client, world, owner, True).status_code == 409
    assert anonymize(client, world, item["id"], body["email"]).status_code == 409
    assert requests_(client, world) == []


def test_anonymize_keeps_history_and_reports(client, clinical, db):
    world = clinical
    book(client, world)
    db.add(
        Reminder(
            user_id=world.owner.id, channel=ReminderChannel.IN_APP, kind=ReminderKind.APPOINTMENT_24H, message="Прийом",
            remind_at=datetime(2026, 12, 1, 7, tzinfo=timezone.utc), event_at=datetime(2026, 12, 2, 7, tzinfo=timezone.utc), status=ReminderStatus.SENT,
            sent_at=datetime(2026, 12, 1, 7, tzinfo=timezone.utc),
        )
    )
    db.commit()

    def snapshot():
        db.expire_all()
        rows = {
            model.__name__: [
                {column.key: getattr(row, column.key) for column in model.__table__.columns}
                for row in db.scalars(select(model).order_by(model.id))
            ]
            for model in (Pet, Appointment, MedicalRecord, TreatmentPlan)
        }
        get = lambda path: client.get(f"/api/reports/{path}", headers=world.auth["admin"])
        period = "date_from=2026-01-01&date_to=2027-12-31"
        dashboards = [get(f"dashboard?period={period_}").json() for period_ in ("week", "month", "year")]
        for item in dashboards:
            for visit in item["recent"]:
                visit.pop("owner_name", None)  # ім'я стерто, решта рядка та сама
        assert dashboards[1]["reminders_sent"] >= 1
        return rows, dashboards, get(f"summary?{period}").json(), get(f"summary.csv?{period}").text

    before = snapshot()
    ask(client, world.auth["owner"])
    [item] = requests_(client, world)
    assert item["future_visits"] == 1
    assert anonymize(client, world, item["id"]).status_code == 200
    assert snapshot() == before

    # лікар і далі бачить історію, але без особистих даних власника
    pet = client.get(f"/api/pets/{world.pet.id}", headers=world.auth["vet"])
    assert pet.status_code == 200 and pet.json()["owner"]["full_name"].startswith("Видалений користувач")
    assert pet.json()["owner"]["email"] is None and pet.json()["owner"]["phone"] is None
    patients = client.get("/api/patients", headers=world.auth["vet"]).json()["items"]
    assert [row["pet"]["owner"]["email"] for row in patients if row["pet"]["id"] == world.pet.id] == [None]
    assert client.get(f"/api/medical-records?pet_id={world.pet.id}", headers=world.auth["vet"]).json()["total"] >= 1


def test_email_is_free_after_anonymization(client, world):
    data = {"email": "owner@example.com", "password": "Password1!", "full_name": "Нова людина"}
    ask(client, world.auth["owner"])
    assert client.post("/api/auth/register", json=data).status_code == 409
    [item] = requests_(client, world)
    anonymize(client, world, item["id"])
    created = client.post("/api/auth/register", json=data)
    assert created.status_code == 201 and created.json()["id"] != world.owner.id
    fresh = token(client, password="Password1!")
    assert client.get("/api/pets", headers=fresh).json()["total"] == 0
    # службову адресу зареєструвати не можна
    reserved = data | {"email": f"deleted-{world.owner.id}@invalid.local"}
    assert client.post("/api/auth/register", json=reserved).status_code == 422


def test_deactivated_owner_can_be_anonymized(client, world):
    ask(client, world.auth["owner"])
    deactivate(client, world.auth["owner"])
    [item] = requests_(client, world)
    assert anonymize(client, world, item["id"]).status_code == 200


# ---- блокування лікаря ----


def test_blocked_vet_visits_go_to_affected(client, world):
    visit = book(client, world)
    affected = lambda query="": client.get(f"/api/clinic/affected{query}", headers=world.auth["admin"]).json()["items"]
    assert affected() == []
    set_active(client, world, world.vet, False)
    [item] = affected(f"?vet_id={world.vet.id}")
    assert (item["id"], item["cause"]) == (visit, "BLOCKED")
    assert [vet["id"] for vet in item["candidates"]] == [world.other_vet.id]
    assert affected(f"?vet_id={world.other_vet.id}") == []

    # зник із форми запису й лендингу
    booking = client.get("/api/users/vets", headers=world.auth["owner"]).json()["items"]
    about = client.get("/api/clinic/about").json()["vets"]
    assert world.vet.id not in [vet["id"] for vet in booking + about]
    named = client.get("/api/users/vets?include_blocked=true", headers=world.auth["owner"]).json()["items"]
    assert world.vet.full_name in [vet["full_name"] for vet in named]

    moved = client.patch(f"/api/appointments/{visit}", json={"vet_id": world.other_vet.id}, headers=world.auth["admin"])
    assert moved.status_code == 200, moved.text
    assert affected() == []


def test_blocked_vet_visit_can_be_cancelled_or_kept(client, world):
    visit = book(client, world)
    set_active(client, world, world.vet, False)
    body = {"status": "CANCELLED_BY_CLINIC", "cancel_reason": "Лікар не приймає"}
    assert client.patch(f"/api/appointments/{visit}", json=body, headers=world.auth["admin"]).status_code == 200
    assert client.get("/api/clinic/affected", headers=world.auth["admin"]).json()["items"] == []
