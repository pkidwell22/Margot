"""SQLAlchemy model for failure diagnoses (LOBSTER3-004)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB

from app.database import Base


class FailureDiagnosis(Base):
    """LLM-generated root-cause analysis for failed/partial conversations."""

    __tablename__ = "failure_diagnoses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id = Column(String(255), nullable=False)
    user_message_id = Column(
        UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )

    root_cause_category = Column(String(50), nullable=False)
    failing_tool = Column(String(255), nullable=True)
    failing_step = Column(Integer, nullable=True)
    diagnosis_text = Column(Text, nullable=False)
    suggested_fix = Column(Text, nullable=True)
    fix_strategy = Column(String(50), nullable=False)
    confidence = Column(Float, nullable=False)
    processed = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    meta = Column("metadata", JSONB, default=dict, nullable=True)

    __table_args__ = (
        Index("idx_failure_diagnoses_conversation_id", "conversation_id"),
        Index("idx_failure_diagnoses_user_id", "user_id"),
        Index("idx_failure_diagnoses_user_message_id", "user_message_id"),
        Index("idx_failure_diagnoses_processed", "processed"),
        Index(
            "idx_failure_diagnoses_fix_strategy_processed",
            "fix_strategy",
            "processed",
        ),
    )
