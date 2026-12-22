"""service record type, medical record fields per type, next vaccination reminders

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KINDS_OLD = ("APPOINTMENT_24H", "APPOINTMENT_2H", "PROCEDURE", "VACCINATION")
KINDS_NEW = KINDS_OLD + ("NEXT_VACCINATION",)


def _kinds(values) -> str:
    return "kind IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    # тип форми «Завершити прийом» залежить від послуги
    op.add_column(
        "services",
        sa.Column("record_type", sa.String(length=20), server_default="EXAM", nullable=False),
    )
    op.execute(
        """
        UPDATE services SET record_type = CASE
            WHEN name ILIKE '%вакцин%' THEN 'VACCINATION'
            WHEN name ILIKE '%огляд%' OR name ILIKE '%захворюван%' THEN 'EXAM'
            ELSE 'PROCEDURE'
        END
        """
    )
    op.create_check_constraint(
        op.f("ck_services_recordtype"),
        "services",
        "record_type IN ('EXAM', 'VACCINATION', 'PROCEDURE')",
    )

    # діагноз необов'язковий (профілактичний огляд, вакцинація)
    op.alter_column("medical_records", "diagnosis", existing_type=sa.String(length=500), nullable=True)
    op.add_column("medical_records", sa.Column("vaccine_name", sa.String(length=255), nullable=True))
    op.add_column("medical_records", sa.Column("vaccine_batch", sa.String(length=100), nullable=True))
    op.add_column("medical_records", sa.Column("next_vaccination_date", sa.Date(), nullable=True))
    op.add_column(
        "medical_records",
        sa.Column("needs_treatment_plan", sa.Boolean(), server_default=sa.false(), nullable=False),
    )

    # нагадування про наступне щеплення прив'язане до медичного запису
    op.drop_constraint(op.f("ck_reminders_reminderkind"), "reminders", type_="check")
    op.create_check_constraint(op.f("ck_reminders_reminderkind"), "reminders", _kinds(KINDS_NEW))
    op.add_column("reminders", sa.Column("medical_record_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_reminders_medical_record_id_medical_records"),
        "reminders",
        "medical_records",
        ["medical_record_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_reminders_medical_record_id"), "reminders", ["medical_record_id"])
    op.drop_constraint(op.f("ck_reminders_single_source"), "reminders", type_="check")
    op.create_check_constraint(
        op.f("ck_reminders_single_source"),
        "reminders",
        "num_nonnulls(appointment_id, procedure_id, medical_record_id) <= 1",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_reminders_single_source"), "reminders", type_="check")
    op.create_check_constraint(
        op.f("ck_reminders_single_source"), "reminders", "appointment_id IS NULL OR procedure_id IS NULL"
    )
    op.execute("DELETE FROM reminders WHERE kind = 'NEXT_VACCINATION'")
    op.drop_index(op.f("ix_reminders_medical_record_id"), table_name="reminders")
    op.drop_constraint(op.f("fk_reminders_medical_record_id_medical_records"), "reminders", type_="foreignkey")
    op.drop_column("reminders", "medical_record_id")
    op.drop_constraint(op.f("ck_reminders_reminderkind"), "reminders", type_="check")
    op.create_check_constraint(op.f("ck_reminders_reminderkind"), "reminders", _kinds(KINDS_OLD))
    for column in ("needs_treatment_plan", "next_vaccination_date", "vaccine_batch", "vaccine_name"):
        op.drop_column("medical_records", column)
    op.execute("UPDATE medical_records SET diagnosis = '' WHERE diagnosis IS NULL")
    op.alter_column("medical_records", "diagnosis", existing_type=sa.String(length=500), nullable=False)
    op.drop_constraint(op.f("ck_services_recordtype"), "services", type_="check")
    op.drop_column("services", "record_type")
