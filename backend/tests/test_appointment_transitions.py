"""Заборонені й дозволені переходи статусу прийому через PATCH /appointments/{id}."""

from datetime import timedelta

import pytest

from app.models import Appointment, AppointmentStatus as S
from tests.conftest import TEST_NOW

PAST = TEST_NOW - timedelta(hours=2)  # той самий день клініки, прийом уже минув
FUTURE = "2026-12-03T09:00:00Z"  # четвер, робочий час
CANCEL_DONE = "Завершений прийом не можна скасувати"
REOPEN_DONE = "Завершений прийом не можна повернути в заплановані: створіть новий запис"
COMPLETE_CANCELLED = "Скасований прийом не можна позначити завершеним"


def visit(db, world, status, start=PAST):
    appointment = Appointment(
        pet_id=world.pet.id, vet_id=world.vet.id, service_id=world.service.id,
        starts_at=start, ends_at=start + timedelta(minutes=30), status=status,
    )
    db.add(appointment)
    db.commit()
    return appointment


def patch(client, world, appointment, role, body):
    return client.patch(f"/api/appointments/{appointment.id}", json=body, headers=world.auth[role])


FORBIDDEN = [
    (S.COMPLETED, {"status": "CANCELLED"}, CANCEL_DONE),
    (S.COMPLETED, {"status": "CANCELLED_BY_CLINIC", "cancel_reason": "Лікар захворів"}, CANCEL_DONE),
    (S.COMPLETED, {"status": "SCHEDULED"}, REOPEN_DONE),
    (S.COMPLETED, {"status": "SCHEDULED", "starts_at": FUTURE}, REOPEN_DONE),
    (S.CANCELLED, {"status": "COMPLETED"}, COMPLETE_CANCELLED),
]


@pytest.mark.parametrize("role", ["admin", "vet"])
@pytest.mark.parametrize("start,body,message", FORBIDDEN)
def test_forbidden_transition(client, db, world, role, start, body, message):
    appointment = visit(db, world, start)
    response = patch(client, world, appointment, role, body)
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == message
    db.refresh(appointment)
    assert appointment.status == start and appointment.starts_at == PAST


def test_owner_cannot_cancel_completed(client, db, world):
    # власник і раніше отримував 409: скасувати можна лише запланований прийом
    appointment = visit(db, world, S.COMPLETED)
    assert patch(client, world, appointment, "owner", {"status": "CANCELLED"}).status_code == 409


ALLOWED = [
    ("vet", S.NO_SHOW, {"status": "SCHEDULED"}),  # зняти помилкову неявку в день прийому
    ("vet", S.NO_SHOW, {"status": "COMPLETED"}),
    ("vet", S.COMPLETED, {"status": "NO_SHOW"}),  # медичного запису немає
    ("vet", S.CANCELLED, {"status": "SCHEDULED", "starts_at": FUTURE}),
    ("admin", S.CANCELLED, {"status": "SCHEDULED", "starts_at": FUTURE}),
    ("admin", S.NO_SHOW, {"status": "CANCELLED"}),
    ("admin", S.CANCELLED, {"status": "NO_SHOW"}),
    ("admin", S.SCHEDULED, {"status": "COMPLETED"}),
    ("vet", S.SCHEDULED, {"status": "NO_SHOW"}),
]


@pytest.mark.parametrize("role,start,body", ALLOWED)
def test_other_transitions_unchanged(client, db, world, role, start, body):
    appointment = visit(db, world, start)
    response = patch(client, world, appointment, role, body)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == body["status"]
