from datetime import datetime, time
from decimal import Decimal
from typing import Annotated, ClassVar

from pydantic import AfterValidator, AwareDatetime, Field

from app.models import MissedPolicy, PrescriptionKind, TreatmentPlace
from app.schemas.common import Id, InputModel, ORMModel, PatchModel, Str100, Str255, Str500, Text
from app.schemas.drug import DrugBrief
from app.schemas.treatment import PrescriptionCreate

TemplateName = Annotated[Str255, AfterValidator(lambda value: " ".join(value.split()))]


class RecordTemplateFields(InputModel):
    """Текстові поля медичного запису; вага й дати в шаблон не потрапляють."""

    complaints: Text | None = None
    examination: Text | None = None
    diagnosis: Str500 | None = None
    recommendations: Text | None = None
    notes: Text | None = None
    vaccine_name: Str255 | None = None
    vaccine_batch: Str100 | None = None


class RecordTemplateCreate(InputModel):
    name: TemplateName
    # null — для всіх послуг
    service_id: Id | None = None
    fields: RecordTemplateFields
    needs_treatment_plan: bool = False
    # шаблон плану для «Призначити лікування» після збереження запису (лише з needs_treatment_plan)
    plan_template_id: Id | None = None


class TemplateUpdate(PatchModel):
    name: TemplateName | None = None
    # деактивація замість видалення
    is_active: bool | None = None


class RecordTemplateRead(ORMModel):
    id: int
    name: str
    service_id: int | None
    service_name: str | None
    fields: dict[str, str]
    needs_treatment_plan: bool
    # лише активний шаблон плану
    plan_template_id: int | None = Field(validation_alias="active_plan_template_id")
    plan_template_name: str | None
    created_by_id: int
    created_by_name: str
    created_at: datetime
    is_active: bool


class PlanTemplateCreate(InputModel):
    """З поточних призначень форми плану: дата першої дози стає годиною й зсувом у днях від сьогодні."""

    name: TemplateName
    title: Str255
    service_id: Id | None = None
    prescriptions: list[PrescriptionCreate] = Field(min_length=1, max_length=50)


class PlanTemplateUpdate(TemplateUpdate):
    nullable: ClassVar[frozenset[str]] = frozenset()

    title: Str255 | None = None


class PlanTemplateItemRead(ORMModel):
    kind: PrescriptionKind
    name: str
    drug_id: int | None
    drug: DrugBrief | None
    dosage: str | None
    dose_mg_per_kg: Decimal | None
    place: TreatmentPlace
    interval_hours: int | None
    duration_days: int | None
    first_dose_time: time
    first_dose_day_offset: int
    on_missed: MissedPolicy
    unmarked_alert: bool
    unmarked_threshold: int
    notes: str | None
    position: int


class PlanTemplateRead(ORMModel):
    id: int
    name: str
    title: str
    service_id: int | None
    service_name: str | None
    created_by_id: int
    created_by_name: str
    created_at: datetime
    is_active: bool
    items: list[PlanTemplateItemRead]


class PlanTemplateApply(InputModel):
    pet_id: Id


class AppliedPrescription(ORMModel):
    """Призначення для форми плану: ті самі поля, що PrescriptionCreate, плюс доза під вагу тварини."""

    kind: PrescriptionKind
    name: str
    drug_id: int | None
    drug: DrugBrief | None
    dosage: str | None
    dose_mg_per_kg: Decimal | None
    place: TreatmentPlace
    on_missed: MissedPolicy
    interval_hours: int | None
    duration_days: int | None
    first_dose_at: AwareDatetime
    notes: str | None
    unmarked_alert: bool
    unmarked_threshold: int
    # доза за вагою, перерахована під цю тварину (те саме округлення, що в графіку)
    dose_mg: Decimal | None
    # час першої дози вже минув — перенесено на наступний день
    shifted: bool


class AppliedPlan(ORMModel):
    title: str
    prescriptions: list[AppliedPrescription]
