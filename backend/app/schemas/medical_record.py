from datetime import date, datetime
from decimal import Decimal
from typing import ClassVar

from pydantic import ConfigDict

from app.models import RecordType
from app.schemas.common import Id, InputModel, ORMModel, PatchModel, Str100, Str255, Str500, Text
from app.schemas.pet import Weight


class MedicalRecordCreate(InputModel):
    """Поля залежать від типу послуги прийому (`Service.record_type`): див. services/medical_records.py."""

    appointment_id: Id
    # діагноз (огляд) або результат/висновок (процедура)
    diagnosis: Str500 | None = None
    notes: Text | None = None
    complaints: Text | None = None
    examination: Text | None = None
    recommendations: Text | None = None
    # нова вага одразу стає вагою тварини
    weight_kg: Weight | None = None
    vaccine_name: Str255 | None = None
    vaccine_batch: Str100 | None = None
    next_vaccination_date: date | None = None
    follow_up_date: date | None = None
    needs_treatment_plan: bool = False


class MedicalRecordUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset(
        {
            "diagnosis",
            "notes",
            "complaints",
            "examination",
            "recommendations",
            "vaccine_name",
            "vaccine_batch",
            "next_vaccination_date",
            "follow_up_date",
            "weight_kg",
        }
    )

    diagnosis: Str500 | None = None
    notes: Text | None = None
    complaints: Text | None = None
    examination: Text | None = None
    recommendations: Text | None = None
    vaccine_name: Str255 | None = None
    vaccine_batch: Str100 | None = None
    next_vaccination_date: date | None = None
    follow_up_date: date | None = None
    needs_treatment_plan: bool | None = None
    weight_kg: Weight | None = None


class OwnerMedicalRecordRead(ORMModel):
    """Запис для власника: без `notes` — примітки лікаря лише для клініки.

    `extra="forbid"`: відповідь із `notes` під цю схему не підходить, тож у `Union` з
    `MedicalRecordRead` FastAPI однозначно обирає схему за тим, чи є в даних `notes`.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: int
    pet_id: int
    vet_id: int
    appointment_id: int | None
    record_type: RecordType
    diagnosis: str | None
    complaints: str | None
    examination: str | None
    recommendations: str | None
    weight_kg: Decimal | None
    vaccine_name: str | None
    vaccine_batch: str | None
    next_vaccination_date: date | None
    follow_up_date: date | None
    needs_treatment_plan: bool
    created_at: datetime


class MedicalRecordRead(OwnerMedicalRecordRead):
    """Запис для лікаря й адміністратора: разом із примітками лікаря."""

    notes: str | None
