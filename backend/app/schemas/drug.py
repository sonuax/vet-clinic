from datetime import datetime
from typing import Annotated, ClassVar

from pydantic import AfterValidator, Field, StringConstraints

from app.models import AllergenGroup
from app.schemas.common import InputModel, ORMModel, PatchModel, Str255, Text

# зайві пробіли всередині назви прибираються, як у послуг
DrugName = Annotated[Str255, AfterValidator(lambda value: " ".join(value.split()))]
InstructionUrl = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^https?://\S+$")
]


def _unique(groups: list[AllergenGroup]) -> list[AllergenGroup]:
    return list(dict.fromkeys(groups))


AllergenGroups = Annotated[list[AllergenGroup], Field(max_length=len(AllergenGroup)), AfterValidator(_unique)]


class DrugCreate(InputModel):
    name: DrugName
    active_substance: Str255
    excipients: Text | None = None
    allergen_groups: AllergenGroups = Field(default_factory=list)
    instruction_url: InstructionUrl | None = None


class DrugUpdate(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"excipients", "instruction_url"})

    name: DrugName | None = None
    active_substance: Str255 | None = None
    excipients: Text | None = None
    allergen_groups: AllergenGroups | None = None
    instruction_url: InstructionUrl | None = None
    # деактивація замість видалення: на препарат можуть посилатися призначення
    is_active: bool | None = None
    # «Підтвердити» склад
    verified: bool | None = None


class AllergenMatch(ORMModel):
    allergy: str
    # «група алергенів препарату», «діюча речовина» або «допоміжні речовини»
    reason: str
    # що саме в складі збіглося: підпис групи чи речовина
    found: str


class DrugBrief(ORMModel):
    id: int
    name: str
    active_substance: str
    excipients: str | None
    allergen_groups: list[AllergenGroup]
    instruction_url: str | None
    is_active: bool
    verified: bool


class DrugRead(DrugBrief):
    created_by_id: int
    created_by_name: str
    created_at: datetime
    # збіги з алергіями тварини, лише коли в пошуку вказано pet_id
    matches: list[AllergenMatch] = Field(default_factory=list)
