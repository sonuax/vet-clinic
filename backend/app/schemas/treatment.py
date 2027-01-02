from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, ClassVar

from pydantic import AwareDatetime, Field, model_validator

from app.models import MissedPolicy, PrescriptionKind, TreatmentPlace, TreatmentPlanStatus
from app.schemas.common import Id, InputModel, ORMModel, PatchModel, Str100, Str255, Text
from app.schemas.drug import DrugBrief
from app.schemas.hospital import HospitalInput, HospitalStayDetails

IntervalHours = Annotated[int, Field(gt=0, le=8760)]
DurationDays = Annotated[int, Field(gt=0, le=3650)]

DoseRate = Annotated[Decimal, Field(gt=0, le=10000, max_digits=8, decimal_places=3)]
# «Нагадати власнику, якщо не відмічає»: після 1–3 невідмічених доз поспіль; діє лише для place = HOME
UnmarkedThreshold = Annotated[int, Field(ge=1, le=3)]


class PrescriptionCreate(InputModel):
    kind: PrescriptionKind
    name: Str255
    # препарат з довідника (лише для препарату чи вакцинації); null — призначення без довідника
    drug_id: Id | None = None
    dosage: Str100 | None = None
    dose_mg_per_kg: DoseRate | None = None
    place: TreatmentPlace | None = None
    on_missed: MissedPolicy = MissedPolicy.NONE
    interval_hours: IntervalHours | None = None
    duration_days: DurationDays | None = None
    first_dose_at: AwareDatetime
    notes: Text | None = None
    unmarked_alert: bool = False
    unmarked_threshold: UnmarkedThreshold = 2

    @model_validator(mode="after")
    def default_place(self):
        """За замовчуванням — вдома для будь-якого типу. Вакцинація «у стаціонарі» не буває: місце для неї
        не обирається (щеплення робить і відмічає лікар), тож CLINIC, наприклад зі старого шаблону, стає HOME."""
        if self.place is None or self.kind == PrescriptionKind.VACCINATION:
            self.place = TreatmentPlace.HOME
        return self


# лікар підтверджує, що перевірив склад препаратів щодо алергій тварини; у базі не зберігається
CompositionChecked = Annotated[bool, Field(description="Склад препаратів перевірено щодо алергій тварини")]


class PrescriptionAdd(PrescriptionCreate):
    """Призначення до наявного плану."""

    composition_checked: CompositionChecked = False


class PrescriptionUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset(
        {"drug_id", "dosage", "dose_mg_per_kg", "interval_hours", "duration_days", "notes"}
    )

    kind: PrescriptionKind | None = None
    name: Str255 | None = None
    drug_id: Id | None = None
    dosage: Str100 | None = None
    dose_mg_per_kg: DoseRate | None = None
    place: TreatmentPlace | None = None
    interval_hours: IntervalHours | None = None
    duration_days: DurationDays | None = None
    first_dose_at: AwareDatetime | None = None
    on_missed: MissedPolicy | None = None
    notes: Text | None = None
    unmarked_alert: bool | None = None
    unmarked_threshold: UnmarkedThreshold | None = None
    composition_checked: CompositionChecked = False


class PrescriptionRead(ORMModel):
    id: int
    plan_id: int
    kind: PrescriptionKind
    name: str
    drug_id: int | None
    # коротко про препарат з довідника: склад і групи алергенів
    drug: DrugBrief | None
    dosage: str | None
    dose_mg_per_kg: Decimal | None
    place: TreatmentPlace
    on_missed: MissedPolicy
    interval_hours: int | None
    duration_days: int | None
    first_dose_at: datetime
    notes: str | None
    unmarked_alert: bool
    unmarked_threshold: int


class TreatmentPlanCreate(InputModel):
    # план створюється лише з медичного запису, тварина береться із запису
    medical_record_id: Id
    title: Str255
    description: Text | None = None
    start_date: date
    end_date: date | None = None
    prescriptions: list[PrescriptionCreate] = Field(default_factory=list, max_length=50)
    composition_checked: CompositionChecked = False
    # дати стаціонару, якщо є призначення «у стаціонарі»; без них — типові (services/hospital.defaults)
    hospital: HospitalInput | None = None


class TreatmentPlanUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"description", "end_date"})

    title: Str255 | None = None
    description: Text | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: TreatmentPlanStatus | None = None
    # обов'язкова разом зі статусом COMPLETED (дострокове завершення)
    close_reason: Str255 | None = None


class TreatmentPlanRead(ORMModel):
    id: int
    pet_id: int
    vet_id: int
    medical_record_id: int | None
    title: str
    description: str | None
    start_date: date
    end_date: date | None
    status: TreatmentPlanStatus
    # не порожня лише в плану, завершеного лікарем достроково
    close_reason: str | None
    prescriptions: list[PrescriptionRead]
    # стаціонар за призначеннями «у стаціонарі» (власник бачить його лише тут)
    hospital_stay: HospitalStayDetails | None
