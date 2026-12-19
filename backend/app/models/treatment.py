from datetime import date, datetime

from sqlalchemy import ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.enums import ProcedureStatus, TreatmentPlanStatus


class TreatmentPlan(Base):
    __tablename__ = "treatment_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    vet_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    medical_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("medical_records.id"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date]
    end_date: Mapped[date | None]
    status: Mapped[TreatmentPlanStatus] = mapped_column(
        str_enum(TreatmentPlanStatus), server_default=TreatmentPlanStatus.ACTIVE.value
    )
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())

    pet: Mapped["Pet"] = relationship(back_populates="treatment_plans")
    vet: Mapped["User"] = relationship()
    medical_record: Mapped["MedicalRecord | None"] = relationship()
    procedures: Mapped[list["TreatmentProcedure"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TreatmentProcedure.scheduled_at",
    )


class TreatmentProcedure(Base):
    __tablename__ = "treatment_procedures"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("treatment_plans.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    scheduled_at: Mapped[datetime] = mapped_column(TZDateTime)
    status: Mapped[ProcedureStatus] = mapped_column(
        str_enum(ProcedureStatus), server_default=ProcedureStatus.PLANNED.value
    )
    notes: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(TZDateTime)

    plan: Mapped["TreatmentPlan"] = relationship(back_populates="procedures")
