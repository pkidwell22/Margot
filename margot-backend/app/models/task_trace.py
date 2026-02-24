"""SQLAlchemy model for task execution traces (LOBSTER3-001)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Column,
    String,
    Integer,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB

from app.database import Base


class TaskTrace(Base):
    """Records every tool execution for diagnosis and procedural learning."""

    __tablename__ = "task_traces"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Nullable: heartbeat/watch callers have no conversation context
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=True,
    )
    # LOBSTER3-002: Links trace to the triggering user message for per-turn
    # consulted-procedure attribution. 007 joins on this to get consulted IDs.
    user_message_id = Column(
        UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_id = Column(String(255), nullable=False, default="system")
    iteration = Column(Integer, nullable=True)

    # Caller context
    source = Column(String(50), nullable=False, default="coordinator")
    tool_call_id = Column(String(255), nullable=True)

    # What was attempted
    tool_name = Column(String(255), nullable=False)
    tool_arguments = Column(JSONB, nullable=False, default=dict)
    user_intent = Column(Text, nullable=True)

    # What happened
    outcome = Column(String(50), nullable=False)
    result_summary = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    error_type = Column(String(255), nullable=True)

    # Performance context
    duration_ms = Column(Integer, nullable=True)
    result_size_chars = Column(Integer, nullable=True)

    # Summarizer tracking
    was_summarized = Column(Boolean, default=False)
    summarizer_preserved_fields = Column(JSONB, nullable=True)

    # Diagnosis tracking (set by 007's DiagnosisWorker)
    diagnosed = Column(Boolean, default=False)

    # Timestamps & extensible metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    meta = Column("metadata", JSONB, default=dict, nullable=True)

    __table_args__ = (
        Index("idx_task_traces_user_id", "user_id"),
        Index("idx_task_traces_tool_name", "tool_name"),
        Index("idx_task_traces_created_at", "created_at"),
        Index("idx_task_traces_source", "source"),
        # Worker: undiagnosed traces for a conversation
        Index("idx_task_traces_conv_diagnosed", "conversation_id", "diagnosed"),
        # Worker: traces by outcome for a conversation
        Index("idx_task_traces_conv_outcome", "conversation_id", "outcome"),
        # Cleanup: old diagnosed success traces
        Index(
            "idx_task_traces_outcome_diagnosed_created",
            "outcome",
            "diagnosed",
            "created_at",
        ),
        # Cleanup: old non-coordinator traces
        Index("idx_task_traces_source_created", "source", "created_at"),
        # LOBSTER3-002: 007 lookups by user_message_id for consulted-procedure attribution
        Index("idx_task_traces_user_message_id", "user_message_id"),
    )
