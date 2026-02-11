"""Compatibility placeholder for missing historical revision.

Revision ID: 008_create_rag_documents
Revises: 007_add_conversation_type
Create Date: 2026-02-09

This repository no longer includes the original migration content for this
revision id, but some environments are stamped at this revision. This no-op
migration restores a valid Alembic graph so upgrades can proceed.
"""

from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = "008_create_rag_documents"
down_revision: Union[str, None] = "007_add_conversation_type"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
