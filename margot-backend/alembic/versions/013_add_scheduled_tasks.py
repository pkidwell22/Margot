"""Add scheduled_tasks and task_executions tables.

Revision ID: 013_scheduled_tasks
Revises: 012_filter_bc_preview
Create Date: 2026-02-25

Standalone task scheduling and execution system independent of heartbeat/watch
infrastructure. Two tables: scheduled_tasks (definitions) and task_executions
(execution history).
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision: str = "013_scheduled_tasks"
down_revision: Union[str, None] = "012_filter_bc_preview"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -- scheduled_tasks --
    op.create_table(
        "scheduled_tasks",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.String(255), nullable=False),

        # Display
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("description", sa.Text),

        # Schedule
        sa.Column("schedule_mode", sa.String(20), nullable=False, server_default="once"),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("time_of_day", sa.String(5)),
        sa.Column("day_of_week", sa.SmallInteger),
        sa.Column("day_of_month", sa.SmallInteger),
        sa.Column("interval_minutes", sa.Integer),
        sa.Column("cron_expression", sa.Text),
        sa.Column("timezone", sa.String(50), server_default="America/New_York"),

        # Execution config
        sa.Column("prompt", sa.Text, nullable=False),
        sa.Column("tool_allowlist", sa.ARRAY(sa.Text)),
        sa.Column("max_iterations", sa.Integer, server_default="10"),
        sa.Column("timeout_seconds", sa.Integer, server_default="120"),

        # Status
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("is_running", sa.Boolean, server_default="false"),
        sa.Column("last_run_at", sa.DateTime(timezone=True)),
        sa.Column("last_run_status", sa.String(20)),
        sa.Column("last_run_summary", sa.Text),
        sa.Column("last_error", sa.Text),
        sa.Column("next_run_at", sa.DateTime(timezone=True)),
        sa.Column("run_count", sa.Integer, server_default="0"),
        sa.Column("error_count", sa.Integer, server_default="0"),
        sa.Column("consecutive_errors", sa.Integer, server_default="0"),

        # Notification preferences
        sa.Column("notify_on_failure", sa.Boolean, server_default="true"),
        sa.Column("notify_on_success", sa.Boolean, server_default="false"),

        # Metadata
        sa.Column("conversation_id", UUID(as_uuid=True)),
        sa.Column("metadata", JSONB, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )

    # Indexes for scheduled_tasks
    op.create_index(
        "ix_scheduled_tasks_user",
        "scheduled_tasks",
        ["user_id", "status"],
    )
    op.execute(
        "CREATE INDEX ix_scheduled_tasks_due ON scheduled_tasks (next_run_at) "
        "WHERE status = 'active' AND is_running = FALSE"
    )

    # -- task_executions --
    op.create_table(
        "task_executions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "task_id",
            UUID(as_uuid=True),
            sa.ForeignKey("scheduled_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(255), nullable=False),

        # Result
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("summary", sa.Text),
        sa.Column("error", sa.Text),
        sa.Column("tool_calls", sa.Integer, server_default="0"),
        sa.Column("iterations", sa.Integer, server_default="0"),
        sa.Column("duration_ms", sa.Integer),

        # Notification
        sa.Column("notification_sent", sa.Boolean, server_default="false"),
        sa.Column("notification_type", sa.String(20)),

        # Audit
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )

    # Indexes for task_executions
    op.create_index(
        "ix_task_executions_task",
        "task_executions",
        ["task_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_task_executions_user",
        "task_executions",
        ["user_id", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_task_executions_user", table_name="task_executions")
    op.drop_index("ix_task_executions_task", table_name="task_executions")
    op.drop_table("task_executions")
    op.drop_index("ix_scheduled_tasks_due", table_name="scheduled_tasks")
    op.drop_index("ix_scheduled_tasks_user", table_name="scheduled_tasks")
    op.drop_table("scheduled_tasks")
