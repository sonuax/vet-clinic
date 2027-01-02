"""Типи форми «Завершити прийом», наступне щеплення, статус пацієнта й лічильники лікаря."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.db.seed import DEMO_SERVICES
from app.models import MedicalRecord, Pet, Reminder, ReminderStatus, Service
from app.services import patients, scheduling

# тест-«зараз» (conftest) — 01.12.2026; прийоми січня 2027 завжди в майбутньому
SLOT = "2027-01-11T10:00:00Z"
AFTER = datetime(2027, 1, 11, 10, 40, tzinfo=timezone.utc)  # прийом уже почався й закінчився


def service(db, name):
    return db.scalar(select(Service).where(Service.name == name))


def book(client, world, svc, starts_at=SLOT, vet="vet", **extra):
    body = {
        "pet_id": world.pet.id,
        "vet_id": getattr(world, vet).id,
        "service_id": svc.id,
        "starts_at": starts_at,
    } | extra
    response = client.post("/api/appointments", json=body, headers=world.auth["owner"])
    assert response.status_code == 201, response.text
    return response.json()["id"]


def finish(client, world, appointment_id, role="vet", **fields):
    body = {"appointment_id": appointment_id} | fields
    return client.post("/api/medical-records", json=body, headers=world.auth[role])


@pytest.fixture
def clock(monkeypatch):
    """Переносить «зараз» за кінець прийому; викликати після запису на прийом (у минуле записати не можна)."""

    def start(moment=AFTER):
        monkeypatch.setattr(scheduling, "now", lambda: moment)

    return start


# ---- тип послуги ----


def test_seeded_services_have_record_types(db):
    for name, _, _, _, record_type in DEMO_SERVICES:
        assert service(db, name).record_type == record_type
    assert service(db, "Вакцинація").record_type.value == "VACCINATION"
    assert service(db, "Прийом при захворюванні").record_type.value == "EXAM"
    assert service(db, "Аналізи").record_type.value == "PROCEDURE"


def test_admin_chooses_record_type(client, world):
    admin = world.auth["admin"]
    data = {"name": "Мікрочипування", "price": "300", "duration_minutes": 15, "record_type": "PROCEDURE"}
    created = client.post("/api/services", json=data, headers=admin)
    assert created.status_code == 201 and created.json()["record_type"] == "PROCEDURE"
    default = client.post("/api/services", json=data | {"name": "Консультація"} | {"record_type": "EXAM"}, headers=admin)
    assert default.json()["record_type"] == "EXAM"
    url = f"/api/services/{created.json()['id']}"
    assert client.patch(url, json={"record_type": "VACCINATION"}, headers=admin).json()["record_type"] == "VACCINATION"
    assert client.patch(url, json={"record_type": "OTHER"}, headers=admin).status_code == 422
    assert client.patch(url, json={"record_type": None}, headers=admin).status_code == 422
    assert client.patch(url, json={"record_type": "EXAM"}, headers=world.auth["vet"]).status_code == 403


# ---- обов'язкові поля кожної форми ----


def test_exam_preventive_has_no_required_fields(client, world, db, clock):
    appointment = book(client, world, world.service)  # Профілактичний огляд
    clock()
    response = finish(client, world, appointment)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["record_type"] == "EXAM" and body["diagnosis"] is None and body["needs_treatment_plan"] is False


def test_exam_illness_requires_diagnosis(client, world, db, clock):
    illness = service(db, "Прийом при захворюванні")
    appointment = book(client, world, illness, reason="Кашляє")
    clock()
    assert finish(client, world, appointment).status_code == 422
    assert finish(client, world, appointment, diagnosis="  ").status_code == 422
    ok = finish(client, world, appointment, diagnosis="Бронхіт", complaints="Кашель", needs_treatment_plan=True)
    assert ok.status_code == 201 and ok.json()["needs_treatment_plan"] is True


def test_vaccination_form(client, world, db, clock):
    appointment = book(client, world, service(db, "Вакцинація"))
    clock()
    assert finish(client, world, appointment).status_code == 422  # вакцина обов'язкова
    assert finish(client, world, appointment, vaccine_name="Нобівак", complaints="x").status_code == 422
    assert finish(client, world, appointment, vaccine_name="Нобівак", needs_treatment_plan=True).status_code == 422
    assert finish(client, world, appointment, vaccine_name="Нобівак", diagnosis="x").status_code == 422
    # наступне щеплення не раніше дня прийому
    assert finish(client, world, appointment, vaccine_name="Нобівак", next_vaccination_date="2027-01-11").status_code == 422
    ok = finish(
        client, world, appointment,
        vaccine_name="Нобівак", vaccine_batch="A123", notes="Реакції немає", weight_kg=5.5,
        next_vaccination_date="2028-01-11",
    )
    assert ok.status_code == 201, ok.text
    body = ok.json()
    assert (body["record_type"], body["vaccine_name"], body["vaccine_batch"]) == ("VACCINATION", "Нобівак", "A123")
    assert body["next_vaccination_date"] == "2028-01-11" and body["weight_kg"] == "5.50"


def test_procedure_form(client, world, db, clock):
    appointment = book(client, world, service(db, "Аналізи"))
    clock()
    assert finish(client, world, appointment).status_code == 422  # результат обов'язковий
    assert finish(client, world, appointment, diagnosis="Норма", vaccine_name="Нобівак").status_code == 422
    assert finish(client, world, appointment, diagnosis="Норма", examination="x").status_code == 422
    ok = finish(client, world, appointment, diagnosis="Показники в нормі", recommendations="Повторити через рік", needs_treatment_plan=False)
    assert ok.status_code == 201 and ok.json()["record_type"] == "PROCEDURE"


def test_update_keeps_type_rules(client, world, db, clock):
    illness = service(db, "Прийом при захворюванні")
    appointment = book(client, world, illness, reason="Кашляє")
    clock()
    record = finish(client, world, appointment, diagnosis="Бронхіт").json()
    url = f"/api/medical-records/{record['id']}"
    vet = world.auth["vet"]
    assert client.patch(url, json={"diagnosis": None}, headers=vet).status_code == 422
    assert client.patch(url, json={"vaccine_name": "Нобівак"}, headers=vet).status_code == 422
    assert client.patch(url, json={"needs_treatment_plan": True}, headers=vet).json()["needs_treatment_plan"] is True


# ---- нагадування про наступне щеплення ----


def next_reminders(db, record_id):
    return list(db.scalars(select(Reminder).where(Reminder.medical_record_id == record_id).order_by(Reminder.id)))


def test_next_vaccination_creates_reminder_three_days_before(client, world, db, clock):
    appointment = book(client, world, service(db, "Вакцинація"))
    clock()
    record = finish(
        client, world, appointment, vaccine_name="Нобівак", next_vaccination_date="2028-01-11"
    ).json()
    rows = next_reminders(db, record["id"])
    assert [(r.kind.value, r.channel.value, r.status) for r in rows] == [
        ("NEXT_VACCINATION", "IN_APP", ReminderStatus.PENDING)
    ]
    reminder = rows[0]
    assert reminder.user_id == world.owner.id
    # дата без часу: початок робочого дня клініки (09:00 Київ = 07:00 UTC взимку), за 3 дні
    assert reminder.event_at == datetime(2028, 1, 11, 7, 0, tzinfo=timezone.utc)
    assert reminder.remind_at == datetime(2028, 1, 8, 7, 0, tzinfo=timezone.utc)
    assert "Нобівак" in reminder.message and "11.01" in reminder.message
    # бачить власник у списку, з посиланням на запис
    items = client.get("/api/reminders?limit=100", headers=world.auth["owner"]).json()["items"]
    mine = [i for i in items if i["kind"] == "NEXT_VACCINATION"]
    assert len(mine) == 1 and mine[0]["medical_record_id"] == record["id"] and mine[0]["pet_id"] == world.pet.id
    # зміна дати переносить нагадування, очищення дати скасовує
    url = f"/api/medical-records/{record['id']}"
    vet = world.auth["vet"]
    client.patch(url, json={"next_vaccination_date": "2028-02-01"}, headers=vet)
    db.expire_all()
    assert next_reminders(db, record["id"])[0].remind_at == datetime(2028, 1, 29, 7, 0, tzinfo=timezone.utc)
    client.patch(url, json={"next_vaccination_date": None}, headers=vet)
    db.expire_all()
    assert [r.status for r in next_reminders(db, record["id"])] == [ReminderStatus.CANCELLED]


def test_no_reminder_without_date_or_when_too_late(client, world, db, clock):
    first = book(client, world, service(db, "Вакцинація"))
    second = book(client, world, service(db, "Вакцинація"), starts_at="2027-01-12T10:00:00Z")
    clock(datetime(2027, 1, 12, 11, 0, tzinfo=timezone.utc))
    plain = finish(client, world, first, vaccine_name="Нобівак").json()
    assert next_reminders(db, plain["id"]) == []
    # до щеплення менше 3 днів: час нагадування вже минув, нагадування не створюється
    soon = finish(client, world, second, vaccine_name="Нобівак", next_vaccination_date="2027-01-14")
    assert soon.status_code == 201, soon.text
    assert next_reminders(db, soon.json()["id"]) == []


def test_reminders_can_be_filtered_by_appointment(client, world, db):
    appointment = book(client, world, world.service)
    other = book(client, world, world.service, starts_at="2027-01-12T10:00:00Z")
    for item, expected in ((appointment, 2), (other, 2)):
        found = client.get(f"/api/reminders?appointment_id={item}", headers=world.auth["vet"]).json()
        assert found["total"] == expected and {r["appointment_id"] for r in found["items"]} == {item}
    assert client.get(f"/api/reminders?appointment_id={appointment}", headers=world.auth["other_vet"]).json()["total"] == 0


# ---- статус пацієнта й лічильники ----


def status_of(client, world, role="vet", **params):
    response = client.get("/api/patients", params=params, headers=world.auth[role])
    assert response.status_code == 200, response.text
    return {item["pet"]["name"]: item["status"] for item in response.json()["items"]}


def attention(client, world, role="vet"):
    return client.get("/api/patients/attention", headers=world.auth[role]).json()


def test_status_awaiting_then_attention_then_done(client, world, db, monkeypatch):
    appointment = book(client, world, world.service)
    # майбутній прийом: очікує
    assert status_of(client, world)["Барсик"] == "AWAITING"
    # час минув, прийом не закрито: потребує дій; автоматично статус прийому не змінюється
    monkeypatch.setattr(scheduling, "now", lambda: AFTER)
    assert status_of(client, world)["Барсик"] == "ATTENTION"
    saved = client.get(f"/api/appointments/{appointment}", headers=world.auth["vet"]).json()
    assert saved["status"] == "SCHEDULED"
    # закрито: завершено
    assert finish(client, world, appointment).status_code == 201
    assert status_of(client, world)["Барсик"] == "DONE"


def test_status_needs_plan_then_treatment(client, world, db, clock):
    illness = service(db, "Прийом при захворюванні")
    appointment = book(client, world, illness, reason="Кашляє")
    clock()
    record = finish(client, world, appointment, diagnosis="Бронхіт", needs_treatment_plan=True).json()
    assert status_of(client, world)["Барсик"] == "ATTENTION"
    assert attention(client, world)["patients_need_plan"] == 1
    plan = {
        "medical_record_id": record["id"],
        "title": "Курс",
        "start_date": "2027-01-11",
        "prescriptions": [
            {"kind": "MEDICATION", "name": "Амоксицилін", "interval_hours": 12, "duration_days": 5, "first_dose_at": "2027-01-12T08:00:00Z"}
        ],
    }
    assert client.post("/api/treatment-plans", json=plan, headers=world.auth["vet"]).status_code == 201
    assert status_of(client, world)["Барсик"] == "TREATMENT"
    assert attention(client, world)["patients_need_plan"] == 0


def test_status_priority_and_ordering(client, world, db, monkeypatch):
    """Потребує дій > очікує прийому > на лікуванні > завершено; сортування за терміновістю."""
    pets = {p["name"]: p["id"] for p in client.get("/api/pets", headers=world.auth["admin"]).json()["items"]}

    def visit(name, starts_at, owner="owner"):
        body = {"pet_id": pets[name], "vet_id": world.vet.id, "service_id": world.service.id, "starts_at": starts_at}
        response = client.post("/api/appointments", json=body, headers=world.auth[owner])
        assert response.status_code == 201, response.text
        return response.json()["id"]

    done = visit("Кеша", "2027-01-11T08:00:00Z")  # завершиться
    treated = visit("Луна", "2027-01-11T08:45:00Z")  # завершиться й отримає план
    stale = visit("Барсик", "2027-01-11T09:30:00Z")  # час мине, прийом лишиться відкритим
    visit("Чужий", "2027-01-12T10:00:00Z", owner="admin")  # майбутній
    monkeypatch.setattr(scheduling, "now", lambda: datetime(2027, 1, 11, 10, 40, tzinfo=timezone.utc))
    assert finish(client, world, done).status_code == 201
    record = finish(client, world, treated, needs_treatment_plan=True).json()
    assert status_of(client, world)["Луна"] == "ATTENTION"  # план ще не призначено
    plan = {
        "medical_record_id": record["id"],
        "title": "Курс",
        "start_date": "2027-01-11",
        "prescriptions": [{"kind": "PROCEDURE", "name": "Крапельниця", "first_dose_at": "2027-01-13T09:00:00Z"}],
    }
    assert client.post("/api/treatment-plans", json=plan, headers=world.auth["vet"]).status_code == 201
    statuses = [(i["pet"]["name"], i["status"]) for i in client.get("/api/patients", headers=world.auth["vet"]).json()["items"]]
    assert statuses == [("Барсик", "ATTENTION"), ("Чужий", "AWAITING"), ("Луна", "TREATMENT"), ("Кеша", "DONE")]
    assert stale  # прийом Барсика не закривали


def test_status_filter(client, world, db, clock):
    book(client, world, world.service, starts_at="2027-02-01T10:00:00Z")
    assert status_of(client, world, status="AWAITING") == {"Барсик": "AWAITING"}
    assert status_of(client, world, status="DONE") == {}
    assert client.get("/api/patients?status=BAD", headers=world.auth["vet"]).status_code == 422


def test_attention_counters(client, world, db, monkeypatch):
    appointment = book(client, world, world.service)
    book(client, world, world.service, starts_at="2027-01-12T10:00:00Z")
    assert attention(client, world) == {"unclosed_appointments": 0, "patients_need_plan": 0, "missed_procedures": 0, "cancelled_visits": 0, "overdue_stays": 0, "total": 0}
    monkeypatch.setattr(scheduling, "now", lambda: AFTER)
    assert attention(client, world)["unclosed_appointments"] == 1
    assert attention(client, world, "other_vet")["total"] == 0  # чужі прийоми не рахуються
    for role in ("owner", "admin"):
        assert client.get("/api/patients/attention", headers=world.auth[role]).status_code == 403
    assert finish(client, world, appointment).status_code == 201
    assert attention(client, world)["unclosed_appointments"] == 0


def test_missed_procedures_counted(client, world, db, monkeypatch):
    appointment = book(client, world, world.service)
    monkeypatch.setattr(scheduling, "now", lambda: AFTER)
    record = finish(client, world, appointment).json()
    plan = {
        "medical_record_id": record["id"],
        "title": "Курс",
        "start_date": "2027-01-11",
        "prescriptions": [
            # у «Потребують дій» — лише процедури «у клініці»
            {"kind": "MEDICATION", "name": "Амоксицилін", "place": "CLINIC", "interval_hours": 24, "duration_days": 3, "first_dose_at": "2027-01-12T08:00:00Z"}
        ],
    }
    created = client.post("/api/treatment-plans", json=plan, headers=world.auth["vet"])
    assert created.status_code == 201, created.text
    assert attention(client, world)["missed_procedures"] == 0
    # лікар відмітив першу процедуру пропущеною
    first = client.get("/api/treatment-procedures?limit=100", headers=world.auth["vet"]).json()["items"][0]
    monkeypatch.setattr(scheduling, "now", lambda: datetime(2027, 1, 12, 9, 0, tzinfo=timezone.utc))
    assert client.patch(f"/api/treatment-procedures/{first['id']}", json={"status": "SKIPPED"}, headers=world.auth["vet"]).status_code == 200
    assert attention(client, world)["missed_procedures"] == 1
    assert attention(client, world)["total"] == 1
    assert attention(client, world, "other_vet")["missed_procedures"] == 0


def test_next_vaccination_date_must_be_tomorrow_or_later(client, world, db, clock):
    appointment = book(client, world, service(db, "Вакцинація"))
    clock()  # зараз 2027-01-11 12:40 за часом клініки
    for bad in ("2027-01-11", "2027-01-10", "2026-01-01"):
        denied = finish(client, world, appointment, vaccine_name="Нобівак", next_vaccination_date=bad)
        assert denied.status_code == 422, bad
        assert "завтра" in denied.json()["detail"]
    ok = finish(client, world, appointment, vaccine_name="Нобівак", next_vaccination_date="2027-01-12")
    assert ok.status_code == 201, ok.text


def test_attention_items_list_what_counters_count(client, world, db, monkeypatch):
    appointment = book(client, world, world.service)
    monkeypatch.setattr(scheduling, "now", lambda: AFTER)

    def items(role="vet"):
        response = client.get("/api/patients/attention/items", headers=world.auth[role])
        assert response.status_code == 200, response.text
        return response.json()

    found = items()
    assert [u["appointment_id"] for u in found["unclosed"]] == [appointment]
    assert found["unclosed"][0]["pet_name"] == world.pet.name
    assert found["need_plan"] == [] and found["missed"] == []
    record = finish(client, world, appointment, needs_treatment_plan=True)
    assert record.status_code == 201, record.text
    found = items()
    assert found["unclosed"] == []
    assert found["need_plan"] == [
        {"pet_id": world.pet.id, "pet_name": world.pet.name, "record_id": record.json()["id"]}
    ]
    assert attention(client, world)["patients_need_plan"] == len(found["need_plan"])
    # власник і адмін не бачать; чужий лікар не бачить чужих справ
    for role in ("owner", "admin"):
        assert client.get("/api/patients/attention/items", headers=world.auth[role]).status_code == 403
    assert items("other_vet") == {"unclosed": [], "need_plan": [], "missed": [], "cancelled": [], "overdue_stays": []}


def test_need_plan_lists_only_own_records(client, world, monkeypatch):
    """«Потрібен план»: лише записи самого лікаря — план створює тільки автор запису."""
    own = book(client, world, world.service)
    others = book(client, world, world.service, starts_at="2027-01-11T09:00:00Z", vet="other_vet")
    monkeypatch.setattr(scheduling, "now", lambda: AFTER)

    def need_plan(role):
        items = client.get("/api/patients/attention/items", headers=world.auth[role]).json()["need_plan"]
        return items, attention(client, world, role)["patients_need_plan"]

    # запис іншого лікаря: у нього є, у цього лікаря — ні (хоча тварина — пацієнт обох)
    record = finish(client, world, others, role="other_vet", needs_treatment_plan=True)
    assert record.status_code == 201, record.text
    assert need_plan("vet") == ([], 0)
    assert need_plan("other_vet") == ([{"pet_id": world.pet.id, "pet_name": world.pet.name, "record_id": record.json()["id"]}], 1)
    # свій запис — потрапляє
    mine = finish(client, world, own, needs_treatment_plan=True)
    assert mine.status_code == 201, mine.text
    assert need_plan("vet") == ([{"pet_id": world.pet.id, "pet_name": world.pet.name, "record_id": mine.json()["id"]}], 1)


def test_patient_status_counts_only_own_records(client, world, db, monkeypatch):
    """«Потребує дій» у «Пацієнтах»: лікарю — лише за його записами, адміну — за будь-якими."""
    own = book(client, world, world.service)
    others = book(client, world, world.service, starts_at="2027-01-11T09:00:00Z", vet="other_vet")
    monkeypatch.setattr(scheduling, "now", lambda: AFTER)
    mine = finish(client, world, own)
    assert mine.status_code == 201, mine.text
    assert finish(client, world, others, role="other_vet", needs_treatment_plan=True).status_code == 201

    name = world.pet.name
    assert status_of(client, world) == {name: "DONE"}
    assert status_of(client, world, status="ATTENTION") == {}
    assert status_of(client, world, role="other_vet") == {name: "ATTENTION"}
    # «Пацієнти» адміну недоступні (403), тож гілку адміна перевіряємо на самому виразі статусу
    assert client.get("/api/patients", headers=world.auth["admin"]).status_code == 403
    rank = lambda user: db.scalar(select(patients.status_rank(user)).where(Pet.id == world.pet.id))  # noqa: E731
    assert (rank(world.admin), rank(world.vet)) == (0, 3)

    # свій запис «потрібен план» — і цей лікар бачить «Потребує дій»
    edited = client.patch(f"/api/medical-records/{mine.json()['id']}", json={"needs_treatment_plan": True}, headers=world.auth["vet"])
    assert edited.status_code == 200, edited.text
    assert status_of(client, world, status="ATTENTION") == {name: "ATTENTION"}


def test_last_no_show_flag(client, world, monkeypatch):
    first = book(client, world, world.service)
    second = book(client, world, world.service, starts_at="2027-01-12T10:00:00Z")
    monkeypatch.setattr(scheduling, "now", lambda: datetime(2027, 1, 13, 9, 0, tzinfo=timezone.utc))

    def flag():
        items = client.get("/api/patients", headers=world.auth["vet"]).json()["items"]
        return {i["pet"]["name"]: i["last_no_show"] for i in items}

    assert flag() == {world.pet.name: False}
    assert client.patch(f"/api/appointments/{second}", json={"status": "NO_SHOW"}, headers=world.auth["vet"]).status_code == 200
    assert flag() == {world.pet.name: True}
    # неявку за минулий день не скасувати; ще одна неявка раніше позначку не змінює
    assert client.patch(f"/api/appointments/{second}", json={"status": "SCHEDULED"}, headers=world.auth["vet"]).status_code == 422
    assert client.patch(f"/api/appointments/{first}", json={"status": "NO_SHOW"}, headers=world.auth["vet"]).status_code == 200
    assert flag() == {world.pet.name: True}
