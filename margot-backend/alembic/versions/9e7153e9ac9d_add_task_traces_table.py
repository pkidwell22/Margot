"""add_task_traces_table

Revision ID: 9e7153e9ac9d
Revises: e7f8a9b0c1d2
Create Date: 2026-02-20 20:10:14.041043

LOBSTER3-001: Universal trace emitter — records every tool execution for
diagnosis and procedural learning.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "9e7153e9ac9d"
down_revision: Union[str, None] = "e7f8a9b0c1d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_traces",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("conversation_id", sa.UUID(), nullable=True),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("iteration", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("tool_call_id", sa.String(length=255), nullable=True),
        sa.Column("tool_name", sa.String(length=255), nullable=False),
        sa.Column(
            "tool_arguments",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("user_intent", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(length=50), nullable=False),
        sa.Column("result_summary", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("error_type", sa.String(length=255), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("result_size_chars", sa.Integer(), nullable=True),
        sa.Column("was_summarized", sa.Boolean(), nullable=True),
        sa.Column(
            "summarizer_preserved_fields",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("diagnosed", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_task_traces_user_id", "task_traces", ["user_id"], unique=False
    )
    op.create_index(
        "idx_task_traces_tool_name", "task_traces", ["tool_name"], unique=False
    )
    op.create_index(
        "idx_task_traces_created_at",
        "task_traces",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "idx_task_traces_source", "task_traces", ["source"], unique=False
    )
    op.create_index(
        "idx_task_traces_conv_diagnosed",
        "task_traces",
        ["conversation_id", "diagnosed"],
        unique=False,
    )
    op.create_index(
        "idx_task_traces_conv_outcome",
        "task_traces",
        ["conversation_id", "outcome"],
        unique=False,
    )
    op.create_index(
        "idx_task_traces_outcome_diagnosed_created",
        "task_traces",
        ["outcome", "diagnosed", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_task_traces_source_created",
        "task_traces",
        ["source", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_task_traces_source_created", table_name="task_traces")
    op.drop_index(
        "idx_task_traces_outcome_diagnosed_created", table_name="task_traces"
    )
    op.drop_index("idx_task_traces_conv_outcome", table_name="task_traces")
    op.drop_index("idx_task_traces_conv_diagnosed", table_name="task_traces")
    op.drop_index("idx_task_traces_source", table_name="task_traces")
    op.drop_index("idx_task_traces_created_at", table_name="task_traces")
    op.drop_index("idx_task_traces_tool_name", table_name="task_traces")
    op.drop_index("idx_task_traces_user_id", table_name="task_traces")
    op.drop_table("task_traces")
