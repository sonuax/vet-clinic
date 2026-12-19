from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.enums import ReminderStatus


class Reminder(Base):
    __tablename__ = "reminders"
    __table_args__ = (
        # нагадування стосується або прийому, або процедури, або нічого (довільне)
        CheckConstraint("appointment_id IS NULL OR procedure_id IS NULL", name="single_source"),
        Index("ix_reminders_status_remind_at", "status", "remind_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    appointment_id: Mapped[int | None] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE"), index=True
    )
    procedure_id: Mapped[int | None] = mapped_column(
        ForeignKey("treatment_procedures.id", ondelete="CASCADE"), index=True
    )
    message: Mapped[str] = mapped_column(String(500))
    remind_at: Mapped[datetime] = mapped_column(TZDateTime)
    status: Mapped[ReminderStatus] = mapped_column(
        str_enum(ReminderStatus), server_default=ReminderStatus.PENDING.value
    )
    sent_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())

    user: Mapped["User"] = relationship()
    appointment: Mapped["Appointment | None"] = relationship()
    procedure: Mapped["TreatmentProcedure | None"] = relationship()
