"""SQLAlchemy models for the multi-layered memory system."""

from datetime import datetime
from typing import List, Dict, Any
import uuid

from sqlalchemy import (
    Column,
    String,
    Text,
    Integer,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from pgvector.sqlalchemy import Vector

from app.database import Base


class Conversation(Base):
    """Short-term: Conversation sessions."""

    __tablename__ = "conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(String(255), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    title = Column(String(500))
    is_pinned = Column(Boolean, default=False, nullable=False)
    pin_order = Column(Integer, nullable=True)
    last_message_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    message_count = Column(Integer, default=0, nullable=False)
    token_count = Column(Integer, default=0, nullable=False)
    preview_text = Column(Text)
    meta = Column("metadata", JSONB, default=dict, nullable=False)
    conversation_type = Column(
        String(50), nullable=False, default="main"
    )  # main, coding, image, video, research, deep_research_v2

    __table_args__ = (
        Index("idx_conversations_user_created", "user_id", "created_at"),
        Index(
            "idx_conversations_user_last_message",
            "user_id",
            last_message_at.desc(),
            id.desc(),
        ),
        Index(
            "idx_conversations_user_pinned",
            "user_id",
            is_pinned.desc(),
            pin_order.asc().nulls_last(),
            last_message_at.desc(),
            id.desc(),
        ),
    )


class Message(Base):
    """Short-term: Individual messages in conversations."""

    __tablename__ = "messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role = Column(String(50), nullable=False)  # 'user', 'assistant', 'system', 'tool'
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    meta = Column("metadata", JSONB, default=dict, nullable=False)

    # For tool calls
    tool_calls = Column(JSONB)
    tool_results = Column(JSONB)

    __table_args__ = (
        Index("idx_messages_conversation", "conversation_id", "created_at"),
    )


class SemanticMemory(Base):
    """Semantic: Facts, preferences, and knowledge."""

    __tablename__ = "semantic_memories"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(String(255), nullable=False, index=True)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(1536))  # OpenAI text-embedding-3-small
    category = Column(String(100))  # 'preference', 'fact', 'context', 'entity'
    confidence = Column(Float, default=1.0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    source_conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id"))
    meta = Column("metadata", JSONB, default=dict, nullable=False)

    __table_args__ = (
        Index("idx_semantic_user", "user_id"),
        Index("idx_semantic_category", "category"),
        # HNSW index for vector similarity search
        Index(
            "idx_semantic_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class EpisodicMemory(Base):
    """Episodic: Summaries of past conversations."""

    __tablename__ = "episodic_memories"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(String(255), nullable=False, index=True)
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    summary = Column(Text, nullable=False)
    embedding = Column(Vector(1536))
    key_topics = Column(ARRAY(Text))  # Array of main topics
    importance_score = Column(Float, default=0.5, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    meta = Column("metadata", JSONB, default=dict, nullable=False)

    __table_args__ = (
        Index("idx_episodic_user_created", "user_id", "created_at"),
        Index("idx_episodic_importance", "importance_score"),
        # HNSW index for vector similarity search
        Index(
            "idx_episodic_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class ProceduralMemory(Base):
    """Procedural: Skills, workflows, and learned procedures."""

    __tablename__ = "procedural_memories"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(String(255), index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    workflow_template = Column(JSONB, nullable=False)  # Structured workflow steps
    embedding = Column(Vector(1536))
    tags = Column(ARRAY(Text))
    usage_count = Column(Integer, default=0, nullable=False)
    success_rate = Column(Float, default=1.0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    version = Column(Integer, default=1, nullable=False)
    meta = Column("metadata", JSONB, default=dict, nullable=False)

    __table_args__ = (
        Index("idx_procedural_tags", "tags", postgresql_using="gin"),
        Index("idx_procedural_user", "user_id"),
        Index("idx_procedural_name", "name"),
        # HNSW index for vector similarity search
        Index(
            "idx_procedural_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class MemoryOperation(Base):
    """Memory operations log for debugging and analytics."""

    __tablename__ = "memory_operations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    operation_type = Column(String(50))  # 'add', 'update', 'delete', 'retrieve'
    memory_type = Column(String(50))  # 'semantic', 'episodic', 'procedural'
    memory_id = Column(UUID(as_uuid=True))
    user_id = Column(String(255))
    conversation_id = Column(UUID(as_uuid=True))
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    meta = Column("metadata", JSONB, default=dict, nullable=False)

    __table_args__ = (
        Index("idx_memory_ops_user_created", "user_id", "created_at"),
        Index("idx_memory_ops_type", "operation_type", "memory_type"),
    )
