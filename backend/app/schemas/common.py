"""Спільні типи для вхідних даних і пагінації."""

from decimal import Decimal
from typing import Annotated, ClassVar, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

T = TypeVar("T")

MAX_ID = 2**31 - 1
Id = Annotated[int, Field(ge=1, le=MAX_ID)]

Str32 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
Str50 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Str100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Str255 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Str500 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]

# сортування списків адміністратора: лише ці колонки, інше значення → 422
SortOrder = Literal["asc", "desc"]
UserSort = Literal["name", "phone", "role", "access"]
AppointmentSort = Literal["date", "pet", "owner", "vet", "service", "status"]


def two_places(value: Decimal) -> Decimal:
    """Щоб 900 і 900.00 віддавались однаково, ще до перечитування з бази."""
    return value.quantize(Decimal("0.01"))


class InputModel(BaseModel):
    """Вхідні дані: невідомі поля відхиляються."""

    model_config = ConfigDict(extra="forbid")


class PatchModel(InputModel):
    """Часткове оновлення: null дозволений лише для полів із nullable."""

    nullable: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def reject_nulls(self):
        for name in self.model_fields_set - self.nullable:
            if getattr(self, name) is None:
                raise ValueError(f"Поле {name} не може бути null")
        return self


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int
