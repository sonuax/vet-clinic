from typing import Annotated, ClassVar

from pydantic import AfterValidator, EmailStr, Field

from app.core.security import MAX_PASSWORD_BYTES
from app.models import UserRole
from app.schemas.common import InputModel, ORMModel, PatchModel, Str32, Str255


def check_password_bytes(value: str) -> str:
    if len(value.encode()) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Пароль довший за {MAX_PASSWORD_BYTES} байти")
    return value


Password = Annotated[str, Field(min_length=8), AfterValidator(check_password_bytes)]


class UserRead(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    phone: str | None
    role: UserRole
    is_active: bool
    # куди власник просить надсилати нагадування (на сайті — завжди)
    notify_email: bool
    notify_telegram: bool
    telegram_connected: bool
    telegram_username: str | None


class VetRead(ORMModel):
    id: int
    full_name: str


class RegisterRequest(InputModel):
    email: EmailStr
    password: Password
    full_name: Str255
    phone: Str32 | None = None


class UserCreate(RegisterRequest):
    role: UserRole = UserRole.VET


class UserUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"phone"})

    full_name: Str255 | None = None
    phone: Str32 | None = None
    is_active: bool | None = None
