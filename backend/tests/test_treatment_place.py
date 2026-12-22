"""Де виконується призначення (вдома / у клініці) і хто що може відмічати."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models import ProcedureStatus, Reminder, TreatmentProcedure
from app.services import delivery, reminders, scheduling, telegram

FIRST = "2027-01-10T08:00:00Z"


pytestmark = pytest.mark.usefixtures("clinical")  # план створюється із запису `world.record`


def rx(kind="MEDICATION", name="Препарат", **changes):
    return {
        "kind": kind,
        "name": name,
        "interval_hours": 12,
        "duration_days": 1,
        "first_dose_at": FIRST,
    } | changes


def make_plan(client, world, *items):
    body = {"medical_record_id": world.record.id, "title": "Курс", "start_date": "2027-01-10", "prescriptions": list(items)}
    response = client.post("/api/treatment-plans", json=body, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    return response.json()


def procedures(client, world, role="vet"):
    response = client.get("/api/treatment-procedures?limit=100", headers=world.auth[role])
    assert response.status_code == 200, response.text
    return response.json()["items"]


def mark(client, world, role, procedure_id, status="DONE"):
    return client.patch(
        f"/api/treatment-procedures/{procedure_id}", json={"status": status}, headers=world.auth[role]
    )


@pytest.fixture
def plan(client, world):
    """Препарат (вдома), процедура й вакцинація (у клініці) — за замовчуванням."""
    created = make_plan(
        client, world, rx(name="Паста"), rx("PROCEDURE", "Капельниця"), rx("VACCINATION", "Сказ")
    )
    by_name = {}
    for item in procedures(client, world):
        by_name.setdefault(item["name"], item)
    return created, by_name


def test_default_place_by_kind(plan):
    created, _ = plan
    assert [(p["kind"], p["place"]) for p in created["prescriptions"]] == [
        ("MEDICATION", "HOME"),
        ("PROCEDURE", "CLINIC"),
        ("VACCINATION", "CLINIC"),
    ]


def test_place_can_be_set_explicitly(client, world):
    created = make_plan(client, world, rx(place="CLINIC"), rx("PROCEDURE", "Укол", place="HOME"))
    assert [p["place"] for p in created["prescriptions"]] == ["CLINIC", "HOME"]
    assert {i["name"]: i["place"] for i in procedures(client, world)} == {"Препарат": "CLINIC", "Укол": "HOME"}
    bad = client.post(
        "/api/treatment-plans",
        json={"medical_record_id": world.record.id, "title": "x", "start_date": "2027-01-10", "prescriptions": [rx(place="WORK")]},
        headers=world.auth["vet"],
    )
    assert bad.status_code == 422


def test_owner_marks_home_procedure_and_it_records_who(client, world, plan):
    _, by_name = plan
    response = mark(client, world, "owner", by_name["Паста"]["id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "DONE" and body["completed_at"]
    assert (body["completed_by_name"], body["completed_by_role"]) == (world.owner.full_name, "OWNER")
    assert body["place"] == "HOME"


def test_owner_cannot_mark_clinic_procedure(client, world, plan):
    _, by_name = plan
    for name in ("Капельниця", "Сказ"):
        response = mark(client, world, "owner", by_name[name]["id"])
        assert response.status_code == 403
    after = {i["name"]: i for i in procedures(client, world)}
    assert after["Капельниця"]["status"] == "PLANNED" and after["Капельниця"]["completed_by_name"] is None


def test_owner_cannot_mark_other_owners_pet(client, world, plan):
    _, by_name = plan
    assert mark(client, world, "other_owner", by_name["Паста"]["id"]).status_code == 404
    assert procedures(client, world, "other_owner") == []
    assert procedures(client, world)[0]["status"] == "PLANNED"


def test_vet_marks_any_and_can_correct_owner(client, world, plan):
    _, by_name = plan
    assert mark(client, world, "owner", by_name["Паста"]["id"]).status_code == 200
    fixed = mark(client, world, "vet", by_name["Паста"]["id"], "SKIPPED").json()
    assert fixed["status"] == "SKIPPED"
    assert (fixed["completed_by_name"], fixed["completed_by_role"]) == (world.vet.full_name, "VET")
    clinic = mark(client, world, "vet", by_name["Капельниця"]["id"]).json()
    assert clinic["status"] == "DONE" and clinic["completed_by_role"] == "VET"


def test_unmarked_procedure_has_no_author(client, plan):
    _, by_name = plan
    assert by_name["Паста"]["completed_by_name"] is None and by_name["Паста"]["completed_by_role"] is None


# ---- Telegram ----


@pytest.fixture
def bot(monkeypatch, db, world):
    """Telegram «налаштовано», надсилання й відповіді боту записуються, мережі немає."""
    log = {"messages": [], "api": []}
    monkeypatch.setattr(delivery, "email_enabled", lambda: False)
    monkeypatch.setattr(delivery, "telegram_enabled", lambda: True)
    monkeypatch.setattr(telegram, "enabled", lambda: True)

    def send(chat_id, text, buttons=None):
        log["messages"].append((chat_id, text, buttons))

    monkeypatch.setattr(telegram, "send_message", send)
    monkeypatch.setattr(telegram, "api", lambda method, **params: log["api"].append((method, params)))
    world.owner.telegram_chat_id = "777"
    world.owner.notify_telegram = True
    world.other_owner.telegram_chat_id = "888"
    db.commit()
    return log


def deliver_telegram(db, monkeypatch):
    now = datetime(2027, 1, 10, 7, 35, tzinfo=timezone.utc)  # за 25 хв до процедур о 08:00
    monkeypatch.setattr(scheduling, "now", lambda: now)
    reminders.process_due(db)


def test_home_reminder_has_buttons_and_clinic_has_none(client, world, plan, bot, db, monkeypatch):
    # план створено до підключення в `bot`; приводимо нагадування у відповідність
    reminders.sync_owner(db, world.owner)
    db.commit()
    deliver_telegram(db, monkeypatch)
    sent = {text.split("\n")[0]: buttons for _, text, buttons in bot["messages"]}
    pasta = next(v for k, v in sent.items() if "Паста" in k)
    assert [label for label, _ in pasta] == ["✓ Дав", "Пропустив"]
    assert all(data.startswith("p:") for _, data in pasta)
    assert all(b is None for k, b in sent.items() if "Паста" not in k)


def press(db, chat_id, data, message_id=5):
    callback = {"id": "cb1", "data": data, "message": {"message_id": message_id, "chat": {"id": chat_id}}}
    return telegram.handle_callback(db, callback)


def status_of(db, procedure_id):
    db.expire_all()
    return db.get(TreatmentProcedure, procedure_id)


def test_button_marks_procedure_done_or_skipped(world, plan, bot, db):
    _, by_name = plan
    pid = by_name["Паста"]["id"]
    assert press(db, 777, f"p:{pid}:d").startswith("Записано")
    row = status_of(db, pid)
    assert row.status == ProcedureStatus.DONE and row.completed_by_id == world.owner.id
    assert press(db, 777, f"p:{pid}:s").startswith("Записано")
    assert status_of(db, pid).status == ProcedureStatus.SKIPPED


def test_button_respects_permissions(world, plan, bot, db):
    _, by_name = plan
    home, clinic = by_name["Паста"]["id"], by_name["Капельниця"]["id"]
    assert "лише лікар" in press(db, 777, f"p:{clinic}:d")
    assert status_of(db, clinic).status == ProcedureStatus.PLANNED
    # чужий чат (інший власник) і невідомий чат нічого не змінюють
    assert press(db, 888, f"p:{home}:d") == "Процедуру не знайдено"
    assert "не підключено" in press(db, 999, f"p:{home}:d")
    assert status_of(db, home).status == ProcedureStatus.PLANNED
    assert press(db, 777, "p:abc:d") == "Невідома дія."
    assert press(db, 777, f"p:{home}:x") == "Невідома дія."


def test_vet_chat_cannot_use_buttons(world, plan, bot, db):
    _, by_name = plan
    world.vet.telegram_chat_id = "555"
    db.commit()
    assert "не підключено" in press(db, 555, f"p:{by_name['Паста']['id']}:d")


def test_process_updates_answers_callback_and_removes_buttons(world, plan, bot, db, monkeypatch):
    _, by_name = plan
    pid = by_name["Паста"]["id"]
    update = {"update_id": 1, "callback_query": {"id": "cb9", "data": f"p:{pid}:d", "message": {"message_id": 5, "chat": {"id": 777}}}}
    monkeypatch.setattr(telegram, "SessionLocal", lambda: db)
    telegram.process_updates([update])
    methods = [m for m, _ in bot["api"]]
    assert methods == ["answerCallbackQuery", "editMessageReplyMarkup"]
    assert bot["api"][0][1]["callback_query_id"] == "cb9"


def test_reminder_list_exposes_place_and_status_of_procedure(client, world, plan, bot, db):
    _, by_name = plan
    reminders.sync_owner(db, world.owner)
    db.commit()
    mark(client, world, "owner", by_name["Паста"]["id"])
    response = client.get("/api/reminders?limit=100", headers=world.auth["owner"])
    assert response.status_code == 200
    found = {(r["procedure_id"], r["procedure_place"], r["procedure_status"]) for r in response.json()["items"]}
    # відмічену процедуру нагадування вже не стосуються, але ті, що лишились, мають поля
    assert any(p == "CLINIC" and s == "PLANNED" for _, p, s in found)
