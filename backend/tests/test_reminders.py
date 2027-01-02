"""Нагадування: створення, відправлення (з підміною каналів), повтори, Telegram, права."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models import Reminder, ReminderChannel, ReminderStatus, User
from app.services import delivery, reminders, scheduling, telegram

START = "2027-01-11T10:00:00Z"  # понеділок, 12:00 за Києвом


pytestmark = pytest.mark.usefixtures("clinical")  # план створюється із запису `world.record`


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


@pytest.fixture
def sent(monkeypatch):
    """Усі канали «налаштовано», але замість мережі записуємо, що було б надіслано."""
    log = {"email": [], "telegram": []}
    monkeypatch.setattr(delivery, "email_enabled", lambda: True)
    monkeypatch.setattr(delivery, "telegram_enabled", lambda: True)
    monkeypatch.setattr(delivery, "send_email", lambda to, subject, body: log["email"].append((to, subject, body)))
    monkeypatch.setattr(telegram, "send_message", lambda chat_id, text: log["telegram"].append((chat_id, text)))
    return log


def travel(monkeypatch, moment: str):
    monkeypatch.setattr(scheduling, "now", lambda: utc(moment))


def book(client, world, **changes):
    body = {"pet_id": world.pet.id, "vet_id": world.vet.id, "service_id": world.service.id, "starts_at": START}
    response = client.post("/api/appointments", json=body | changes, headers=world.auth["owner"])
    assert response.status_code == 201, response.text
    return response.json()


def rows(db, **filters):
    return list(db.scalars(select(Reminder).filter_by(**filters).order_by(Reminder.remind_at, Reminder.id)))


def connect_telegram(db, user, chat_id="777"):
    user.telegram_chat_id = chat_id
    db.commit()


def test_appointment_creates_two_reminders_in_app_only_without_channels(client, world, db):
    appointment = book(client, world)
    found = rows(db, appointment_id=appointment["id"])
    assert [(r.kind.value, r.channel.value) for r in found] == [
        ("APPOINTMENT_24H", "IN_APP"),
        ("APPOINTMENT_2H", "IN_APP"),
    ]
    assert found[0].remind_at == utc("2027-01-10T10:00:00")
    assert found[1].remind_at == utc("2027-01-11T08:00:00")
    assert all(r.user_id == world.owner.id and r.status == ReminderStatus.PENDING for r in found)
    assert "Профілактичний огляд" in found[0].message and "12:00" in found[0].message


def test_channels_follow_owner_choice(client, world, db, sent):
    connect_telegram(db, world.owner)
    appointment = book(client, world)
    channels = {r.channel.value for r in rows(db, appointment_id=appointment["id"])}
    assert channels == {"IN_APP", "EMAIL", "TELEGRAM"}

    response = client.patch(
        "/api/auth/me", json={"notify_email": False}, headers=world.auth["owner"]
    )
    assert response.status_code == 200 and response.json()["notify_email"] is False
    by_status = {(r.channel.value, r.status.value) for r in rows(db, appointment_id=appointment["id"])}
    assert ("EMAIL", "CANCELLED") in by_status and ("EMAIL", "PENDING") not in by_status

    client.patch("/api/auth/me", json={"notify_email": True}, headers=world.auth["owner"])
    assert ("EMAIL", "PENDING") in {
        (r.channel.value, r.status.value) for r in rows(db, appointment_id=appointment["id"])
    }


def test_late_booking_skips_passed_reminders(client, world, db, monkeypatch):
    travel(monkeypatch, "2027-01-11T05:00:00")  # до прийому 5 год: 24 год уже минули
    appointment = book(client, world)
    assert [r.kind.value for r in rows(db, appointment_id=appointment["id"])] == ["APPOINTMENT_2H"]


def test_reschedule_updates_and_cancel_cancels(client, world, db):
    appointment = book(client, world)
    moved = client.patch(
        f"/api/appointments/{appointment['id']}",
        json={"starts_at": "2027-01-12T11:00:00Z"},
        headers=world.auth["vet"],
    )
    assert moved.status_code == 200, moved.text
    found = rows(db, appointment_id=appointment["id"], status=ReminderStatus.PENDING)
    assert [r.remind_at for r in found] == [utc("2027-01-11T11:00:00"), utc("2027-01-12T09:00:00")]
    assert all(r.event_at == utc("2027-01-12T11:00:00") for r in found)

    client.patch(
        f"/api/appointments/{appointment['id']}", json={"status": "CANCELLED"}, headers=world.auth["owner"]
    )
    assert rows(db, appointment_id=appointment["id"], status=ReminderStatus.PENDING) == []
    assert len(rows(db, appointment_id=appointment["id"], status=ReminderStatus.CANCELLED)) == 2


def plan(client, world, *items):
    body = {"medical_record_id": world.record.id, "title": "Курс", "start_date": "2027-01-10", "prescriptions": list(items)}
    response = client.post("/api/treatment-plans", json=body, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    return response.json()


def rx(**changes):
    return {
        "kind": "MEDICATION",
        "name": "Амоксицилін",
        "interval_hours": 12,
        "duration_days": 2,
        "first_dose_at": "2027-01-10T08:00:00Z",
    } | changes


def test_procedures_remind_30_minutes_before_and_vaccination_also_3_days(client, world, db):
    # щеплення «вдома»: процедури «у стаціонарі» не нагадуються (test_hospital.py)
    plan(client, world, rx(), rx(kind="VACCINATION", name="Сказ", interval_hours=None, duration_days=None,
                                first_dose_at="2027-01-20T09:00:00Z", place="HOME"))
    medication = rows(db, kind="PROCEDURE")
    assert len(medication) == 5  # 4 дози + 1 щеплення за 30 хв
    first = min(medication, key=lambda r: r.event_at)
    assert first.remind_at == utc("2027-01-10T07:30:00") and "Амоксицилін" in first.message
    vaccine = rows(db, kind="VACCINATION")
    assert len(vaccine) == 1 and vaccine[0].remind_at == utc("2027-01-17T09:00:00")
    assert "щеплення" in vaccine[0].message


def test_done_procedure_and_cancelled_plan_stop_reminders(client, world, db, monkeypatch):
    created = plan(client, world, rx())
    travel(monkeypatch, "2027-01-10T06:00:00")
    procedure = client.get(
        f"/api/treatment-procedures?plan_id={created['id']}", headers=world.auth["vet"]
    ).json()["items"][0]
    done = client.patch(
        f"/api/treatment-procedures/{procedure['id']}",
        json={"status": "SKIPPED"},
        headers=world.auth["owner"],  # вдома відмічає лише власник
    )
    assert done.status_code == 200, done.text
    assert rows(db, procedure_id=procedure["id"], status=ReminderStatus.PENDING) == []

    client.patch(f"/api/treatment-plans/{created['id']}", json={"status": "CANCELLED"}, headers=world.auth["vet"])
    assert rows(db, status=ReminderStatus.PENDING) == []


def test_weight_change_updates_dose_in_message(client, world, db):
    created = plan(client, world, rx(dose_mg_per_kg="10"))
    world.pet.weight_kg = None
    db.commit()
    client.patch(f"/api/pets/{world.pet.id}", json={"weight_kg": "6"}, headers=world.auth["vet"])
    assert any("60 мг" in r.message for r in rows(db, kind="PROCEDURE", status=ReminderStatus.PENDING))


def test_due_reminders_are_sent_by_channel(client, world, db, sent, monkeypatch):
    connect_telegram(db, world.owner)
    appointment = book(client, world)
    travel(monkeypatch, "2027-01-10T10:01:00")  # настав час «за 24 год»
    assert reminders.process_due(db) == 3
    found = rows(db, appointment_id=appointment["id"], kind="APPOINTMENT_24H")
    assert {r.status for r in found} == {ReminderStatus.SENT}
    assert all(r.sent_at == utc("2027-01-10T10:01:00") for r in found)
    assert sent["email"][0][0] == "owner@example.com" and "Профілактичний огляд" in sent["email"][0][2]
    assert sent["telegram"][0][0] == "777"
    # нагадування «за 2 год» ще не настало
    assert len(rows(db, appointment_id=appointment["id"], status=ReminderStatus.PENDING)) == 3
    assert reminders.process_due(db) == 0  # повторний запуск нічого не дублює
    assert len(sent["email"]) == 1


def test_failure_is_retried_three_times_then_failed(client, world, db, sent, monkeypatch):
    book(client, world)

    def broken(to, subject, body):
        raise delivery.DeliveryError("SMTP: ConnectionRefusedError")

    monkeypatch.setattr(delivery, "send_email", broken)
    moment = datetime(2027, 1, 10, 10, 1, tzinfo=timezone.utc)
    email = lambda: rows(db, kind="APPOINTMENT_24H", channel=ReminderChannel.EMAIL)[0]
    for attempt in range(1, 5):
        monkeypatch.setattr(scheduling, "now", lambda m=moment: m)
        reminders.process_due(db)
        current = email()
        assert current.attempts == attempt and "SMTP" in current.error
        if attempt < 4:
            assert current.status == ReminderStatus.PENDING
            assert reminders.process_due(db) == 0  # до retry_at не чіпаємо
        moment = current.retry_at or moment
    assert current.status == ReminderStatus.FAILED
    assert email().retry_at is None
    # інші канали не постраждали
    assert rows(db, kind="APPOINTMENT_24H", channel=ReminderChannel.IN_APP)[0].status == ReminderStatus.SENT


def test_permanent_failure_has_no_retries_and_unexpected_error_is_caught(client, world, db, sent, monkeypatch):
    connect_telegram(db, world.owner)
    book(client, world)
    travel(monkeypatch, "2027-01-10T10:01:00")
    monkeypatch.setattr(delivery, "send_email", lambda *a: (_ for _ in ()).throw(delivery.DeliveryError("Адресу відхилено", retry=False)))
    monkeypatch.setattr(telegram, "send_message", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    reminders.process_due(db)
    email = rows(db, kind="APPOINTMENT_24H", channel=ReminderChannel.EMAIL)[0]
    assert email.status == ReminderStatus.FAILED and email.attempts == 1
    # непередбачена помилка: запис про неї є, цикл не зупинився
    hidden = [r for r in rows(db, channel=ReminderChannel.TELEGRAM) if r.error]
    assert hidden and "RuntimeError" in hidden[0].error and hidden[0].status == ReminderStatus.PENDING


def test_reminder_for_passed_event_is_cancelled_not_sent(client, world, db, sent, monkeypatch):
    appointment = book(client, world)
    travel(monkeypatch, "2027-01-11T10:30:00")  # сервер «лежав» і прокинувся після прийому
    reminders.process_due(db)
    found = rows(db, appointment_id=appointment["id"])
    assert {r.status for r in found} == {ReminderStatus.CANCELLED}
    assert sent["email"] == []


def test_in_app_unread_and_read(client, world, db, monkeypatch):
    book(client, world)
    travel(monkeypatch, "2027-01-11T08:01:00")
    reminders.process_due(db)
    auth = world.auth["owner"]
    assert client.get("/api/reminders/unread-count", headers=auth).json() == {"count": 2}
    sent_rows = client.get("/api/reminders?status=SENT&channel=IN_APP", headers=auth).json()["items"]
    assert len(sent_rows) == 2 and sent_rows[0]["read_at"] is None
    assert sent_rows[0]["pet_name"] == world.pet.name and sent_rows[0]["title"].startswith(world.pet.name)
    marked = client.post(f"/api/reminders/{sent_rows[0]['id']}/read", headers=auth)
    assert marked.status_code == 200 and marked.json() == {"count": 1}
    assert client.post("/api/reminders/read-all", headers=auth).json() == {"count": 1}
    assert client.get("/api/reminders/unread-count", headers=auth).json() == {"count": 0}
    assert all(r["read_at"] for r in client.get("/api/reminders?status=SENT", headers=auth).json()["items"])


def test_cannot_read_foreign_or_pending_or_non_in_app(client, world, db, sent, monkeypatch):
    book(client, world)
    pending = rows(db)[0]
    assert client.post(f"/api/reminders/{pending.id}/read", headers=world.auth["owner"]).status_code == 403
    assert client.post(f"/api/reminders/{pending.id}/read", headers=world.auth["other_owner"]).status_code == 404
    assert client.post(f"/api/reminders/{pending.id}/read", headers=world.auth["vet"]).status_code == 403
    travel(monkeypatch, "2027-01-10T10:01:00")
    reminders.process_due(db)
    email = rows(db, channel=ReminderChannel.EMAIL)[0]
    assert client.post(f"/api/reminders/{email.id}/read", headers=world.auth["owner"]).status_code == 403
    assert client.post("/api/reminders/read-all", headers=world.auth["vet"]).status_code == 403


def test_visibility_by_role(client, world, db):
    book(client, world)
    count = lambda role: client.get("/api/reminders?limit=100", headers=world.auth[role]).json()["total"]
    assert count("owner") == 2
    assert count("other_owner") == 0
    assert count("vet") == 2  # лікар свого прийому бачить, статуси лише для перегляду
    assert count("other_vet") == 0
    # тексти нагадувань містять лікування: адміністратор бачить лише лічильник на дашборді
    assert client.get("/api/reminders", headers=world.auth["admin"]).status_code == 403
    assert client.get("/api/reminders/unread-count", headers=world.auth["vet"]).json() == {"count": 0}
    assert client.get("/api/reminders", headers=None).status_code == 401


def test_vet_sees_reminders_of_all_own_patients_appointments(client, world, db):
    """Нагадування пацієнтів лікаря: зокрема про прийоми й плани інших лікарів; чужих пацієнтів — ні."""
    book(client, world)  # прийом у vet: тварина — його пацієнт
    other = book(client, world, vet_id=world.other_vet.id, starts_at="2027-01-12T10:00:00+02:00")
    count = lambda role: client.get("/api/reminders?limit=100", headers=world.auth[role]).json()["total"]
    assert count("vet") == 4  # і прийом іншого лікаря свого пацієнта
    assert count("other_vet") == 4  # тварина і його пацієнт: бачить усі нагадування про неї
    client.patch(f"/api/appointments/{other['id']}", json={"status": "CANCELLED"}, headers=world.auth["owner"])
    assert count("other_vet") == 0  # після скасування вона вже не його пацієнт
    assert count("vet") == 4  # а для vet лишається пацієнтом (рядки скасованих нагадувань теж видно)


def test_list_filters_and_order(client, world, db):
    book(client, world)
    auth = world.auth["owner"]
    asc = client.get("/api/reminders?status=PENDING", headers=auth).json()["items"]
    desc = client.get("/api/reminders?status=PENDING&newest_first=true", headers=auth).json()["items"]
    assert [r["id"] for r in asc] == [r["id"] for r in reversed(desc)]
    assert client.get("/api/reminders?status=SENT", headers=auth).json()["total"] == 0
    assert client.get(f"/api/reminders?pet_id={world.other_pet.id}", headers=auth).json()["total"] == 0
    assert client.get("/api/reminders?date_to=2027-01-10T12:00:00Z", headers=auth).json()["total"] == 1


def test_blocked_user_reminders_are_cancelled(client, world, db, monkeypatch):
    book(client, world)
    world.owner.is_active = False
    db.commit()
    travel(monkeypatch, "2027-01-10T10:01:00")
    reminders.process_due(db)
    due = rows(db, kind="APPOINTMENT_24H")
    assert {r.status for r in due} == {ReminderStatus.CANCELLED} and due[0].error == "Користувача заблоковано"


def test_dashboard_counts_sent_and_failed(client, world, db, sent, monkeypatch):
    book(client, world)
    travel(monkeypatch, "2027-01-10T10:01:00")
    monkeypatch.setattr(delivery, "send_email", lambda *a: (_ for _ in ()).throw(delivery.DeliveryError("x", retry=False)))
    reminders.process_due(db)
    data = client.get("/api/reports/dashboard?period=month", headers=world.auth["admin"]).json()
    assert data["reminders_sent"] == 1 and data["reminders_failed"] == 1
    assert data["reminders_change"] is None


# ---- Telegram ----


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setattr(telegram, "enabled", lambda: True)
    monkeypatch.setattr(telegram, "bot_username", lambda: "vetconnect_bot")
    delivered = []
    monkeypatch.setattr(telegram, "send_message", lambda chat_id, text: delivered.append((chat_id, text)))
    return delivered


def link(client, world, role="owner"):
    response = client.post("/api/auth/me/telegram/link", headers=world.auth[role])
    assert response.status_code == 200, response.text
    url = response.json()["url"]
    assert url.startswith("https://t.me/vetconnect_bot?start=")
    return url.split("start=")[1]


def start(db, code, chat_id=555, username="olena_k"):
    update = {"message": {"text": f"/start {code}", "chat": {"id": chat_id, "type": "private"}, "from": {"username": username}}}
    return telegram.handle_update(db, update)


def test_telegram_link_connects_once_and_disconnects(client, world, db, bot):
    book(client, world)
    code = link(client, world)
    assert "підключено" not in (start(db, "wrong") or "") and "недійсний" in start(db, "wrong")
    assert "Готово" in start(db, code)
    me = client.get("/api/auth/me", headers=world.auth["owner"]).json()
    assert me["telegram_connected"] is True and me["telegram_username"] == "olena_k"
    # існуючі нагадування отримали канал Telegram
    assert any(r.channel == ReminderChannel.TELEGRAM for r in rows(db, status=ReminderStatus.PENDING))
    # код одноразовий
    assert "недійсний" in start(db, code, chat_id=999)

    disconnected = client.delete("/api/auth/me/telegram", headers=world.auth["owner"])
    assert disconnected.status_code == 200 and disconnected.json()["telegram_connected"] is False
    assert not any(r.channel == ReminderChannel.TELEGRAM for r in rows(db, status=ReminderStatus.PENDING))


def test_chat_cannot_be_shared_and_code_expires(client, world, db, bot, monkeypatch):
    start(db, link(client, world))
    assert "іншого облікового запису" in start(db, link(client, world, "other_owner"))
    expired = link(client, world, "other_owner")
    travel(monkeypatch, "2026-12-01T09:00:00")  # код діє 15 хв
    assert "недійсний" in start(db, expired, chat_id=888)


def test_stop_command_disconnects(client, world, db, bot):
    start(db, link(client, world))
    reply = telegram.handle_update(db, {"message": {"text": "/stop", "chat": {"id": 555, "type": "private"}}})
    assert "відключено" in reply
    assert db.get(User, world.owner.id).telegram_chat_id is None


def test_only_owner_manages_telegram_and_settings(client, world, bot):
    for role in ("vet", "admin"):
        assert client.post("/api/auth/me/telegram/link", headers=world.auth[role]).status_code == 403
        assert client.patch("/api/auth/me", json={"notify_email": False}, headers=world.auth[role]).status_code == 403
        assert client.delete("/api/auth/me/telegram", headers=world.auth[role]).status_code == 403
    assert client.patch("/api/auth/me", json={"notify_email": None}, headers=world.auth["owner"]).status_code == 422
    assert client.patch("/api/auth/me", json={"role": "ADMIN"}, headers=world.auth["owner"]).status_code == 422


def test_telegram_not_configured_is_503_and_server_works(client, world):
    response = client.post("/api/auth/me/telegram/link", headers=world.auth["owner"])
    assert response.status_code == 503
    assert client.get("/api/health").status_code == 200


def test_telegram_errors_never_contain_token(monkeypatch):
    import httpx
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "telegram_bot_token", "SECRET:TOKEN")

    def fail(*args, **kwargs):
        raise httpx.ConnectError("https://api.telegram.org/botSECRET:TOKEN/sendMessage")

    monkeypatch.setattr(httpx, "post", fail)
    with pytest.raises(telegram.TelegramError) as error:
        telegram.send_message("1", "x")
    assert "SECRET" not in str(error.value)


def test_email_sender_talks_smtp_and_wraps_errors(monkeypatch):
    import smtplib
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "mail.test")
    # не залежати від SMTP_* у .env розробника
    monkeypatch.setattr(settings, "smtp_starttls", False)
    monkeypatch.setattr(settings, "smtp_user", "")
    messages = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("mail.test", settings.smtp_port)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def send_message(self, message):
            messages.append(message)

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    delivery.send_email("a@b.c", "Тема", "Текст")
    assert messages[0]["To"] == "a@b.c" and messages[0]["Subject"] == "Тема"

    def refuse(*args, **kwargs):
        raise ConnectionRefusedError("down")

    monkeypatch.setattr(smtplib, "SMTP", refuse)
    with pytest.raises(delivery.DeliveryError) as error:
        delivery.send_email("a@b.c", "Тема", "Текст")
    assert error.value.retry is True
    monkeypatch.setattr(settings, "smtp_host", "")
    with pytest.raises(delivery.DeliveryError) as error:
        delivery.send_email("a@b.c", "Тема", "Текст")
    assert error.value.retry is False


def test_scheduler_disabled_by_default_in_tests_and_starts_cleanly(monkeypatch):
    from app.core.config import get_settings
    from app.services import scheduler

    scheduler.start()  # SCHEDULER_ENABLED=false: нічого не запускає
    assert scheduler._scheduler is None
    monkeypatch.setattr(get_settings(), "scheduler_enabled", True)
    scheduler.start()
    try:
        assert scheduler._scheduler is not None and scheduler._poller is None
        job = scheduler._scheduler.get_job("send-reminders")
        assert job.trigger.interval.total_seconds() == 60
    finally:
        scheduler.stop()


def test_channels_availability_and_pet_fields(client, world, sent):
    assert client.get("/api/reminders/channels", headers=world.auth["owner"]).json() == {"email": True, "telegram": True}
    book(client, world)
    item = client.get("/api/reminders", headers=world.auth["owner"]).json()["items"][0]
    assert item["pet_species"] == world.pet.species and item["pet_photo_url"] is None


def test_poller_requests_updates_and_handles_them(client, world, db, bot, monkeypatch):
    """getUpdates викликається коректно (без конфлікту параметрів) і оновлення доходять до обробника."""
    import httpx

    calls = []

    class Response:
        status_code = 200

        def json(self):
            return {"ok": True, "result": [{"update_id": 5, "message": {"text": "/start x", "chat": {"id": 1, "type": "private"}}}]}

    def fake_post(url, json, timeout):
        calls.append((url, json, timeout))
        poller.stop()
        return Response()

    handled = []
    monkeypatch.setattr(telegram, "enabled", lambda: True)
    monkeypatch.setattr(telegram.get_settings(), "telegram_bot_token", "T")
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(telegram, "process_updates", lambda updates: handled.extend(updates))
    poller = telegram.Poller()
    poller.run()
    assert calls[0][0].endswith("/getUpdates") and calls[0][1]["timeout"] == 20 and calls[0][2] == 30
    assert handled[0]["update_id"] == 5


# ---- тестове нагадування ----


@pytest.fixture(autouse=True)
def reset_test_limit():
    reminders._last_test.clear()


def send_test(client, world, role="owner"):
    return client.post("/api/reminders/test", headers=world.auth[role])


def test_test_reminder_goes_to_every_enabled_channel(client, world, db, sent):
    connect_telegram(db, world.owner)
    response = send_test(client, world)
    assert response.status_code == 200, response.text
    body = response.json()
    assert {(r["channel"], r["ok"]) for r in body["results"]} == {("IN_APP", True), ("EMAIL", True), ("TELEGRAM", True)}
    assert body["retry_after"] == 30
    assert sent["email"][0][0] == "owner@example.com" and "Тестове" in sent["email"][0][1]
    assert sent["telegram"][0][0] == "777" and "Тестове" in sent["telegram"][0][1]
    # тест нічого не створює в списку нагадувань
    assert client.get("/api/reminders", headers=world.auth["owner"]).json()["total"] == 0


def test_test_reminder_skips_channels_owner_turned_off(client, world, db, sent):
    client.patch("/api/auth/me", json={"notify_email": False}, headers=world.auth["owner"])
    body = send_test(client, world).json()
    assert [r["channel"] for r in body["results"]] == ["IN_APP"]  # Telegram не підключено, email вимкнено
    assert sent == {"email": [], "telegram": []}


def test_test_reminder_reports_each_channel_error(client, world, db, sent, monkeypatch):
    connect_telegram(db, world.owner)
    monkeypatch.setattr(delivery, "send_email", lambda *a: (_ for _ in ()).throw(delivery.DeliveryError("SMTP: ConnectionRefusedError")))
    monkeypatch.setattr(telegram, "send_message", lambda *a: (_ for _ in ()).throw(RuntimeError("secret detail")))
    results = {r["channel"]: r for r in send_test(client, world).json()["results"]}
    assert results["IN_APP"]["ok"] is True
    assert results["EMAIL"] == {"channel": "EMAIL", "ok": False, "error": "SMTP: ConnectionRefusedError"}
    assert results["TELEGRAM"]["ok"] is False and "secret detail" not in results["TELEGRAM"]["error"]


def test_test_reminder_not_configured_channels_show_error(client, world, db):
    # SMTP і токен у тестах порожні, але власник підключив Telegram і не вимикав email
    connect_telegram(db, world.owner)
    results = {r["channel"]: r for r in send_test(client, world).json()["results"]}
    assert "SMTP_HOST" in results["EMAIL"]["error"] and "TELEGRAM_BOT_TOKEN" in results["TELEGRAM"]["error"]


def test_test_reminder_limited_to_once_per_30_seconds(client, world, sent, monkeypatch):
    travel(monkeypatch, "2026-12-01T08:00:00")
    assert send_test(client, world).status_code == 200
    travel(monkeypatch, "2026-12-01T08:00:10")
    early = send_test(client, world)
    assert early.status_code == 429 and "20" in early.json()["detail"]
    assert len(sent["email"]) == 1  # другий запит нічого не надіслав
    # ліміт на користувача, а не загальний
    assert send_test(client, world, "other_owner").status_code == 200
    travel(monkeypatch, "2026-12-01T08:00:31")
    assert send_test(client, world).status_code == 200


def test_failed_test_still_counts_toward_limit(client, world, sent, monkeypatch):
    monkeypatch.setattr(delivery, "send_email", lambda *a: (_ for _ in ()).throw(delivery.DeliveryError("x")))
    assert send_test(client, world).status_code == 200
    assert send_test(client, world).status_code == 429


def test_only_owner_sends_test_reminder(client, world):
    for role in ("vet", "admin"):
        assert send_test(client, world, role).status_code == 403
    assert client.post("/api/reminders/test").status_code == 401
