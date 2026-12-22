from decimal import Decimal

from sqlalchemy import CheckConstraint, Numeric, String, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, str_enum
from app.models.enums import RecordType


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("price >= 0", name="price_non_negative"),
        CheckConstraint("duration_minutes > 0", name="duration_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int]
    is_active: Mapped[bool] = mapped_column(server_default=true())
    # запис на таку послугу вимагає опису скарги (Appointment.reason)
    requires_reason: Mapped[bool] = mapped_column(server_default=false())
    # яка форма «Завершити прийом» відкривається для цієї послуги
    record_type: Mapped[RecordType] = mapped_column(
        str_enum(RecordType), server_default=RecordType.EXAM.value
    )
