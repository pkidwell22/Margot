"""Add index for browser workflow retrieval

Revision ID: 008_add_browser_workflow_index
Revises: 007_add_conversation_type
Create Date: 2025-01-08

BROWSER-010: Memory Architecture for Browser Agent
Adds GIN index on procedural_memories.tags for efficient browser workflow retrieval.
Browser agent stores workflows with tags like ['browser_workflow', 'linkedin', 'job_search']
and this index accelerates tag-based queries.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '008_add_browser_workflow_index'
down_revision: Union[str, None] = '007_add_conversation_type'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create GIN index for efficient tag-based queries on procedural memories
    # This speeds up browser workflow retrieval by tag (e.g., 'browser_workflow', 'linkedin')
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_procedural_memories_tags_gin
        ON procedural_memories USING gin(tags)
    """)

    # Create partial index specifically for browser workflows
    # This further optimizes queries that filter for 'browser_workflow' tag
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_procedural_browser_workflows
        ON procedural_memories USING gin(tags)
        WHERE 'browser_workflow' = ANY(tags)
    """)

    # Create index for failure pattern queries
    # Useful for avoiding known failure modes
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_procedural_failures
        ON procedural_memories USING gin(tags)
        WHERE 'failure' = ANY(tags)
    """)


def downgrade() -> None:
    # Drop the indexes in reverse order
    op.execute("DROP INDEX IF EXISTS idx_procedural_failures")
    op.execute("DROP INDEX IF EXISTS idx_procedural_browser_workflows")
    op.execute("DROP INDEX IF EXISTS idx_procedural_memories_tags_gin")
