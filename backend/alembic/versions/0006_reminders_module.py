"""reminders module: kinds, delivery attempts, read marks, notification settings

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-20
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KINDS = ("APPOINTMENT_24H", "APPOINTMENT_2H", "PROCEDURE", "VACCINATION")


def upgrade() -> None:
    # нагадувань досі ніхто не створював, але заповнюємо типові значення про всяк випадок
    op.add_column(
        "reminders",
        sa.Column("kind", sa.String(length=20), server_default="PROCEDURE", nullable=False),
    )
    op.alter_column("reminders", "kind", server_default=None)
    op.create_check_constraint(
        op.f("ck_reminders_reminderkind"),
        "reminders",
        "kind IN (" + ", ".join(f"'{kind}'" for kind in KINDS) + ")",
    )
    op.add_column(
        "reminders",
        sa.Column("event_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.alter_column("reminders", "event_at", server_default=None)
    op.add_column("reminders", sa.Column("attempts", sa.Integer(), server_default="0", nullable=False))
    op.add_column("reminders", sa.Column("retry_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("reminders", sa.Column("read_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_reminders_user_id_channel_status", "reminders", ["user_id", "channel", "status"])

    op.add_column("users", sa.Column("notify_email", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column("users", sa.Column("notify_telegram", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column("users", sa.Column("telegram_username", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("telegram_link_hash", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("telegram_link_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint(op.f("uq_users_telegram_chat_id"), "users", ["telegram_chat_id"])
    op.create_unique_constraint(op.f("uq_users_telegram_link_hash"), "users", ["telegram_link_hash"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_users_telegram_link_hash"), "users", type_="unique")
    op.drop_constraint(op.f("uq_users_telegram_chat_id"), "users", type_="unique")
    for column in ("telegram_link_expires_at", "telegram_link_hash", "telegram_username", "notify_telegram", "notify_email"):
        op.drop_column("users", column)
    op.drop_index("ix_reminders_user_id_channel_status", table_name="reminders")
    for column in ("read_at", "retry_at", "attempts", "event_at"):
        op.drop_column("reminders", column)
    op.drop_constraint(op.f("ck_reminders_reminderkind"), "reminders", type_="check")
    op.drop_column("reminders", "kind")
