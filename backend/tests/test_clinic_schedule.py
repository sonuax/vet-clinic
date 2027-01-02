"""Закриті дати, відсутність лікаря, скасування клінікою, передача прийому, коментар, вид тварини, нагадування в момент процедури."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models import Pet, Reminder, ReminderStatus, Service
from app.services import delivery, reminders, scheduling, specialization, telegram

DAY = "2027-01-11"  # понеділок
START = f"{DAY}T10:00:00Z"  # 12:00 за Києвом


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


@pytest.fixture
def travel(monkeypatch):
    return lambda moment: monkeypatch.setattr(scheduling, "now", lambda: utc(moment))


@pytest.fixture
def sent(monkeypatch, db, world):
    """Email і Telegram «налаштовано»; замість мережі — записи."""
    log = {"email": [], "telegram": []}
    monkeypatch.setattr(delivery, "email_enabled", lambda: True)
    monkeypatch.setattr(delivery, "telegram_enabled", lambda: True)
    monkeypatch.setattr(delivery, "send_email", lambda to, subject, body: log["email"].append((to, subject, body)))
    monkeypatch.setattr(
        telegram, "send_message", lambda chat, text, buttons=None: log["telegram"].append((chat, text, buttons))
    )
    world.owner.telegram_chat_id = "777"
    db.commit()
    return log


def book(client, world, starts_at=START, role="owner", **changes):
    body = {"pet_id": world.pet.id, "vet_id": world.vet.id, "service_id": world.service.id, "starts_at": starts_at}
    return client.post("/api/appointments", json=body | changes, headers=world.auth[role])


def booked(client, world, **changes):
    response = book(client, world, **changes)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def close(client, world, date=DAY, role="admin", reason="Санітарний день"):
    return client.post("/api/clinic/closures", json={"date": date, "reason": reason}, headers=world.auth[role])


def absent(client, world, role="vet", date_from=DAY, date_to=DAY, **changes):
    body = {"date_from": date_from, "date_to": date_to, "reason": "Відпустка"} | changes
    return client.post("/api/clinic/absences", json=body, headers=world.auth[role])


def patch(client, world, appointment, role, **body):
    return client.patch(f"/api/appointments/{appointment}", json=body, headers=world.auth[role])


def cancel(client, world, appointment, role="admin", reason="Лікар захворів"):
    return patch(client, world, appointment, role, status="CANCELLED_BY_CLINIC", cancel_reason=reason)


def slots(client, world, day=DAY, vet=None):
    url = f"/api/appointments/available-slots?vet_id={(vet or world.vet).id}&service_id={world.service.id}&date={day}"
    return client.get(url, headers=world.auth["owner"]).json()


def affected(client, world, role="admin"):
    response = client.get("/api/clinic/affected", headers=world.auth[role])
    assert response.status_code == 200, response.text
    return response.json()["items"]


def rows(db, **filters):
    db.expire_all()
    return list(db.scalars(select(Reminder).filter_by(**filters).order_by(Reminder.id)))


# ---- закриті дати ----


def test_closure_removes_slots_and_blocks_booking(client, world):
    assert slots(client, world)["slots"]
    created = close(client, world)
    assert created.status_code == 201, created.text
    page = slots(client, world)
    assert page["slots"] == [] and "Санітарний день" in page["note"]
    for role in ("owner", "vet", "admin"):
        response = book(client, world, role=role)
        assert response.status_code == 422 and "не працює" in response.json()["detail"]
    assert slots(client, world, "2027-01-12")["slots"]
    # перенести на закриту дату теж не можна
    other = booked(client, world, starts_at="2027-01-12T10:00:00Z")
    assert patch(client, world, other, "vet", starts_at=START).status_code == 422
    # після видалення дата знову відкрита
    url = f"/api/clinic/closures/{created.json()['id']}"
    assert client.delete(url, headers=world.auth["admin"]).status_code == 204
    assert book(client, world).status_code == 201


def test_closure_rules_and_access(client, world):
    assert close(client, world).status_code == 201
    assert close(client, world).status_code == 409
    assert close(client, world, "2026-11-30").status_code == 422  # минуле
    assert close(client, world, "2027-01-17").status_code == 422  # неділя
    assert close(client, world, "2027-01-12", reason="  ").status_code == 422
    for role in ("vet", "owner"):
        assert close(client, world, "2027-01-12", role=role).status_code == 403
    for path in ("closures", "absences", "affected"):
        assert client.get(f"/api/clinic/{path}", headers=world.auth["owner"]).status_code == 403
        assert client.get(f"/api/clinic/{path}").status_code == 401


# ---- відсутність лікаря ----


def test_absence_covers_both_ends_for_one_vet(client, world):
    assert absent(client, world, date_to="2027-01-13").status_code == 201
    for day in (DAY, "2027-01-12", "2027-01-13"):
        page = slots(client, world, day)
        # власник не бачить причини
        assert page["slots"] == [] and page["note"] == "Лікар відсутній у цей день"
    assert slots(client, world, "2027-01-14")["slots"] and slots(client, world, vet=world.other_vet)["slots"]
    assert book(client, world).status_code == 422
    assert book(client, world, vet_id=world.other_vet.id).status_code == 201


def test_absence_rules_and_access(client, world):
    created = absent(client, world)
    assert created.status_code == 201 and created.json()["vet_id"] == world.vet.id
    assert absent(client, world).status_code == 409  # перетин
    assert absent(client, world, "other_vet", vet_id=world.vet.id, date_from="2027-02-01", date_to="2027-02-02").status_code == 403
    assert absent(client, world, "admin").status_code == 422  # адмін має обрати лікаря
    assert absent(client, world, "admin", vet_id=world.owner.id).status_code == 422
    assert absent(client, world, "admin", vet_id=world.other_vet.id).status_code == 201
    assert absent(client, world, "owner").status_code == 403
    assert absent(client, world, date_from="2027-02-02", date_to="2027-02-01").status_code == 422
    assert absent(client, world, date_from="2026-11-01", date_to="2027-02-01").status_code == 422
    count = lambda role: client.get("/api/clinic/absences", headers=world.auth[role]).json()["total"]
    assert (count("vet"), count("other_vet"), count("admin")) == (1, 1, 2)
    url = f"/api/clinic/absences/{created.json()['id']}"
    assert client.delete(url, headers=world.auth["other_vet"]).status_code == 404
    assert client.delete(url, headers=world.auth["vet"]).status_code == 204
    assert book(client, world).status_code == 201


# ---- зачеплені прийоми ----


def test_affected_list_and_candidates(client, world, db):
    appointment = booked(client, world)
    booked(client, world, starts_at="2027-01-12T10:00:00Z")
    assert affected(client, world) == []
    absent(client, world)
    [item] = affected(client, world)
    assert (item["id"], item["cause"], item["cause_reason"]) == (appointment, "ABSENCE", "Відпустка")
    # екзотолог не приймає котів, хірург не робить оглядів
    assert [vet["full_name"] for vet in item["candidates"]] == ["other_vet"]
    assert [row["id"] for row in affected(client, world, "vet")] == [appointment]
    assert affected(client, world, "other_vet") == []

    # зайнятий у цей час
    book(client, world, pet_id=world.other_pet.id, vet_id=world.other_vet.id, role="admin")
    assert affected(client, world)[0]["candidates"] == []


def test_candidates_need_service_species_and_presence(client, world, db):
    booked(client, world)
    absent(client, world)
    names = lambda: [vet["full_name"] for vet in affected(client, world)[0]["candidates"]]
    assert names() == ["other_vet"]
    all_services = list(db.scalars(select(Service.id)))
    specialization.assign(db, world.other_vet, service_ids=all_services, species=["птах"])
    db.commit()
    assert names() == []
    specialization.assign(db, world.other_vet, service_ids=[i for i in all_services if i != world.service.id], species=[])
    db.commit()
    assert names() == []
    specialization.assign_all(db, world.other_vet)
    db.commit()
    assert names() == ["other_vet"]
    absent(client, world, "other_vet")
    assert names() == []


def test_closure_affects_all_vets_and_cannot_be_transferred(client, world):
    first = booked(client, world)
    second = booked(client, world, pet_id=world.other_pet.id, vet_id=world.other_vet.id, role="admin")
    close(client, world)
    items = affected(client, world)
    assert {item["id"] for item in items} == {first, second}
    assert all(item["cause"] == "CLOSURE" and item["candidates"] == [] for item in items)
    assert patch(client, world, first, "admin", vet_id=world.other_vet.id).status_code == 409  # інший прийом
    assert cancel(client, world, second).status_code == 200
    assert patch(client, world, first, "admin", vet_id=world.other_vet.id).status_code == 422  # зачинено


# ---- передача ----


def test_transfer_notifies_and_updates_reminders(client, world, db, sent):
    appointment = booked(client, world)
    absent(client, world)
    response = patch(client, world, appointment, "admin", vet_id=world.other_vet.id)
    assert response.status_code == 200 and response.json()["vet_id"] == world.other_vet.id
    assert datetime.fromisoformat(response.json()["starts_at"]) == datetime.fromisoformat(START)
    assert affected(client, world) == []
    notices = rows(db, kind="VISIT_MOVED")
    assert {r.channel.value for r in notices} == {"IN_APP", "EMAIL", "TELEGRAM"}
    assert all(r.status == ReminderStatus.SENT for r in notices)
    [(_, _, email)], [(chat, text, buttons)] = sent["email"], sent["telegram"]
    assert "Ваш прийом переведено до: other_vet (час той самий" in email and chat == "777" and buttons is None
    # майбутні нагадування тепер про нового лікаря
    pending = rows(db, appointment_id=appointment, status=ReminderStatus.PENDING)
    assert len(pending) == 6 and all("other_vet" in r.message for r in pending)


def test_failed_notice_is_retried_by_scheduler(client, world, db, sent, monkeypatch, travel):
    appointment = booked(client, world)

    def broken(*args):
        raise delivery.DeliveryError("SMTP: ConnectionRefusedError")

    monkeypatch.setattr(delivery, "send_email", broken)
    # помилка пошти не заважає скасуванню
    assert cancel(client, world, appointment).status_code == 200
    [email] = rows(db, kind="VISIT_CANCELLED", channel="EMAIL")
    assert email.status == ReminderStatus.PENDING and email.attempts == 1
    again = []
    monkeypatch.setattr(delivery, "send_email", lambda *args: again.append(args))
    travel("2026-12-01T08:10:00")
    reminders.process_due(db)
    assert len(again) == 1 and rows(db, kind="VISIT_CANCELLED", channel="EMAIL")[0].status == ReminderStatus.SENT


# ---- скасування клінікою ----


def test_cancel_by_clinic_notifies_and_frees_time(client, world, db, sent):
    appointment = booked(client, world)
    response = cancel(client, world, appointment)
    assert response.status_code == 200, response.text
    assert (response.json()["status"], response.json()["cancel_reason"]) == ("CANCELLED_BY_CLINIC", "Лікар захворів")
    assert rows(db, appointment_id=appointment, status=ReminderStatus.PENDING) == []
    [(to, subject, body)] = sent["email"]
    link = f"http://localhost:5173/owner/appointments/new?pet={world.pet.id}&service={world.service.id}"
    assert to == "owner@example.com" and "скасовано клінікою" in subject and "Лікар захворів" in body and link in body
    # локальну адресу Telegram у кнопці не приймає: посилання в тексті
    assert link in sent["telegram"][0][1] and sent["telegram"][0][2] is None
    items = client.get("/api/reminders?limit=100", headers=world.auth["owner"]).json()["items"]
    [notice] = [item for item in items if item["kind"] == "VISIT_CANCELLED" and item["channel"] == "IN_APP"]
    assert (notice["pet_id"], notice["service_id"], notice["status"]) == (world.pet.id, world.service.id, "SENT")
    # власник бачить статус і причину, час вільний, відновити не можна
    mine = client.get(f"/api/appointments/{appointment}", headers=world.auth["owner"]).json()
    assert mine["cancel_reason"] == "Лікар захворів"
    assert patch(client, world, appointment, "admin", status="SCHEDULED").status_code == 409
    assert book(client, world).status_code == 201


def test_public_site_url_becomes_telegram_button(client, world, db, sent, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "site_url", "https://vet.example.com/")
    cancel(client, world, booked(client, world))
    [(_, text, buttons)] = sent["telegram"]
    [(label, url)] = buttons
    assert label == "Обрати інший час" and url.startswith("https://vet.example.com/owner/appointments/new?pet=")
    assert "https://" not in text


def test_cancel_permissions_and_reason(client, world, travel):
    appointment = booked(client, world)
    assert patch(client, world, appointment, "vet", status="CANCELLED_BY_CLINIC").status_code == 422
    assert cancel(client, world, appointment, "vet", reason=" ").status_code == 422
    assert patch(client, world, appointment, "vet", status="CANCELLED").status_code == 422
    assert patch(client, world, appointment, "vet", cancel_reason="Причина").status_code == 422
    assert cancel(client, world, appointment, "owner").status_code == 403
    assert cancel(client, world, appointment, "other_vet").status_code == 404
    # пацієнт іншого лікаря видимий йому, але чужий прийом скасувати не можна
    booked(client, world, starts_at="2027-01-13T10:00:00Z", vet_id=world.other_vet.id)
    assert cancel(client, world, appointment, "other_vet").status_code == 403
    assert cancel(client, world, appointment, "vet").status_code == 200
    assert cancel(client, world, appointment, "vet").status_code == 409
    late = booked(client, world, starts_at="2027-01-12T10:00:00Z")
    travel("2027-01-12T10:05:00")
    assert cancel(client, world, late, "vet").status_code == 422


def test_clinic_cancellation_counts_as_cancelled(client, world):
    cancel(client, world, booked(client, world))
    url = "/api/reports/summary?date_from=2027-01-01&date_to=2027-01-31"
    totals = client.get(url, headers=world.auth["admin"]).json()["totals"]
    assert (totals["appointments"], totals["cancelled"]) == (0, 1)
    # через скасований прийом тварина не стає пацієнтом
    assert client.get(f"/api/pets/{world.pet.id}", headers=world.auth["vet"]).status_code == 404


# ---- коментар ----


def test_comment_is_optional_and_visible_to_vet(client, world, db):
    plain = booked(client, world)
    assert client.get(f"/api/appointments/{plain}", headers=world.auth["vet"]).json()["reason"] is None
    noted = booked(client, world, starts_at="2027-01-12T10:00:00Z", reason="Боїться інших собак")
    assert client.get(f"/api/appointments/{noted}", headers=world.auth["vet"]).json()["reason"] == "Боїться інших собак"
    assert book(client, world, starts_at="2027-01-13T10:00:00Z", reason="а" * 501).status_code == 422
    sick = db.scalar(select(Service).where(Service.requires_reason))
    assert book(client, world, starts_at="2027-01-13T10:00:00Z", service_id=sick.id).status_code == 422


# ---- вид тварини ----


def test_species_group_and_clarification(client, world):
    def create(**fields):
        return client.post("/api/pets", json={"name": "Нова"} | fields, headers=world.auth["owner"])

    assert create(species="Кіт").status_code == 422 and create(species_group="слон").status_code == 422
    hamster = create(species_group="гризун", species="хом'як").json()
    assert (hamster["species_group"], hamster["species"]) == ("гризун", "хом'як")
    assert create(species_group="собака").json()["species"] == "Собака"
    url = f"/api/pets/{hamster['id']}"
    changed = client.patch(url, json={"species_group": "інше"}, headers=world.auth["owner"]).json()
    assert (changed["species_group"], changed["species"]) == ("інше", "Інше")


def test_vet_matching_uses_only_group(client, world, db):
    # текст каже «кіт», але група — птах: вирішує група
    pet = Pet(owner_id=world.owner.id, name="Плутанина", species_group="птах", species="Кіт")
    db.add(pet)
    db.commit()
    url = f"/api/users/vets?service_id={world.service.id}&pet_id={pet.id}"
    found = {vet["full_name"] for vet in client.get(url, headers=world.auth["owner"]).json()["items"]}
    assert "Наталія Гончар" in found


# ---- графік і нагадування в момент процедури ----


def plan(client, world, **changes):
    item = {"kind": "MEDICATION", "name": "Паста", "first_dose_at": "2027-01-10T08:00:00Z"} | changes
    body = {"medical_record_id": world.record.id, "title": "Курс", "start_date": "2027-01-10", "prescriptions": [item]}
    response = client.post("/api/treatment-plans", json=body, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    return response.json()


def procedures(client, world, role="owner"):
    return client.get("/api/treatment-procedures?limit=100", headers=world.auth[role]).json()["items"]


def test_weekly_interval_for_four_weeks_gives_four_procedures(client, clinical):
    plan(client, clinical, interval_hours=7 * 24, duration_days=4 * 7)
    assert [item["scheduled_at"][:10] for item in procedures(client, clinical)] == [
        "2027-01-10", "2027-01-17", "2027-01-24", "2027-01-31",
    ]


def test_due_reminder_only_at_home_without_email(client, clinical, db, sent):
    plan(client, clinical)
    due = rows(db, kind="PROCEDURE_DUE")
    assert {r.channel.value for r in due} == {"IN_APP", "TELEGRAM"}
    assert all(r.remind_at == r.event_at == utc("2027-01-10T08:00:00") for r in due)
    assert {r.channel.value for r in rows(db, kind="PROCEDURE")} == {"IN_APP", "EMAIL", "TELEGRAM"}
    plan(client, clinical, kind="PROCEDURE", name="Капельниця", place="CLINIC")  # «у стаціонарі» обирають явно
    assert len(rows(db, kind="PROCEDURE_DUE")) == 2


def test_due_reminder_survives_sync_and_expires_at_day_end(client, clinical, db, sent, travel):
    plan(client, clinical)
    travel("2027-01-10T08:00:30")
    # між настанням часу й хвилинним тактом інша дія не скасовує нагадування
    reminders.sync_owner(db, clinical.owner)
    assert len(rows(db, kind="PROCEDURE_DUE", status=ReminderStatus.PENDING)) == 2
    travel("2027-01-10T22:30:00")  # уже наступна доба за Києвом
    reminders.process_due(db)
    assert {r.status for r in rows(db, kind="PROCEDURE_DUE")} == {ReminderStatus.CANCELLED}
    assert sent["telegram"] == []


def test_marking_or_moving_to_clinic_cancels_due_reminder(client, clinical, db, travel):
    created = plan(client, clinical, interval_hours=12, duration_days=1)
    travel("2027-01-10T06:00:00")
    first = procedures(client, clinical)[0]["id"]
    client.patch(f"/api/treatment-procedures/{first}", json={"status": "DONE"}, headers=clinical.auth["owner"])
    [left] = rows(db, kind="PROCEDURE_DUE", status=ReminderStatus.PENDING)
    assert left.procedure_id != first
    url = f"/api/treatment-plans/{created['id']}/prescriptions/{created['prescriptions'][0]['id']}"
    moved = client.patch(url, json={"place": "CLINIC"}, headers=clinical.auth["vet"])
    assert moved.status_code == 200, moved.text
    assert rows(db, kind="PROCEDURE_DUE", status=ReminderStatus.PENDING) == []


def test_unmarked_clinic_procedure_needs_attention_after_a_day(client, clinical, travel):
    # «Потребують дій» — лише процедури «у стаціонарі»; домашні відмічає власник (тест нижче)
    plan(client, clinical, kind="PROCEDURE", name="Інгаляція", interval_hours=48, duration_days=6, place="CLINIC")  # план лишається активним
    total = lambda: client.get("/api/patients/attention", headers=clinical.auth["vet"]).json()["missed_procedures"]
    items = lambda: client.get("/api/patients/attention/items", headers=clinical.auth["vet"]).json()["missed"]
    travel("2027-01-11T07:59:00")  # ще не минула доба
    assert total() == 0 and items() == []
    travel("2027-01-11T08:01:00")
    assert total() == 1
    [item] = items()
    assert (item["count"], item["unmarked"]) == (1, 1)
    # пропущене лікарем — теж пропуск, але вже з відміткою
    procedure = procedures(client, clinical, "vet")[0]["id"]
    client.patch(f"/api/treatment-procedures/{procedure}", json={"status": "SKIPPED"}, headers=clinical.auth["vet"])
    [item] = items()
    assert (item["count"], item["unmarked"]) == (1, 0)


def test_home_procedures_are_not_in_attention(client, clinical, travel):
    plan(client, clinical, interval_hours=24, duration_days=3)
    total = lambda: client.get("/api/patients/attention", headers=clinical.auth["vet"]).json()["missed_procedures"]
    items = lambda: client.get("/api/patients/attention/items", headers=clinical.auth["vet"]).json()["missed"]
    travel("2027-01-11T22:01:00")  # дві домашні дози вже не відмічені вчасно
    assert total() == 0 and items() == []
    procedure = procedures(client, clinical)[0]["id"]
    client.patch(f"/api/treatment-procedures/{procedure}", json={"status": "SKIPPED"}, headers=clinical.auth["owner"])
    assert total() == 0 and items() == []
