"""Type definitions for the memory system."""
from enum import Enum
from typing import Dict, List, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


class MemoryType(str, Enum):
    """Types of memory in the system."""
    SHORT_TERM = "short_term"
    SEMANTIC = "semantic"
    EPISODIC = "episodic"
    PROCEDURAL = "procedural"


class MemoryOperation(str, Enum):
    """Memory CRUD operations."""
    ADD = "add"
    UPDATE = "update"
    DELETE = "delete"
    RETRIEVE = "retrieve"


class MemoryCategory(str, Enum):
    """Categories for semantic memories."""
    PREFERENCE = "preference"    # User preferences
    FACT = "fact"               # Factual knowledge
    CONTEXT = "context"         # Work/project context
    ENTITY = "entity"           # People, places, things


class Memory(BaseModel):
    """Base memory model."""
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    user_id: str
    content: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SemanticMemoryModel(Memory):
    """Semantic memory with vector embedding."""
    embedding: Optional[List[float]] = None
    category: MemoryCategory
    confidence: float = 1.0
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    source_conversation_id: Optional[uuid.UUID] = None


class EpisodicMemoryModel(Memory):
    """Episodic memory of past conversations."""
    conversation_id: uuid.UUID
    summary: str
    embedding: Optional[List[float]] = None
    key_topics: List[str] = Field(default_factory=list)
    importance_score: float = 0.5


class ProceduralMemoryModel(Memory):
    """Procedural memory for workflows."""
    name: str
    description: Optional[str] = None
    workflow_template: Dict[str, Any]
    embedding: Optional[List[float]] = None
    tags: List[str] = Field(default_factory=list)
    usage_count: int = 0
    success_rate: float = 1.0
    version: int = 1


class MemorySearchResult(BaseModel):
    """Result from memory search."""
    memory: Dict[str, Any]
    similarity: float
    rank: int
