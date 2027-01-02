"""Стаціонар з оплатою за добу: госпіталізація з плану, розрахунок, виписка, права, аналітика."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import HospitalStay, Prescription, Reminder, ReminderKind, Service, TreatmentPlan, TreatmentProcedure
from app.models.enums import RecordType, TreatmentPlace
from app.services import hospital, reminders, scheduling
from app.services.errors import InvalidDataError

FIRST = "2027-01-10T08:00:00Z"
ADMITTED = datetime(2027, 1, 10, 7, 30, tzinfo=timezone.utc)  # перша процедура мінус 30 хв

pytestmark = pytest.mark.usefixtures("clinical")


def rx(kind="PROCEDURE", name="Капельниця", **changes):
    # «у стаціонарі» треба обирати явно: за замовчуванням усе «вдома»
    return {"kind": kind, "name": name, "interval_hours": 24, "duration_days": 3, "first_dose_at": FIRST, "place": "CLINIC"} | changes


def make_plan(client, world, *items, hospital_input=None, expect=201):
    body = {"medical_record_id": world.record.id, "title": "Курс", "start_date": "2027-01-10", "prescriptions": list(items)}
    if hospital_input:
        body["hospital"] = hospital_input
    response = client.post("/api/treatment-plans", json=body, headers=world.auth["vet"])
    assert response.status_code == expect, response.text
    return response.json()


def at(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def travel(monkeypatch, moment):
    monkeypatch.setattr(scheduling, "now", lambda: moment)


def stay_of(db, plan_id) -> HospitalStay:
    db.expire_all()
    return db.scalar(select(HospitalStay).where(HospitalStay.plan_id == plan_id))


def notices(db, kind):
    return list(db.scalars(select(Reminder).where(Reminder.kind == kind).order_by(Reminder.id)))


# --- розрахунок діб ---------------------------------------------------------


def kyiv(day: int, hour: int, minute: int = 0) -> datetime:
    """Січень 2027 за Києвом (UTC+2)."""
    return datetime(2027, 1, day, hour, minute, tzinfo=timezone(timedelta(hours=2)))


@pytest.mark.parametrize(
    ("last_day", "discharge_day", "days"),
    [(5, 6, 3), (6, 7, 4), (3, 4, 1)],
)
def test_default_discharge_next_day_at_ten_and_days_are_nights(last_day, discharge_day, days):
    # щоденні процедури о 09:00 з 03.01 до last_day
    times = [kyiv(day, 9) for day in range(3, last_day + 1)]
    admitted, planned = hospital.defaults(times)
    assert admitted == kyiv(3, 8, 30)
    assert planned == kyiv(discharge_day, 10)
    # орієнтовно діб = днів із процедурами
    assert hospital.days_between(admitted, planned) == days == len(times)


@pytest.mark.parametrize(
    ("start", "end", "days"),
    [
        (kyiv(3, 8, 30), kyiv(3, 18), 1),  # госпіталізація й виписка в один день
        (kyiv(3, 23, 30), kyiv(4, 0, 30), 1),  # одна ніч, хоч і година
        (kyiv(3, 8, 30), kyiv(5, 12), 2),  # фактична виписка 05.01 при плані на 06.01
        (kyiv(3, 8, 30), kyiv(6, 10), 3),
        (kyiv(3, 8, 30), kyiv(6, 20), 3),  # годин понад 3 доби, але ночей три
    ],
)
def test_days_are_calendar_nights_minimum_one(start, end, days):
    assert hospital.days_between(start, end) == days


def test_charge_is_days_times_price():
    assert hospital.charge(Decimal("450.00"), ADMITTED, ADMITTED + timedelta(days=2)) == (2, Decimal("900.00"))  # дві ночі


def test_discharge_before_admission_costs_nothing():
    assert hospital.charge(Decimal("450.00"), ADMITTED, ADMITTED - timedelta(hours=1)) == (0, Decimal("0.00"))


# --- госпіталізація з плану ---------------------------------------------------


def test_plan_with_hospital_procedure_admits_with_defaults(client, world, db):
    plan = make_plan(client, world, rx(), rx("MEDICATION", "Паста", place="HOME"))
    stay = plan["hospital_stay"]
    assert stay["status"] == "ACTIVE"
    # госпіталізація — перша процедура «у стаціонарі» мінус 30 хв; виписка — 10:00 (Київ) наступного дня після останньої
    assert at(stay["admitted_at"]) == at("2027-01-10T07:30:00Z")
    assert at(stay["planned_discharge_at"]) == at("2027-01-13T08:00:00Z")
    assert Decimal(stay["price_per_day"]) == Decimal("450.00")
    assert stay["discharged_at"] is None and stay["days"] is None and stay["total"] is None
    admitted = notices(db, ReminderKind.HOSPITAL_ADMITTED)
    assert len(admitted) == 1 and admitted[0].user_id == world.owner.id
    assert "госпіталізовано" in admitted[0].message and "13.01 о 10:00" in admitted[0].message


def test_plan_without_hospital_procedures_has_no_stay(client, world, db):
    plan = make_plan(client, world, rx("MEDICATION", "Паста", place="HOME"))
    assert plan["hospital_stay"] is None
    assert db.scalar(select(HospitalStay)) is None


def test_dates_from_form_are_used(client, world):
    dates = {"admitted_at": "2027-01-09T18:00:00Z", "planned_discharge_at": "2027-01-13T09:00:00Z"}
    stay = make_plan(client, world, rx(), hospital_input=dates)["hospital_stay"]
    assert at(stay["admitted_at"]) == at("2027-01-09T18:00:00Z")
    assert at(stay["planned_discharge_at"]) == at("2027-01-13T09:00:00Z")


def test_discharge_before_admission_is_rejected(client, world, db):
    dates = {"admitted_at": "2027-01-10T07:00:00Z", "planned_discharge_at": "2027-01-10T06:00:00Z"}
    body = make_plan(client, world, rx(), hospital_input=dates, expect=422)
    assert "пізніше за госпіталізацію" in str(body)
    preview = client.post(
        "/api/treatment-plans/preview",
        json={"pet_id": world.pet.id, "prescriptions": [rx()], "hospital": dates},
        headers=world.auth["vet"],
    )
    assert preview.status_code == 422
    assert db.scalar(select(HospitalStay)) is None


def test_price_is_snapshot_at_admission(client, world, db):
    plan = make_plan(client, world, rx())
    service = db.scalar(select(Service).where(Service.record_type == RecordType.HOSPITAL))
    response = client.patch(f"/api/services/{service.id}", json={"price": "600.00"}, headers=world.auth["admin"])
    assert response.status_code == 200, response.text
    stay = stay_of(db, plan["id"])
    assert stay.price_per_day == Decimal("450.00")
    hospital.discharge(db, stay, ADMITTED + timedelta(days=2), "cancel")  # 10.01 → 12.01: дві ночі
    assert (stay.days, stay.total) == (2, Decimal("900.00"))


def test_one_active_stay_per_pet(client, world, db):
    make_plan(client, world, rx())
    second = make_plan(client, world, rx(name="Інфузія"), expect=409)
    assert "вже в стаціонарі" in str(second)
    # план без процедур «у стаціонарі» для тієї ж тварини — можна
    make_plan(client, world, rx("MEDICATION", "Паста", place="HOME"))
    assert len(list(db.scalars(select(HospitalStay)))) == 1


def test_owner_cannot_book_hospital_as_appointment(db):
    service = db.scalar(select(Service).where(Service.record_type == RecordType.HOSPITAL))
    with pytest.raises(InvalidDataError, match="Стаціонар не записується"):
        scheduling.get_active_service(db, service.id)


def test_hospital_service_hidden_from_owner(client, world):
    names = {s["name"] for s in client.get("/api/services?limit=100", headers=world.auth["owner"]).json()["items"]}
    assert "Стаціонар (доба)" not in names


# --- попередній перегляд ------------------------------------------------------


def test_preview_estimate_and_home_warning(client, world):
    items = [rx(), rx("MEDICATION", "Паста", place="HOME", interval_hours=12)]
    response = client.post(
        "/api/treatment-plans/preview", json={"pet_id": world.pet.id, "prescriptions": items}, headers=world.auth["vet"]
    )
    assert response.status_code == 200, response.text
    body = response.json()
    estimate = body["hospital"]
    # процедури 10–12.01 → виписка 13.01 о 10:00: три ночі — 3 доби
    assert estimate["days"] == 3 and Decimal(estimate["total"]) == Decimal("1350.00")
    assert any("Паста" in w and "тварина в цей час у стаціонарі" in w for w in body["warnings"])


def test_preview_without_hospital_procedures_has_no_estimate(client, world):
    items = [rx("MEDICATION", "Паста", place="HOME")]
    body = client.post(
        "/api/treatment-plans/preview", json={"pet_id": world.pet.id, "prescriptions": items}, headers=world.auth["vet"]
    ).json()
    assert body["hospital"] is None
    assert not any("стаціонар" in w for w in body["warnings"])


# --- нагадування ----------------------------------------------------------------


def test_no_reminders_for_hospital_procedures(client, world, db):
    make_plan(client, world, rx(), rx("MEDICATION", "Паста", place="HOME"))
    rows = db.execute(
        select(TreatmentProcedure.place, Reminder.kind)
        .join(Reminder, Reminder.procedure_id == TreatmentProcedure.id)
    ).all()
    assert rows, "процедури «вдома» мають нагадування"
    assert {place for place, _ in rows} == {TreatmentPlace.HOME}


# --- виписка ----------------------------------------------------------------------


def discharge(client, world, stay_id, role="vet", **body):
    return client.post(f"/api/hospital-stays/{stay_id}/discharge", json=body, headers=world.auth[role])


def test_discharge_needs_choice_when_procedures_remain(client, world, monkeypatch):
    stay = make_plan(client, world, rx())["hospital_stay"]
    travel(monkeypatch, datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc))
    response = discharge(client, world, stay["id"])
    assert response.status_code == 422
    assert "оберіть" in response.text


def test_discharge_remaining_home(client, world, db, monkeypatch):
    plan = make_plan(client, world, rx())
    travel(monkeypatch, datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc))  # після першої процедури
    response = discharge(client, world, plan["hospital_stay"]["id"], remaining="home")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "DISCHARGED" and body["days"] == 1 and Decimal(body["total"]) == Decimal("450.00")
    db.expire_all()
    places = [p.place for p in db.scalars(select(TreatmentProcedure).order_by(TreatmentProcedure.scheduled_at))]
    assert places == [TreatmentPlace.CLINIC, TreatmentPlace.HOME, TreatmentPlace.HOME]
    plan_body = client.get(f"/api/treatment-plans/{plan['id']}", headers=world.auth["vet"]).json()
    assert plan_body["prescriptions"][0]["place"] == "HOME"
    # решта тепер «вдома» — з'явилися нагадування
    assert db.scalar(select(Reminder).where(Reminder.procedure_id.is_not(None))) is not None
    done = notices(db, ReminderKind.HOSPITAL_DISCHARGED)
    assert len(done) == 1 and f"{world.pet.name} можна забрати" in done[0].message
    assert "Перебування: 1 доба, 450 грн" in done[0].message


def test_discharge_remaining_cancel(client, world, db, monkeypatch):
    plan = make_plan(client, world, rx())
    travel(monkeypatch, datetime(2027, 1, 11, 9, 0, tzinfo=timezone.utc))  # 10.01 → 11.01: одна ніч
    body = discharge(client, world, plan["hospital_stay"]["id"], remaining="cancel").json()
    assert body["days"] == 1 and Decimal(body["total"]) == Decimal("450.00")
    db.expire_all()
    statuses = [p.status.value for p in db.scalars(select(TreatmentProcedure).order_by(TreatmentProcedure.scheduled_at))]
    assert statuses == ["PLANNED", "PLANNED", "CANCELLED"]
    again = discharge(client, world, plan["hospital_stay"]["id"], remaining="cancel")
    assert again.status_code == 409


def test_actual_discharge_earlier_than_planned_counts_nights(client, world, monkeypatch):
    plan = make_plan(client, world, rx())  # процедури 10–12.01, орієнтовно 13.01 о 10:00 — 3 доби
    assert at(plan["hospital_stay"]["planned_discharge_at"]) == at("2027-01-13T08:00:00Z")
    travel(monkeypatch, datetime(2027, 1, 12, 14, 0, tzinfo=timezone.utc))  # після останньої процедури
    body = discharge(client, world, plan["hospital_stay"]["id"]).json()
    assert body["days"] == 2 and Decimal(body["total"]) == Decimal("900.00")


def test_discharge_without_remaining_ignores_choice(client, world, monkeypatch):
    stay = make_plan(client, world, rx(duration_days=1))["hospital_stay"]
    travel(monkeypatch, datetime(2027, 1, 10, 20, 0, tzinfo=timezone.utc))
    response = discharge(client, world, stay["id"])
    assert response.status_code == 200, response.text
    assert response.json()["days"] == 1


def test_update_planned_discharge(client, world, db):
    stay = make_plan(client, world, rx())["hospital_stay"]
    url = f"/api/hospital-stays/{stay['id']}"
    ok = client.patch(url, json={"planned_discharge_at": "2027-01-14T10:00:00Z"}, headers=world.auth["vet"])
    assert ok.status_code == 200, ok.text
    assert at(ok.json()["planned_discharge_at"]) == at("2027-01-14T10:00:00Z")
    bad = client.patch(url, json={"planned_discharge_at": "2027-01-09T10:00:00Z"}, headers=world.auth["vet"])
    assert bad.status_code == 422


# --- автовиписка ----------------------------------------------------------------


def test_cancel_plan_discharges(client, world, db, monkeypatch):
    plan = make_plan(client, world, rx())
    travel(monkeypatch, datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc))
    response = client.patch(f"/api/treatment-plans/{plan['id']}", json={"status": "CANCELLED"}, headers=world.auth["vet"])
    assert response.status_code == 200, response.text
    stay = stay_of(db, plan["id"])
    assert stay.status.value == "DISCHARGED" and stay.days == 1 and stay.total == Decimal("450.00")
    assert stay.discharged_at == datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc)


def test_early_completion_discharges(client, world, db, monkeypatch):
    plan = make_plan(client, world, rx())
    travel(monkeypatch, datetime(2027, 1, 11, 12, 0, tzinfo=timezone.utc))
    response = client.patch(
        f"/api/treatment-plans/{plan['id']}",
        json={"status": "COMPLETED", "close_reason": "Одужання"},
        headers=world.auth["vet"],
    )
    assert response.status_code == 200, response.text
    stay = stay_of(db, plan["id"])
    assert stay.status.value == "DISCHARGED" and stay.days == 1  # 10.01 → 11.01


def test_moving_all_to_home_discharges(client, world, db, monkeypatch):
    plan = make_plan(client, world, rx())
    travel(monkeypatch, datetime(2027, 1, 10, 6, 0, tzinfo=timezone.utc))  # до госпіталізації
    prescription = plan["prescriptions"][0]["id"]
    response = client.patch(
        f"/api/treatment-plans/{plan['id']}/prescriptions/{prescription}",
        json={"place": "HOME"},
        headers=world.auth["vet"],
    )
    assert response.status_code == 200, response.text
    stay = stay_of(db, plan["id"])
    # виписка раніше за госпіталізацію — без оплати, власнику «госпіталізацію скасовано»
    assert stay.status.value == "DISCHARGED" and stay.days == 0 and stay.total == Decimal("0.00")
    assert "госпіталізацію скасовано" in notices(db, ReminderKind.HOSPITAL_DISCHARGED)[-1].message
    # повторно «у стаціонарі» в тому ж плані — вже ні
    back = client.patch(
        f"/api/treatment-plans/{plan['id']}/prescriptions/{prescription}",
        json={"place": "CLINIC"},
        headers=world.auth["vet"],
    )
    assert back.status_code == 422


# --- аналітика ------------------------------------------------------------------


def test_revenue_counted_by_discharge_date(client, world, db, monkeypatch):
    plan = make_plan(client, world, rx())
    travel(monkeypatch, datetime(2027, 1, 12, 9, 0, tzinfo=timezone.utc))  # 10.01 → 12.01: дві ночі
    discharge(client, world, plan["hospital_stay"]["id"], remaining="cancel")

    def summary(day):
        response = client.get(f"/api/reports/summary?date_from={day}&date_to={day}", headers=world.auth["admin"])
        assert response.status_code == 200, response.text
        return response.json()

    admitted_day, discharged_day = summary("2027-01-10"), summary("2027-01-12")
    assert Decimal(admitted_day["totals"]["hospital_revenue"]) == 0
    assert Decimal(discharged_day["totals"]["hospital_revenue"]) == Decimal("900.00")
    assert Decimal(discharged_day["totals"]["revenue"]) >= Decimal("900.00")
    row = next(s for s in discharged_day["services"] if s["name"] == "Стаціонар (доба)")
    assert row["days"] == 2 and Decimal(row["revenue"]) == Decimal("900.00")
    csv = client.get("/api/reports/summary.csv?date_from=2027-01-12&date_to=2027-01-12", headers=world.auth["admin"])
    assert "з них стаціонар" in csv.text and "Стаціонар (доба)" in csv.text


def test_dashboard_counts_hospital_now(client, world):
    make_plan(client, world, rx())
    body = client.get("/api/reports/dashboard", headers=world.auth["admin"]).json()
    assert body["hospital_now"] == 1


# --- права ------------------------------------------------------------------------


def test_access_rights(client, world):
    plan = make_plan(client, world, rx())
    stay_id = plan["hospital_stay"]["id"]

    def listed(role):
        response = client.get("/api/hospital-stays?active=true", headers=world.auth[role])
        return response.status_code, [s["id"] for s in response.json().get("items", [])] if response.status_code == 200 else []

    assert listed("vet") == (200, [stay_id])
    assert listed("admin") == (200, [stay_id])
    assert listed("other_vet") == (200, [])
    assert listed("owner")[0] == 403
    # власник бачить стаціонар у складі плану своєї тварини; чужий — 404
    own = client.get(f"/api/treatment-plans/{plan['id']}", headers=world.auth["owner"])
    assert own.status_code == 200 and own.json()["hospital_stay"]["id"] == stay_id
    assert client.get(f"/api/treatment-plans/{plan['id']}", headers=world.auth["other_owner"]).status_code == 404
    # зміни й виписка: власник і чужий лікар — 404 (стаціонар не видно)
    for role in ("owner", "other_vet"):
        assert client.patch(
            f"/api/hospital-stays/{stay_id}", json={"planned_discharge_at": "2027-01-14T10:00:00Z"}, headers=world.auth[role]
        ).status_code in (403, 404)
        assert discharge(client, world, stay_id, role=role, remaining="cancel").status_code in (403, 404)


# --- вакцинація не буває «у стаціонарі» -----------------------------------------


def vaccination(**changes):
    # інтервал 21 день, курс 42 дні — два щеплення; місце не вказано
    return {"kind": "VACCINATION", "name": "Сказ", "interval_hours": 21 * 24, "duration_days": 42, "first_dose_at": FIRST} | changes


def test_vaccination_every_21_days_has_reminders_and_no_stay(client, world, db):
    plan = make_plan(client, world, vaccination())
    assert plan["hospital_stay"] is None and plan["prescriptions"][0]["place"] == "HOME"
    assert db.scalar(select(HospitalStay)) is None
    doses = list(db.scalars(select(TreatmentProcedure).order_by(TreatmentProcedure.scheduled_at)))
    assert len(doses) == 2
    for dose in doses:
        kinds = {row.kind for row in db.scalars(select(Reminder).where(Reminder.procedure_id == dose.id))}
        # «за 3 дні» й «за 30 хв», як щепленню в клініці; кнопок відмітки для власника немає — відмічає лікар
        assert {ReminderKind.VACCINATION, ReminderKind.PROCEDURE} <= kinds
        assert ReminderKind.PROCEDURE_DUE not in kinds
    text = db.scalar(select(Reminder.message).where(Reminder.kind == ReminderKind.VACCINATION).limit(1))
    assert "приведіть тварину на щеплення" in text


def test_old_clinic_vaccination_is_not_hospital(client, world, db, monkeypatch):
    """У БД можуть бути вакцинації з place = CLINIC (до цієї зміни): стаціонару вони не створюють."""
    plan = make_plan(client, world, vaccination())
    db.execute(Prescription.__table__.update().values(place=TreatmentPlace.CLINIC))
    db.execute(TreatmentProcedure.__table__.update().values(place=TreatmentPlace.CLINIC))
    db.commit()
    row = db.get(TreatmentPlan, plan["id"])
    hospital.sync_plan(db, row)
    reminders.sync_plan(db, row)
    db.commit()
    assert db.scalar(select(HospitalStay)) is None
    assert db.scalar(select(Reminder).where(Reminder.kind == ReminderKind.VACCINATION)) is not None
    # і відмічає її лікар
    dose = db.scalar(select(TreatmentProcedure.id).order_by(TreatmentProcedure.scheduled_at).limit(1))
    travel(monkeypatch, datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc))
    done = {"status": "DONE"}
    assert client.patch(f"/api/treatment-procedures/{dose}", json=done, headers=world.auth["owner"]).status_code == 403
    assert client.patch(f"/api/treatment-procedures/{dose}", json=done, headers=world.auth["vet"]).status_code == 200


def test_vaccination_inside_hospital_period_is_not_warned(client, world):
    items = [rx(), vaccination(first_dose_at="2027-01-11T08:00:00Z", interval_hours=None, duration_days=None)]
    body = client.post(
        "/api/treatment-plans/preview", json={"pet_id": world.pet.id, "prescriptions": items}, headers=world.auth["vet"]
    ).json()
    assert body["hospital"] is not None
    assert not any("Сказ" in warning for warning in body["warnings"])


def test_hospital_procedures_do_not_take_booking_slots(client, world):
    """Процедури «у стаціонарі» показуються в розкладі лікаря окремо від прийомів і вільного часу не займають."""
    def free():
        response = client.get(
            "/api/appointments/available-slots",
            params={"vet_id": world.vet.id, "service_id": world.service.id, "date": "2027-01-11"},
            headers=world.auth["owner"],
        )
        assert response.status_code == 200, response.text
        return [slot["starts_at"] for slot in response.json()["slots"]]

    before = free()
    make_plan(client, world, rx(first_dose_at="2027-01-11T08:00:00Z", interval_hours=1, duration_days=1))
    assert free() == before and before
