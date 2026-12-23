"""place is stored per procedure, so changing it in a prescription affects only unmarked ones

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "treatment_procedures",
        sa.Column("place", sa.String(length=20), server_default="CLINIC", nullable=False),
    )
    # наявні процедури беруть місце зі свого призначення; без призначення — у клініці
    op.execute(
        """
        UPDATE treatment_procedures AS t SET place = p.place
        FROM prescriptions AS p WHERE t.prescription_id = p.id
        """
    )
    op.create_check_constraint(
        op.f("ck_treatment_procedures_treatmentplace"),
        "treatment_procedures",
        "place IN ('HOME', 'CLINIC')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_treatment_procedures_treatmentplace"), "treatment_procedures", type_="check"
    )
    op.drop_column("treatment_procedures", "place")
