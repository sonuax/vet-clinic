from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, Field

from app.models import RecordType
from app.schemas.common import InputModel, ORMModel, PatchModel, Str255, two_places

Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2), AfterValidator(two_places)]
Minutes = Annotated[int, Field(gt=0, le=1440)]


# зайві пробіли всередині назви прибираються
ServiceName = Annotated[Str255, AfterValidator(lambda value: " ".join(value.split()))]


class ServiceCreate(InputModel):
    name: ServiceName
    price: Price
    duration_minutes: Minutes
    is_active: bool = True
    requires_reason: bool = False
    record_type: RecordType = RecordType.EXAM


class ServiceUpdate(PatchModel):
    name: ServiceName | None = None
    price: Price | None = None
    duration_minutes: Minutes | None = None
    is_active: bool | None = None
    requires_reason: bool | None = None
    record_type: RecordType | None = None


class ServiceRead(ORMModel):
    id: int
    name: str
    price: Decimal
    duration_minutes: int
    is_active: bool
    requires_reason: bool
    record_type: RecordType
