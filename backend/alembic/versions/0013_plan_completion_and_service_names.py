"""plan completion with early close reason and notice, case-insensitive service names, dose to 0.01 mg

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-25
"""
from decimal import ROUND_HALF_UP, Decimal
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KINDS_OLD = (
    "APPOINTMENT_24H", "APPOINTMENT_2H", "PROCEDURE", "PROCEDURE_DUE", "VACCINATION", "NEXT_VACCINATION",
    "FOLLOW_UP", "VISIT_CANCELLED", "VISIT_MOVED",
)
SOURCES_OLD = "appointment_id, procedure_id, medical_record_id"
CLEAN = r"regexp_replace(btrim(name), '\s+', ' ', 'g')"


def _reminder_checks(kinds, sources: str) -> None:
    for name in ("ck_reminders_reminderkind", "ck_reminders_single_source"):
        op.drop_constraint(op.f(name), "reminders", type_="check")
    values = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(op.f("ck_reminders_reminderkind"), "reminders", f"kind IN ({values})")
    op.create_check_constraint(op.f("ck_reminders_single_source"), "reminders", f"num_nonnulls({sources}) <= 1")


def _text(dose: Decimal) -> str:
    return f" {dose.normalize():f} мг".replace(".", ",")


def _small_doses(bind) -> None:
    """Дози до 1 мг у ще не виконаних процедурах: 0,3 → 0,28, також у тексті нагадувань, що чекають."""
    rows = bind.execute(
        sa.text(
            "SELECT id, dose_mg, dose_weight_kg * dose_mg_per_kg AS exact FROM treatment_procedures "
            "WHERE status = 'PLANNED' AND scheduled_at > now() AND dose_mg IS NOT NULL "
            "AND dose_weight_kg * dose_mg_per_kg < 1"
        )
    ).all()
    for procedure_id, old, exact in rows:
        new = exact.quantize(Decimal("0.01"), ROUND_HALF_UP)
        if new == old:
            continue
        bind.execute(
            sa.text("UPDATE treatment_procedures SET dose_mg = :dose WHERE id = :id"), {"dose": new, "id": procedure_id}
        )
        bind.execute(
            sa.text(
                "UPDATE reminders SET message = replace(message, :old, :new) "
                "WHERE procedure_id = :id AND status = 'PENDING'"
            ),
            {"old": _text(old), "new": _text(new), "id": procedure_id},
        )


def upgrade() -> None:
    op.add_column("treatment_plans", sa.Column("close_reason", sa.String(length=255), nullable=True))
    # плани, де все вже відмічено, досі лишалися активними; звістку за них не надсилаємо
    op.execute(
        "UPDATE treatment_plans p SET status = 'COMPLETED' WHERE status = 'ACTIVE' "
        "AND EXISTS (SELECT 1 FROM treatment_procedures t WHERE t.plan_id = p.id AND t.status IN ('DONE', 'SKIPPED')) "
        "AND NOT EXISTS (SELECT 1 FROM treatment_procedures t WHERE t.plan_id = p.id AND t.status = 'PLANNED')"
    )

    op.add_column("reminders", sa.Column("plan_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_reminders_plan_id_treatment_plans"), "reminders", "treatment_plans", ["plan_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index(op.f("ix_reminders_plan_id"), "reminders", ["plan_id"])
    _reminder_checks((*KINDS_OLD, "PLAN_COMPLETED"), f"{SOURCES_OLD}, plan_id")

    op.drop_constraint(op.f("uq_services_name"), "services", type_="unique")
    # назви, що відрізнялися лише регістром чи пробілами: новіша отримує свій номер, прийоми не змінюються
    op.execute(
        f"UPDATE services SET name = left({CLEAN}, 240) || ' (' || id || ')' WHERE id IN (SELECT id FROM ("
        f"SELECT id, row_number() OVER (PARTITION BY lower({CLEAN}) ORDER BY id) AS n FROM services) s WHERE n > 1)"
    )
    op.execute(f"UPDATE services SET name = {CLEAN} WHERE name <> {CLEAN}")
    op.create_index("uq_services_name_normalized", "services", [sa.text(f"lower({CLEAN})")], unique=True)

    op.alter_column("treatment_procedures", "dose_mg", type_=sa.Numeric(10, 2), existing_type=sa.Numeric(10, 1))
    _small_doses(op.get_bind())


def downgrade() -> None:
    op.alter_column("treatment_procedures", "dose_mg", type_=sa.Numeric(10, 1), existing_type=sa.Numeric(10, 2))
    op.drop_index("uq_services_name_normalized", table_name="services")
    op.create_unique_constraint(op.f("uq_services_name"), "services", ["name"])
    op.execute("DELETE FROM reminders WHERE kind = 'PLAN_COMPLETED'")
    _reminder_checks(KINDS_OLD, SOURCES_OLD)
    op.drop_index(op.f("ix_reminders_plan_id"), table_name="reminders")
    op.drop_constraint(op.f("fk_reminders_plan_id_treatment_plans"), "reminders", type_="foreignkey")
    op.drop_column("reminders", "plan_id")
    op.drop_column("treatment_plans", "close_reason")
