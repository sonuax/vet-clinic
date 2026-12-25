from datetime import datetime

from sqlalchemy import ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime


class DeletionRequest(Base):
    """Запит власника на видалення даних; виконаний (`resolved_at`) означає, що акаунт знеособлено."""

    __tablename__ = "deletion_requests"
    __table_args__ = (
        # один відкритий запит на користувача
        Index("uq_deletion_requests_open", "user_id", unique=True, postgresql_where=text("resolved_at IS NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    user: Mapped["User"] = relationship(foreign_keys=[user_id], back_populates="deletion_requests")
