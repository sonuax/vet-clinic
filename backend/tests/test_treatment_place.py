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
def plan(client, world, monkeypatch):
    """Препарат вдома, процедура «у стаціонарі» (обрано явно), вакцинація — місце не обирається, відмічає лікар."""
    created = make_plan(
        client, world, rx(name="Паста"), rx("PROCEDURE", "Капельниця", place="CLINIC"), rx("VACCINATION", "Сказ")
    )
    by_name = {}
    for item in procedures(client, world):
        by_name.setdefault(item["name"], item)
    # ранок дня процедур: наперед, до цього дня, відмічати не можна
    monkeypatch.setattr(scheduling, "now", lambda: datetime(2027, 1, 10, 6, 0, tzinfo=timezone.utc))
    return created, by_name


def test_default_place_is_home_for_every_kind(client, world):
    created = make_plan(client, world, rx(name="Паста"), rx("PROCEDURE", "Капельниця"), rx("VACCINATION", "Сказ"))
    assert [(p["kind"], p["place"]) for p in created["prescriptions"]] == [
        ("MEDICATION", "HOME"),
        ("PROCEDURE", "HOME"),
        ("VACCINATION", "HOME"),
    ]
    assert created["hospital_stay"] is None
    # призначення, додане до плану пізніше, теж «вдома»
    added = client.post(
        f"/api/treatment-plans/{created['id']}/prescriptions", json=rx("PROCEDURE", "Укол"), headers=world.auth["vet"]
    )
    assert added.status_code == 201, added.text
    assert added.json()["place"] == "HOME"


def test_vaccination_is_never_in_hospital(client, world, plan):
    created, by_name = plan
    # явне CLINIC для вакцинації (наприклад, зі старого шаблону) стає «вдома»
    again = make_plan(client, world, rx("VACCINATION", "Чума", place="CLINIC"))
    assert again["prescriptions"][0]["place"] == "HOME" and again["hospital_stay"] is None
    # і перевести її «у стаціонарі» не можна
    vaccine = next(p for p in created["prescriptions"] if p["kind"] == "VACCINATION")
    moved = client.patch(
        f"/api/treatment-plans/{created['id']}/prescriptions/{vaccine['id']}", json={"place": "CLINIC"}, headers=world.auth["vet"]
    )
    assert moved.status_code == 422
    # щеплення «вдома» однаково відмічає лікар, не власник
    assert mark(client, world, "owner", by_name["Сказ"]["id"]).status_code == 403
    assert mark(client, world, "vet", by_name["Сказ"]["id"]).status_code == 200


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


def test_vet_and_admin_cannot_mark_home_procedure(client, world, plan):
    _, by_name = plan
    home = by_name["Паста"]["id"]
    assert mark(client, world, "vet", home).status_code == 403
    assert mark(client, world, "admin", home).status_code == 403
    assert mark(client, world, "other_vet", home).status_code == 404  # не пацієнт
    assert procedures(client, world)[0]["status"] == "PLANNED"
    # після відмітки власника лікар її теж не виправляє
    assert mark(client, world, "owner", home).status_code == 200
    assert mark(client, world, "vet", home, "SKIPPED").status_code == 403
    assert procedures(client, world, "vet")[0]["status"] == "DONE"


def test_only_patient_vet_marks_clinic_procedure(client, world, plan):
    _, by_name = plan
    clinic = by_name["Капельниця"]["id"]
    assert mark(client, world, "admin", clinic).status_code == 403
    assert mark(client, world, "owner", clinic).status_code == 403
    assert mark(client, world, "other_vet", clinic).status_code == 404
    done = mark(client, world, "vet", clinic).json()
    assert done["status"] == "DONE" and (done["completed_by_name"], done["completed_by_role"]) == (world.vet.full_name, "VET")
    # лікар виправляє й скасовує свою відмітку без обмеження в часі
    assert mark(client, world, "vet", clinic, "SKIPPED").json()["status"] == "SKIPPED"
    cleared = mark(client, world, "vet", clinic, "PLANNED").json()
    assert (cleared["status"], cleared["completed_at"], cleared["completed_by_name"]) == ("PLANNED", None, None)
    assert mark(client, world, "vet", clinic, "PLANNED").status_code == 422  # відмітки вже немає


def test_owner_can_change_or_clear_own_mark(client, world, plan):
    _, by_name = plan
    home = by_name["Паста"]["id"]
    assert mark(client, world, "owner", home, "PLANNED").status_code == 422  # нічого скасовувати
    assert mark(client, world, "owner", home).json()["status"] == "DONE"
    assert mark(client, world, "owner", home, "SKIPPED").json()["status"] == "SKIPPED"
    cleared = mark(client, world, "owner", home, "PLANNED").json()
    assert (cleared["status"], cleared["completed_at"], cleared["completed_by_name"]) == ("PLANNED", None, None)
    assert mark(client, world, "owner", home).json()["status"] == "DONE"


def at_clinic_time(monkeypatch, moment):
    monkeypatch.setattr(scheduling, "now", lambda: datetime.fromisoformat(moment))


def test_owner_change_window_ends_at_end_of_next_day(client, world, plan, monkeypatch):
    _, by_name = plan
    home = by_name["Паста"]["id"]  # scheduled_at 2027-01-10 08:00Z = 10:00 за Києвом
    at_clinic_time(monkeypatch, "2027-01-10T09:00:00+00:00")
    assert mark(client, world, "owner", home).status_code == 200
    # 23:59 наступного дня (11.01) ще можна
    at_clinic_time(monkeypatch, "2027-01-11T21:59:00+00:00")
    assert mark(client, world, "owner", home, "SKIPPED").status_code == 200
    # 00:00 12.01 за Києвом — вже ні, змінити й скасувати не можна
    at_clinic_time(monkeypatch, "2027-01-11T22:00:00+00:00")
    for status in ("DONE", "PLANNED"):
        late = mark(client, world, "owner", home, status)
        assert late.status_code == 422 and late.json()["detail"] == "Відмітку вже не можна змінити"
    assert procedures(client, world)[0]["status"] == "SKIPPED"
    # лікар цю «домашню» відмітку теж не змінює
    assert mark(client, world, "vet", home).status_code == 403


def test_owner_cannot_change_mark_of_someone_else(client, world, plan, db):
    _, by_name = plan
    home = by_name["Паста"]["id"]
    row = db.get(TreatmentProcedure, home)  # стара відмітка лікаря (до нового правила)
    row.status, row.completed_by_id, row.completed_at = ProcedureStatus.DONE, world.vet.id, scheduling.now()
    db.flush()
    assert mark(client, world, "owner", home, "SKIPPED").status_code == 403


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


def deliver_telegram(db, monkeypatch, hour=7, minute=35):
    now = datetime(2027, 1, 10, hour, minute, tzinfo=timezone.utc)  # типово за 25 хв до процедур о 08:00
    monkeypatch.setattr(scheduling, "now", lambda: now)
    reminders.process_due(db)


def test_home_reminder_has_buttons_and_clinic_has_none(client, world, plan, bot, db, monkeypatch):
    # план створено до підключення в `bot`; приводимо нагадування у відповідність
    reminders.sync_owner(db, world.owner)
    db.commit()
    # за 30 хв — «вдома» і щеплення, без кнопок: процедури «у стаціонарі» не нагадуються
    deliver_telegram(db, monkeypatch)
    assert sum("за 30 хв" in text for _, text, _ in bot["messages"]) == 2
    assert any("Сказ" in text and "приведіть тварину на щеплення" in text for _, text, _ in bot["messages"])
    assert not any("Капельниця" in text for _, text, _ in bot["messages"])
    assert all(buttons is None for _, _, buttons in bot["messages"])
    # у момент процедури — лише для «вдома» (щеплення відмічає лікар), з кнопками
    bot["messages"].clear()
    deliver_telegram(db, monkeypatch, 8, 1)
    [(_, text, buttons)] = bot["messages"]
    assert "Паста" in text and "час процедури о 10:00" in text and "за 30 хв" not in text
    assert [label for label, _ in buttons] == ["✓ Виконано", "Пропущено"]
    assert all(data.startswith("p:") for _, data in buttons)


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
    assert any(p == "HOME" and s == "PLANNED" for _, p, s in found)
    # процедури «у стаціонарі» нагадувань не мають зовсім
    assert not any(p == "CLINIC" for _, p, s in found)


def test_button_follows_same_time_limit(world, plan, bot, db, monkeypatch):
    _, by_name = plan
    pid = by_name["Паста"]["id"]
    assert press(db, 777, f"p:{pid}:d").startswith("Записано")
    # після 23:59 наступного дня за часом клініки відмітку не змінити і кнопкою
    monkeypatch.setattr(scheduling, "now", lambda: datetime(2027, 1, 11, 22, 0, tzinfo=timezone.utc))
    assert press(db, 777, f"p:{pid}:s") == "Відмітку вже не можна змінити"
    assert status_of(db, pid).status == ProcedureStatus.DONE


def test_vet_changes_place_only_for_unmarked_procedures(client, world, plan):
    plan, _ = plan
    home = next(p for p in plan["prescriptions"] if p["kind"] == "MEDICATION")
    items = [p for p in procedures(client, world) if p["name"] == "Паста"]
    assert len(items) == 2 and all(p["place"] == "HOME" for p in items)
    assert mark(client, world, "owner", items[0]["id"]).status_code == 200  # одну вже дано вдома
    url = f"/api/treatment-plans/{plan['id']}/prescriptions/{home['id']}"
    response = client.patch(url, json={"place": "CLINIC"}, headers=world.auth["vet"])
    assert response.status_code == 200 and response.json()["place"] == "CLINIC"
    after = {p["id"]: p for p in procedures(client, world) if p["name"] == "Паста"}
    assert after[items[0]["id"]]["place"] == "HOME" and after[items[0]["id"]]["status"] == "DONE"
    assert after[items[1]["id"]]["place"] == "CLINIC"
    # тепер власник цю процедуру не відмічає, а лікар відмічає
    assert mark(client, world, "owner", items[1]["id"]).status_code == 403
    assert mark(client, world, "vet", items[1]["id"]).status_code == 200


def test_place_cannot_change_without_unmarked_future_procedures(client, world, plan):
    plan, _ = plan
    home = next(p for p in plan["prescriptions"] if p["kind"] == "MEDICATION")
    for item in procedures(client, world):
        if item["name"] == "Паста":
            assert mark(client, world, "owner", item["id"]).status_code == 200
    url = f"/api/treatment-plans/{plan['id']}/prescriptions/{home['id']}"
    response = client.patch(url, json={"place": "CLINIC"}, headers=world.auth["vet"])
    assert response.status_code == 422
    # те саме значення — не зміна
    assert client.patch(url, json={"place": "HOME"}, headers=world.auth["vet"]).status_code == 200


def test_only_patient_vet_changes_place(client, world, plan):
    plan, _ = plan
    home = next(p for p in plan["prescriptions"] if p["kind"] == "MEDICATION")
    url = f"/api/treatment-plans/{plan['id']}/prescriptions/{home['id']}"
    for role in ("owner", "admin"):
        assert client.patch(url, json={"place": "CLINIC"}, headers=world.auth[role]).status_code == 403
    assert client.patch(url, json={"place": "CLINIC"}, headers=world.auth["other_vet"]).status_code == 404
