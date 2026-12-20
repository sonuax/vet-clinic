"""Кабінет адміністратора: звіти, дашборд, список прийомів, зняття неявки."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, update

from app.models import Appointment, AppointmentStatus, Pet, Service
from app.services import scheduling

DAY = datetime(2027, 3, 1, 10, 0, tzinfo=timezone(timedelta(hours=2)))  # 10:00 за Києвом


def service(db, name):
    return db.scalar(select(Service).where(Service.name == name))


def add(db, world, status, *, at=DAY, vet=None, pet=None, price_of="Профілактичний огляд", minutes=30):
    item = Appointment(
        pet_id=(pet or world.pet).id,
        vet_id=(vet or world.vet).id,
        service_id=service(db, price_of).id if price_of else None,
        starts_at=at,
        ends_at=at + timedelta(minutes=minutes),
        status=status,
    )
    db.add(item)
    db.commit()
    return item


@pytest.fixture
def busy(db, world):
    """Прийоми 1 березня 2027: 2 завершені, неявка, скасований, запланований."""
    price = lambda name: service(db, name).price  # noqa: E731
    add(db, world, AppointmentStatus.COMPLETED, at=DAY)
    add(db, world, AppointmentStatus.COMPLETED, at=DAY + timedelta(hours=1), price_of="Вакцинація", vet=world.other_vet)
    add(db, world, AppointmentStatus.NO_SHOW, at=DAY + timedelta(hours=2), vet=world.other_vet)
    add(db, world, AppointmentStatus.CANCELLED, at=DAY + timedelta(hours=3))
    add(db, world, AppointmentStatus.SCHEDULED, at=DAY + timedelta(hours=4), price_of=None)
    return price("Профілактичний огляд") + price("Вакцинація")


def get(client, world, url, role="admin"):
    return client.get(url, headers=world.auth[role])


@pytest.mark.parametrize(
    "url",
    [
        "/api/reports/dashboard",
        "/api/reports/summary?date_from=2027-03-01&date_to=2027-03-01",
        "/api/reports/summary.csv?date_from=2027-03-01&date_to=2027-03-01",
        "/api/reports/appointments",
    ],
)
def test_reports_are_for_admin_only(client, world, url):
    assert client.get(url).status_code == 401
    for role in ("owner", "vet"):
        assert get(client, world, url, role).status_code == 403
    assert get(client, world, url).status_code == 200


def test_summary_counts_and_revenue(client, world, busy):
    body = get(client, world, "/api/reports/summary?date_from=2027-03-01&date_to=2027-03-01").json()
    totals = body["totals"]
    assert (totals["appointments"], totals["scheduled"], totals["completed"]) == (4, 1, 2)
    assert (totals["no_show"], totals["cancelled"]) == (1, 1)
    assert Decimal(totals["revenue"]) == busy  # лише завершені
    assert totals["no_show_rate"] == 33.3  # 1 з 3 прийомів, що вже відбулися

    vets = {row["vet_id"]: row for row in body["vets"]}
    assert (vets[world.vet.id]["appointments"], vets[world.vet.id]["no_show_rate"]) == (2, 0.0)
    assert (vets[world.other_vet.id]["appointments"], vets[world.other_vet.id]["no_show"]) == (2, 1)

    names = {row["name"]: row for row in body["services"]}
    assert names["Профілактичний огляд"]["appointments"] == 2
    assert names["Без послуги"]["appointments"] == 1
    assert sum(row["share"] for row in body["services"]) == pytest.approx(100, abs=0.2)


def test_summary_of_empty_period(client, world):
    body = get(client, world, "/api/reports/summary?date_from=2030-01-01&date_to=2030-01-31").json()
    assert body["totals"]["appointments"] == 0
    assert body["totals"]["no_show_rate"] is None
    assert Decimal(body["totals"]["revenue"]) == 0
    assert all(row["appointments"] == 0 for row in body["vets"])
    assert body["services"] == []


def test_period_uses_clinic_days(client, world, db):
    late = datetime(2027, 3, 1, 21, 30, tzinfo=timezone.utc)  # 23:30 за Києвом, ще 1 березня
    early = datetime(2027, 3, 1, 22, 30, tzinfo=timezone.utc)  # 00:30 за Києвом, уже 2 березня
    add(db, world, AppointmentStatus.SCHEDULED, at=late, price_of=None)
    add(db, world, AppointmentStatus.SCHEDULED, at=early, price_of=None, vet=world.other_vet)
    count = lambda day: get(  # noqa: E731
        client, world, f"/api/reports/summary?date_from={day}&date_to={day}"
    ).json()["totals"]["appointments"]
    assert (count("2027-03-01"), count("2027-03-02")) == (1, 1)


def test_summary_validates_period(client, world):
    for query in (
        "date_from=2027-03-02&date_to=2027-03-01",
        "date_from=2027-03-02",
        "date_from=1999-01-01&date_to=2027-03-01",
        "date_from=abc&date_to=2027-03-01",
    ):
        assert get(client, world, f"/api/reports/summary?{query}").status_code == 422


def test_csv_export(client, world, busy, db):
    world.other_vet.full_name = "=HYPERLINK(1)"
    db.commit()
    response = get(client, world, "/api/reports/summary.csv?date_from=2027-03-01&date_to=2027-03-01")
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    text = response.content.decode("utf-8")
    assert text.startswith("\ufeffЗвіт за період;2027-03-01;2027-03-01\r\n")
    assert "Прийоми (без скасованих);4\r\n" in text
    assert "Частка неявок, %;33,3\r\n" in text  # десяткова кома для Excel
    assert "Лікар;Прийоми;Завершено;Неявки;Неявки, %;Дохід, грн" in text
    assert "'=HYPERLINK(1)" in text  # формула нейтралізована
    assert "\r\n=HYPERLINK" not in text
    assert "Послуга;Прийоми;Частка, %;Дохід, грн" in text


def test_dashboard(client, world, db, busy):
    # «зараз» у тестах — 1 грудня 2026; усі тварини зареєстровані в межах місяця
    db.execute(update(Pet).values(created_at=datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)))
    db.execute(update(Pet).where(Pet.id == world.other_pet.id).values(created_at=datetime(2026, 11, 20, tzinfo=timezone.utc)))
    today = datetime(2026, 12, 1, 12, 0, tzinfo=timezone(timedelta(hours=2)))
    add(db, world, AppointmentStatus.COMPLETED, at=today, price_of="Вакцинація")
    add(db, world, AppointmentStatus.NO_SHOW, at=today + timedelta(hours=1), vet=world.other_vet, price_of=None)
    add(db, world, AppointmentStatus.COMPLETED, at=datetime(2026, 11, 10, 10, tzinfo=timezone.utc), price_of=None)

    month = get(client, world, "/api/reports/dashboard?period=month").json()
    assert (month["date_from"], month["date_to"]) == ("2026-12-01", "2026-12-31")
    assert month["today_appointments"] == 2
    assert month["totals"]["appointments"] == 2
    assert Decimal(month["totals"]["revenue"]) == service(db, "Вакцинація").price
    assert month["totals"]["no_show_rate"] == 50.0
    assert month["appointments_change"] == 100.0  # у листопаді був 1 прийом
    assert month["revenue_change"] is None  # у листопаді дохід 0
    assert month["new_patients"] == len(db.scalars(select(Pet.id)).all()) - 1  # крім тварини, доданої в листопаді
    assert month["granularity"] == "day" and len(month["series"]) == 31
    assert month["series"][0] == {"date": "2026-12-01", "appointments": 2}
    assert sum(point["appointments"] for point in month["series"]) == 2
    assert month["services"][0]["name"] in ("Вакцинація", "Без послуги")
    by_vet = {row["vet_id"]: row["appointments"] for row in month["vets"]}
    assert (by_vet[world.vet.id], by_vet[world.other_vet.id]) == (1, 1)

    week = get(client, world, "/api/reports/dashboard?period=week").json()
    assert (week["date_from"], week["date_to"]) == ("2026-11-30", "2026-12-06")
    assert len(week["series"]) == 7

    year = get(client, world, "/api/reports/dashboard?period=year").json()
    assert year["granularity"] == "month" and len(year["series"]) == 12
    assert year["series"][11]["appointments"] == 2 and year["series"][10]["appointments"] == 1

    assert get(client, world, "/api/reports/dashboard?period=decade").status_code == 422


def test_dashboard_recent_are_past_and_today(client, world, db, busy):
    add(db, world, AppointmentStatus.SCHEDULED, at=datetime(2026, 12, 1, 12, tzinfo=timezone.utc), price_of=None)
    recent = get(client, world, "/api/reports/dashboard").json()["recent"]
    assert [item["starts_at"][:10] for item in recent] == ["2026-12-01"]  # прийоми 2027 року ще попереду
    assert recent[0]["pet_name"] == world.pet.name


def test_appointment_list_filters(client, world, db, busy):
    url = "/api/reports/appointments"
    everything = get(client, world, url).json()
    assert everything["total"] == 5
    starts = [item["starts_at"] for item in everything["items"]]
    assert starts == sorted(starts, reverse=True)
    first = everything["items"][-1]
    assert first["pet_name"] == world.pet.name
    assert first["owner_name"] == world.owner.full_name
    assert first["vet_name"] == world.vet.full_name
    assert first["service_name"] == "Профілактичний огляд"
    assert everything["items"][0]["service_name"] is None

    assert get(client, world, f"{url}?status=NO_SHOW").json()["total"] == 1
    assert get(client, world, f"{url}?vet_id={world.other_vet.id}").json()["total"] == 2
    assert get(client, world, f"{url}?date_from=2027-03-01&date_to=2027-03-01").json()["total"] == 5
    assert get(client, world, f"{url}?date_from=2027-03-02").json()["total"] == 0
    assert get(client, world, f"{url}?date_to=2027-02-28").json()["total"] == 0
    assert get(client, world, f"{url}?date_from=2027-03-02&date_to=2027-03-01").status_code == 422
    assert get(client, world, f"{url}?status=BAD").status_code == 422
    page = get(client, world, f"{url}?limit=2&offset=4").json()
    assert (page["total"], len(page["items"])) == (5, 1)


def set_status(client, world, item, value, role="vet"):
    return client.patch(f"/api/appointments/{item.id}", json={"status": value}, headers=world.auth[role])


def test_no_show_can_be_undone_on_the_same_day(client, world, db, monkeypatch):
    item = add(db, world, AppointmentStatus.SCHEDULED)
    monkeypatch.setattr(scheduling, "now", lambda: datetime(2027, 3, 1, 8, 10, tzinfo=timezone.utc))
    assert set_status(client, world, item, "NO_SHOW").status_code == 200
    assert set_status(client, world, item, "SCHEDULED", role="owner").status_code == 403
    restored = set_status(client, world, item, "SCHEDULED")
    assert restored.status_code == 200 and restored.json()["status"] == "SCHEDULED"
    # після зняття неявки прийом можна завершити
    record = {"pet_id": world.pet.id, "appointment_id": item.id, "diagnosis": "Здоровий"}
    assert client.post("/api/medical-records", json=record, headers=world.auth["vet"]).status_code == 201


def test_no_show_cannot_be_undone_after_the_day(client, world, db, monkeypatch):
    item = add(db, world, AppointmentStatus.NO_SHOW)
    # 23:30 за Києвом ще той самий день, 00:30 наступного — уже ні
    monkeypatch.setattr(scheduling, "now", lambda: datetime(2027, 3, 1, 21, 30, tzinfo=timezone.utc))
    assert set_status(client, world, item, "SCHEDULED").status_code == 200
    set_status(client, world, item, "NO_SHOW")
    monkeypatch.setattr(scheduling, "now", lambda: datetime(2027, 3, 1, 22, 30, tzinfo=timezone.utc))
    response = set_status(client, world, item, "SCHEDULED")
    assert response.status_code == 422
    assert "минув" in response.json()["detail"]
    db.refresh(item)
    assert item.status == AppointmentStatus.NO_SHOW


def test_past_scheduled_appointment_still_cannot_be_moved_to_the_past(client, world, db, monkeypatch):
    """Зняття неявки не відкриває обхід перевірки: з COMPLETED у SCHEDULED для минулого часу — як і раніше 422."""
    item = add(db, world, AppointmentStatus.COMPLETED)
    monkeypatch.setattr(scheduling, "now", lambda: datetime(2027, 3, 1, 8, 10, tzinfo=timezone.utc))
    assert set_status(client, world, item, "SCHEDULED").status_code == 422


def test_disabled_service_disappears_from_booking(client, world, db):
    owner, admin = world.auth["owner"], world.auth["admin"]
    url = f"/api/services/{world.service.id}"
    names = lambda headers: {  # noqa: E731
        item["name"] for item in client.get("/api/services?limit=100", headers=headers).json()["items"]
    }
    assert world.service.name in names(owner)
    assert client.patch(url, json={"is_active": False}, headers=admin).status_code == 200
    assert world.service.name not in names(owner)
    assert world.service.name in names(admin)  # адміністратор бачить вимкнені й може увімкнути
    booking = {
        "pet_id": world.pet.id,
        "vet_id": world.vet.id,
        "service_id": world.service.id,
        "starts_at": "2027-03-01T10:00:00+02:00",
    }
    assert client.post("/api/appointments", json=booking, headers=owner).status_code == 422
    client.patch(url, json={"is_active": True}, headers=admin)
    assert client.post("/api/appointments", json=booking, headers=owner).status_code == 201


def test_service_price_and_duration_edit(client, world):
    url = f"/api/services/{world.service.id}"
    body = client.patch(url, json={"price": "999.5", "duration_minutes": 45}, headers=world.auth["admin"]).json()
    assert (body["price"], body["duration_minutes"]) == ("999.50", 45)
