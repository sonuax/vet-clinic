"""Завершення курсу (автоматичне й дострокове), відмітки наперед, назви послуг."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models import Reminder, ReminderStatus, Service, Sex
from app.services import delivery, scheduling, telegram
from app.services.names import genitive

pytestmark = pytest.mark.usefixtures("clinical")


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


@pytest.fixture
def travel(monkeypatch):
    return lambda moment: monkeypatch.setattr(scheduling, "now", lambda: utc(moment))


@pytest.fixture
def sent(monkeypatch, db, world):
    """Email і Telegram «налаштовано», листи й повідомлення записуються замість надсилання."""
    log = []
    monkeypatch.setattr(delivery, "email_enabled", lambda: True)
    monkeypatch.setattr(delivery, "telegram_enabled", lambda: True)
    monkeypatch.setattr(telegram, "enabled", lambda: True)
    monkeypatch.setattr(delivery, "send_email", lambda *args, **kw: log.append(("EMAIL", args, kw)))
    monkeypatch.setattr(delivery, "send_telegram", lambda *args, **kw: log.append(("TELEGRAM", args, kw)))
    world.owner.telegram_chat_id = "777"
    db.commit()
    return log


def create(client, world, **changes):
    """Дві домашні процедури: 10.01 і 11.01 о 10:00 за Києвом."""
    item = {
        "kind": "MEDICATION", "name": "Паста", "interval_hours": 24, "duration_days": 2,
        "first_dose_at": "2027-01-10T08:00:00Z",
    } | changes
    body = {"medical_record_id": world.record.id, "title": "Курс", "start_date": "2027-01-10", "prescriptions": [item]}
    response = client.post("/api/treatment-plans", json=body, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    return response.json()


def procedures(client, world, query=""):
    url = f"/api/treatment-procedures?limit=100{query}"
    items = client.get(url, headers=world.auth["owner"]).json()["items"]
    return sorted(items, key=lambda item: item["scheduled_at"])


def mark(client, world, item, status="DONE", role="owner"):
    return client.patch(f"/api/treatment-procedures/{item['id']}", json={"status": status}, headers=world.auth[role])


def plan_of(client, world, plan):
    return client.get(f"/api/treatment-plans/{plan['id']}", headers=world.auth["vet"]).json()


def change(client, world, plan, role="vet", **fields):
    return client.patch(f"/api/treatment-plans/{plan['id']}", json=fields, headers=world.auth[role])


def notices(db):
    db.expire_all()
    return list(db.scalars(select(Reminder).where(Reminder.kind == "PLAN_COMPLETED").order_by(Reminder.id)))


def completion_sent(sent):
    """Надіслані звістки про завершення курсу (без звісток стаціонару для планів «у стаціонарі»)."""
    return [item for item in sent if "завершено" in item[1][1]]


def missed(client, world):
    return client.get("/api/patients/attention", headers=world.auth["vet"]).json()["missed_procedures"]


# ---- автоматичне завершення ----


def test_plan_completes_when_nothing_is_left_and_reopens(client, world, db, travel, sent):
    # у клініці: пропуск такої процедури лікар бачить у «Потребують дій» (домашні туди не потрапляють)
    plan = create(client, world, place="CLINIC")
    first, last = procedures(client, world)
    travel("2027-01-11T09:00:00")
    assert mark(client, world, first, "SKIPPED", role="vet").status_code == 200
    assert plan_of(client, world, plan)["status"] == "ACTIVE"
    assert missed(client, world) == 1
    assert notices(db) == []
    assert mark(client, world, last, role="vet").status_code == 200
    # пропущена з «не переносити» теж закрита; із дзвіночка лікаря вона зникла
    assert plan_of(client, world, plan)["status"] == "COMPLETED"
    assert plan_of(client, world, plan)["close_reason"] is None
    assert missed(client, world) == 0
    found = notices(db)
    assert {(r.channel.value, r.status.value) for r in found} == {
        (channel, "SENT") for channel in ("IN_APP", "EMAIL", "TELEGRAM")
    }
    assert found[0].message.startswith(f"Курс лікування {genitive(world.pet.name, world.pet.sex)} завершено")
    assert len(completion_sent(sent)) == 2
    # скасована відмітка повертає план, повторна не надсилає звістку вдруге
    assert mark(client, world, last, "PLANNED", role="vet").status_code == 200
    assert plan_of(client, world, plan)["status"] == "ACTIVE"
    assert mark(client, world, last, role="vet").status_code == 200
    assert plan_of(client, world, plan)["status"] == "COMPLETED"
    assert len(notices(db)) == 3 and len(completion_sent(sent)) == 2


def test_missed_dose_with_append_keeps_plan_open(client, world, travel):
    plan = create(client, world, on_missed="APPEND")
    first, last = procedures(client, world)
    travel("2027-01-11T09:00:00")
    mark(client, world, first)
    mark(client, world, last)
    assert plan_of(client, world, plan)["status"] == "COMPLETED"
    # виправлення «виконано» → «пропущено» додає процедуру в кінець, тож курс триває
    mark(client, world, last, "SKIPPED")
    assert plan_of(client, world, plan)["status"] == "ACTIVE"
    assert len(procedures(client, world)) == 3


def test_completed_plan_reopens_after_mark_change_and_notifies_once(client, world, db, travel, sent):
    """Щойно завершений курс: зміна відмітки в межах правила відкриває його знову; звістка одна."""
    plan = create(client, world, on_missed="APPEND")
    first, last = procedures(client, world)
    travel("2027-01-11T09:00:00")
    mark(client, world, first)
    mark(client, world, last)
    assert plan_of(client, world, plan)["status"] == "COMPLETED"
    assert len(notices(db)) == 3 and len(sent) == 2
    # наступного дня ввечері (понад добу після звістки): «виконано» → «пропущено» з «додати в кінець»
    travel("2027-01-12T21:30:00")
    assert mark(client, world, last, "SKIPPED").status_code == 200
    assert plan_of(client, world, plan)["status"] == "ACTIVE"
    extra = [p for p in procedures(client, world) if p["status"] == "PLANNED"]
    assert len(extra) == 1 and extra[0]["replaces_id"] == last["id"]
    travel(extra[0]["scheduled_at"].replace("Z", "")[:19])
    assert mark(client, world, extra[0]).status_code == 200
    assert plan_of(client, world, plan)["status"] == "COMPLETED"
    # знову відкрився й завершився — звістка «Курс лікування завершено» не повторюється
    assert len(notices(db)) == 3 and len(sent) == 2
    # скасована відмітка (PLANNED) так само повертає курс і не дає нової звістки
    assert mark(client, world, extra[0], "PLANNED").status_code == 200
    assert plan_of(client, world, plan)["status"] == "ACTIVE"
    assert mark(client, world, extra[0]).status_code == 200
    assert plan_of(client, world, plan)["status"] == "COMPLETED"
    assert len(notices(db)) == 3 and len(sent) == 2


def test_completed_plan_mark_change_window_still_applies(client, world, travel):
    plan = create(client, world)
    first, last = procedures(client, world)
    travel("2027-01-11T09:00:00")
    mark(client, world, first)
    mark(client, world, last)
    # 23:59 12.01 за Києвом — ще можна; 13.01 після півночі — ні, і курс лишається завершеним
    travel("2027-01-13T00:00:00")
    response = mark(client, world, last, "SKIPPED")
    assert response.status_code == 422 and "вже не можна змінити" in response.text
    assert plan_of(client, world, plan)["status"] == "COMPLETED"


def test_early_finished_plan_never_reopens(client, world, db, travel, sent):
    plan = create(client, world, on_missed="APPEND")
    first, last = procedures(client, world)
    travel("2027-01-10T09:00:00")
    mark(client, world, first)
    assert change(client, world, plan, status="COMPLETED", close_reason="Одужав").status_code == 200
    # жодна зміна відміток у межах звичного правила не відкриває його знову
    for item, status in ((first, "SKIPPED"), (first, "PLANNED"), (last, "DONE"), (last, "SKIPPED")):
        assert mark(client, world, item, status).status_code == 409
    view = plan_of(client, world, plan)
    assert (view["status"], view["close_reason"]) == ("COMPLETED", "Одужав")
    assert [p["status"] for p in procedures(client, world)] == ["DONE", "CANCELLED"]
    assert len(notices(db)) == 3


def test_new_prescription_reopens_completed_plan(client, world, travel):
    plan = create(client, world, interval_hours=None, duration_days=None)
    travel("2027-01-10T09:00:00")
    mark(client, world, procedures(client, world)[0])
    assert plan_of(client, world, plan)["status"] == "COMPLETED"
    url = f"/api/treatment-plans/{plan['id']}/prescriptions"
    item = {"kind": "MEDICATION", "name": "Краплі", "first_dose_at": "2027-01-12T08:00:00Z"}
    added = client.post(url, json=item, headers=world.auth["vet"])
    assert added.status_code == 201, added.text
    assert plan_of(client, world, plan)["status"] == "ACTIVE"
    assert client.delete(f"{url}/{added.json()['id']}", headers=world.auth["vet"]).status_code == 204
    assert plan_of(client, world, plan)["status"] == "COMPLETED"


def test_plan_status_filter_accepts_several(client, world, travel):
    create(client, world, interval_hours=None, duration_days=None)
    travel("2027-01-10T09:00:00")
    mark(client, world, procedures(client, world)[0])
    assert procedures(client, world, "&plan_status=ACTIVE") == []
    assert len(procedures(client, world, "&plan_status=ACTIVE&plan_status=COMPLETED")) == 1


def test_telegram_button_completes_plan(client, world, db, travel, sent):
    plan = create(client, world, interval_hours=None, duration_days=None)
    procedure = procedures(client, world)[0]
    press = {"id": "1", "data": f"p:{procedure['id']}:d", "message": {"message_id": 1, "chat": {"id": 777}}}
    # наперед, до дня процедури, кнопка нічого не змінює
    travel("2027-01-09T21:59:00")
    assert "наперед" in telegram.handle_callback(db, press)
    travel("2027-01-09T22:00:00")  # 00:00 10.01 за Києвом
    assert telegram.handle_callback(db, press).startswith("Записано")
    assert plan_of(client, world, plan)["status"] == "COMPLETED"
    assert {r.status for r in notices(db)} == {ReminderStatus.SENT}


def test_vet_sees_notice_of_patient_and_pet_filter_works(client, world, travel):
    create(client, world, interval_hours=None, duration_days=None)
    travel("2027-01-10T09:00:00")
    mark(client, world, procedures(client, world)[0])
    for role, expected in (("owner", 1), ("vet", 1), ("other_owner", 0), ("other_vet", 0)):
        items = client.get(f"/api/reminders?limit=100&pet_id={world.pet.id}", headers=world.auth[role])
        found = [r for r in items.json().get("items", []) if r["kind"] == "PLAN_COMPLETED"]
        assert len(found) == expected, role


# ---- відмітки наперед ----


@pytest.mark.parametrize("place,role", [("HOME", "owner"), ("CLINIC", "vet")])
def test_future_procedure_cannot_be_marked(client, world, travel, place, role):
    create(client, world, place=place)
    today, tomorrow = procedures(client, world)
    travel("2027-01-10T06:00:00")  # раніше за час процедури, але того самого дня
    assert mark(client, world, today, role=role).status_code == 200
    for status in ("DONE", "SKIPPED"):
        response = mark(client, world, tomorrow, status, role)
        assert response.status_code == 422
        assert response.json()["detail"] == "Процедуру заплановано на 11.01: наперед відмічати не можна"


# ---- дострокове завершення ----


def test_early_finish_cancels_the_rest_and_tells_owner(client, world, db, travel, sent):
    plan = create(client, world)
    first, last = procedures(client, world)
    travel("2027-01-10T09:00:00")
    mark(client, world, first)
    assert change(client, world, plan, status="COMPLETED").status_code == 422  # причина обов'язкова
    assert change(client, world, plan, status="COMPLETED", close_reason="  ").status_code == 422
    assert change(client, world, plan, close_reason="Одужав").status_code == 422
    assert change(client, world, plan, status="CANCELLED", close_reason="Одужав").status_code == 422
    assert change(client, world, plan, "owner", status="COMPLETED", close_reason="Одужав").status_code == 403
    assert change(client, world, plan, "admin", status="COMPLETED", close_reason="Одужав").status_code == 403
    assert change(client, world, plan, "other_vet", status="COMPLETED", close_reason="Одужав").status_code == 404

    response = change(client, world, plan, status="COMPLETED", close_reason="Одужав")
    assert response.status_code == 200, response.text
    assert (response.json()["status"], response.json()["close_reason"]) == ("COMPLETED", "Одужав")
    assert [p["status"] for p in procedures(client, world)] == ["DONE", "CANCELLED"]
    db.expire_all()
    waiting = select(Reminder).where(Reminder.procedure_id.is_not(None), Reminder.status == ReminderStatus.PENDING)
    assert list(db.scalars(waiting)) == []
    assert all("достроково, причина: Одужав" in r.message for r in notices(db)) and len(notices(db)) == 3
    # закритий план більше не змінюється
    assert mark(client, world, first, "PLANNED").status_code == 409
    assert mark(client, world, last).status_code == 409
    for status in ("ACTIVE", "CANCELLED"):
        assert change(client, world, plan, status=status).status_code == 409
    item = {"kind": "MEDICATION", "name": "Краплі", "first_dose_at": "2027-01-12T08:00:00Z"}
    url = f"/api/treatment-plans/{plan['id']}/prescriptions"
    assert client.post(url, json=item, headers=world.auth["vet"]).status_code == 409


# ---- відмінювання кличок ----


@pytest.mark.parametrize(
    "name,sex,expected",
    [
        ("Барсик", Sex.MALE, "Барсика"), ("Луна", Sex.FEMALE, "Луни"), ("Маша", Sex.FEMALE, "Маші"),
        ("Соня", Sex.FEMALE, "Соні"), ("Мія", Sex.FEMALE, "Мії"), ("Сірко", Sex.MALE, "Сірка"),
        ("Сніжок", Sex.MALE, "Сніжка"), ("Кай", Sex.MALE, "Кая"), ("Джеррі", Sex.MALE, "Джеррі"),
        ("Ніколь", Sex.FEMALE, "Ніколь"), ("Рок", Sex.MALE, "Рока"), ("Rex", Sex.MALE, None),
        ("Пан Кіт", Sex.MALE, None),
    ],
)
def test_genitive(name, sex, expected):
    assert genitive(name, sex) == expected


# ---- назви послуг ----


def test_service_name_is_unique_ignoring_case_and_spaces(client, world, db):
    admin = world.auth["admin"]
    new = {"name": "  Грумінг   їжака ", "price": "300", "duration_minutes": 30}
    created = client.post("/api/services", json=new, headers=admin)
    assert created.status_code == 201 and created.json()["name"] == "Грумінг їжака"
    for name in ("грумінг їжака", "ГРУМІНГ  ЇЖАКА"):
        assert client.post("/api/services", json=new | {"name": name}, headers=admin).status_code == 409
    other = client.post("/api/services", json=new | {"name": "Стрижка"}, headers=admin).json()["id"]
    assert client.patch(f"/api/services/{other}", json={"name": "грумінг Їжака"}, headers=admin).status_code == 409
    # свою назву можна змінити лише регістром
    own = f"/api/services/{created.json()['id']}"
    assert client.patch(own, json={"name": "ГРУМІНГ їжака"}, headers=admin).status_code == 200


def test_database_rejects_same_service_name(db):
    from sqlalchemy.exc import IntegrityError

    name = db.scalar(select(Service.name).limit(1))
    db.add(Service(name=f" {name.upper()}", price=1, duration_minutes=10))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
