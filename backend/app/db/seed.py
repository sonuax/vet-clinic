"""Демо-дані: користувачі, послуги, тварини. Запуск: python -m app.db.seed (повторний запуск безпечний)."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import Pet, Service, Sex, UserRole
from app.services import users

DEMO_USERS = [
    ("admin@example.com", "Admin123!", "Адміністратор Демо", UserRole.ADMIN),
    ("vet@example.com", "Vet12345!", "Ветеринар Демо", UserRole.VET),
    ("owner@example.com", "Owner123!", "Власник Демо", UserRole.OWNER),
]


# назва, ціна (грн), тривалість (хв)
DEMO_SERVICES = [
    ("Первинний огляд", "450.00", 30),
    ("Повторний огляд", "300.00", 20),
    ("Вакцинація", "600.00", 20),
    ("УЗД", "700.00", 30),
    ("Чищення зубів", "1500.00", 60),
]

DEMO_OWNER_EMAIL = "owner@example.com"

DEMO_PETS = [
    {
        "name": "Барсик",
        "species": "Кіт",
        "breed": "Британська короткошерста",
        "sex": Sex.MALE,
        "microchip": "900000000000001",
        "birth_date": date(2021, 4, 12),
        "weight_kg": Decimal("5.40"),
    },
    {
        "name": "Луна",
        "species": "Собака",
        "breed": "Лабрадор",
        "sex": Sex.FEMALE,
        "microchip": "900000000000002",
        "birth_date": date(2019, 9, 3),
        "weight_kg": Decimal("28.00"),
    },
    {
        "name": "Кеша",
        "species": "Папуга",
        "breed": "Хвилястий",
        "sex": Sex.UNKNOWN,
        "birth_date": date(2024, 2, 20),
        "weight_kg": Decimal("0.04"),
    },
]


def seed_users(db: Session) -> int:
    created = 0
    for email, password, full_name, role in DEMO_USERS:
        if users.get_by_email(db, email) is None:
            users.create_user(db, email=email, password=password, full_name=full_name, role=role)
            created += 1
    return created


def seed_services(db: Session) -> int:
    existing = set(db.scalars(select(Service.name)))
    new = [
        Service(name=name, price=Decimal(price), duration_minutes=minutes)
        for name, price, minutes in DEMO_SERVICES
        if name not in existing
    ]
    db.add_all(new)
    return len(new)


def seed_pets(db: Session) -> int:
    owner = users.get_by_email(db, DEMO_OWNER_EMAIL)
    existing = set(db.scalars(select(Pet.name).where(Pet.owner_id == owner.id)))
    new = [Pet(owner_id=owner.id, **data) for data in DEMO_PETS if data["name"] not in existing]
    db.add_all(new)
    return len(new)


def seed(db: Session) -> dict[str, int]:
    """Додає лише відсутні записи."""
    created = {"users": seed_users(db), "services": seed_services(db), "pets": seed_pets(db)}
    db.commit()
    return created


if __name__ == "__main__":
    with SessionLocal() as session:
        print(f"Створено: {seed(session)}")
