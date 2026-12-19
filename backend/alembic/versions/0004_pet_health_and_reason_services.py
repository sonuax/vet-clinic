"""pet health fields and services that require a reason

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "pets",
        sa.Column("allergies", postgresql.ARRAY(sa.String(length=100)), server_default="{}", nullable=False),
    )
    op.add_column("pets", sa.Column("chronic_conditions", sa.Text(), nullable=True))
    op.add_column("pets", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column(
        "services",
        sa.Column("requires_reason", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.execute("UPDATE services SET requires_reason = true WHERE name = 'Прийом при захворюванні'")


def downgrade() -> None:
    op.drop_column("services", "requires_reason")
    for column in ("notes", "chronic_conditions", "allergies"):
        op.drop_column("pets", column)
