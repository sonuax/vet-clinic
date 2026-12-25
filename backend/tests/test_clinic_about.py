"""Відкриті дані про клініку для лендингу (`GET /clinic/about`, без токена)."""

from datetime import date, datetime, timezone

import pytest

from app.models import ClinicClosure, Service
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
    assert set(body) == {"services", "vets", "open_until", "opens_at"}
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
