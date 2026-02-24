"""add_user_message_id_to_task_traces

Revision ID: f8a9b0c1d2e3
Revises: 9e7153e9ac9d
Create Date: 2026-02-21

LOBSTER3-002: Adds user_message_id FK to task_traces for deterministic
per-turn consulted-procedure attribution. 007's DiagnosisWorker joins
on this column to retrieve consulted_procedure_ids from the triggering
user message's metadata.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f8a9b0c1d2e3"
down_revision: Union[str, None] = "9e7153e9ac9d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "task_traces",
        sa.Column("user_message_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_task_traces_user_message_id",
        "task_traces",
        "messages",
        ["user_message_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "idx_task_traces_user_message_id",
        "task_traces",
        ["user_message_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_task_traces_user_message_id", table_name="task_traces")
    op.drop_constraint(
        "fk_task_traces_user_message_id", "task_traces", type_="foreignkey"
    )
    op.drop_column("task_traces", "user_message_id")
