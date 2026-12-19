"""treatment schedule doses and pet photo

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("pets", sa.Column("photo", sa.String(length=64), nullable=True))
    op.add_column("prescriptions", sa.Column("dose_mg_per_kg", sa.Numeric(8, 3), nullable=True))
    op.create_check_constraint(
        op.f("ck_prescriptions_dose_positive"), "prescriptions", "dose_mg_per_kg > 0"
    )
    op.add_column(
        "treatment_procedures",
        sa.Column("rescheduled", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("treatment_procedures", sa.Column("dose_mg", sa.Numeric(10, 1), nullable=True))
    op.add_column("treatment_procedures", sa.Column("dose_weight_kg", sa.Numeric(5, 2), nullable=True))
    op.add_column("treatment_procedures", sa.Column("dose_mg_per_kg", sa.Numeric(8, 3), nullable=True))


def downgrade() -> None:
    for column in ("dose_mg_per_kg", "dose_weight_kg", "dose_mg", "rescheduled"):
        op.drop_column("treatment_procedures", column)
    op.drop_constraint(op.f("ck_prescriptions_dose_positive"), "prescriptions", type_="check")
    op.drop_column("prescriptions", "dose_mg_per_kg")
    op.drop_column("pets", "photo")
