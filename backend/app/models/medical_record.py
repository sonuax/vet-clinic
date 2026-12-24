from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, Text, false, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime
from app.models.enums import RecordType


class MedicalRecord(Base):
    __tablename__ = "medical_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    vet_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    appointment_id: Mapped[int | None] = mapped_column(ForeignKey("appointments.id"), unique=True)
    # діагноз (огляд), висновок (процедура); для вакцинації й профілактичного огляду необов'язковий
    diagnosis: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)
    complaints: Mapped[str | None] = mapped_column(Text)
    examination: Mapped[str | None] = mapped_column(Text)
    recommendations: Mapped[str | None] = mapped_column(Text)
    # вакцинація
    vaccine_name: Mapped[str | None] = mapped_column(String(255))
    vaccine_batch: Mapped[str | None] = mapped_column(String(100))
    next_vaccination_date: Mapped[date | None]
    # рекомендована дата повторного огляду (огляд, процедура)
    follow_up_date: Mapped[date | None]
    # подальші дії після огляду чи процедури: потрібен план лікування
    needs_treatment_plan: Mapped[bool] = mapped_column(server_default=false())
    # вага тварини на момент прийому
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())

    pet: Mapped["Pet"] = relationship(back_populates="medical_records")
    vet: Mapped["User"] = relationship()
    appointment: Mapped["Appointment | None"] = relationship()

    @property
    def record_type(self) -> RecordType:
        """Тип запису береться з послуги прийому; без неї — звичайний огляд."""
        service = self.appointment.service if self.appointment else None
        return service.record_type if service else RecordType.EXAM
