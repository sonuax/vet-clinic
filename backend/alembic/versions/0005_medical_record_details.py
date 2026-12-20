"""complaints, examination, weight and recommendations in medical records

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-20
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TEXTS = ("complaints", "examination", "recommendations")


def upgrade() -> None:
    for column in TEXTS:
        op.add_column("medical_records", sa.Column(column, sa.Text(), nullable=True))
    op.add_column("medical_records", sa.Column("weight_kg", sa.Numeric(precision=5, scale=2), nullable=True))


def downgrade() -> None:
    for column in ("weight_kg", *TEXTS):
        op.drop_column("medical_records", column)
