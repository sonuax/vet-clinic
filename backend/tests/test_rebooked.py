"""«Обрати інший час» після скасування клінікою зникає, коли власник уже записався повторно (поле rebooked)."""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.models import Appointment, Reminder, ReminderKind, Service

DAY = "2027-01-11"  # понеділок


def book(client, world, hour, service=None):
    body = {
        "pet_id": world.pet.id,
        "vet_id": world.vet.id,
        "service_id": (service or world.service).id,
        "starts_at": f"{DAY}T{hour:02d}:00:00Z",
    }
    response = client.post("/api/appointments", json=body, headers=world.auth["owner"])
    assert response.status_code == 201, response.text
    return response.json()["id"]


def cancel(client, world, appointment, status="CANCELLED_BY_CLINIC", role="admin"):
    body = {"status": status} | ({"cancel_reason": "Лікар захворів"} if status == "CANCELLED_BY_CLINIC" else {})
    response = client.patch(f"/api/appointments/{appointment}", json=body, headers=world.auth[role])
    assert response.status_code == 200, response.text


def after_cancel(db, rebook, cancelled):
    """У тесті все йде в одній транзакції, і now() у базі однаковий: повторний запис «створюємо» на хвилину пізніше."""
    notice = db.scalar(select(Reminder).where(Reminder.appointment_id == cancelled, Reminder.kind == ReminderKind.VISIT_CANCELLED))
    db.get(Appointment, rebook).created_at = notice.created_at + timedelta(minutes=1)
    db.commit()


def notice(client, world, appointment):
    items = client.get("/api/reminders?limit=100", headers=world.auth["owner"]).json()["items"]
    [item] = [
        item
        for item in items
        if item["kind"] == "VISIT_CANCELLED" and item["appointment_id"] == appointment and item["channel"] == "IN_APP"
    ]
    return item


def test_without_rebooking_button_stays(client, world, db):
    appointment = book(client, world, 10)
    cancel(client, world, appointment)
    assert notice(client, world, appointment)["rebooked"] is False


def test_rebooking_same_pet_and_service_hides_button(client, world, db):
    appointment = book(client, world, 10)
    cancel(client, world, appointment)
    after_cancel(db, book(client, world, 11), appointment)
    assert notice(client, world, appointment)["rebooked"] is True


def test_cancelled_rebooking_brings_button_back(client, world, db):
    appointment = book(client, world, 10)
    cancel(client, world, appointment)
    rebook = book(client, world, 11)
    after_cancel(db, rebook, appointment)
    cancel(client, world, rebook, status="CANCELLED", role="owner")
    assert notice(client, world, appointment)["rebooked"] is False


def test_booking_other_service_keeps_button(client, world, db):
    other = Service(name="Аналізи крові", price=Decimal("300"), duration_minutes=30)
    db.add(other)
    db.flush()
    world.vet.provided_services.append(other)
    db.commit()
    appointment = book(client, world, 10)
    cancel(client, world, appointment)
    after_cancel(db, book(client, world, 11, service=other), appointment)
    assert notice(client, world, appointment)["rebooked"] is False


def test_appointment_booked_before_cancellation_does_not_count(client, world, db):
    # запис, зроблений ще до скасування, — не повторний: кнопка лишається
    earlier = book(client, world, 11)
    appointment = book(client, world, 10)
    cancel(client, world, appointment)
    db.get(Appointment, earlier).created_at = notice_created(db, appointment) - timedelta(minutes=1)
    db.commit()
    assert notice(client, world, appointment)["rebooked"] is False


def notice_created(db, appointment):
    return db.scalar(
        select(Reminder.created_at).where(Reminder.appointment_id == appointment, Reminder.kind == ReminderKind.VISIT_CANCELLED)
    )
