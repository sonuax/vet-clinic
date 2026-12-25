from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.common import InputModel, Str255
from app.schemas.user import UserRead


class PasswordConfirm(InputModel):
    password: Annotated[str, Field(min_length=1, max_length=1000)]


class AnonymizeConfirm(InputModel):
    # друге підтвердження: адміністратор вводить email власника
    email: Str255


class DeletionRequestRead(BaseModel):
    id: int
    created_at: datetime
    user: UserRead
    # заплановані прийоми власника: знеособлення їх не змінює
    future_visits: int
