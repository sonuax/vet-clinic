"""Довідник препаратів клініки й збіг складу з алергіями тварини.

Довідник лише підказує: склад у ньому може бути неповним, тому підтвердження перевірки складу
лікарем (`treatment_plans._check_composition`) лишається обов'язковим і для препаратів з довідника.
"""

import re

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import ALLERGEN_LABELS, AllergenGroup, Drug, Pet, PrescriptionKind, User
from app.schemas.drug import DrugCreate, DrugUpdate
from app.services.common import apply_changes
from app.services.errors import ConflictError, InvalidDataError, NotFoundError

SEARCH_LIMIT = 20
# коротший текст алергії («а», «ок») збігався б підрядком майже з будь-чим
MIN_SUBSTRING = 3

GROUP = "група алергенів препарату"
SUBSTANCE = "діюча речовина"
EXCIPIENTS = "допоміжні речовини"


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def group_terms(group: AllergenGroup) -> set[str]:
    """Підпис групи та його частини: «молочні (лактоза)» → «молочні (лактоза)», «молочні», «лактоза»."""
    label = ALLERGEN_LABELS[group]
    parts = {_norm(part) for part in re.split(r"[()]", label)}
    return ({_norm(label)} | parts) - {""}


def _contains(text: str, part: str) -> bool:
    return len(part) >= MIN_SUBSTRING and part in text


def allergen_matches(pet: Pet, drug: Drug) -> list[dict]:
    """Збіги алергій тварини (вільний текст) зі складом препарату: [{allergy, reason, found}].

    Алергія збігається з підписом групи алергенів препарату або входить підрядком у діючу
    чи допоміжні речовини, або навпаки (речовина входить у текст алергії). Без урахування регістру.
    """
    substance = _norm(drug.active_substance)
    excipients = [part for part in (_norm(p) for p in re.split(r"[,;]", drug.excipients or "")) if part]
    matches: list[dict] = []
    for allergy in pet.allergies or []:
        text = _norm(allergy)
        if not text:
            continue
        for group in drug.allergen_groups:
            if text in group_terms(AllergenGroup(group)):
                matches.append({"allergy": allergy, "reason": GROUP, "found": ALLERGEN_LABELS[AllergenGroup(group)]})
                break
        if _contains(substance, text) or _contains(text, substance):
            matches.append({"allergy": allergy, "reason": SUBSTANCE, "found": drug.active_substance})
        for part in excipients:
            if _contains(part, text) or _contains(text, part):
                matches.append({"allergy": allergy, "reason": EXCIPIENTS, "found": part})
                break
    return matches


def match_warnings(pet: Pet, drug: Drug) -> list[str]:
    """Збіги як попередження для preview плану, поряд із наявними."""
    return [
        f"Алергія: у тварини алергія на «{match['allergy']}», а «{drug.name}» містить: "
        f"{match['found']} ({match['reason']})"
        for match in allergen_matches(pet, drug)
    ]


def get_drug(db: Session, drug_id: int) -> Drug:
    drug = db.get(Drug, drug_id)
    if drug is None:
        raise NotFoundError("Препарат не знайдено")
    return drug


def active_drug(db: Session, drug_id: int) -> Drug:
    """Препарат для призначення: лише наявний і активний."""
    drug = db.get(Drug, drug_id)
    if drug is None or not drug.is_active:
        raise InvalidDataError("Препарату немає в довіднику або його деактивовано")
    return drug


# препарат з довідника вказують лише для цих типів призначень
LINKABLE = frozenset({PrescriptionKind.MEDICATION, PrescriptionKind.VACCINATION})


def linked_drug(db: Session, kind: PrescriptionKind, drug_id: int | None) -> Drug | None:
    """Препарат, вибраний у призначенні; None — призначення без довідника."""
    if drug_id is None:
        return None
    if kind not in LINKABLE:
        raise InvalidDataError("Препарат з довідника можна вказати лише для препарату чи вакцинації")
    return active_drug(db, drug_id)


def search(db: Session, query: str | None, *, include_inactive: bool = False) -> list[Drug]:
    """Пошук за назвою або діючою речовиною: активні, до 20. `include_inactive` — уся таблиця для адміністратора."""
    statement = select(Drug).order_by(func.lower(Drug.name), Drug.id)
    if not include_inactive:
        statement = statement.where(Drug.is_active).limit(SEARCH_LIMIT)
    if query and query.strip():
        text = query.strip()
        statement = statement.where(
            or_(Drug.name.icontains(text, autoescape=True), Drug.active_substance.icontains(text, autoescape=True))
        )
    return list(db.scalars(statement).unique())


def _check_name(db: Session, name: str | None, drug_id: int | None = None) -> None:
    if name is None:
        return
    # та сама функція, що в унікальному індексі: без урахування регістру й зайвих пробілів
    normalized = func.lower(func.regexp_replace(func.btrim(Drug.name), r"\s+", " ", "g"))
    statement = select(Drug.id).where(normalized == func.lower(name))
    if drug_id is not None:
        statement = statement.where(Drug.id != drug_id)
    if db.scalar(statement.limit(1)) is not None:
        raise ConflictError("Препарат з такою назвою вже є в довіднику")


def create_drug(db: Session, actor: User, data: DrugCreate) -> Drug:
    _check_name(db, data.name)
    values = data.model_dump()
    values["excipients"] = values["excipients"] or None
    drug = Drug(**values, created_by_id=actor.id)
    db.add(drug)
    db.flush()
    db.refresh(drug)
    return drug


def update_drug(db: Session, drug_id: int, data: DrugUpdate) -> Drug:
    drug = get_drug(db, drug_id)
    _check_name(db, data.name, drug.id)
    apply_changes(drug, data)
    if drug.excipients == "":
        drug.excipients = None
    db.flush()
    return drug
