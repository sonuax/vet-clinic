"""clinic closures, vet absences, cancelled by clinic, species group, reminder at procedure time

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-25
"""
import re
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APPOINTMENT_OLD = ("SCHEDULED", "COMPLETED", "CANCELLED", "NO_SHOW")
APPOINTMENT_NEW = APPOINTMENT_OLD + ("CANCELLED_BY_CLINIC",)
KINDS_OLD = (
    "APPOINTMENT_24H", "APPOINTMENT_2H", "PROCEDURE", "VACCINATION", "NEXT_VACCINATION", "FOLLOW_UP",
)
KINDS_ADDED = ("PROCEDURE_DUE", "VISIT_CANCELLED", "VISIT_MOVED")
GROUPS = ("кіт", "собака", "птах", "гризун", "інше")

# визначення групи за текстом виду, яке діяло до цієї міграції (копія, щоб міграція не залежала від коду)
PATTERNS = (
    ("кіт", r"к[іи]т|к[іи]шк|кот"),
    ("собака", r"соб|пес"),
    ("птах", r"птах|папуг|канарк|курк|курч|голуб|качк|гуск|півн|індик|сов[аи]"),
    ("гризун", r"гризун|хом|щур|миш|кролик|шиншил|морськ|свинк|дегу|тушкан|білк|єнот"),
)


def _group(species: str) -> str:
    text = species.strip().lower()
    return next((group for group, pattern in PATTERNS if re.search(pattern, text)), "інше")


def _values(values) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _check(table: str, name: str, column: str, values, *, replace: bool = True) -> None:
    constraint = op.f(f"ck_{table}_{name}")
    if replace:
        op.drop_constraint(constraint, table, type_="check")
    op.create_check_constraint(constraint, table, f"{column} IN ({_values(values)})")


def upgrade() -> None:
    op.create_table(
        "clinic_closures",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_clinic_closures")),
        sa.UniqueConstraint("date", name=op.f("uq_clinic_closures_date")),
    )
    op.create_table(
        "vet_absences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("vet_id", sa.Integer(), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=False),
        sa.Column("date_to", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("date_to >= date_from", name=op.f("ck_vet_absences_date_order")),
        sa.ForeignKeyConstraint(["vet_id"], ["users.id"], name=op.f("fk_vet_absences_vet_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vet_absences")),
    )
    op.create_index("ix_vet_absences_vet_id_date_from", "vet_absences", ["vet_id", "date_from"])

    op.add_column("appointments", sa.Column("cancel_reason", sa.String(length=255), nullable=True))
    _check("appointments", "appointmentstatus", "status", APPOINTMENT_NEW)

    op.add_column("pets", sa.Column("species_group", sa.String(length=20), nullable=True))
    bind = op.get_bind()
    for pet_id, species in bind.execute(sa.text("SELECT id, species FROM pets")).all():
        bind.execute(
            sa.text("UPDATE pets SET species_group = :group WHERE id = :id"), {"group": _group(species), "id": pet_id}
        )
    op.alter_column("pets", "species_group", nullable=False)
    _check("pets", "species_group", "species_group", GROUPS, replace=False)

    _check("reminders", "reminderkind", "kind", KINDS_OLD + KINDS_ADDED)
    # друге нагадування (у час процедури) для вже запланованих процедур «вдома»
    op.execute(
        r"""
        INSERT INTO reminders (user_id, procedure_id, kind, message, remind_at, event_at, status, channel)
        SELECT r.user_id, r.procedure_id, 'PROCEDURE_DUE',
               left(regexp_replace(r.message, 'за 30 хв до', 'час') || ' · відмітьте, чи виконано', 500),
               r.event_at, r.event_at, 'PENDING', r.channel
        FROM reminders AS r JOIN treatment_procedures AS t ON t.id = r.procedure_id
        WHERE r.kind = 'PROCEDURE' AND r.status = 'PENDING' AND r.channel IN ('IN_APP', 'TELEGRAM')
          AND t.place = 'HOME' AND t.status = 'PLANNED'
        """
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM reminders WHERE kind IN ({_values(KINDS_ADDED)})")
    _check("reminders", "reminderkind", "kind", KINDS_OLD)
    op.drop_constraint(op.f("ck_pets_species_group"), "pets", type_="check")
    op.drop_column("pets", "species_group")
    op.execute("UPDATE appointments SET status = 'CANCELLED' WHERE status = 'CANCELLED_BY_CLINIC'")
    _check("appointments", "appointmentstatus", "status", APPOINTMENT_OLD)
    op.drop_column("appointments", "cancel_reason")
    op.drop_index("ix_vet_absences_vet_id_date_from", table_name="vet_absences")
    op.drop_table("vet_absences")
    op.drop_table("clinic_closures")
