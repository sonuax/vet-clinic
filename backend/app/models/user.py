from datetime import datetime

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, String, Table, func, true
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.enums import UserRole
from app.models.pet import SPECIES_GROUPS


# які послуги надає лікар (лікар ↔ послуга)
vet_services = Table(
    "vet_services",
    Base.metadata,
    Column("vet_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("service_id", ForeignKey("services.id", ondelete="CASCADE"), primary_key=True),
    Index("ix_vet_services_service_id", "service_id"),
)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "vet_species <@ ARRAY[" + ", ".join(f"'{value}'" for value in SPECIES_GROUPS) + "]::varchar[]",
            name="vet_species",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(32))
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    telegram_username: Mapped[str | None] = mapped_column(String(64))
    # куди власник хоче отримувати нагадування (на сайті — завжди)
    notify_email: Mapped[bool] = mapped_column(server_default=true())
    notify_telegram: Mapped[bool] = mapped_column(server_default=true())
    # одноразовий код підключення Telegram (зберігається лише хеш) і його строк
    telegram_link_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    telegram_link_expires_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    # одноразове посилання для відновлення пароля (зберігається лише SHA-256) і його строк
    password_reset_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    password_reset_expires_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    role: Mapped[UserRole] = mapped_column(str_enum(UserRole))
    is_active: Mapped[bool] = mapped_column(server_default=true())
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())
    # власник сам деактивував акаунт (на відміну від блокування адміністратором)
    deactivated_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    # особисті дані стерто за запитом власника; відновити не можна
    anonymized_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    # збільшення робить недійсними всі видані токени
    token_version: Mapped[int] = mapped_column(default=0, server_default="0")
    # лише для лікарів: спеціалізація («Терапевт»), види тварин (порожньо — усі) і послуги
    specialization: Mapped[str | None] = mapped_column(String(100))
    vet_species: Mapped[list[str]] = mapped_column(ARRAY(String(20)), default=list, server_default="{}")
    provided_services: Mapped[list["Service"]] = relationship(secondary=vet_services, order_by="Service.id")

    @property
    def service_ids(self) -> list[int]:
        return [service.id for service in self.provided_services]

    @property
    def telegram_connected(self) -> bool:
        return self.telegram_chat_id is not None

    @property
    def deletion_requested_at(self) -> datetime | None:
        """Коли власник попросив видалити дані; None, якщо відкритого запиту немає."""
        return next((item.created_at for item in self.deletion_requests if item.resolved_at is None), None)

    pets: Mapped[list["Pet"]] = relationship(back_populates="owner")
    deletion_requests: Mapped[list["DeletionRequest"]] = relationship(
        foreign_keys="DeletionRequest.user_id", back_populates="user"
    )
