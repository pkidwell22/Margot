"""Add run_diagnostics JSONB column to task_executions.

Revision ID: 016_task_exec_diag
Revises: 015_cancellation
Create Date: 2026-03-03
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "016_task_exec_diag"
down_revision: Union[str, None] = "015_cancellation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "task_executions",
        sa.Column(
            "run_diagnostics",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("task_executions", "run_diagnostics")
