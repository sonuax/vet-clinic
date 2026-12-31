"""record templates (conclusion of a visit) and plan templates with items

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-31
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0018'
down_revision: Union[str, None] = '0017'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('plan_templates',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('service_id', sa.Integer(), nullable=True),
    sa.Column('created_by_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_plan_templates_created_by_id_users')),
    sa.ForeignKeyConstraint(['service_id'], ['services.id'], name=op.f('fk_plan_templates_service_id_services')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_plan_templates'))
    )
    op.create_index(op.f('ix_plan_templates_created_by_id'), 'plan_templates', ['created_by_id'], unique=False)
    op.create_index(op.f('ix_plan_templates_service_id'), 'plan_templates', ['service_id'], unique=False)
    op.create_table('plan_template_items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('template_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Enum('MEDICATION', 'PROCEDURE', 'VACCINATION', name='prescriptionkind', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('drug_id', sa.Integer(), nullable=True),
    sa.Column('dosage', sa.String(length=100), nullable=True),
    sa.Column('dose_mg_per_kg', sa.Numeric(precision=8, scale=3), nullable=True),
    sa.Column('place', sa.Enum('HOME', 'CLINIC', name='treatmentplace', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('interval_hours', sa.Integer(), nullable=True),
    sa.Column('duration_days', sa.Integer(), nullable=True),
    sa.Column('first_dose_time', sa.Time(), nullable=False),
    sa.Column('first_dose_day_offset', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('on_missed', sa.Enum('NONE', 'APPEND', name='missedpolicy', native_enum=False, create_constraint=True, length=20), server_default='NONE', nullable=False),
    sa.Column('unmarked_alert', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('unmarked_threshold', sa.SmallInteger(), server_default='2', nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('position', sa.SmallInteger(), server_default='0', nullable=False),
    sa.CheckConstraint('dose_mg_per_kg > 0', name=op.f('ck_plan_template_items_dose_positive')),
    sa.CheckConstraint('duration_days > 0', name=op.f('ck_plan_template_items_duration_positive')),
    sa.CheckConstraint('first_dose_day_offset BETWEEN 0 AND 30', name=op.f('ck_plan_template_items_day_offset_range')),
    sa.CheckConstraint('interval_hours > 0', name=op.f('ck_plan_template_items_interval_positive')),
    sa.CheckConstraint('unmarked_threshold BETWEEN 1 AND 3', name=op.f('ck_plan_template_items_unmarked_threshold_range')),
    sa.ForeignKeyConstraint(['drug_id'], ['drugs.id'], name=op.f('fk_plan_template_items_drug_id_drugs')),
    sa.ForeignKeyConstraint(['template_id'], ['plan_templates.id'], name=op.f('fk_plan_template_items_template_id_plan_templates'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_plan_template_items'))
    )
    op.create_index(op.f('ix_plan_template_items_drug_id'), 'plan_template_items', ['drug_id'], unique=False)
    op.create_index(op.f('ix_plan_template_items_template_id'), 'plan_template_items', ['template_id'], unique=False)
    op.create_table('record_templates',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('service_id', sa.Integer(), nullable=True),
    sa.Column('fields', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('needs_treatment_plan', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('plan_template_id', sa.Integer(), nullable=True),
    sa.Column('created_by_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_record_templates_created_by_id_users')),
    sa.ForeignKeyConstraint(['plan_template_id'], ['plan_templates.id'], name=op.f('fk_record_templates_plan_template_id_plan_templates')),
    sa.ForeignKeyConstraint(['service_id'], ['services.id'], name=op.f('fk_record_templates_service_id_services')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_record_templates'))
    )
    op.create_index(op.f('ix_record_templates_created_by_id'), 'record_templates', ['created_by_id'], unique=False)
    op.create_index(op.f('ix_record_templates_plan_template_id'), 'record_templates', ['plan_template_id'], unique=False)
    op.create_index(op.f('ix_record_templates_service_id'), 'record_templates', ['service_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_record_templates_service_id'), table_name='record_templates')
    op.drop_index(op.f('ix_record_templates_plan_template_id'), table_name='record_templates')
    op.drop_index(op.f('ix_record_templates_created_by_id'), table_name='record_templates')
    op.drop_table('record_templates')
    op.drop_index(op.f('ix_plan_template_items_template_id'), table_name='plan_template_items')
    op.drop_index(op.f('ix_plan_template_items_drug_id'), table_name='plan_template_items')
    op.drop_table('plan_template_items')
    op.drop_index(op.f('ix_plan_templates_service_id'), table_name='plan_templates')
    op.drop_index(op.f('ix_plan_templates_created_by_id'), table_name='plan_templates')
    op.drop_table('plan_templates')
