"""Task Executor V2 — continuations, slices, execution state, lease heartbeats.

Revision ID: 014_task_exec_v2
Revises: 013_scheduled_tasks
Create Date: 2026-02-26

Adds:
- execution_preset, continuation columns to scheduled_tasks
- Lease/claim columns (current_execution_id, lease_expires_at, etc.)
- task_execution_slices table for per-slice records
- task_execution_state table for continuation state persistence
- Updated claim indexes for V2 stale-lease recovery
- slice_count/continuation_count/max_runtime_reached on task_executions
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision: str = "014_task_exec_v2"
down_revision: Union[str, None] = "013_scheduled_tasks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── 2a. Alter scheduled_tasks — add V2 columns ──
    op.add_column("scheduled_tasks", sa.Column("execution_preset", sa.String(20), nullable=False, server_default="short"))
    op.add_column("scheduled_tasks", sa.Column("continuation_enabled", sa.Boolean, nullable=False, server_default="false"))
    op.add_column("scheduled_tasks", sa.Column("max_total_runtime_seconds", sa.Integer, nullable=True))
    op.add_column("scheduled_tasks", sa.Column("current_execution_id", UUID(as_uuid=True), nullable=True))
    op.add_column("scheduled_tasks", sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("scheduled_tasks", sa.Column("running_worker_id", sa.Text, nullable=True))
    op.add_column("scheduled_tasks", sa.Column("lease_heartbeat_at", sa.DateTime(timezone=True), nullable=True))

    # ── 2b. Backfill existing tasks as custom preset (preserves V1 behavior) ──
    op.execute("UPDATE scheduled_tasks SET execution_preset = 'custom', continuation_enabled = FALSE")

    # ── 2c. Alter task_executions — add V2 columns ──
    op.add_column("task_executions", sa.Column("slice_count", sa.Integer, nullable=False, server_default="0"))
    op.add_column("task_executions", sa.Column("continuation_count", sa.Integer, nullable=False, server_default="0"))
    op.add_column("task_executions", sa.Column("max_runtime_reached", sa.Boolean, nullable=False, server_default="false"))

    # ── 2d. Create task_execution_slices ──
    op.create_table(
        "task_execution_slices",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "execution_id",
            UUID(as_uuid=True),
            sa.ForeignKey("task_executions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "task_id",
            UUID(as_uuid=True),
            sa.ForeignKey("scheduled_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("slice_index", sa.Integer, nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False),  # ok | error | timeout | yielded
        sa.Column("summary", sa.Text),
        sa.Column("error", sa.Text),
        sa.Column("tool_calls", sa.Integer, server_default="0"),
        sa.Column("iterations", sa.Integer, server_default="0"),
        sa.Column("duration_ms", sa.Integer),
        sa.Column("checkpoint", JSONB, server_default=sa.text("'{}'::jsonb")),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index(
        "ix_exec_slices_execution",
        "task_execution_slices",
        ["execution_id", "slice_index"],
    )

    # ── 2e. Create task_execution_state ──
    op.create_table(
        "task_execution_state",
        sa.Column(
            "execution_id",
            UUID(as_uuid=True),
            sa.ForeignKey("task_executions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "task_id",
            UUID(as_uuid=True),
            sa.ForeignKey("scheduled_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("messages", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("next_iteration", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_tool_calls", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_iterations", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_runtime_ms", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("checkpoint", JSONB, server_default=sa.text("'{}'::jsonb")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )

    # ── 2f. Claim indexes ──
    # Drop old V1 claim index and create V2 replacements
    op.drop_index("ix_scheduled_tasks_due", table_name="scheduled_tasks")

    # Primary path: unclaimed tasks
    op.execute(
        "CREATE INDEX ix_scheduled_tasks_claimable_v2 "
        "ON scheduled_tasks (next_run_at) "
        "WHERE status = 'active' AND is_running = FALSE"
    )

    # Stale lease recovery path
    op.execute(
        "CREATE INDEX ix_scheduled_tasks_stale_lease "
        "ON scheduled_tasks (lease_expires_at) "
        "WHERE status = 'active' AND is_running = TRUE"
    )


def downgrade() -> None:
    # Drop V2 indexes
    op.drop_index("ix_scheduled_tasks_stale_lease", table_name="scheduled_tasks")
    op.drop_index("ix_scheduled_tasks_claimable_v2", table_name="scheduled_tasks")

    # Restore V1 claim index
    op.execute(
        "CREATE INDEX ix_scheduled_tasks_due ON scheduled_tasks (next_run_at) "
        "WHERE status = 'active' AND is_running = FALSE"
    )

    # Drop new tables
    op.drop_table("task_execution_state")
    op.drop_index("ix_exec_slices_execution", table_name="task_execution_slices")
    op.drop_table("task_execution_slices")

    # Drop new columns from task_executions
    op.drop_column("task_executions", "max_runtime_reached")
    op.drop_column("task_executions", "continuation_count")
    op.drop_column("task_executions", "slice_count")

    # Drop new columns from scheduled_tasks
    op.drop_column("scheduled_tasks", "lease_heartbeat_at")
    op.drop_column("scheduled_tasks", "running_worker_id")
    op.drop_column("scheduled_tasks", "lease_expires_at")
    op.drop_column("scheduled_tasks", "current_execution_id")
    op.drop_column("scheduled_tasks", "max_total_runtime_seconds")
    op.drop_column("scheduled_tasks", "continuation_enabled")
    op.drop_column("scheduled_tasks", "execution_preset")
