"""Шаблони висновку прийому й плану лікування: спільні для всіх лікарів клініки, автор зберігається.

Шаблон лише заповнює форму (запису чи плану) — сам нічого не створює. Не видаляється, лише деактивується.
"""

from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, SmallInteger, String, Text, Time, false, func, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.drug import Drug
from app.models.enums import MissedPolicy, PrescriptionKind, TreatmentPlace
from app.models.service import Service
from app.models.user import User


class PlanTemplate(Base):
    __tablename__ = "plan_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    # назва плану за замовчуванням
    title: Mapped[str] = mapped_column(String(255))
    # NULL — для всіх послуг
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"), index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())
    is_active: Mapped[bool] = mapped_column(server_default=true())

    service: Mapped[Service | None] = relationship(lazy="joined")
    created_by: Mapped[User] = relationship(lazy="joined")
    items: Mapped[list["PlanTemplateItem"]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        order_by="PlanTemplateItem.position",
        lazy="selectin",
    )

    @property
    def service_name(self) -> str | None:
        return self.service.name if self.service else None

    @property
    def created_by_name(self) -> str:
        return self.created_by.full_name


class PlanTemplateItem(Base):
    """Призначення шаблону: замість дати — година першої дози й зсув у днях від дня плану."""

    __tablename__ = "plan_template_items"
    __table_args__ = (
        CheckConstraint("interval_hours > 0", name="interval_positive"),
        CheckConstraint("duration_days > 0", name="duration_positive"),
        CheckConstraint("dose_mg_per_kg > 0", name="dose_positive"),
        CheckConstraint("unmarked_threshold BETWEEN 1 AND 3", name="unmarked_threshold_range"),
        CheckConstraint("first_dose_day_offset BETWEEN 0 AND 30", name="day_offset_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("plan_templates.id", ondelete="CASCADE"), index=True)
    kind: Mapped[PrescriptionKind] = mapped_column(str_enum(PrescriptionKind))
    name: Mapped[str] = mapped_column(String(255))
    drug_id: Mapped[int | None] = mapped_column(ForeignKey("drugs.id"), index=True)
    # фіксована доза текстом; за вагою — dose_mg_per_kg (доза рахується під вагу тварини при застосуванні)
    dosage: Mapped[str | None] = mapped_column(String(100))
    dose_mg_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    place: Mapped[TreatmentPlace] = mapped_column(str_enum(TreatmentPlace))
    interval_hours: Mapped[int | None]
    duration_days: Mapped[int | None]
    first_dose_time: Mapped[time] = mapped_column(Time)
    # 0 — сьогодні, 1 — завтра (від дня, коли шаблон застосовують)
    first_dose_day_offset: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    on_missed: Mapped[MissedPolicy] = mapped_column(str_enum(MissedPolicy), server_default=MissedPolicy.NONE.value)
    unmarked_alert: Mapped[bool] = mapped_column(server_default=false())
    unmarked_threshold: Mapped[int] = mapped_column(SmallInteger, server_default="2")
    notes: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(SmallInteger, server_default="0")

    template: Mapped[PlanTemplate] = relationship(back_populates="items")
    drug: Mapped[Drug | None] = relationship(lazy="selectin")


class RecordTemplate(Base):
    __tablename__ = "record_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"), index=True)
    # лише текстові поля запису, дозволені для типу послуги (без ваги й дат): {"diagnosis": "...", ...}
    fields: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    needs_treatment_plan: Mapped[bool] = mapped_column(server_default=false())
    plan_template_id: Mapped[int | None] = mapped_column(ForeignKey("plan_templates.id"), index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())
    is_active: Mapped[bool] = mapped_column(server_default=true())

    service: Mapped[Service | None] = relationship(lazy="joined")
    created_by: Mapped[User] = relationship(lazy="joined")
    plan_template: Mapped[PlanTemplate | None] = relationship(lazy="selectin")

    @property
    def service_name(self) -> str | None:
        return self.service.name if self.service else None

    @property
    def created_by_name(self) -> str:
        return self.created_by.full_name

    @property
    def plan_template_name(self) -> str | None:
        """Деактивований шаблон плану вже не пропонується."""
        return self.plan_template.name if self.plan_template and self.plan_template.is_active else None

    @property
    def active_plan_template_id(self) -> int | None:
        return self.plan_template_id if self.plan_template_name else None
