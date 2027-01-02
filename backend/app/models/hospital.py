from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.enums import HospitalStayStatus


class HospitalStay(Base):
    """Перебування тварини в стаціонарі за планом лікування (призначення «у стаціонарі»).

    Оплата за добу: ціна — знімок ціни послуги «Стаціонар (доба)» на момент госпіталізації.
    `days` і `total` заповнюються при виписці; поточну вартість активного рахує `services/hospital.py`.
    """

    __tablename__ = "hospital_stays"
    __table_args__ = (
        CheckConstraint("price_per_day >= 0", name="price_non_negative"),
        CheckConstraint("planned_discharge_at > admitted_at", name="discharge_after_admission"),
        # 0 діб — виписано ще до госпіталізації (план скасовано заздалегідь), без оплати
        CheckConstraint("days >= 0", name="days_non_negative"),
        CheckConstraint(
            "(status = 'ACTIVE') = (discharged_at IS NULL) AND (discharged_at IS NULL) = (days IS NULL) "
            "AND (days IS NULL) = (total IS NULL)",
            name="discharge_fields",
        ),
        # одна активна госпіталізація на тварину
        Index("uq_hospital_stays_active_pet", "pet_id", unique=True, postgresql_where=text("status = 'ACTIVE'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("treatment_plans.id", ondelete="CASCADE"), unique=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"), index=True)
    vet_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"), index=True)
    price_per_day: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    admitted_at: Mapped[datetime] = mapped_column(TZDateTime)
    planned_discharge_at: Mapped[datetime] = mapped_column(TZDateTime)
    discharged_at: Mapped[datetime | None] = mapped_column(TZDateTime, index=True)
    days: Mapped[int | None]
    total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    status: Mapped[HospitalStayStatus] = mapped_column(
        str_enum(HospitalStayStatus), server_default=HospitalStayStatus.ACTIVE.value
    )
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())

    plan: Mapped["TreatmentPlan"] = relationship(back_populates="hospital_stay")
    pet: Mapped["Pet"] = relationship()
    vet: Mapped["User"] = relationship()
    service: Mapped["Service"] = relationship()

    @property
    def pet_name(self) -> str:
        return self.pet.name

    @property
    def plan_title(self) -> str:
        return self.plan.title

    @property
    def vet_name(self) -> str:
        return self.vet.full_name

    @property
    def remaining(self) -> int:
        """Невідмічені процедури «у стаціонарі», що мають відбутися після цього моменту."""
        from app.services import hospital

        return len(hospital.remaining(self))
