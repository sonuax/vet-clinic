import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import Id, InputModel, ORMModel, Str255

Day = Annotated[dt.date, Field(ge=dt.date(2000, 1, 1), le=dt.date(2100, 12, 31))]


class ClosureCreate(InputModel):
    date: Day
    reason: Str255


class ClosureRead(ORMModel):
    id: int
    date: dt.date
    reason: str


class AbsenceCreate(InputModel):
    # лікар створює лише для себе і може не вказувати vet_id
    vet_id: Id | None = None
    date_from: Day
    date_to: Day
    reason: Str255

    @model_validator(mode="after")
    def ordered(self):
        if self.date_to < self.date_from:
            raise ValueError("Кінець відсутності раніше за початок")
        return self


class VetName(ORMModel):
    id: int
    full_name: str
    specialization: str | None


class AbsenceRead(ORMModel):
    id: int
    vet_id: int
    vet: VetName
    date_from: dt.date
    date_to: dt.date
    reason: str


class AffectedAppointment(BaseModel):
    """Запланований прийом, що припадає на закриту дату, відсутність лікаря або записаний до заблокованого лікаря."""

    id: int
    starts_at: dt.datetime
    ends_at: dt.datetime
    pet_id: int
    pet_name: str
    pet_species: str
    owner_name: str
    owner_phone: str | None
    vet_id: int
    vet_name: str
    service_name: str | None
    cause: Literal["CLOSURE", "ABSENCE", "BLOCKED"]
    cause_reason: str
    # лікарі, яким можна передати прийом на той самий час
    candidates: list[VetName]


class PublicService(ORMModel):
    id: int
    name: str
    price: Decimal
    duration_minutes: int


class PublicVet(ORMModel):
    id: int
    full_name: str
    specialization: str | None
    # порожній список — приймає всі види
    vet_species: list[str]
    service_ids: list[int]


class ClinicAbout(BaseModel):
    """Відкриті дані про клініку для лендингу."""

    services: list[PublicService]
    vets: list[PublicVet]
    # клініка зараз працює — до котрої; інакше None
    open_until: dt.datetime | None
    # клініка зараз зачинена — коли відчиниться; None, якщо працює або закрита надовго
    opens_at: dt.datetime | None
    # найраніший вільний слот для запису на 14 днів уперед; None — вільного часу немає
    next_free_at: dt.datetime | None
