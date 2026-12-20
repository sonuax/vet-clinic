from datetime import datetime

from sqlalchemy import String, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.enums import UserRole


class User(Base):
    __tablename__ = "users"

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
    role: Mapped[UserRole] = mapped_column(str_enum(UserRole))
    is_active: Mapped[bool] = mapped_column(server_default=true())
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())

    @property
    def telegram_connected(self) -> bool:
        return self.telegram_chat_id is not None

    pets: Mapped[list["Pet"]] = relationship(back_populates="owner")
