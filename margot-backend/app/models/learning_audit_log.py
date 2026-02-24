"""SQLAlchemy model for learning audit log (LOBSTER3-006)."""

import uuid

from sqlalchemy import (
    Column,
    String,
    Float,
    Text,
    DateTime,
    ForeignKey,
    Index,
    func,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB

from app.database import Base


class LearningAuditLog(Base):
    """Audit trail for every learning-pipeline decision."""

    __tablename__ = "learning_audit_log"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    diagnosis_id = Column(
        UUID(as_uuid=True),
        ForeignKey("failure_diagnoses.id"),
        nullable=True,
    )
    conversation_id = Column(UUID(as_uuid=True), nullable=True)
    user_id = Column(String(255), nullable=True)
    action = Column(String(50), nullable=False)
    gate_that_stopped = Column(String(50), nullable=True)
    reason = Column(Text, nullable=True)
    artifact_type = Column(String(50), nullable=True)
    artifact_id = Column(UUID(as_uuid=True), nullable=True)
    confidence = Column(Float, nullable=True)
    created_at = Column(DateTime, default=func.now(), nullable=False)
    meta = Column("metadata", JSONB, nullable=True)

    __table_args__ = (
        Index("idx_learning_audit_action_created", "action", "created_at"),
        Index(
            "idx_learning_audit_user_action_created",
            "user_id",
            "action",
            "created_at",
        ),
        Index("idx_learning_audit_conversation", "conversation_id"),
    )
