"""drugs catalog with composition and allergen groups; prescriptions.drug_id

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-31
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0017"
down_revision: Union[str, None] = "0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# значення фіксовані (app.models.enums.AllergenGroup); міграція не залежить від коду, тож список тут
GROUPS = (
    "CEREALS", "CHICKEN", "BEEF", "FISH", "DAIRY", "EGGS", "SOY",
    "PENICILLINS", "CEPHALOSPORINS", "SULFONAMIDES", "NSAIDS", "GELATIN",
)
CLEAN = r"regexp_replace(btrim(name), '\s+', ' ', 'g')"


def upgrade() -> None:
    op.create_table(
        "drugs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("active_substance", sa.String(length=255), nullable=False),
        sa.Column("excipients", sa.Text(), nullable=True),
        sa.Column("allergen_groups", postgresql.ARRAY(sa.String(length=20)), server_default="{}", nullable=False),
        sa.Column("instruction_url", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "allergen_groups <@ ARRAY[" + ", ".join(f"'{group}'" for group in GROUPS) + "]::varchar[]",
            name=op.f("ck_drugs_allergen_groups"),
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], name=op.f("fk_drugs_created_by_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drugs")),
    )
    op.create_index(op.f("ix_drugs_created_by_id"), "drugs", ["created_by_id"])
    op.create_index("uq_drugs_name_normalized", "drugs", [sa.text(f"lower({CLEAN})")], unique=True)
    op.add_column("prescriptions", sa.Column("drug_id", sa.Integer(), nullable=True))
    op.create_foreign_key(op.f("fk_prescriptions_drug_id_drugs"), "prescriptions", "drugs", ["drug_id"], ["id"])
    op.create_index(op.f("ix_prescriptions_drug_id"), "prescriptions", ["drug_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_prescriptions_drug_id"), table_name="prescriptions")
    op.drop_constraint(op.f("fk_prescriptions_drug_id_drugs"), "prescriptions", type_="foreignkey")
    op.drop_column("prescriptions", "drug_id")
    op.drop_index("uq_drugs_name_normalized", table_name="drugs")
    op.drop_index(op.f("ix_drugs_created_by_id"), table_name="drugs")
    op.drop_table("drugs")
