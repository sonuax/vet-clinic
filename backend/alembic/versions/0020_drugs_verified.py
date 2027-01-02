"""drugs.verified: склад препарату підтверджено адміністратором

Revision ID: 0020
Revises: 0019
Create Date: 2027-01-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0020"
down_revision: Union[str, None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("drugs", sa.Column("verified", sa.Boolean(), server_default=sa.false(), nullable=False))
    # наявні препарати адміністратора (зокрема з seed) вважаються перевіреними; додані лікарями — ні
    op.execute("UPDATE drugs SET verified = true FROM users WHERE users.id = drugs.created_by_id AND users.role = 'ADMIN'")


def downgrade() -> None:
    op.drop_column("drugs", "verified")
