from datetime import date
from decimal import Decimal
from typing import Annotated, ClassVar

from pydantic import AfterValidator, Field

from app.models import Sex
from app.schemas.common import (
    Id,
    InputModel,
    ORMModel,
    PatchModel,
    Str32,
    Str50,
    Str100,
    two_places,
)


def not_in_future(value: date) -> date:
    if value > date.today():
        raise ValueError("Дата народження не може бути в майбутньому")
    return value


BirthDate = Annotated[date, AfterValidator(not_in_future)]
Weight = Annotated[Decimal, Field(gt=0, max_digits=5, decimal_places=2), AfterValidator(two_places)]


class PetCreate(InputModel):
    owner_id: Id | None = None
    name: Str100
    species: Str50
    breed: Str100 | None = None
    sex: Sex = Sex.UNKNOWN
    microchip: Str32 | None = None
    birth_date: BirthDate | None = None
    weight_kg: Weight | None = None


class PetUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"breed", "microchip", "birth_date", "weight_kg"})

    name: Str100 | None = None
    species: Str50 | None = None
    breed: Str100 | None = None
    sex: Sex | None = None
    microchip: Str32 | None = None
    birth_date: BirthDate | None = None
    weight_kg: Weight | None = None


class PetRead(ORMModel):
    id: int
    owner_id: int
    name: str
    species: str
    breed: str | None
    sex: Sex
    microchip: str | None
    birth_date: date | None
    weight_kg: Decimal | None
    photo_url: str | None
