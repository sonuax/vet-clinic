"""alert the owner after several unmarked home doses in a row

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0016"
down_revision: Union[str, None] = "0015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KINDS_OLD = (
    "APPOINTMENT_24H", "APPOINTMENT_2H", "PROCEDURE", "PROCEDURE_DUE", "VACCINATION", "NEXT_VACCINATION",
    "FOLLOW_UP", "VISIT_CANCELLED", "VISIT_MOVED", "PLAN_COMPLETED",
)


def _reminder_kinds(kinds) -> None:
    op.drop_constraint(op.f("ck_reminders_reminderkind"), "reminders", type_="check")
    values = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(op.f("ck_reminders_reminderkind"), "reminders", f"kind IN ({values})")


def upgrade() -> None:
    op.add_column("prescriptions", sa.Column("unmarked_alert", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column(
        "prescriptions", sa.Column("unmarked_threshold", sa.SmallInteger(), server_default="2", nullable=False)
    )
    op.add_column("prescriptions", sa.Column("unmarked_alert_sent_for", sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f("ck_prescriptions_unmarked_threshold_range"), "prescriptions", "unmarked_threshold BETWEEN 1 AND 3"
    )
    _reminder_kinds((*KINDS_OLD, "UNMARKED_DOSES"))


def downgrade() -> None:
    op.execute("DELETE FROM reminders WHERE kind = 'UNMARKED_DOSES'")
    _reminder_kinds(KINDS_OLD)
    op.drop_constraint(op.f("ck_prescriptions_unmarked_threshold_range"), "prescriptions", type_="check")
    op.drop_column("prescriptions", "unmarked_alert_sent_for")
    op.drop_column("prescriptions", "unmarked_threshold")
    op.drop_column("prescriptions", "unmarked_alert")
