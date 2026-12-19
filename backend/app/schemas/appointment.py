from datetime import datetime
from typing import ClassVar

from pydantic import AwareDatetime

from app.models import AppointmentStatus
from app.schemas.common import Id, InputModel, ORMModel, PatchModel, Str500


class AppointmentCreate(InputModel):
    pet_id: Id
    vet_id: Id
    service_id: Id | None = None
    starts_at: AwareDatetime
    # якщо не вказано, обчислюється з тривалості послуги
    ends_at: AwareDatetime | None = None
    reason: Str500 | None = None


class AppointmentUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"service_id", "reason"})

    vet_id: Id | None = None
    service_id: Id | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    status: AppointmentStatus | None = None
    reason: Str500 | None = None


class AppointmentRead(ORMModel):
    id: int
    pet_id: int
    vet_id: int
    service_id: int | None
    starts_at: datetime
    ends_at: datetime
    status: AppointmentStatus
    reason: str | None
