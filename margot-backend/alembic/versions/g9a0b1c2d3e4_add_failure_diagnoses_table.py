"""add_failure_diagnoses_table

Revision ID: g9a0b1c2d3e4
Revises: f8a9b0c1d2e3
Create Date: 2026-02-21

LOBSTER3-004: Adds failure_diagnoses table for automatic root-cause
classification of failed/partial conversations.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision: str = "g9a0b1c2d3e4"
down_revision: Union[str, None] = "f8a9b0c1d2e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "failure_diagnoses",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "conversation_id",
            UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column(
            "user_message_id",
            UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("root_cause_category", sa.String(50), nullable=False),
        sa.Column("failing_tool", sa.String(255), nullable=True),
        sa.Column("failing_step", sa.Integer, nullable=True),
        sa.Column("diagnosis_text", sa.Text, nullable=False),
        sa.Column("suggested_fix", sa.Text, nullable=True),
        sa.Column("fix_strategy", sa.String(50), nullable=False),
        sa.Column("confidence", sa.Float, nullable=False),
        sa.Column(
            "processed", sa.Boolean, nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "created_at",
            sa.DateTime,
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("metadata", JSONB, nullable=True),
    )

    op.create_index(
        "idx_failure_diagnoses_conversation_id",
        "failure_diagnoses",
        ["conversation_id"],
    )
    op.create_index(
        "idx_failure_diagnoses_user_id",
        "failure_diagnoses",
        ["user_id"],
    )
    op.create_index(
        "idx_failure_diagnoses_user_message_id",
        "failure_diagnoses",
        ["user_message_id"],
    )
    op.create_index(
        "idx_failure_diagnoses_processed",
        "failure_diagnoses",
        ["processed"],
    )
    op.create_index(
        "idx_failure_diagnoses_fix_strategy_processed",
        "failure_diagnoses",
        ["fix_strategy", "processed"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_failure_diagnoses_fix_strategy_processed",
        table_name="failure_diagnoses",
    )
    op.drop_index(
        "idx_failure_diagnoses_processed", table_name="failure_diagnoses"
    )
    op.drop_index(
        "idx_failure_diagnoses_user_message_id", table_name="failure_diagnoses"
    )
    op.drop_index(
        "idx_failure_diagnoses_user_id", table_name="failure_diagnoses"
    )
    op.drop_index(
        "idx_failure_diagnoses_conversation_id", table_name="failure_diagnoses"
    )
    op.drop_table("failure_diagnoses")
