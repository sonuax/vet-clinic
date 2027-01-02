from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, computed_field

from app.models import PrescriptionKind, ProcedureStatus, TreatmentPlace, UserRole
from app.schemas.common import Id, InputModel, ORMModel
from app.schemas.drug import AllergenMatch, DrugBrief
from app.schemas.hospital import HospitalEstimate, HospitalInput
from app.schemas.treatment import PrescriptionCreate
from app.services.treatment_schedule import dose_formula


class Dose(ORMModel):
    dose_mg: Decimal | None
    dose_weight_kg: Decimal | None = Field(exclude=True)
    dose_mg_per_kg: Decimal | None = Field(exclude=True)

    @computed_field
    @property
    def dose_formula(self) -> str | None:
        return dose_formula(self.dose_weight_kg, self.dose_mg_per_kg, self.dose_mg)


class ProcedureRead(Dose):
    id: int
    plan_id: int
    pet_id: int
    prescription_id: int | None
    name: str
    dosage: str | None
    scheduled_at: datetime
    status: ProcedureStatus
    completed_at: datetime | None
    rescheduled: bool
    # додана в кінець курсу замість пропущеної процедури з цим id
    replaces_id: int | None
    place: TreatmentPlace
    # тип призначення: щеплення відмічає лікар, навіть якщо place = HOME
    kind: PrescriptionKind | None
    # хто відмітив: ім'я й роль (власник чи лікар)
    completed_by_name: str | None
    completed_by_role: UserRole | None
    # план скасовано або завершено достроково: відмітки вже не змінюються
    plan_closed: bool


class ProcedureMark(InputModel):
    status: Literal[ProcedureStatus.PLANNED, ProcedureStatus.DONE, ProcedureStatus.SKIPPED]  # PLANNED скасовує відмітку
    completed_at: AwareDatetime | None = None


class UnmarkedAlert(BaseModel):
    """Банер на головній власника: серія невідмічених доз «вдома» досягла порогу з призначення."""

    pet_id: int
    pet_name: str
    plan_id: int
    prescription_id: int
    name: str
    count: int
    procedure_ids: list[int]


class PreviewRequest(InputModel):
    pet_id: Id
    prescriptions: list[PrescriptionCreate] = Field(min_length=1, max_length=50)
    # дати стаціонару з форми; без них — типові з процедур «у стаціонарі»
    hospital: HospitalInput | None = None


class PreviewItem(Dose):
    prescription_id: int | None
    prescription_index: int | None
    name: str
    dosage: str | None
    scheduled_at: datetime
    rescheduled: bool


class ConflictItem(ORMModel):
    prescription_id: int | None
    prescription_index: int | None
    name: str
    scheduled_at: datetime


class Conflict(ORMModel):
    first: ConflictItem
    second: ConflictItem
    gap_minutes: int
    move: ConflictItem
    suggested_at: datetime | None
    shift_minutes: int | None


class PreviewDrug(ORMModel):
    """Склад препарату з довідника для призначення з drug_id і збіги з алергіями тварини."""

    prescription_index: int
    drug: DrugBrief
    matches: list[AllergenMatch]


class PreviewResponse(ORMModel):
    procedures: list[PreviewItem]
    conflicts: list[Conflict]
    warnings: list[str]
    drugs: list[PreviewDrug]
    # є призначення «у стаціонарі»: дати, орієнтовні доби й вартість
    hospital: HospitalEstimate | None = None
