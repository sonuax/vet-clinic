from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, SmallInteger, String, Text, false, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.drug import Drug  # noqa: F401 — для relationship("Drug")
from app.models.enums import (
    MissedPolicy,
    PrescriptionKind,
    ProcedureStatus,
    TreatmentPlace,
    TreatmentPlanStatus,
    UserRole,
)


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
    # лише для плану, який лікар завершив достроково; автоматично завершений причини не має
    close_reason: Mapped[str | None] = mapped_column(String(255))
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
    prescriptions: Mapped[list["Prescription"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Prescription.id",
    )
    # стаціонар за призначеннями «у стаціонарі»: один на план
    hospital_stay: Mapped["HospitalStay | None"] = relationship(
        back_populates="plan", cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )


class Prescription(Base):
    """Призначення в плані лікування, з якого формуються окремі процедури."""

    __tablename__ = "prescriptions"
    __table_args__ = (
        CheckConstraint("interval_hours > 0", name="interval_positive"),
        CheckConstraint("duration_days > 0", name="duration_positive"),
        CheckConstraint("dose_mg_per_kg > 0", name="dose_positive"),
        CheckConstraint("unmarked_threshold BETWEEN 1 AND 3", name="unmarked_threshold_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("treatment_plans.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[PrescriptionKind] = mapped_column(str_enum(PrescriptionKind))
    name: Mapped[str] = mapped_column(String(255))
    dosage: Mapped[str | None] = mapped_column(String(100))
    dose_mg_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    # без значення в запиті: препарат — вдома, процедура й вакцинація — у стаціонарі (CLINIC)
    place: Mapped[TreatmentPlace] = mapped_column(
        str_enum(TreatmentPlace), server_default=TreatmentPlace.CLINIC.value
    )
    on_missed: Mapped[MissedPolicy] = mapped_column(
        str_enum(MissedPolicy), server_default=MissedPolicy.NONE.value
    )
    interval_hours: Mapped[int | None]
    duration_days: Mapped[int | None]
    first_dose_at: Mapped[datetime] = mapped_column(TZDateTime)
    notes: Mapped[str | None] = mapped_column(Text)
    # «Нагадати власнику, якщо не відмічає» (лише для place = HOME, services/unmarked_alerts.py):
    # після скількох невідмічених доз поспіль і про яку останню дозу серії вже надіслано
    unmarked_alert: Mapped[bool] = mapped_column(server_default=false())
    unmarked_threshold: Mapped[int] = mapped_column(SmallInteger, server_default="2")
    unmarked_alert_sent_for: Mapped[int | None]
    # препарат із довідника (склад і алергени); NULL — призначення без довідника, лише назва
    drug_id: Mapped[int | None] = mapped_column(ForeignKey("drugs.id"), index=True)

    plan: Mapped["TreatmentPlan"] = relationship(back_populates="prescriptions")
    drug: Mapped["Drug | None"] = relationship(lazy="selectin")
    procedures: Mapped[list["TreatmentProcedure"]] = relationship(
        back_populates="prescription", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def in_hospital(self) -> bool:
        """«У стаціонарі»: CLINIC, але не вакцинація (вакцинація стаціонар не створює, навіть зі старим CLINIC)."""
        return self.place == TreatmentPlace.CLINIC and self.kind != PrescriptionKind.VACCINATION


class TreatmentProcedure(Base):
    __tablename__ = "treatment_procedures"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("treatment_plans.id", ondelete="CASCADE"), index=True
    )
    prescription_id: Mapped[int | None] = mapped_column(
        ForeignKey("prescriptions.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    scheduled_at: Mapped[datetime] = mapped_column(TZDateTime)
    status: Mapped[ProcedureStatus] = mapped_column(
        str_enum(ProcedureStatus), server_default=ProcedureStatus.PLANNED.value
    )
    notes: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(TZDateTime)
    # хто відмітив (власник чи лікар)
    completed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # додана в кінець курсу замість цієї пропущеної процедури
    replaces_id: Mapped[int | None] = mapped_column(
        ForeignKey("treatment_procedures.id", ondelete="CASCADE"), unique=True
    )
    # перенесено з нічних годин
    rescheduled: Mapped[bool] = mapped_column(server_default=false())
    # доза та з чого її розраховано (вага й норма на момент генерації)
    dose_mg: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    dose_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    dose_mg_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    # місце виконання береться з призначення при створенні; зміна в призначенні
    # переносить лише невідмічені процедури
    place: Mapped[TreatmentPlace] = mapped_column(
        str_enum(TreatmentPlace), server_default=TreatmentPlace.CLINIC.value
    )

    plan: Mapped["TreatmentPlan"] = relationship(back_populates="procedures")
    prescription: Mapped["Prescription | None"] = relationship(back_populates="procedures")
    completed_by: Mapped["User | None"] = relationship()

    @property
    def pet_id(self) -> int:
        return self.plan.pet_id

    @property
    def kind(self) -> PrescriptionKind | None:
        return self.prescription.kind if self.prescription else None

    @property
    def is_vaccination(self) -> bool:
        return self.kind == PrescriptionKind.VACCINATION

    @property
    def owner_marks(self) -> bool:
        """Відмічає власник: «вдома», крім вакцинації (щеплення робить і відмічає лікар)."""
        return self.place == TreatmentPlace.HOME and not self.is_vaccination

    @property
    def in_hospital(self) -> bool:
        """«У стаціонарі»: CLINIC, крім вакцинації."""
        return self.place == TreatmentPlace.CLINIC and not self.is_vaccination

    @property
    def plan_closed(self) -> bool:
        """План скасовано або завершено достроково: відмітки вже не змінюються."""
        return self.plan.status == TreatmentPlanStatus.CANCELLED or self.plan.close_reason is not None

    @property
    def completed_by_name(self) -> str | None:
        return self.completed_by.full_name if self.completed_by else None

    @property
    def completed_by_role(self) -> UserRole | None:
        return self.completed_by.role if self.completed_by else None

    @property
    def dosage(self) -> str | None:
        return self.prescription.dosage if self.prescription else None


# ті самі правила в SQL
PROCEDURE_IS_VACCINATION = TreatmentProcedure.prescription.has(Prescription.kind == PrescriptionKind.VACCINATION)
# відмічає власник (і нагадування «вдома», невідмічені дози — лише для них)
OWNER_MARKS = (TreatmentProcedure.place == TreatmentPlace.HOME) & ~PROCEDURE_IS_VACCINATION
# відмічає лікар: «у стаціонарі» й усі вакцинації
VET_MARKS = (TreatmentProcedure.place == TreatmentPlace.CLINIC) | PROCEDURE_IS_VACCINATION
IN_HOSPITAL = (TreatmentProcedure.place == TreatmentPlace.CLINIC) & ~PROCEDURE_IS_VACCINATION
