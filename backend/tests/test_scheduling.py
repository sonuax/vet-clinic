"""Граничні випадки розкладу. Січень: Київ = UTC+2. «Зараз» — 01.12.2026 10:00 за Києвом."""

from datetime import datetime

import pytest

from app.services import scheduling

DAY = "2027-01-11"
URL = "/api/appointments"


def at(clock, day=DAY, offset="+02:00"):
    return f"{day}T{clock}:00{offset}"


def book(client, world, clock, *, role="owner", day=DAY, vet=None, **extra):
    data = {
        "pet_id": world.pet.id,
        "vet_id": (vet or world.vet).id,
        "service_id": world.service.id,  # 30 хв
        "starts_at": at(clock, day),
    } | extra
    return client.post(URL, json=data, headers=world.auth[role])


def patch(client, world, appointment_id, body, role="vet"):
    return client.patch(f"{URL}/{appointment_id}", json=body, headers=world.auth[role])


def slots(client, world, day=DAY, vet=None, service=None):
    params = {
        "vet_id": (vet or world.vet).id,
        "service_id": (service or world.service).id,
        "date": day,
    }
    response = client.get(f"{URL}/available-slots", params=params, headers=world.auth["owner"])
    assert response.status_code == 200, response.text
    return [slot["starts_at"][11:16] for slot in response.json()["slots"]]


@pytest.mark.parametrize("clock", ["09:30", "10:30"])
def test_back_to_back_is_allowed(client, world, clock):
    assert book(client, world, "10:00").status_code == 201
    assert book(client, world, clock).status_code == 201


@pytest.mark.parametrize("clock", ["09:45", "10:00", "10:15"])
def test_overlap_gets_409_with_explanation(client, world, clock):
    book(client, world, "10:00")
    response = book(client, world, clock)
    assert response.status_code == 409
    assert "11.01.2027 10:00–10:30" in response.json()["detail"]


def test_overlap_when_new_appointment_contains_existing(client, world):
    book(client, world, "10:00")
    response = book(client, world, "09:45", role="vet", ends_at=at("11:00"))
    assert response.status_code == 409


def test_other_vet_and_cancelled_do_not_block(client, world):
    first = book(client, world, "10:00").json()["id"]
    other = book(client, world, "10:00", role="admin", vet=world.other_vet, pet_id=world.other_pet.id)
    assert other.status_code == 201
    patch(client, world, first, {"status": "CANCELLED"}, role="owner")
    assert book(client, world, "10:00").status_code == 201
    # повернути скасований прийом на вже зайнятий час не можна
    assert patch(client, world, first, {"status": "SCHEDULED"}).status_code == 409


@pytest.mark.parametrize(
    "clock,expected",
    [("08:45", 422), ("09:00", 201), ("17:30", 201), ("17:45", 422), ("18:00", 422)],
)
def test_working_day_boundaries(client, world, clock, expected):
    assert book(client, world, clock).status_code == expected


def test_cannot_run_into_next_day(client, world):
    response = book(client, world, "17:00", role="admin", ends_at=at("09:30", "2027-01-12"))
    assert response.status_code == 422


def test_hours_are_clinic_local_time(client, world):
    # 07:00 UTC = 09:00 за Києвом узимку
    assert book(client, world, "07:00", starts_at=f"{DAY}T07:00:00Z").status_code == 201
    # улітку зсув +3, тож 06:00 UTC = 09:00
    assert book(client, world, "06:00", starts_at="2027-07-12T06:00:00Z").status_code == 201
    assert book(client, world, "06:00", starts_at="2027-01-12T06:00:00Z").status_code == 422


@pytest.mark.parametrize("start", [at("10:05"), f"{DAY}T10:00:30+02:00"])
def test_start_must_be_on_the_grid(client, world, start):
    assert book(client, world, "10:00", starts_at=start).status_code == 422


@pytest.mark.parametrize(
    "clock,expected", [("09:45", 422), ("10:00", 422), ("10:15", 201)]
)
def test_past_and_present_are_rejected(client, world, clock, expected):
    assert book(client, world, clock, day="2026-12-01").status_code == expected


def test_owner_cannot_choose_duration(client, world):
    assert book(client, world, "10:00", ends_at=at("10:01")).status_code == 422
    assert book(client, world, "10:00", service_id=None, ends_at=at("10:30")).status_code == 422


def test_reschedule_checks_but_ignores_itself(client, world):
    first = book(client, world, "10:00").json()["id"]
    book(client, world, "11:00")
    assert patch(client, world, first, {"starts_at": at("10:15")}).status_code == 200
    assert patch(client, world, first, {"starts_at": at("10:45")}).status_code == 409
    assert patch(client, world, first, {"starts_at": at("17:45")}).status_code == 422
    assert patch(client, world, first, {"starts_at": at("10:00", "2026-11-02")}).status_code == 422


def test_changing_vet_or_service_checks_schedule(client, world):
    first = book(client, world, "10:00").json()["id"]
    other = book(
        client, world, "10:00", role="admin", vet=world.other_vet, pet_id=world.other_pet.id
    ).json()["id"]
    assert patch(client, world, other, {"vet_id": world.vet.id}, "admin").status_code == 409
    book(client, world, "10:30")
    services = client.get("/api/services", headers=world.auth["vet"]).json()["items"]
    hour = next(s["id"] for s in services if s["duration_minutes"] == 60)
    assert patch(client, world, first, {"service_id": hour}).status_code == 409


def test_past_appointment_can_still_be_completed(client, world, monkeypatch):
    first = book(client, world, "10:00").json()["id"]
    later = datetime.fromisoformat(at("12:00", "2027-02-01"))
    monkeypatch.setattr(scheduling, "now", lambda: later)
    response = patch(client, world, first, {"status": "COMPLETED", "reason": "Виконано"})
    assert response.status_code == 200
    # завершений прийом не повертається в заплановані (409; раніше відхилявся як минулий час — 422)
    assert patch(client, world, first, {"status": "SCHEDULED"}).status_code == 409


def test_slots_of_empty_day(client, world):
    result = slots(client, world)
    assert result[0] == "09:00" and result[-1] == "17:30"
    assert len(result) == 35


def test_slots_around_appointment(client, world):
    book(client, world, "10:00")
    result = slots(client, world)
    assert {"09:30", "10:30"} <= set(result)
    assert not {"09:45", "10:00", "10:15"} & set(result)
    assert "10:00" in slots(client, world, vet=world.other_vet)


def test_slots_depend_on_service_duration(client, world):
    services = client.get("/api/services", headers=world.auth["vet"]).json()["items"]
    long = next(s for s in services if s["duration_minutes"] == 60)
    book(client, world, "10:00")
    params = {"vet_id": world.vet.id, "service_id": long["id"], "date": DAY}
    body = client.get(f"{URL}/available-slots", params=params, headers=world.auth["vet"]).json()
    starts = [slot["starts_at"][11:16] for slot in body["slots"]]
    assert starts[0] == "09:00" and starts[1] == "10:30" and starts[-1] == "17:00"


def test_every_offered_slot_can_be_booked_edges(client, world):
    result = slots(client, world)
    assert book(client, world, result[0]).status_code == 201
    assert book(client, world, result[-1]).status_code == 201


def test_slots_today_and_past(client, world):
    assert slots(client, world, day="2026-12-01")[0] == "10:15"
    assert slots(client, world, day="2026-11-30") == []


@pytest.mark.parametrize(
    "change", [{"vet_id": 999999}, {"service_id": 999999}, {"date": "tomorrow"}, {"date": None}]
)
def test_slots_bad_input(client, world, change):
    params = {"vet_id": world.vet.id, "service_id": world.service.id, "date": DAY} | change
    params = {key: value for key, value in params.items() if value is not None}
    response = client.get(f"{URL}/available-slots", params=params, headers=world.auth["owner"])
    assert response.status_code == 422


@pytest.mark.parametrize("clock", ["09:45", "10:00", "10:15"])
def test_pet_cannot_be_at_two_vets_at_once(client, world, clock):
    book(client, world, "10:00")
    response = book(client, world, clock, vet=world.other_vet)
    assert response.status_code == 409
    assert response.json()["detail"].startswith("Тварина")


def test_pet_back_to_back_with_another_vet(client, world):
    book(client, world, "10:00")
    assert book(client, world, "10:30", vet=world.other_vet).status_code == 201


def test_pet_overlap_on_reschedule_and_revive(client, world):
    first = book(client, world, "10:00").json()["id"]
    second = book(client, world, "11:00", vet=world.other_vet).json()["id"]
    # адміністратор бачить усе: після скасування першого прийому тварина вже не пацієнт лікаря vet
    assert patch(client, world, second, {"starts_at": at("10:15")}, "admin").status_code == 409
    patch(client, world, first, {"status": "CANCELLED"}, "admin")
    assert patch(client, world, second, {"starts_at": at("10:15")}, "admin").status_code == 200
    assert patch(client, world, first, {"status": "SCHEDULED"}, "admin").status_code == 409


def test_sunday_is_closed(client, world):
    sunday = "2027-01-17"
    response = book(client, world, "10:00", day=sunday)
    assert response.status_code == 422 and "вихідний" in response.json()["detail"]
    assert slots(client, world, day=sunday) == []
    assert book(client, world, "10:00", day="2027-01-16").status_code == 201
    first = book(client, world, "10:00").json()["id"]
    assert patch(client, world, first, {"starts_at": at("10:00", sunday)}).status_code == 422
