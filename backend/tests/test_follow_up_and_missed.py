"""Повторний огляд, редагування запису, пропущені дози, скасування плану, час неявки й першої процедури."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models import Reminder, ReminderStatus, Service
from app.services import scheduling

START = "2027-01-11T10:00:00Z"  # понеділок, 12:00 за Києвом
FIRST = "2027-01-10T08:00:00Z"


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


@pytest.fixture
def travel(monkeypatch):
    return lambda moment: monkeypatch.setattr(scheduling, "now", lambda: utc(moment))


def book(client, world, db, service="Профілактичний огляд"):
    found = db.scalar(select(Service).where(Service.name == service))
    body = {"pet_id": world.pet.id, "vet_id": world.vet.id, "service_id": found.id, "starts_at": START}
    response = client.post("/api/appointments", json=body, headers=world.auth["owner"])
    assert response.status_code == 201, response.text
    return response.json()["id"]


def finish(client, world, appointment, **fields):
    return client.post("/api/medical-records", json={"appointment_id": appointment} | fields, headers=world.auth["vet"])


def edit(client, world, record_id, role="vet", **fields):
    return client.patch(f"/api/medical-records/{record_id}", json=fields, headers=world.auth[role])


def pending(db, record_id):
    db.expire_all()
    query = select(Reminder).where(Reminder.medical_record_id == record_id, Reminder.status == ReminderStatus.PENDING)
    return list(db.scalars(query))


# ---- повторний огляд ----


@pytest.mark.parametrize("service,fields", [("Профілактичний огляд", {}), ("Аналізи", {"diagnosis": "Норма"})])
def test_follow_up_reminds_three_days_before(client, world, db, travel, service, fields):
    appointment = book(client, world, db, service)
    travel("2027-01-11T10:40:00")
    for bad in ("2027-01-11", "2027-01-10"):
        assert finish(client, world, appointment, follow_up_date=bad, **fields).status_code == 422
    created = finish(client, world, appointment, follow_up_date="2027-02-01", **fields)
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["follow_up_date"] == "2027-02-01"
    [reminder] = pending(db, record["id"])
    assert reminder.kind.value == "FOLLOW_UP" and reminder.remind_at == utc("2027-01-29T07:00:00")
    assert "час записатися на повторний огляд" in reminder.message and "01.02" in reminder.message
    items = client.get("/api/reminders?limit=100", headers=world.auth["owner"]).json()["items"]
    [mine] = [item for item in items if item["kind"] == "FOLLOW_UP"]
    # з цього збирається посилання на форму запису
    assert (mine["pet_id"], mine["vet_id"]) == (world.pet.id, world.vet.id)
    # перенесення й очищення дати
    assert edit(client, world, record["id"], follow_up_date="2027-02-10").status_code == 200
    assert [r.remind_at for r in pending(db, record["id"])] == [utc("2027-02-07T07:00:00")]
    assert edit(client, world, record["id"], follow_up_date=None).status_code == 200
    assert pending(db, record["id"]) == []


def test_follow_up_is_not_for_vaccination(client, world, db, travel):
    appointment = book(client, world, db, "Вакцинація")
    travel("2027-01-11T10:40:00")
    assert finish(client, world, appointment, vaccine_name="Нобівак", follow_up_date="2027-02-01").status_code == 422


# ---- редагування запису ----


def test_record_editable_until_end_of_next_day(client, world, db, travel):
    appointment = book(client, world, db)
    travel("2027-01-11T10:40:00")
    record = finish(client, world, appointment, diagnosis="Отит", follow_up_date="2027-01-12", weight_kg=5).json()["id"]
    # 23:59 12.01 за Києвом; незмінена дата повторного огляду (вже сьогодні) не заважає
    travel("2027-01-12T21:59:00")
    changed = edit(client, world, record, diagnosis="Дерматит", follow_up_date="2027-01-12", weight_kg=5.2)
    assert changed.status_code == 200, changed.text
    assert (changed.json()["diagnosis"], changed.json()["weight_kg"]) == ("Дерматит", "5.20")
    pet = client.get(f"/api/pets/{world.pet.id}", headers=world.auth["vet"]).json()
    assert pet["weight_kg"] == "5.20"
    assert edit(client, world, record, follow_up_date="2027-01-11").status_code == 422
    assert edit(client, world, record, role="owner", diagnosis="x").status_code == 403
    travel("2027-01-12T22:00:00")  # 00:00 13.01
    assert edit(client, world, record, diagnosis="Пізно").status_code == 422
    assert client.delete(f"/api/medical-records/{record}", headers=world.auth["vet"]).status_code == 422


# ---- неявка й завершення ----


def test_no_show_only_fifteen_minutes_after_start(client, world, db, travel):
    appointment = book(client, world, db)
    url, vet = f"/api/appointments/{appointment}", world.auth["vet"]
    travel("2027-01-11T09:59:00")
    assert finish(client, world, appointment).status_code == 422
    travel("2027-01-11T10:14:00")
    early = client.patch(url, json={"status": "NO_SHOW"}, headers=vet)
    assert early.status_code == 422 and "12:15" in early.json()["detail"]
    travel("2027-01-11T10:15:00")
    assert client.patch(url, json={"status": "NO_SHOW"}, headers=vet).status_code == 200


def test_finish_is_available_from_the_start(client, world, db, travel):
    appointment = book(client, world, db)
    travel("2027-01-11T10:00:00")
    assert finish(client, world, appointment).status_code == 201


# ---- плани ----


def rx(**changes):
    return {
        "kind": "MEDICATION", "name": "Паста", "interval_hours": 12, "duration_days": 2,
        "first_dose_at": FIRST, "on_missed": "APPEND",
    } | changes


def create(client, world, *items):
    body = {"medical_record_id": world.record.id, "title": "Курс", "start_date": "2027-01-10", "prescriptions": list(items)}
    return client.post("/api/treatment-plans", json=body, headers=world.auth["vet"])


def procedures(client, world):
    items = client.get("/api/treatment-procedures?limit=100", headers=world.auth["owner"]).json()["items"]
    return sorted(items, key=lambda item: item["scheduled_at"])


def mark(client, world, item, status, role="owner"):
    return client.patch(f"/api/treatment-procedures/{item['id']}", json={"status": status}, headers=world.auth[role])


def times(client, world):
    return [datetime.fromisoformat(item["scheduled_at"]).astimezone(timezone.utc).strftime("%d %H") for item in procedures(client, world)]


def test_first_dose_cannot_be_in_the_past(client, clinical, travel):
    world, vet = clinical, clinical.auth["vet"]
    past = rx(first_dose_at="2026-11-30T08:00:00Z")
    assert create(client, world, past).status_code == 422
    preview = {"pet_id": world.pet.id, "prescriptions": [past]}
    assert client.post("/api/treatment-plans/preview", json=preview, headers=vet).status_code == 422
    plan = create(client, world, rx()).json()
    url = f"/api/treatment-plans/{plan['id']}/prescriptions"
    assert client.post(url, json=past, headers=vet).status_code == 422
    item = f"{url}/{plan['prescriptions'][0]['id']}"
    assert client.patch(item, json={"first_dose_at": past["first_dose_at"]}, headers=vet).status_code == 422
    # курс уже триває: інші поля змінюються, дата початку лишається
    travel("2027-01-10T12:00:00")
    assert client.patch(item, json={"interval_hours": 24, "first_dose_at": FIRST}, headers=vet).status_code == 200


def test_missed_dose_is_appended_and_removed(client, clinical, db, travel):
    world = clinical
    plan = create(client, world, rx(dose_mg_per_kg=10)).json()
    assert plan["prescriptions"][0]["on_missed"] == "APPEND"
    base = ["10 08", "10 20", "11 08", "11 20"]
    assert times(client, world) == base
    travel("2027-01-10T07:00:00")
    first, second = procedures(client, world)[:2]
    for _ in range(2):  # повторна відмітка другої процедури не додає
        assert mark(client, world, first, "SKIPPED").status_code == 200
    assert times(client, world) == base + ["12 08"]
    extra = procedures(client, world)[-1]
    assert extra["replaces_id"] == first["id"] and extra["place"] == "HOME"
    assert extra["dose_mg"] == first["dose_mg"] is not None
    row = db.scalar(select(Reminder).where(Reminder.procedure_id == extra["id"]))
    assert row.status == ReminderStatus.PENDING and row.remind_at == utc("2027-01-12T07:30:00")
    # друга пропущена; зняття першої не лишає проміжку в курсі
    mark(client, world, second, "SKIPPED")
    assert times(client, world) == base + ["12 08", "12 20"]
    assert mark(client, world, first, "PLANNED").status_code == 200
    assert times(client, world) == base + ["12 08"]
    assert procedures(client, world)[-1]["replaces_id"] == second["id"]
    # пропущено → виконано теж прибирає
    assert mark(client, world, second, "DONE").status_code == 200
    assert times(client, world) == base


def test_marked_extra_blocks_undo(client, clinical, travel):
    world = clinical
    create(client, world, rx())
    first = procedures(client, world)[-1]  # 11.01: 12.01 ще можна змінити
    travel("2027-01-11T20:05:00")
    mark(client, world, first, "SKIPPED")
    extra = procedures(client, world)[-1]
    travel("2027-01-12T08:05:00")
    assert mark(client, world, extra, "DONE").status_code == 200
    assert mark(client, world, first, "PLANNED").status_code == 409
    assert next(p for p in procedures(client, world) if p["id"] == first["id"])["status"] == "SKIPPED"
    assert mark(client, world, extra, "PLANNED").status_code == 200
    assert mark(client, world, first, "PLANNED").status_code == 200
    assert len(procedures(client, world)) == 4


def test_missed_dose_default_adds_nothing(client, clinical, travel):
    world = clinical
    item = rx()
    del item["on_missed"]
    assert create(client, world, item).json()["prescriptions"][0]["on_missed"] == "NONE"
    travel("2027-01-10T07:00:00")
    assert mark(client, world, procedures(client, world)[0], "SKIPPED").status_code == 200
    assert len(procedures(client, world)) == 4


def test_append_needs_interval(client, clinical):
    world = clinical
    assert create(client, world, rx(interval_hours=None, duration_days=None)).status_code == 422
    plan = create(client, world, rx()).json()
    url = f"/api/treatment-plans/{plan['id']}/prescriptions/{plan['prescriptions'][0]['id']}"
    assert client.patch(url, json={"interval_hours": None}, headers=world.auth["vet"]).status_code == 422


def test_late_mark_never_appends_into_the_past(client, clinical, travel):
    world = clinical
    create(client, world, rx())
    last = procedures(client, world)[-1]  # 11.01 20:00Z
    travel("2027-01-12T10:00:00")  # наступна за інтервалом (12.01 08:00) уже минула
    assert mark(client, world, last, "SKIPPED").status_code == 200
    assert times(client, world)[-1] == "12 20"


def test_regenerate_keeps_appended_dose(client, clinical, travel):
    world = clinical
    plan = create(client, world, rx()).json()
    travel("2027-01-10T07:00:00")
    mark(client, world, procedures(client, world)[0], "SKIPPED")
    url = f"/api/treatment-plans/{plan['id']}/prescriptions/{plan['prescriptions'][0]['id']}"
    assert client.patch(url, json={"duration_days": 1}, headers=world.auth["vet"]).status_code == 200
    assert times(client, world) == ["10 08", "10 20", "11 08"]


def test_cancel_and_delete_plan(client, clinical, db, travel):
    world, vet = clinical, clinical.auth["vet"]
    clean = create(client, world, rx()).json()
    assert client.delete(f"/api/treatment-plans/{clean['id']}", headers=vet).status_code == 204
    plan = create(client, world, rx()).json()
    url = f"/api/treatment-plans/{plan['id']}"
    first, second = procedures(client, world)[:2]
    travel("2027-01-10T07:00:00")
    mark(client, world, first, "DONE")
    assert client.delete(url, headers=vet).status_code == 409
    assert client.patch(url, json={"status": "CANCELLED"}, headers=vet).json()["status"] == "CANCELLED"
    assert [p["status"] for p in procedures(client, world)] == ["DONE", "CANCELLED", "CANCELLED", "CANCELLED"]
    db.expire_all()
    left = select(Reminder).where(Reminder.procedure_id.is_not(None), Reminder.status == ReminderStatus.PENDING)
    assert list(db.scalars(left)) == []
    # скасований план лишається в історії без змін
    assert mark(client, world, second, "DONE").status_code == 409
    assert client.patch(url, json={"status": "ACTIVE"}, headers=vet).status_code == 409
    assert client.post(f"{url}/prescriptions", json=rx(), headers=vet).status_code == 409
    assert mark(client, world, second, "CANCELLED").status_code == 422
