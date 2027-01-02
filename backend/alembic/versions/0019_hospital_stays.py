"""hospital stays with a daily price: a plan with procedures «у стаціонарі» admits the pet

Revision ID: 0019
Revises: 0018
Create Date: 2027-01-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0019"
down_revision: Union[str, None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KINDS_OLD = (
    "APPOINTMENT_24H", "APPOINTMENT_2H", "PROCEDURE", "PROCEDURE_DUE", "VACCINATION", "NEXT_VACCINATION",
    "FOLLOW_UP", "VISIT_CANCELLED", "VISIT_MOVED", "PLAN_COMPLETED", "UNMARKED_DOSES",
)
KINDS_NEW = (*KINDS_OLD, "HOSPITAL_ADMITTED", "HOSPITAL_DISCHARGED")
RECORD_TYPES_OLD = ("EXAM", "VACCINATION", "PROCEDURE")
RECORD_TYPES_NEW = (*RECORD_TYPES_OLD, "HOSPITAL")
HOSPITAL_SERVICE = "Стаціонар (доба)"


def _check(table: str, name: str, column: str, values) -> None:
    op.drop_constraint(op.f(name), table, type_="check")
    listed = ", ".join(f"'{value}'" for value in values)
    op.create_check_constraint(op.f(name), table, f"{column} IN ({listed})")


def upgrade() -> None:
    _check("services", "ck_services_recordtype", "record_type", RECORD_TYPES_NEW)
    _check("reminders", "ck_reminders_reminderkind", "kind", KINDS_NEW)
    op.create_table(
        "hospital_stays",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("pet_id", sa.Integer(), nullable=False),
        sa.Column("vet_id", sa.Integer(), nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=False),
        sa.Column("price_per_day", sa.Numeric(10, 2), nullable=False),
        sa.Column("admitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("planned_discharge_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("discharged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("days", sa.Integer(), nullable=True),
        sa.Column("total", sa.Numeric(12, 2), nullable=True),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "DISCHARGED", name="hospitalstaystatus", native_enum=False, create_constraint=True, length=20),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("price_per_day >= 0", name=op.f("ck_hospital_stays_price_non_negative")),
        sa.CheckConstraint("planned_discharge_at > admitted_at", name=op.f("ck_hospital_stays_discharge_after_admission")),
        sa.CheckConstraint("days >= 0", name=op.f("ck_hospital_stays_days_non_negative")),
        sa.CheckConstraint(
            "(status = 'ACTIVE') = (discharged_at IS NULL) AND (discharged_at IS NULL) = (days IS NULL) "
            "AND (days IS NULL) = (total IS NULL)",
            name=op.f("ck_hospital_stays_discharge_fields"),
        ),
        sa.ForeignKeyConstraint(["plan_id"], ["treatment_plans.id"], name=op.f("fk_hospital_stays_plan_id_treatment_plans"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pet_id"], ["pets.id"], name=op.f("fk_hospital_stays_pet_id_pets")),
        sa.ForeignKeyConstraint(["vet_id"], ["users.id"], name=op.f("fk_hospital_stays_vet_id_users")),
        sa.ForeignKeyConstraint(["service_id"], ["services.id"], name=op.f("fk_hospital_stays_service_id_services")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hospital_stays")),
        sa.UniqueConstraint("plan_id", name=op.f("uq_hospital_stays_plan_id")),
    )
    op.create_index(op.f("ix_hospital_stays_pet_id"), "hospital_stays", ["pet_id"])
    op.create_index(op.f("ix_hospital_stays_vet_id"), "hospital_stays", ["vet_id"])
    op.create_index(op.f("ix_hospital_stays_service_id"), "hospital_stays", ["service_id"])
    op.create_index(op.f("ix_hospital_stays_discharged_at"), "hospital_stays", ["discharged_at"])
    op.create_index(
        "uq_hospital_stays_active_pet", "hospital_stays", ["pet_id"], unique=True, postgresql_where=sa.text("status = 'ACTIVE'")
    )
    # послуга з ціною доби: без неї стаціонар не призначити (у seed — та сама).
    # Після відкату (downgrade) вона лишається вимкненою процедурою з тією ж назвою — повертаємо їй тип і вмикаємо.
    op.execute(
        sa.text(
            "UPDATE services SET record_type = 'HOSPITAL', is_active = true "
            "WHERE id = (SELECT min(id) FROM services WHERE lower(regexp_replace(btrim(name), '\\s+', ' ', 'g')) = lower(:name)) "
            "AND NOT EXISTS (SELECT 1 FROM services WHERE record_type = 'HOSPITAL')"
        ).bindparams(name=HOSPITAL_SERVICE)
    )
    op.execute(
        sa.text(
            "INSERT INTO services (name, price, duration_minutes, is_active, requires_reason, record_type) "
            "SELECT :name, 450.00, 1440, true, false, 'HOSPITAL' "
            "WHERE NOT EXISTS (SELECT 1 FROM services WHERE record_type = 'HOSPITAL' "
            "OR lower(regexp_replace(btrim(name), '\\s+', ' ', 'g')) = lower(:name))"
        ).bindparams(name=HOSPITAL_SERVICE)
    )


def downgrade() -> None:
    op.drop_index("uq_hospital_stays_active_pet", table_name="hospital_stays")
    op.drop_index(op.f("ix_hospital_stays_discharged_at"), table_name="hospital_stays")
    op.drop_index(op.f("ix_hospital_stays_service_id"), table_name="hospital_stays")
    op.drop_index(op.f("ix_hospital_stays_vet_id"), table_name="hospital_stays")
    op.drop_index(op.f("ix_hospital_stays_pet_id"), table_name="hospital_stays")
    op.drop_table("hospital_stays")
    op.execute("DELETE FROM reminders WHERE kind IN ('HOSPITAL_ADMITTED', 'HOSPITAL_DISCHARGED')")
    _check("reminders", "ck_reminders_reminderkind", "kind", KINDS_OLD)
    # послугу не видаляємо (на неї могли посилатися), а робимо звичайною й вимикаємо
    op.execute("UPDATE services SET record_type = 'PROCEDURE', is_active = false WHERE record_type = 'HOSPITAL'")
    _check("services", "ck_services_recordtype", "record_type", RECORD_TYPES_OLD)
