"""Відкриті дані про клініку для лендингу (`GET /clinic/about`, без токена)."""

from datetime import date, datetime, timedelta, timezone

import pytest

from app.models import Appointment, AppointmentStatus, ClinicClosure, Service, User, UserRole, VetAbsence
from app.services import scheduling


def about(client):
    response = client.get("/api/clinic/about")
    assert response.status_code == 200, response.text
    return response.json()


def test_about_shows_active_services_and_vets_without_contacts(client, world, db):
    world.other_vet.is_active = False
    db.get(Service, world.service.id).is_active = False
    db.commit()
    body = about(client)
    assert set(body) == {"services", "vets", "open_until", "opens_at", "next_free_at"}
    assert len(body["services"]) == 6
    assert all(set(s) == {"id", "name", "price", "duration_minutes"} for s in body["services"])
    assert world.service.id not in {s["id"] for s in body["services"]}
    assert all(
        set(v) == {"id", "full_name", "specialization", "vet_species", "service_ids"} for v in body["vets"]
    )
    ids = {v["id"] for v in body["vets"]}
    assert world.vet.id in ids and world.other_vet.id not in ids


@pytest.mark.parametrize(
    "moment,open_until,opens_at",
    [
        # 2026-12-04 — п'ятниця, 05.12 — субота, 06.12 — неділя, 07.12 закрито; за Києвом UTC+2
        ("2026-12-04T06:59", None, "2026-12-04T07:00"),
        ("2026-12-04T07:00", "2026-12-04T16:00", None),
        ("2026-12-04T15:59", "2026-12-04T16:00", None),
        ("2026-12-04T16:00", None, "2026-12-05T07:00"),
        ("2026-12-05T17:00", None, "2026-12-08T07:00"),
        ("2026-12-06T10:00", None, "2026-12-08T07:00"),
        ("2026-12-07T10:00", None, "2026-12-08T07:00"),
    ],
)
def test_opening_respects_hours_sunday_and_closures(client, db, monkeypatch, moment, open_until, opens_at):
    db.add(ClinicClosure(date=date(2026, 12, 7), reason="Санітарний день"))
    db.commit()
    utc = lambda text: text and datetime.fromisoformat(text).replace(tzinfo=timezone.utc)  # noqa: E731
    monkeypatch.setattr(scheduling, "now", lambda: utc(moment))
    body = about(client)
    parse = lambda text: text and datetime.fromisoformat(text)  # noqa: E731
    assert (parse(body["open_until"]), parse(body["opens_at"])) == (utc(open_until), utc(opens_at))


# ---- найближчий вільний час (рядок над заголовком лендингу) ----


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


@pytest.fixture
def one_vet(client, world, db, monkeypatch):
    """Лише `world.vet` приймає; найкоротша його послуга — 30 хв (решту вимкнено). Повертає «зараз → next_free_at»."""
    for vet in db.query(User).filter(User.role == UserRole.VET, User.id != world.vet.id):
        vet.is_active = False
    for service in db.query(Service):
        service.is_active = service.id == world.service.id
    world.service.duration_minutes = 30
    db.commit()

    def free_at(moment: str):
        monkeypatch.setattr(scheduling, "now", lambda: utc(moment))
        value = about(client)["next_free_at"]
        return value and datetime.fromisoformat(value)

    return free_at


def book(db, world, starts: str, minutes: int):
    start = utc(starts)
    db.add(Appointment(pet_id=world.pet.id, vet_id=world.vet.id, service_id=world.service.id, starts_at=start,
                       ends_at=start + timedelta(minutes=minutes), status=AppointmentStatus.SCHEDULED))
    db.commit()


# 2026-12-04 — п'ятниця, за Києвом UTC+2; 05.12 — субота, 06.12 — неділя (вихідний)
def test_next_free_is_the_nearest_step_after_now(one_vet):
    assert one_vet("2026-12-04T13:20") == utc("2026-12-04T13:30")  # 15:20 → «сьогодні з 15:30»
    assert one_vet("2026-12-04T06:00") == utc("2026-12-04T07:00")  # до відкриття → з 9:00
    # 17:31 за Києвом: 30 хв до 18:00 уже не вміщаються → субота з 9:00
    assert one_vet("2026-12-04T15:31") == utc("2026-12-05T07:00")


def test_next_free_skips_busy_time(one_vet, db, world):
    book(db, world, "2026-12-04T13:30", 60)
    assert one_vet("2026-12-04T13:20") == utc("2026-12-04T14:30")
    # прийом, що вже скасовано, час не займає
    db.query(Appointment).update({"status": AppointmentStatus.CANCELLED})
    db.commit()
    assert one_vet("2026-12-04T13:20") == utc("2026-12-04T13:30")


def test_next_free_skips_closures_absences_and_sunday(one_vet, db, world):
    db.add(VetAbsence(vet_id=world.vet.id, date_from=date(2026, 12, 4), date_to=date(2026, 12, 4), reason="Навчання"))
    db.add(ClinicClosure(date=date(2026, 12, 5), reason="Санітарний день"))
    db.commit()
    # п'ятниця — лікар відсутній, субота — закрито, неділя — вихідний → понеділок з 9:00
    assert one_vet("2026-12-04T08:00") == utc("2026-12-07T07:00")


def test_no_free_time_for_14_days(one_vet, db, world):
    db.add(VetAbsence(vet_id=world.vet.id, date_from=date(2026, 12, 4), date_to=date(2026, 12, 17), reason="Відпустка"))
    db.commit()
    assert one_vet("2026-12-04T08:00") is None
    # лікар без жодної активної послуги не приймає
    db.query(VetAbsence).delete()
    db.query(Service).update({"is_active": False})
    db.commit()
    assert one_vet("2026-12-04T08:00") is None
