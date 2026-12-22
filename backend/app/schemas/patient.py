from datetime import datetime

from pydantic import BaseModel

from app.services.patients import PatientStatus
from app.schemas.common import ORMModel, Page
from app.schemas.pet import PetRead


class LastVisit(ORMModel):
    starts_at: datetime
    service: str | None


class Patient(BaseModel):
    pet: PetRead
    last_visit: LastVisit | None
    on_treatment: bool
    vaccination_soon: bool
    # обчислюється при кожному запиті, не зберігається
    status: PatientStatus


class PatientPage(Page[Patient]):
    # у всій клініці, без урахування пошуку й фільтра
    pets_total: int
    owners_total: int


class Attention(BaseModel):
    """Лічильники «потрібні дії» лікаря; total — на дзвіночку, unclosed_appointments — на вкладці «Розклад»."""

    unclosed_appointments: int
    patients_need_plan: int
    missed_procedures: int
    total: int
