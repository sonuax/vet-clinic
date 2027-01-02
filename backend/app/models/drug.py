from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, false, func, text, true
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TZDateTime
from app.models.enums import AllergenGroup
from app.models.service import NORMALIZED_NAME
from app.models.user import User

ALLERGEN_VALUES = ", ".join(f"'{group.value}'" for group in AllergenGroup)


class Drug(Base):
    """Довідник препаратів клініки: склад і групи алергенів для підказки в плані лікування.

    Не видаляється (на препарат посилаються призначення) — лише деактивується (`is_active`).
    """

    __tablename__ = "drugs"
    __table_args__ = (
        CheckConstraint(f"allergen_groups <@ ARRAY[{ALLERGEN_VALUES}]::varchar[]", name="allergen_groups"),
        # «Омепразол», «омепразол» і «Омепразол  » — одна назва
        Index("uq_drugs_name_normalized", text(NORMALIZED_NAME), unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    active_substance: Mapped[str] = mapped_column(String(255))
    # допоміжні речовини: вільний текст через кому
    excipients: Mapped[str | None] = mapped_column(Text)
    allergen_groups: Mapped[list[str]] = mapped_column(ARRAY(String(20)), default=list, server_default="{}")
    instruction_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(server_default=true())
    # склад підтверджено адміністратором; додані лікарем через «Додати в довідник» — ні, доки адмін не перевірить
    verified: Mapped[bool] = mapped_column(server_default=false())
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, server_default=func.now())

    created_by: Mapped[User] = relationship(lazy="joined")

    @property
    def created_by_name(self) -> str:
        return self.created_by.full_name
