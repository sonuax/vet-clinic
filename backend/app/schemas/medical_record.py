from datetime import datetime
from decimal import Decimal
from typing import ClassVar

from app.schemas.common import Id, InputModel, ORMModel, PatchModel, Str500, Text
from app.schemas.pet import Weight


class MedicalRecordCreate(InputModel):
    # запис створюється лише із прийому свого лікаря; тварина береться з прийому
    appointment_id: Id
    diagnosis: Str500
    notes: Text | None = None
    complaints: Text | None = None
    examination: Text | None = None
    recommendations: Text | None = None
    # нова вага одразу стає вагою тварини
    weight_kg: Weight | None = None


class MedicalRecordUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"notes", "complaints", "examination", "recommendations"})

    diagnosis: Str500 | None = None
    notes: Text | None = None
    complaints: Text | None = None
    examination: Text | None = None
    recommendations: Text | None = None


class MedicalRecordRead(ORMModel):
    id: int
    pet_id: int
    vet_id: int
    appointment_id: int | None
    diagnosis: str
    notes: str | None
    complaints: str | None
    examination: str | None
    recommendations: str | None
    weight_kg: Decimal | None
    created_at: datetime
