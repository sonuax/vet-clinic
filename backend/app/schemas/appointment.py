import datetime as dt
from datetime import datetime
from typing import Annotated, ClassVar

from pydantic import AfterValidator, AwareDatetime, BaseModel

from app.models import AppointmentStatus
from app.schemas.common import Id, InputModel, ORMModel, PatchModel, Str255, Str500


def reasonable_year(value: datetime) -> datetime:
    # на межі діапазону datetime переведення між поясами переповнюється
    if not 2000 <= value.year <= 9000:
        raise ValueError("Некоректний рік")
    return value


Moment = Annotated[AwareDatetime, AfterValidator(reasonable_year)]


class AppointmentCreate(InputModel):
    pet_id: Id
    vet_id: Id
    service_id: Id | None = None
    starts_at: Moment
    # якщо не вказано, обчислюється з тривалості послуги
    ends_at: Moment | None = None
    reason: Str500 | None = None


class AppointmentUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"service_id", "reason"})

    vet_id: Id | None = None
    service_id: Id | None = None
    starts_at: Moment | None = None
    ends_at: Moment | None = None
    status: AppointmentStatus | None = None
    reason: Str500 | None = None
    # обов'язкова разом зі статусом CANCELLED_BY_CLINIC
    cancel_reason: Str255 | None = None


class AppointmentRead(ORMModel):
    id: int
    pet_id: int
    vet_id: int
    service_id: int | None
    starts_at: datetime
    ends_at: datetime
    status: AppointmentStatus
    reason: str | None
    cancel_reason: str | None


class Slot(BaseModel):
    starts_at: datetime
    ends_at: datetime


class AvailableSlots(BaseModel):
    vet_id: int
    service_id: int
    date: dt.date
    duration_minutes: int
    slots: list[Slot]
    # чому слотів немає: клініка зачинена або лікар відсутній
    note: str | None = None
