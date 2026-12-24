"""Тести працюють з окремою базою <назва>_test на тому ж PostgreSQL."""

import os
import tempfile
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import bcrypt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings

# фото з тестів не повинні потрапляти в backend/media; встановити до імпорту app.main
os.environ["MEDIA_DIR"] = tempfile.mkdtemp(prefix="vet-media-")
# фонові задачі й реальні канали в тестах не потрібні
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["SMTP_HOST"] = ""
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["SITE_URL"] = "http://localhost:5173"

from app.core.security import create_access_token
from app.db.seed import seed
from app.db.session import get_db
from app.main import app
from app.models import Appointment, AppointmentStatus, MedicalRecord, Pet, Service, User, UserRole
from app.services import scheduling, specialization, users

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def fast_password_hashing():
    """Мінімальна вартість bcrypt, щоб тести не витрачали час на хешування."""
    original = bcrypt.gensalt
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(bcrypt, "gensalt", lambda: original(rounds=4))
        yield


# «зараз» у тестах, щоб фіксовані дати 2027 року завжди були в майбутньому
TEST_NOW = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clinic_schedule(monkeypatch):
    """Тести не залежать від сьогоднішньої дати й локального .env."""
    settings = get_settings()
    for name, value in {
        "clinic_timezone": "Europe/Kyiv",
        "clinic_open": time(9, 0),
        "clinic_close": time(18, 0),
        "slot_step_minutes": 15,
        "clinic_days_off": {7},
        "night_start": time(23, 0),
        "night_end": time(7, 0),
        "procedure_min_gap_minutes": 30,
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(scheduling, "now", lambda: TEST_NOW)


@pytest.fixture(scope="session")
def engine():
    url = make_url(get_settings().database_url)
    test_url = url.set(database=f"{url.database}_test")

    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": test_url.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{test_url.database}"'))
    admin.dispose()

    config = Config(BACKEND_DIR / "alembic.ini")
    config.set_main_option("sqlalchemy.url", test_url.render_as_string(hide_password=False))
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    engine = create_engine(test_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine):
    """Кожен тест виконується в транзакції, яка потім відкочується."""
    with engine.connect() as connection:
        transaction = connection.begin()
        # expire_on_commit=False, як у SessionLocal застосунку
        with Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as session:
            seed(session)
            yield session
        transaction.rollback()


@pytest.fixture
def client(db):
    def request_session():
        # кожен запит поводиться як нова сесія: без кешу й без незакомічених змін
        db.expire_all()
        yield db
        db.rollback()

    app.dependency_overrides[get_db] = request_session
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def bearer(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


@pytest.fixture
def world(db):
    """Користувачі кожної ролі, другі власник і лікар, тварини обох власників."""
    extra = {
        "other_owner": ("other@example.com", UserRole.OWNER),
        "other_vet": ("vet2@example.com", UserRole.VET),
    }
    people = {
        name: users.create_user(db, email=email, password="Password1!", full_name=name, role=role)
        for name, (email, role) in extra.items()
    }
    for name in ("admin", "vet", "owner"):
        people[name] = users.get_by_email(db, f"{name}@example.com")
    # більшість тестів не про спеціалізацію: ці лікарі надають усі послуги й приймають усі види
    for name in ("vet", "other_vet"):
        specialization.assign_all(db, people[name])

    pet = db.scalar(select(Pet).where(Pet.owner_id == people["owner"].id).order_by(Pet.id))
    other_pet = Pet(owner_id=people["other_owner"].id, name="Чужий", species_group="кіт", species="Кіт")
    db.add(other_pet)
    service = db.scalar(select(Service).where(Service.name == "Профілактичний огляд"))
    db.commit()

    return SimpleNamespace(
        **people,
        pet=pet,
        other_pet=other_pet,
        service=service,
        auth={name: bearer(user) for name, user in people.items()},
    )


@pytest.fixture
def clinical(world, db):
    """Тварина `world.pet` — пацієнт лікаря `vet`: завершений прийом і запис до нього.

    Плани лікування створюються лише з медичного запису (`world.record`).
    """
    visit_at = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    visit = Appointment(
        pet_id=world.pet.id,
        vet_id=world.vet.id,
        service_id=world.service.id,
        starts_at=visit_at,
        ends_at=visit_at + timedelta(minutes=30),
        status=AppointmentStatus.COMPLETED,
    )
    db.add(visit)
    db.flush()
    record = MedicalRecord(
        pet_id=world.pet.id, vet_id=world.vet.id, appointment_id=visit.id, diagnosis="Профілактичний огляд"
    )
    db.add(record)
    db.commit()
    world.visit, world.record = visit, record
    return world
