"""Демо-користувачі. Запуск: python -m app.db.seed (повторний запуск безпечний)."""

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import UserRole
from app.services import users

DEMO_USERS = [
    ("admin@example.com", "Admin123!", "Адміністратор Демо", UserRole.ADMIN),
    ("vet@example.com", "Vet12345!", "Ветеринар Демо", UserRole.VET),
    ("owner@example.com", "Owner123!", "Власник Демо", UserRole.OWNER),
]


def seed(db: Session) -> int:
    created = 0
    for email, password, full_name, role in DEMO_USERS:
        if users.get_by_email(db, email) is None:
            users.create_user(db, email=email, password=password, full_name=full_name, role=role)
            created += 1
    db.commit()
    return created


if __name__ == "__main__":
    with SessionLocal() as session:
        print(f"Створено користувачів: {seed(session)}")
