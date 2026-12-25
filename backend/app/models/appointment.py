from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, false, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.enums import AppointmentStatus


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="time_order"),
        Index("ix_appointments_vet_id_starts_at", "vet_id", "starts_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    vet_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(TZDateTime)
    ends_at: Mapped[datetime] = mapped_column(TZDateTime)
    status: Mapped[AppointmentStatus] = mapped_column(
        str_enum(AppointmentStatus), server_default=AppointmentStatus.SCHEDULED.value
    )
    # «Що турбує?» або «Коментар для лікаря»
    reason: Mapped[str | None] = mapped_column(String(500))
    # для CANCELLED_BY_CLINIC, а також для CANCELLED через деактивацію акаунта власника
    cancel_reason: Mapped[str | None] = mapped_column(String(255))
    # лікар ще не бачив, що прийом скасовано через деактивацію акаунта (дзвіночок)
    vet_notice: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())

    pet: Mapped["Pet"] = relationship(back_populates="appointments")
    vet: Mapped["User"] = relationship()
    service: Mapped["Service | None"] = relationship()
