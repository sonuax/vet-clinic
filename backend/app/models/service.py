from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, Numeric, String, false, text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, str_enum
from app.models.enums import RecordType


# «Груминг», «груминг» і «Груминг  » — одна назва
NORMALIZED_NAME = r"lower(regexp_replace(btrim(name), '\s+', ' ', 'g'))"


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("price >= 0", name="price_non_negative"),
        CheckConstraint("duration_minutes > 0", name="duration_positive"),
        Index("uq_services_name_normalized", text(NORMALIZED_NAME), unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int]
    is_active: Mapped[bool] = mapped_column(server_default=true())
    # запис на таку послугу вимагає опису скарги (Appointment.reason)
    requires_reason: Mapped[bool] = mapped_column(server_default=false())
    # яка форма «Завершити прийом» відкривається для цієї послуги
    record_type: Mapped[RecordType] = mapped_column(
        str_enum(RecordType), server_default=RecordType.EXAM.value
    )
