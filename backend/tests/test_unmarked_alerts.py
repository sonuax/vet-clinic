"""Нагадування власнику про невідмічені домашні дози (правило в призначенні, services/unmarked_alerts.py)."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import Prescription, ProcedureStatus, Reminder, ReminderKind, ReminderStatus, TreatmentPlace, TreatmentProcedure
from app.services import delivery, scheduling, telegram, unmarked_alerts

pytestmark = pytest.mark.usefixtures("clinical")


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


@pytest.fixture
def travel(monkeypatch):
    return lambda moment: monkeypatch.setattr(scheduling, "now", lambda: utc(moment))


@pytest.fixture
def sent(monkeypatch, db, world):
    """Email і Telegram «налаштовано»; замість мережі — записи."""
    log = {"EMAIL": [], "TELEGRAM": []}
    monkeypatch.setattr(delivery, "email_enabled", lambda: True)
    monkeypatch.setattr(delivery, "telegram_enabled", lambda: True)
    monkeypatch.setattr(delivery, "send_email", lambda to, subject, body: log["EMAIL"].append((to, subject, body)))
    monkeypatch.setattr(
        delivery, "send_telegram", lambda chat, text, buttons=None: log["TELEGRAM"].append((chat, text, buttons))
    )
    world.owner.telegram_chat_id = "777"
    db.commit()
    return log


def create(client, world, **changes):
    """Паста вдома кожні 12 год, 3 дні: 10.01 о 08:00 і 20:00 UTC, далі так само."""
    item = {
        "kind": "MEDICATION", "name": "Паста", "dosage": "1 см пасти", "interval_hours": 12, "duration_days": 3,
        "first_dose_at": "2027-01-10T08:00:00Z", "unmarked_alert": True, "unmarked_threshold": 2,
    } | changes
    body = {"medical_record_id": world.record.id, "title": "Курс", "start_date": "2027-01-10", "prescriptions": [item]}
    response = client.post("/api/treatment-plans", json=body, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    return response.json()


def doses(db):
    db.expire_all()
    return list(db.scalars(select(TreatmentProcedure).order_by(TreatmentProcedure.scheduled_at)))


def alerts(db):
    db.expire_all()
    return list(
        db.scalars(select(Reminder).where(Reminder.kind == ReminderKind.UNMARKED_DOSES).order_by(Reminder.id))
    )


def mark(client, world, procedure, status="DONE", role="owner"):
    return client.patch(f"/api/treatment-procedures/{procedure.id}", json={"status": status}, headers=world.auth[role])


def banner(client, world):
    response = client.get("/api/treatment-procedures/unmarked-alerts", headers=world.auth["owner"])
    assert response.status_code == 200, response.text
    return response.json()


# ---- підрахунок серії ----


def dose(id_, hours_ago, status=ProcedureStatus.PLANNED):
    now = utc("2027-01-10T12:00:00")
    return TreatmentProcedure(id=id_, scheduled_at=now - timedelta(hours=hours_ago), status=status, place=TreatmentPlace.HOME)


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        ([dose(1, 30), dose(2, 18), dose(3, 6)], [3, 2, 1]),
        # DONE чи SKIPPED обриває серію
        ([dose(1, 30), dose(2, 18, ProcedureStatus.DONE), dose(3, 6)], [3]),
        ([dose(1, 30), dose(2, 18), dose(3, 6, ProcedureStatus.SKIPPED)], []),
        # менше 3 год — ще не «невідмічена», але й серію не обриває; майбутні не рахуються
        ([dose(1, 18), dose(2, 6), dose(3, 2), dose(4, -6)], [2, 1]),
        ([dose(1, 18, ProcedureStatus.DONE), dose(2, 2)], []),
    ],
)
def test_series_counts_unmarked_doses_in_a_row(items, expected):
    found = unmarked_alerts.series(items, utc("2027-01-10T12:00:00"))
    assert [item.id for item in found] == expected


# ---- сповіщення ----


def test_alert_when_threshold_reached_in_all_channels(client, world, db, travel, sent):
    create(client, world)
    first, second, *_ = doses(db)
    travel("2027-01-10T22:59:00")  # друга доза минула лише 2 год 59 хв тому
    assert unmarked_alerts.run(db) == 0 and alerts(db) == []
    travel("2027-01-10T23:00:00")
    assert unmarked_alerts.run(db) == 1
    found = alerts(db)
    assert {(row.channel.value, row.status) for row in found} == {
        (channel, ReminderStatus.SENT) for channel in ("IN_APP", "EMAIL", "TELEGRAM")
    }
    assert {row.procedure_id for row in found} == {second.id}
    assert found[0].message.startswith("Паста для ") and "2 дози поспіль без відмітки" in found[0].message
    assert "Лікар бачить ваші відмітки — від них залежить оцінка лікування." in found[0].message
    assert "10.01 о 10:00, 10.01 о 22:00" in found[0].message  # за часом клініки
    assert db.get(Prescription, second.prescription_id).unmarked_alert_sent_for == second.id
    [(to, subject, body)] = sent["EMAIL"]
    assert to == world.owner.email and f"/owner/pets/{world.pet.id}#course-{second.plan_id}" in body
    [(chat, text, buttons)] = sent["TELEGRAM"]
    assert chat == "777" and "без відмітки" in text
    assert buttons == [
        [("✓ 10.01 10:00", f"p:{first.id}:d"), ("Пропущено", f"p:{first.id}:s")],
        [("✓ 10.01 22:00", f"p:{second.id}:d"), ("Пропущено", f"p:{second.id}:s")],
    ]


def test_same_series_is_not_alerted_twice(client, world, db, travel, sent):
    create(client, world)
    travel("2027-01-10T23:00:00")
    assert unmarked_alerts.run(db) == 1
    assert unmarked_alerts.run(db) == 0
    # серія росте, але відміток не було — це та сама серія
    travel("2027-01-11T11:00:00")
    assert unmarked_alerts.run(db) == 0
    assert len(alerts(db)) == 3 and len(sent["EMAIL"]) == 1


def test_new_series_after_a_mark_gets_a_new_alert(client, world, db, travel, sent):
    create(client, world)
    first, second, third, fourth, *_ = doses(db)
    travel("2027-01-10T23:00:00")
    assert unmarked_alerts.run(db) == 1
    assert mark(client, world, second).status_code == 200
    travel("2027-01-11T23:00:00")  # третя й четверта не відмічені — нова серія
    assert unmarked_alerts.run(db) == 1
    db.expire_all()
    assert db.get(Prescription, fourth.prescription_id).unmarked_alert_sent_for == fourth.id
    assert "2 дози поспіль" in alerts(db)[-1].message and len(sent["EMAIL"]) == 2


def test_threshold_one_and_three(client, world, db, travel, sent):
    create(client, world, unmarked_threshold=1)
    other = create(client, world, name="Краплі", first_dose_at="2027-01-10T08:30:00Z", unmarked_threshold=3)
    travel("2027-01-10T11:00:00")
    assert unmarked_alerts.run(db) == 1  # «Паста» вже за 1 дозою, «Краплі» — ще ні
    assert "Паста" in alerts(db)[0].message and "1 доза без відмітки" in alerts(db)[0].message
    travel("2027-01-10T23:30:00")
    assert unmarked_alerts.run(db) == 0  # «Краплі»: лише 2; «Паста» — та сама серія
    travel("2027-01-11T11:30:00")
    assert unmarked_alerts.run(db) == 1
    assert "Краплі для " in alerts(db)[-1].message and "3 дози поспіль" in alerts(db)[-1].message and other["prescriptions"][0]["unmarked_threshold"] == 3


def test_rule_off_or_clinic_does_nothing(client, world, db, travel, sent):
    create(client, world, unmarked_alert=False)
    create(client, world, name="Інгаляція", kind="PROCEDURE", place="CLINIC", unmarked_alert=True)
    travel("2027-01-12T23:00:00")
    assert unmarked_alerts.run(db) == 0 and alerts(db) == [] and banner(client, world) == []


def test_marking_before_delivery_cancels_the_alert(client, world, db, travel, sent):
    create(client, world)
    first, second, *_ = doses(db)
    travel("2027-01-10T23:00:00")
    sent_notices = unmarked_alerts.reminders.send_notices
    # перевірка створила сповіщення, але відправлення ще не відбулося
    unmarked_alerts.reminders.send_notices = lambda db, **source: None
    try:
        assert unmarked_alerts.run(db) == 1
    finally:
        unmarked_alerts.reminders.send_notices = sent_notices
    assert mark(client, world, first).status_code == 200 and mark(client, world, second).status_code == 200
    unmarked_alerts.reminders.process_due(db)
    assert {row.status for row in alerts(db)} == {ReminderStatus.CANCELLED}
    assert sent["EMAIL"] == [] and sent["TELEGRAM"] == []


# ---- банер власника ----


def test_owner_banner_until_doses_are_marked(client, world, db, travel):
    create(client, world)
    first, second, *_ = doses(db)
    travel("2027-01-10T22:00:00")
    assert banner(client, world) == []
    travel("2027-01-10T23:00:00")
    [item] = banner(client, world)
    assert (item["pet_id"], item["name"], item["count"], item["procedure_ids"]) == (
        world.pet.id, "Паста", 2, [second.id, first.id]
    )
    assert mark(client, world, second, "SKIPPED").status_code == 200
    assert banner(client, world) == []
    # чужий власник банера не бачить, лікар — не має доступу
    assert client.get("/api/treatment-procedures/unmarked-alerts", headers=world.auth["vet"]).status_code == 403
    assert client.get("/api/treatment-procedures/unmarked-alerts", headers=world.auth["other_owner"]).json() == []


# ---- кнопки Telegram ----


def test_telegram_buttons_mark_doses_one_by_one(client, world, db, travel, sent):
    create(client, world)
    first, second, *_ = doses(db)
    travel("2027-01-10T23:00:00")
    unmarked_alerts.run(db)
    [(_, _, buttons)] = sent["TELEGRAM"]
    keyboard = {"inline_keyboard": [[{"text": text, "callback_data": data} for text, data in row] for row in buttons]}
    callback = {"message": {"chat": {"id": 777}}, "data": f"p:{first.id}:d"}
    assert telegram.handle_callback(db, callback) == "Записано: виконано ✓"
    assert doses(db)[0].status == ProcedureStatus.DONE
    # з повідомлення зникає лише рядок відміченої дози
    left = telegram.without_procedure(keyboard, str(first.id))
    assert [button["callback_data"] for button in left[0]] == [f"p:{second.id}:d", f"p:{second.id}:s"]
    assert telegram.handle_callback(db, {"message": {"chat": {"id": 777}}, "data": f"p:{second.id}:s"}) == "Записано: пропущено"
    # ті самі перевірки, що й на сайті: чужий чат не відмітить
    assert "не підключено" in telegram.handle_callback(db, {"message": {"chat": {"id": 1}}, "data": f"p:{second.id}:d"})


# ---- поля призначення ----


def test_prescription_fields_defaults_validation_and_update(client, world, db):
    body = {
        "medical_record_id": world.record.id, "title": "Курс", "start_date": "2027-01-10",
        "prescriptions": [{"kind": "MEDICATION", "name": "Паста", "first_dose_at": "2027-01-10T08:00:00Z"}],
    }
    created = client.post("/api/treatment-plans", json=body, headers=world.auth["vet"]).json()
    item = created["prescriptions"][0]
    assert (item["unmarked_alert"], item["unmarked_threshold"]) == (False, 2)  # як DEFAULT у базі
    for bad in ({"unmarked_threshold": 0}, {"unmarked_threshold": 4}, {"unmarked_alert": None}):
        bad_body = body | {"prescriptions": [body["prescriptions"][0] | bad]}
        assert client.post("/api/treatment-plans", json=bad_body, headers=world.auth["vet"]).status_code == 422
    url = f"/api/treatment-plans/{created['id']}/prescriptions/{item['id']}"
    changed = client.patch(url, json={"unmarked_alert": True, "unmarked_threshold": 3}, headers=world.auth["vet"])
    assert changed.status_code == 200, changed.text
    assert (changed.json()["unmarked_alert"], changed.json()["unmarked_threshold"]) == (True, 3)
    assert client.patch(url, json={"unmarked_threshold": None}, headers=world.auth["vet"]).status_code == 422
    preview = client.post(
        "/api/treatment-plans/preview",
        json={"pet_id": world.pet.id, "prescriptions": [body["prescriptions"][0] | {"unmarked_alert": True, "unmarked_threshold": 1}]},
        headers=world.auth["vet"],
    )
    assert preview.status_code == 200, preview.text
