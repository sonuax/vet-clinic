from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.enums import ReminderChannel, ReminderKind, ReminderStatus


class Reminder(Base):
    __tablename__ = "reminders"
    __table_args__ = (
        # нагадування стосується одного: прийому, процедури, медичного запису або плану лікування
        CheckConstraint(
            "num_nonnulls(appointment_id, procedure_id, medical_record_id, plan_id) <= 1", name="single_source"
        ),
        Index("ix_reminders_status_remind_at", "status", "remind_at"),
        Index("ix_reminders_user_id_channel_status", "user_id", "channel", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    appointment_id: Mapped[int | None] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE"), index=True
    )
    procedure_id: Mapped[int | None] = mapped_column(
        ForeignKey("treatment_procedures.id", ondelete="CASCADE"), index=True
    )
    medical_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("medical_records.id", ondelete="CASCADE"), index=True
    )
    plan_id: Mapped[int | None] = mapped_column(
        ForeignKey("treatment_plans.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[ReminderKind] = mapped_column(str_enum(ReminderKind))
    message: Mapped[str] = mapped_column(String(500))
    remind_at: Mapped[datetime] = mapped_column(TZDateTime)
    status: Mapped[ReminderStatus] = mapped_column(
        str_enum(ReminderStatus), server_default=ReminderStatus.PENDING.value
    )
    channel: Mapped[ReminderChannel] = mapped_column(
        str_enum(ReminderChannel), server_default=ReminderChannel.IN_APP.value
    )
    # коли відбудеться подія (прийом чи процедура): після неї нагадувати вже нема сенсу
    event_at: Mapped[datetime] = mapped_column(TZDateTime)
    # зроблені спроби надсилання; після помилки наступна не раніше retry_at
    attempts: Mapped[int] = mapped_column(server_default="0")
    retry_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    # для IN_APP: коли власник побачив сповіщення
    read_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    error: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())

    user: Mapped["User"] = relationship()
    appointment: Mapped["Appointment | None"] = relationship()
    procedure: Mapped["TreatmentProcedure | None"] = relationship()
    medical_record: Mapped["MedicalRecord | None"] = relationship()
    plan: Mapped["TreatmentPlan | None"] = relationship()
