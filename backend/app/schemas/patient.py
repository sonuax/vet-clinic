from datetime import datetime

from pydantic import BaseModel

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


class PatientPage(Page[Patient]):
    # у всій клініці, без урахування пошуку й фільтра
    pets_total: int
    owners_total: int
