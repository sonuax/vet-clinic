import datetime as dt

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime


class ClinicClosure(Base):
    """День, коли клініка не працює (крім постійних вихідних CLINIC_DAYS_OFF)."""

    __tablename__ = "clinic_closures"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[dt.date] = mapped_column(unique=True)
    reason: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[dt.datetime] = mapped_column(TZDateTime, server_default=func.now())


class VetAbsence(Base):
    """Дні відсутності лікаря, обидві межі включно (за календарем клініки)."""

    __tablename__ = "vet_absences"
    __table_args__ = (
        CheckConstraint("date_to >= date_from", name="date_order"),
        Index("ix_vet_absences_vet_id_date_from", "vet_id", "date_from"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    vet_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    date_from: Mapped[dt.date]
    date_to: Mapped[dt.date]
    reason: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[dt.datetime] = mapped_column(TZDateTime, server_default=func.now())

    vet: Mapped["User"] = relationship()
