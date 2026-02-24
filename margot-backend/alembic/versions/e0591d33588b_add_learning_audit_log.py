"""add_learning_audit_log

Revision ID: e0591d33588b
Revises: g9a0b1c2d3e4
Create Date: 2026-02-21 01:03:07.498077

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e0591d33588b'
down_revision: Union[str, None] = 'g9a0b1c2d3e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('learning_audit_log',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('diagnosis_id', sa.UUID(), nullable=True),
    sa.Column('conversation_id', sa.UUID(), nullable=True),
    sa.Column('user_id', sa.String(length=255), nullable=True),
    sa.Column('action', sa.String(length=50), nullable=False),
    sa.Column('gate_that_stopped', sa.String(length=50), nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('artifact_type', sa.String(length=50), nullable=True),
    sa.Column('artifact_id', sa.UUID(), nullable=True),
    sa.Column('confidence', sa.Float(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.ForeignKeyConstraint(['diagnosis_id'], ['failure_diagnoses.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_learning_audit_action_created', 'learning_audit_log', ['action', 'created_at'], unique=False)
    op.create_index('idx_learning_audit_conversation', 'learning_audit_log', ['conversation_id'], unique=False)
    op.create_index('idx_learning_audit_user_action_created', 'learning_audit_log', ['user_id', 'action', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('idx_learning_audit_user_action_created', table_name='learning_audit_log')
    op.drop_index('idx_learning_audit_conversation', table_name='learning_audit_log')
    op.drop_index('idx_learning_audit_action_created', table_name='learning_audit_log')
    op.drop_table('learning_audit_log')
