from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime, str_enum
from app.models.enums import Sex


# групи видів: за ними підбирають лікаря (порожній User.vet_species — усі)
SPECIES_GROUPS = ("кіт", "собака", "птах", "гризун", "інше")


class Pet(Base):
    __tablename__ = "pets"
    __table_args__ = (
        CheckConstraint(
            "species_group IN (" + ", ".join(f"'{value}'" for value in SPECIES_GROUPS) + ")", name="species_group"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    species_group: Mapped[str] = mapped_column(String(20))
    # для показу: уточнення («хом'як») або назва групи («Кіт»)
    species: Mapped[str] = mapped_column(String(50))
    breed: Mapped[str | None] = mapped_column(String(100))
    sex: Mapped[Sex] = mapped_column(str_enum(Sex), server_default=Sex.UNKNOWN.value)
    microchip: Mapped[str | None] = mapped_column(String(32), unique=True)
    birth_date: Mapped[date | None]
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    photo: Mapped[str | None] = mapped_column(String(64))  # ім'я файлу в MEDIA_DIR/pets
    allergies: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list, server_default="{}")
    chronic_conditions: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())

    owner: Mapped["User"] = relationship(back_populates="pets")
    appointments: Mapped[list["Appointment"]] = relationship(back_populates="pet")
    medical_records: Mapped[list["MedicalRecord"]] = relationship(back_populates="pet")
    treatment_plans: Mapped[list["TreatmentPlan"]] = relationship(back_populates="pet")

    @property
    def photo_url(self) -> str | None:
        return f"/media/pets/{self.photo}" if self.photo else None
