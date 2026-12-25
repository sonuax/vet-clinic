from datetime import datetime
from typing import Annotated, ClassVar, Literal

from pydantic import AfterValidator, EmailStr, Field

from app.core.security import MAX_PASSWORD_BYTES
from app.models import UserRole
from app.models import SPECIES_GROUPS
from app.schemas.common import Id, InputModel, ORMModel, PatchModel, Str32, Str100, Str255


def check_password_bytes(value: str) -> str:
    if len(value.encode()) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Пароль довший за {MAX_PASSWORD_BYTES} байти")
    return value


Password = Annotated[str, Field(min_length=8), AfterValidator(check_password_bytes)]


Species = Literal[SPECIES_GROUPS]  # type: ignore[valid-type]


class UserRead(ORMModel):
    id: int
    # не EmailStr: адреса знеособленого акаунта навмисно недійсна
    email: str
    full_name: str
    phone: str | None
    role: UserRole
    is_active: bool
    # деактивував сам власник; дані стерто; є відкритий запит на видалення даних
    deactivated_at: datetime | None
    anonymized_at: datetime | None
    deletion_requested_at: datetime | None
    # куди власник просить надсилати нагадування (на сайті — завжди)
    notify_email: bool
    notify_telegram: bool
    telegram_connected: bool
    telegram_username: str | None
    # лише для лікарів: спеціалізація, види тварин (порожньо — усі) і id послуг, які він надає
    specialization: str | None
    vet_species: list[str]
    service_ids: list[int]


class VetRead(ORMModel):
    id: int
    full_name: str
    specialization: str | None
    vet_species: list[str]
    service_ids: list[int]


class RegisterRequest(InputModel):
    email: EmailStr
    password: Password
    full_name: Str255
    phone: Str32 | None = None


class UserCreate(RegisterRequest):
    role: UserRole = UserRole.VET
    specialization: Str100 | None = None
    service_ids: list[Id] = Field(default_factory=list, max_length=200)
    vet_species: list[Species] = Field(default_factory=list, max_length=len(SPECIES_GROUPS))


class UserUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"phone", "specialization"})

    specialization: Str100 | None = None
    service_ids: list[Id] | None = Field(default=None, max_length=200)
    vet_species: list[Species] | None = Field(default=None, max_length=len(SPECIES_GROUPS))
    full_name: Str255 | None = None
    phone: Str32 | None = None
    is_active: bool | None = None
