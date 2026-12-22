"""Спеціалізація лікарів: які послуги він надає й тварин яких видів приймає."""

import re

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import SPECIES_GROUPS, Pet, Service, User, UserRole
from app.services.errors import InvalidDataError

# вид тварини — вільний текст, тому групу визначаємо за коренем слова
_PATTERNS = (
    ("кіт", r"к[іи]т|к[іи]шк|кот"),
    ("собака", r"соб|пес"),
    ("птах", r"птах|папуг|канарк|курк|курч|голуб|качк|гуск|півн|індик|сов[аи]"),
    ("гризун", r"гризун|хом|щур|миш|кролик|шиншил|морськ|свинк|дегу|тушкан|білк|єнот"),
)


def species_group(species: str) -> str:
    """Група виду для фільтра лікарів: кіт, собака, птах, гризун або інше."""
    text = species.strip().lower()
    for group, pattern in _PATTERNS:
        if re.search(pattern, text):
            return group
    return "інше"


def normalize_species(values: list[str]) -> list[str]:
    """Без повторів, у порядку переліку; невідомий вид → 422."""
    unknown = [value for value in values if value not in SPECIES_GROUPS]
    if unknown:
        raise InvalidDataError(f"Невідомий вид тварин: {unknown[0]}. Дозволено: {', '.join(SPECIES_GROUPS)}")
    return [group for group in SPECIES_GROUPS if group in values]


def assign(db: Session, vet: User, *, service_ids: list[int] | None, species: list[str] | None) -> None:
    """Задає послуги й види лікаря; None — не змінювати. Лише для ролі VET."""
    if service_ids is None and species is None:
        return
    if vet.role != UserRole.VET:
        if service_ids or species:
            raise InvalidDataError("Послуги й види тварин задаються лише лікарю")
        return
    if service_ids is not None:
        unique = sorted(set(service_ids))
        found = list(db.scalars(select(Service).where(Service.id.in_(unique)).order_by(Service.id)))
        if len(found) != len(unique):
            raise InvalidDataError("service_ids містить невідому послугу")
        vet.provided_services = found
    if species is not None:
        vet.vet_species = normalize_species(species)
    db.flush()


def assign_all(db: Session, vet: User) -> None:
    """Лікар надає всі послуги й приймає всі види (для наявних лікарів і тестів)."""
    assign(db, vet, service_ids=list(db.scalars(select(Service.id))), species=[])


def accepts_species(vet: User, pet: Pet) -> bool:
    return not vet.vet_species or species_group(pet.species) in vet.vet_species


def provides(vet: User, service: Service) -> bool:
    return any(item.id == service.id for item in vet.provided_services)


def check_vet_fits(vet: User, pet: Pet, service: Service | None) -> None:
    """Запис до лікаря, який не надає послугу або не приймає вид тварини → 422."""
    if service is not None and not provides(vet, service):
        raise InvalidDataError(f"Лікар {vet.full_name} не надає послугу «{service.name}»")
    if not accepts_species(vet, pet):
        raise InvalidDataError(f"Лікар {vet.full_name} не приймає тварин виду «{pet.species}»")


def vets_filter(query, *, service_id: int | None, pet: Pet | None):
    """Лише лікарі, які надають послугу й приймають вид тварини."""
    if service_id is not None:
        query = query.where(User.provided_services.any(Service.id == service_id))
    if pet is not None:
        query = query.where(or_(User.vet_species == [], User.vet_species.contains([species_group(pet.species)])))
    return query
