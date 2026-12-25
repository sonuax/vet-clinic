from datetime import date
from decimal import Decimal
from typing import Annotated, ClassVar, Literal

from pydantic import AfterValidator, Field, model_validator

from app.models import SPECIES_GROUPS, Sex
from app.schemas.common import (
    Id,
    InputModel,
    ORMModel,
    PatchModel,
    Str32,
    Str50,
    Str100,
    Text,
    two_places,
)


def not_in_future(value: date) -> date:
    if value > date.today():
        raise ValueError("Дата народження не може бути в майбутньому")
    return value


BirthDate = Annotated[date, AfterValidator(not_in_future)]
Weight = Annotated[Decimal, Field(gt=0, max_digits=5, decimal_places=2), AfterValidator(two_places)]


def unique_names(values: list[str]) -> list[str]:
    """Без повторів, незалежно від регістру."""
    seen: dict[str, str] = {}
    for value in values:
        seen.setdefault(value.casefold(), value)
    return list(seen.values())


Allergies = Annotated[list[Str100], Field(max_length=30), AfterValidator(unique_names)]


SpeciesGroup = Literal[SPECIES_GROUPS]  # type: ignore[valid-type]


class PetCreate(InputModel):
    owner_id: Id | None = None
    name: Str100
    species_group: SpeciesGroup
    # уточнення («хом'як»); без нього — назва групи
    species: Str50 | None = None
    breed: Str100 | None = None
    sex: Sex = Sex.UNKNOWN
    microchip: Str32 | None = None
    birth_date: BirthDate | None = None
    weight_kg: Weight | None = None
    allergies: Allergies = Field(default_factory=list)
    chronic_conditions: Text | None = None
    notes: Text | None = None


class PetUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset(
        {"breed", "microchip", "birth_date", "weight_kg", "chronic_conditions", "notes"}
    )

    name: Str100 | None = None
    species_group: SpeciesGroup | None = None
    species: Str50 | None = None
    breed: Str100 | None = None
    sex: Sex | None = None
    microchip: Str32 | None = None
    birth_date: BirthDate | None = None
    weight_kg: Weight | None = None
    allergies: Allergies | None = None
    chronic_conditions: Text | None = None
    notes: Text | None = None


class OwnerContact(ORMModel):
    full_name: str
    # у знеособленого власника адреса службова (deleted-<id>@invalid.local): лікарю її не показуємо
    email: str | None
    phone: str | None

    @model_validator(mode="before")
    @classmethod
    def hide_anonymized_email(cls, data):
        if getattr(data, "anonymized_at", None):
            return {"full_name": data.full_name, "email": None, "phone": None}
        return data


class PetRead(ORMModel):
    id: int
    owner_id: int
    name: str
    species_group: str
    species: str
    breed: str | None
    sex: Sex
    microchip: str | None
    birth_date: date | None
    weight_kg: Decimal | None
    photo_url: str | None
    allergies: list[str]
    chronic_conditions: str | None
    notes: str | None
    owner: OwnerContact
