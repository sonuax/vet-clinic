"""Шаблони висновку прийому й плану лікування."""

from datetime import datetime, time, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import Drug, PlanTemplate, PlanTemplateItem, RecordTemplate, Service
from app.services import templates

RECORDS = "/api/record-templates"
PLANS = "/api/plan-templates"
MELOXICAM = "Мелоксикам (Метакам для котів)"


def rx(**changes):
    return {
        "kind": "MEDICATION",
        "name": MELOXICAM,
        "dose_mg_per_kg": "0.05",
        "place": "HOME",
        "interval_hours": 24,
        "duration_days": 3,
        "first_dose_at": "2026-12-02T07:00:00Z",
        "unmarked_alert": True,
        "unmarked_threshold": 1,
    } | changes


def service_id(db, name):
    return db.scalar(select(Service.id).where(Service.name == name))


@pytest.fixture
def plan_template(client, world):
    body = {"name": "Знеболення", "title": "Знеболення після процедури", "prescriptions": [rx()]}
    response = client.post(PLANS, json=body, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    return response.json()


# --- «Зберегти як шаблон» з плану: час і зсув, а не дата ---


def test_save_from_plan_keeps_time_not_date(client, world, db):
    """Зараз у тестах 1 грудня 10:00 за Києвом: 3 грудня 20:30 → «через 2 дні о 20:30»."""
    meloxicam = db.scalar(select(Drug).where(Drug.name == MELOXICAM))
    body = {
        "name": "Курс",
        "title": "Курс",
        "prescriptions": [
            rx(drug_id=meloxicam.id),
            rx(kind="PROCEDURE", name="Перев'язка", dose_mg_per_kg=None, place="CLINIC", interval_hours=None,
               duration_days=None, first_dose_at="2026-12-03T18:30:00Z"),
        ],
    }
    response = client.post(PLANS, json=body, headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    first, second = response.json()["items"]
    assert (first["first_dose_time"], first["first_dose_day_offset"]) == ("09:00:00", 1)
    assert (second["first_dose_time"], second["first_dose_day_offset"]) == ("20:30:00", 2)
    assert first["drug"]["name"] == MELOXICAM and first["dose_mg_per_kg"] == "0.050"
    assert [first["position"], second["position"]] == [0, 1]
    # у таблиці немає дати першої дози — лише година й зсув
    assert not hasattr(PlanTemplateItem, "first_dose_at")
    template_id = response.json()["id"]
    stored = db.scalars(
        select(PlanTemplateItem).where(PlanTemplateItem.template_id == template_id).order_by(PlanTemplateItem.position)
    ).all()
    assert [(item.first_dose_time, item.first_dose_day_offset) for item in stored] == [(time(9), 1), (time(20, 30), 2)]


def test_offset_over_30_days_is_422(client, world):
    body = {"name": "Далеко", "title": "Далеко", "prescriptions": [rx(first_dose_at="2027-01-15T07:00:00Z")]}
    assert client.post(PLANS, json=body, headers=world.auth["vet"]).status_code == 422


# --- застосування: доза під вагу і дата в часовому поясі клініки ---


@pytest.mark.parametrize("weight,dose", [("3.4", "0.17"), ("5", "0.25"), ("28.4", "1.4")])
def test_apply_recalculates_dose_for_weight(client, clinical, db, plan_template, weight, dose):
    clinical.pet.weight_kg = Decimal(weight)
    db.commit()
    url = f"{PLANS}/{plan_template['id']}/apply"
    response = client.post(url, json={"pet_id": clinical.pet.id}, headers=clinical.auth["vet"])
    assert response.status_code == 200, response.text
    applied = response.json()
    assert applied["title"] == "Знеболення після процедури"
    [item] = applied["prescriptions"]
    assert Decimal(item["dose_mg"]) == Decimal(dose)
    assert item["dose_mg_per_kg"] == "0.050" and item["unmarked_threshold"] == 1


def test_apply_without_weight_has_no_dose(client, clinical, db, plan_template):
    clinical.pet.weight_kg = None
    db.commit()
    url = f"{PLANS}/{plan_template['id']}/apply"
    [item] = client.post(url, json={"pet_id": clinical.pet.id}, headers=clinical.auth["vet"]).json()["prescriptions"]
    assert item["dose_mg"] is None


def test_first_dose_in_clinic_timezone(client, clinical, plan_template):
    """Завтра о 09:00 за Києвом (UTC+2 узимку) = 07:00 UTC; результат підходить для форми плану."""
    url = f"{PLANS}/{plan_template['id']}/apply"
    [item] = client.post(url, json={"pet_id": clinical.pet.id}, headers=clinical.auth["vet"]).json()["prescriptions"]
    assert datetime.fromisoformat(item["first_dose_at"]) == datetime(2026, 12, 2, 7, 0, tzinfo=timezone.utc)
    assert item["shifted"] is False
    # призначення з відповіді приймає preview без змін (крім службових полів)
    prescription = {key: value for key, value in item.items() if key not in {"dose_mg", "shifted", "drug"}}
    body = {"pet_id": clinical.pet.id, "prescriptions": [prescription]}
    assert client.post("/api/treatment-plans/preview", json=body, headers=clinical.auth["vet"]).status_code == 200


def test_today_offset_and_past_time():
    """Зсув 0: сьогодні о 20:00 — ще попереду; о 09:00 уже минуло (зараз 10:00) — переноситься на завтра."""
    today = datetime(2026, 12, 1).date()
    evening = PlanTemplateItem(first_dose_time=time(20, 0), first_dose_day_offset=0)
    assert templates.first_dose_at(evening, today) == (datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc), False)
    morning = PlanTemplateItem(first_dose_time=time(9, 0), first_dose_day_offset=0)
    moment, shifted = templates.first_dose_at(morning, today)
    assert moment == datetime(2026, 12, 2, 7, 0, tzinfo=timezone.utc) and shifted


def test_apply_for_foreign_pet_or_inactive_template(client, clinical, plan_template, db):
    url = f"{PLANS}/{plan_template['id']}/apply"
    assert client.post(url, json={"pet_id": clinical.other_pet.id}, headers=clinical.auth["vet"]).status_code == 404
    assert client.post(url, json={"pet_id": clinical.pet.id}, headers=clinical.auth["owner"]).status_code == 403
    db.get(PlanTemplate, plan_template["id"]).is_active = False
    db.commit()
    assert client.post(url, json={"pet_id": clinical.pet.id}, headers=clinical.auth["vet"]).status_code == 404


# --- шаблони висновку ---


def record_body(db, **changes):
    return {
        "name": "Здоровий",
        "service_id": service_id(db, "Профілактичний огляд"),
        "fields": {"complaints": "Скарг немає", "diagnosis": "Клінічно здоровий", "examination": "  "},
    } | changes


def test_create_record_template(client, world, db, plan_template):
    response = client.post(RECORDS, json=record_body(db), headers=world.auth["vet"])
    assert response.status_code == 201, response.text
    created = response.json()
    # порожні поля не зберігаються
    assert created["fields"] == {"complaints": "Скарг немає", "diagnosis": "Клінічно здоровий"}
    assert created["created_by_name"] == "Андрій Мельник" and created["created_by_id"] == world.vet.id
    assert created["service_name"] == "Профілактичний огляд"
    linked = record_body(db, name="З планом", needs_treatment_plan=True, plan_template_id=plan_template["id"])
    response = client.post(RECORDS, json=linked, headers=world.auth["admin"])
    assert response.status_code == 201, response.text
    assert response.json()["plan_template_name"] == "Знеболення"


@pytest.mark.parametrize(
    "service,fields,extra",
    [
        ("Аналізи", {"complaints": "Скарги"}, {}),  # процедура: скарг немає
        ("Вакцинація", {"diagnosis": "Діагноз"}, {}),
        ("Профілактичний огляд", {"weight_kg": "5"}, {}),  # вага й дати не в шаблоні
        ("Профілактичний огляд", {"follow_up_date": "2027-01-01"}, {}),
        ("Профілактичний огляд", {"diagnosis": " "}, {}),  # порожній шаблон
        ("Вакцинація", {"vaccine_name": "Нобівак"}, {"needs_treatment_plan": True}),
        ("Профілактичний огляд", {"diagnosis": "Х"}, {"plan_template_id": 999999, "needs_treatment_plan": True}),
    ],
)
def test_invalid_record_template_is_422(client, world, db, service, fields, extra):
    body = {"name": "Неправильний", "service_id": service_id(db, service), "fields": fields} | extra
    assert client.post(RECORDS, json=body, headers=world.auth["vet"]).status_code == 422


def test_plan_template_needs_treatment_plan_flag(client, world, db, plan_template):
    body = record_body(db, plan_template_id=plan_template["id"])
    assert client.post(RECORDS, json=body, headers=world.auth["vet"]).status_code == 422


def test_list_for_service_includes_general_first_service(client, world, db):
    exam = service_id(db, "Профілактичний огляд")
    headers = world.auth["vet"]
    client.post(RECORDS, json={"name": "Аа загальний", "fields": {"recommendations": "Пити воду"}}, headers=headers)
    client.post(RECORDS, json=record_body(db, name="Яя для огляду"), headers=headers)
    analysis = {"name": "Для аналізів", "service_id": service_id(db, "Аналізи"), "fields": {"diagnosis": "Норма"}}
    client.post(RECORDS, json=analysis, headers=headers)
    names = [item["name"] for item in client.get(RECORDS, params={"service_id": exam}, headers=headers).json()]
    assert "Для аналізів" not in names
    # спершу шаблони послуги, потім загальні
    assert names.index("Яя для огляду") < names.index("Аа загальний")


def test_deactivated_template_is_not_returned(client, world, db, plan_template):
    created = client.post(RECORDS, json=record_body(db), headers=world.auth["vet"]).json()
    response = client.patch(f"{RECORDS}/{created['id']}", json={"is_active": False}, headers=world.auth["vet"])
    assert response.status_code == 200 and not response.json()["is_active"]
    assert created["id"] not in [item["id"] for item in client.get(RECORDS, headers=world.auth["vet"]).json()]
    response = client.patch(f"{PLANS}/{plan_template['id']}", json={"is_active": False}, headers=world.auth["admin"])
    assert response.status_code == 200
    assert plan_template["id"] not in [item["id"] for item in client.get(PLANS, headers=world.auth["vet"]).json()]
    # адміністратор бачить усі, з деактивованими; лікар так не може
    everything = client.get(PLANS, params={"include_inactive": True}, headers=world.auth["admin"]).json()
    assert plan_template["id"] in [item["id"] for item in everything]
    assert client.get(PLANS, params={"include_inactive": True}, headers=world.auth["vet"]).status_code == 403


def test_inactive_plan_template_is_hidden_in_record_template(client, world, db, plan_template):
    body = record_body(db, needs_treatment_plan=True, plan_template_id=plan_template["id"])
    created = client.post(RECORDS, json=body, headers=world.auth["vet"]).json()
    db.get(PlanTemplate, plan_template["id"]).is_active = False
    db.commit()
    [found] = [item for item in client.get(RECORDS, headers=world.auth["vet"]).json() if item["id"] == created["id"]]
    assert found["plan_template_id"] is None and found["needs_treatment_plan"]


# --- права ---


def test_permissions(client, world, db, plan_template):
    owner = world.auth["owner"]
    created = client.post(RECORDS, json=record_body(db), headers=world.auth["vet"]).json()
    for method, url in [("get", RECORDS), ("get", PLANS)]:
        assert getattr(client, method)(url, headers=owner).status_code == 403
    assert client.post(RECORDS, json=record_body(db), headers=owner).status_code == 403
    assert client.post(PLANS, json={"name": "x", "title": "x", "prescriptions": [rx()]}, headers=owner).status_code == 403
    assert client.get(RECORDS).status_code == 401
    # інший лікар бачить, але не змінює; автор і адміністратор — змінюють
    other = world.auth["other_vet"]
    assert any(item["id"] == created["id"] for item in client.get(RECORDS, headers=other).json())
    assert client.patch(f"{RECORDS}/{created['id']}", json={"name": "Моє"}, headers=other).status_code == 403
    assert client.patch(f"{PLANS}/{plan_template['id']}", json={"is_active": False}, headers=other).status_code == 403
    assert client.patch(f"{RECORDS}/{created['id']}", json={"name": "Нове ім'я"}, headers=world.auth["vet"]).status_code == 200
    assert client.patch(f"{PLANS}/{plan_template['id']}", json={"title": "Інша назва"}, headers=world.auth["admin"]).status_code == 200
    assert client.patch(f"{RECORDS}/999999", json={"name": "x"}, headers=world.auth["admin"]).status_code == 404
    assert db.scalar(select(RecordTemplate.name).where(RecordTemplate.id == created["id"])) == "Нове ім'я"


def test_plan_template_checks_drug_and_rules(client, world, db):
    headers = world.auth["vet"]
    meloxicam = db.scalar(select(Drug).where(Drug.name == MELOXICAM))
    meloxicam.is_active = False
    db.commit()
    for item in (rx(drug_id=meloxicam.id), rx(on_missed="APPEND", interval_hours=None)):
        body = {"name": "x", "title": "x", "prescriptions": [item]}
        assert client.post(PLANS, json=body, headers=headers).status_code == 422
