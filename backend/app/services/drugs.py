"""Довідник препаратів клініки й збіг складу з алергіями тварини.

Довідник лише підказує: склад у ньому може бути неповним, тому підтвердження перевірки складу
лікарем (`treatment_plans._check_composition`) лишається обов'язковим і для препаратів з довідника.
"""

import re

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import ALLERGEN_LABELS, AllergenGroup, Drug, Pet, PrescriptionKind, User, UserRole
from app.schemas.drug import DrugCreate, DrugUpdate
from app.services.common import apply_changes
from app.services.errors import ConflictError, InvalidDataError, NotFoundError

SEARCH_LIMIT = 20
# найкоротша основа слова й підрядок для збігу: «кіт», «ок» не збігаються ні з чим
MIN_STEM = 4

GROUP = "група алергенів препарату"
SUBSTANCE = "діюча речовина"
EXCIPIENTS = "допоміжні речовини"

# речовини, що належать до групи: алергія на групу знаходить препарат з такою речовиною, і навпаки
GROUP_SYNONYMS: dict[AllergenGroup, tuple[str, ...]] = {
    AllergenGroup.PENICILLINS: ("амоксицилін", "ампіцилін", "бензилпеніцилін"),
    AllergenGroup.CEPHALOSPORINS: ("цефалексин", "цефтріаксон"),
    AllergenGroup.DAIRY: ("лактоза", "молоко", "сироватка"),
    AllergenGroup.CEREALS: ("пшениця", "кукурудза", "ячмінь", "овес", "глютен"),
    AllergenGroup.NSAIDS: ("мелоксикам", "карпрофен", "кетопрофен"),
}
# закінчення, які відкидаються, щоб отримати основу: «злаки» → «злак», «кукурудза» → «кукурудз»
ENDING = re.compile(r"[аяоеєиіїуюьйʼ']+$")


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", text.casefold())


def _stem(word: str) -> str:
    return ENDING.sub("", word)


def word_match(a: str, b: str) -> bool:
    """Слова однієї основи: основа одного (від 4 літер) — початок іншого («пеніцилін» ↔ «пеніциліни»)."""
    return any(len(_stem(x)) >= MIN_STEM and y.startswith(_stem(x)) for x, y in ((a, b), (b, a)))


def text_match(a: str, b: str) -> bool:
    """Фрази збігаються, якщо в них є слова однієї основи."""
    return any(word_match(x, y) for x in _words(a) for y in _words(b))


def group_terms(group: AllergenGroup) -> set[str]:
    """Підпис групи та його частини: «молочні (лактоза)» → «молочні (лактоза)», «молочні», «лактоза»."""
    label = ALLERGEN_LABELS[group]
    parts = {_norm(part) for part in re.split(r"[()]", label)}
    return ({_norm(label)} | parts) - {""}


def allergy_groups(allergy: str) -> list[AllergenGroup]:
    """Групи, до яких належить алергія: за підписом (точно чи за основою слова) або за речовиною-синонімом."""
    text = _norm(allergy)
    return [
        group
        for group in AllergenGroup
        if text in group_terms(group)
        or any(text_match(text, term) for term in group_terms(group) | set(GROUP_SYNONYMS.get(group, ())))
    ]


def _contains(text: str, part: str) -> bool:
    return len(part) >= MIN_STEM and part in text


def _parts(text: str | None) -> list[str]:
    return [part for part in (_norm(p) for p in re.split(r"[,;]", text or "")) if part]


def allergen_matches(pet: Pet, drug: Drug) -> list[dict]:
    """Збіги алергій тварини (вільний текст) зі складом препарату: [{allergy, reason, found}].

    - група: алергія належить до групи алергенів препарату — за підписом групи (точно або за основою
      слова: «пеніцилін» ↔ «пеніциліни») чи за речовиною-синонімом («амоксицилін» → пеніциліни);
    - речовини: алергія і діюча чи допоміжна речовина мають спільну основу слова або одна містить
      іншу, або речовина — синонім групи алергії, якої немає серед груп препарату
      («злаки» → «крохмаль (пшениця)»).
    Без урахування регістру; основа й підрядок — від 4 літер.
    """
    found_in = ((SUBSTANCE, _parts(drug.active_substance)), (EXCIPIENTS, _parts(drug.excipients)))
    matches: list[dict] = []
    for allergy in pet.allergies or []:
        text = _norm(allergy)
        if not text:
            continue
        groups = allergy_groups(text)
        shared = [group for group in groups if group in drug.allergen_groups]
        if shared:
            matches.append({"allergy": allergy, "reason": GROUP, "found": ALLERGEN_LABELS[shared[0]]})
        # речовини груп алергії, яких немає серед груп препарату: група могла бути не вказана в довіднику
        related = {
            word
            for group in groups
            if group not in shared
            for word in (*group_terms(group), *GROUP_SYNONYMS.get(group, ()))
        }
        for reason, parts in found_in:
            for part in parts:
                if (
                    _contains(part, text)
                    or _contains(text, part)
                    or text_match(text, part)
                    or any(text_match(word, part) for word in related)
                ):
                    matches.append({"allergy": allergy, "reason": reason, "found": part})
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
    # від адміністратора — одразу перевірений; від лікаря — «не перевірено», доки адмін не підтвердить
    drug = Drug(**values, created_by_id=actor.id, verified=actor.role == UserRole.ADMIN)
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
