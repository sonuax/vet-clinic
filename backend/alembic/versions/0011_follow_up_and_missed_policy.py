"""follow-up date in medical records, missed dose policy, cancelled procedures

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-24
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KINDS_OLD = ("APPOINTMENT_24H", "APPOINTMENT_2H", "PROCEDURE", "VACCINATION", "NEXT_VACCINATION")
KINDS_NEW = KINDS_OLD + ("FOLLOW_UP",)
STATUSES_OLD = ("PLANNED", "DONE", "SKIPPED")
STATUSES_NEW = STATUSES_OLD + ("CANCELLED",)


def _check(table: str, name: str, column: str, values, *, replace: bool = True) -> None:
    constraint = op.f(f"ck_{table}_{name}")
    if replace:
        op.drop_constraint(constraint, table, type_="check")
    op.create_check_constraint(constraint, table, f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")")


def upgrade() -> None:
    op.add_column("medical_records", sa.Column("follow_up_date", sa.Date(), nullable=True))
    _check("reminders", "reminderkind", "kind", KINDS_NEW)

    # що робити з пропущеною дозою
    op.add_column(
        "prescriptions",
        sa.Column("on_missed", sa.String(length=20), server_default="NONE", nullable=False),
    )
    _check("prescriptions", "missedpolicy", "on_missed", ("NONE", "APPEND"), replace=False)
    # процедура, додана в кінець курсу замість пропущеної
    op.add_column("treatment_procedures", sa.Column("replaces_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_treatment_procedures_replaces_id_treatment_procedures"),
        "treatment_procedures",
        "treatment_procedures",
        ["replaces_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(op.f("uq_treatment_procedures_replaces_id"), "treatment_procedures", ["replaces_id"])

    # невідмічені процедури скасованих планів
    _check("treatment_procedures", "procedurestatus", "status", STATUSES_NEW)
    op.execute(
        """
        UPDATE treatment_procedures AS t SET status = 'CANCELLED'
        FROM treatment_plans AS p
        WHERE t.plan_id = p.id AND p.status = 'CANCELLED' AND t.status = 'PLANNED'
        """
    )


def downgrade() -> None:
    op.execute("UPDATE treatment_procedures SET status = 'PLANNED' WHERE status = 'CANCELLED'")
    _check("treatment_procedures", "procedurestatus", "status", STATUSES_OLD)
    op.drop_constraint(op.f("uq_treatment_procedures_replaces_id"), "treatment_procedures", type_="unique")
    op.drop_constraint(
        op.f("fk_treatment_procedures_replaces_id_treatment_procedures"), "treatment_procedures", type_="foreignkey"
    )
    op.drop_column("treatment_procedures", "replaces_id")
    op.drop_constraint(op.f("ck_prescriptions_missedpolicy"), "prescriptions", type_="check")
    op.drop_column("prescriptions", "on_missed")
    op.execute("DELETE FROM reminders WHERE kind = 'FOLLOW_UP'")
    _check("reminders", "reminderkind", "kind", KINDS_OLD)
    op.drop_column("medical_records", "follow_up_date")
