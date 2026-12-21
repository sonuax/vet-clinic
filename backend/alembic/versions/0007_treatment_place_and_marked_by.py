"""prescription place (home / clinic) and who marked a procedure

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "prescriptions",
        sa.Column("place", sa.String(length=20), server_default="CLINIC", nullable=False),
    )
    # наявні призначення: препарат — вдома, решта — у клініці
    op.execute("UPDATE prescriptions SET place = 'HOME' WHERE kind = 'MEDICATION'")
    op.create_check_constraint(
        op.f("ck_prescriptions_treatmentplace"),
        "prescriptions",
        "place IN ('HOME', 'CLINIC')",
    )
    op.add_column("treatment_procedures", sa.Column("completed_by_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_treatment_procedures_completed_by_id_users"),
        "treatment_procedures",
        "users",
        ["completed_by_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_treatment_procedures_completed_by_id_users"), "treatment_procedures", type_="foreignkey"
    )
    op.drop_column("treatment_procedures", "completed_by_id")
    op.drop_constraint(op.f("ck_prescriptions_treatmentplace"), "prescriptions", type_="check")
    op.drop_column("prescriptions", "place")
