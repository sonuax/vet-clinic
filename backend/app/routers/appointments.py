import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import AwareDatetime

from app.core.deps import AdminUser, CurrentUser, DbSession, PageParams, PathId, QueryId
from app.models import AppointmentStatus
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentRead,
    AppointmentUpdate,
    AvailableSlots,
)
from app.schemas.common import MAX_ID, Page
from app.services import appointments, reminders, scheduling

router = APIRouter(prefix="/appointments", tags=["appointments"])


@router.get("", response_model=Page[AppointmentRead])
def list_appointments(
    db: DbSession,
    actor: CurrentUser,
    page: PageParams,
    pet_id: QueryId = None,
    vet_id: QueryId = None,
    status: AppointmentStatus | None = None,
    date_from: AwareDatetime | None = None,
    date_to: AwareDatetime | None = None,
):
    return appointments.list_appointments(
        db,
        actor,
        pet_id=pet_id,
        vet_id=vet_id,
        status=status,
        date_from=date_from,
        date_to=date_to,
        limit=page.limit,
        offset=page.offset,
    )


@router.post("", response_model=AppointmentRead, status_code=201)
def create_appointment(data: AppointmentCreate, db: DbSession, actor: CurrentUser):
    appointment = appointments.create_appointment(db, actor, data)
    db.commit()
    return appointment


# має бути оголошений раніше за /{appointment_id}
@router.get("/available-slots", response_model=AvailableSlots)
def available_slots(
    db: DbSession,
    actor: CurrentUser,
    vet_id: Annotated[int, Query(ge=1, le=MAX_ID)],
    service_id: Annotated[int, Query(ge=1, le=MAX_ID)],
    day: Annotated[dt.date, Query(alias="date", ge=dt.date(2000, 1, 1), le=dt.date(9000, 1, 1))],
):
    return scheduling.available_slots(db, vet_id, day, service_id)


@router.get("/{appointment_id}", response_model=AppointmentRead)
def get_appointment(appointment_id: PathId, db: DbSession, actor: CurrentUser):
    return appointments.get_appointment(db, actor, appointment_id)


@router.patch("/{appointment_id}", response_model=AppointmentRead)
def update_appointment(
    appointment_id: PathId, data: AppointmentUpdate, db: DbSession, actor: CurrentUser
):
    appointment = appointments.update_appointment(db, actor, appointment_id, data)
    db.commit()
    # після commit: власник отримує звістку про скасування чи передачу одразу, а не за розкладом
    reminders.send_notices(db, appointment_id=appointment.id)
    return appointment


@router.delete("/{appointment_id}", status_code=204)
def delete_appointment(appointment_id: PathId, db: DbSession, actor: AdminUser) -> None:
    appointments.delete_appointment(db, actor, appointment_id)
    db.commit()
