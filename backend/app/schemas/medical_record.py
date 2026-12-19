from datetime import datetime
from typing import ClassVar

from app.schemas.common import Id, InputModel, ORMModel, PatchModel, Str500, Text


class MedicalRecordCreate(InputModel):
    pet_id: Id
    appointment_id: Id | None = None
    diagnosis: Str500
    notes: Text | None = None


class MedicalRecordUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"notes"})

    diagnosis: Str500 | None = None
    notes: Text | None = None


class MedicalRecordRead(ORMModel):
    id: int
    pet_id: int
    vet_id: int
    appointment_id: int | None
    diagnosis: str
    notes: str | None
    created_at: datetime
