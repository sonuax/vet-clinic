"""vet specialization: users.specialization, users.vet_species, vet_services

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SPECIES = ("кіт", "собака", "птах", "гризун", "інше")


def upgrade() -> None:
    op.add_column("users", sa.Column("specialization", sa.String(length=100), nullable=True))
    # порожній список видів — лікар приймає всі види
    op.add_column(
        "users",
        sa.Column("vet_species", postgresql.ARRAY(sa.String(length=20)), server_default="{}", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_users_vet_species"),
        "users",
        "vet_species <@ ARRAY[" + ", ".join(f"'{value}'" for value in SPECIES) + "]::varchar[]",
    )
    op.create_table(
        "vet_services",
        sa.Column("vet_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id", ondelete="CASCADE"), nullable=False),
        sa.PrimaryKeyConstraint("vet_id", "service_id"),
    )
    op.create_index("ix_vet_services_service_id", "vet_services", ["service_id"])
    # наявні лікарі надають усі послуги й приймають усі види, щоб нічого не зламалося
    op.execute(
        "INSERT INTO vet_services (vet_id, service_id) "
        "SELECT u.id, s.id FROM users u CROSS JOIN services s WHERE u.role = 'VET'"
    )


def downgrade() -> None:
    op.drop_index("ix_vet_services_service_id", table_name="vet_services")
    op.drop_table("vet_services")
    op.drop_constraint(op.f("ck_users_vet_species"), "users", type_="check")
    op.drop_column("users", "vet_species")
    op.drop_column("users", "specialization")
