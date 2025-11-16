# 01-memory-003: Base Interfaces & Embedding Utilities

**Status**: 🟡 READY  
**Phase**: 01 - Memory  
**Priority**: P1 - Foundation  
**Estimated Effort**: 3-4 hours

## Description

Create base interfaces and utility classes that all memory layers will use. This includes the base Memory class, embedding generation utilities, and common vector operations. These abstractions ensure consistent behavior across all memory types.

## Objectives

1. Create base Memory interface
2. Implement embedding generation with OpenAI
3. Add vector similarity utilities
4. Create common database helpers
5. Implement memory operation logging
6. Add type definitions

## Implementation

### 1. Dependencies

Update `requirements.txt`:
```txt
openai>=1.0.0          # For embeddings API
numpy>=1.24.0          # Vector operations
pydantic>=2.0.0        # Data validation
```

### 2. Type Definitions

Create `app/services/memory/types.py`:
```python
from enum import Enum
from typing import Dict, List, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime
import uuid

class MemoryType(str, Enum):
    """Types of memory in the system"""
    SHORT_TERM = "short_term"
    SEMANTIC = "semantic"
    EPISODIC = "episodic"
    PROCEDURAL = "procedural"

class MemoryOperation(str, Enum):
    """Memory CRUD operations"""
    ADD = "add"
    UPDATE = "update"
    DELETE = "delete"
    RETRIEVE = "retrieve"

class MemoryCategory(str, Enum):
    """Categories for semantic memories"""
    PREFERENCE = "preference"    # User preferences
    FACT = "fact"               # Factual knowledge
    CONTEXT = "context"         # Work/project context
    ENTITY = "entity"           # People, places, things

class Memory(BaseModel):
    """Base memory model"""
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    user_id: str
    content: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)

class SemanticMemory(Memory):
    """Semantic memory with vector embedding"""
    embedding: Optional[List[float]] = None
    category: MemoryCategory
    confidence: float = 1.0
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    source_conversation_id: Optional[uuid.UUID] = None

class EpisodicMemory(Memory):
    """Episodic memory of past conversations"""
    conversation_id: uuid.UUID
    summary: str
    embedding: Optional[List[float]] = None
    key_topics: List[str] = Field(default_factory=list)
    importance_score: float = 0.5

class ProceduralMemory(Memory):
    """Procedural memory for workflows"""
    name: str
    description: Optional[str] = None
    workflow_template: Dict[str, Any]
    embedding: Optional[List[float]] = None
    tags: List[str] = Field(default_factory=list)
    usage_count: int = 0
    success_rate: float = 1.0
    version: int = 1

class MemorySearchResult(BaseModel):
    """Result from memory search"""
    memory: Memory
    similarity: float
    rank: int
```

### 3. Embedding Utilities

Create `app/services/memory/embeddings.py`:
```python
from typing import List, Optional
from openai import AsyncOpenAI
from app.config import settings
import numpy as np

class EmbeddingService:
    """
    Generate and manipulate vector embeddings
    
    Uses OpenAI text-embedding-3-small (1536 dimensions):
    - $0.00002/1K tokens (very cheap)
    - Good quality for most use cases
    - Fast generation (~200ms)
    """
    
    MODEL = "text-embedding-3-small"
    DIMENSIONS = 1536
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._cache: Dict[str, List[float]] = {}
    
    async def generate_embedding(
        self,
        text: str,
        use_cache: bool = True
    ) -> List[float]:
        """
        Generate embedding for text
        
        Args:
            text: Text to embed
            use_cache: Use cached embeddings if available
        
        Returns:
            List of floats representing the embedding vector
        """
        # Check cache first
        if use_cache and text in self._cache:
            return self._cache[text]
        
        # Generate embedding
        response = await self.client.embeddings.create(
            model=self.MODEL,
            input=text,
            dimensions=self.DIMENSIONS
        )
        
        embedding = response.data[0].embedding
        
        # Cache for future use
        if use_cache:
            self._cache[text] = embedding
        
        return embedding
    
    async def generate_batch_embeddings(
        self,
        texts: List[str]
    ) -> List[List[float]]:
        """
        Generate embeddings for multiple texts in batch
        
        More efficient than individual calls for large batches
        """
        if not texts:
            return []
        
        response = await self.client.embeddings.create(
            model=self.MODEL,
            input=texts,
            dimensions=self.DIMENSIONS
        )
        
        return [item.embedding for item in response.data]
    
    @staticmethod
    def cosine_similarity(
        embedding1: List[float],
        embedding2: List[float]
    ) -> float:
        """
        Calculate cosine similarity between two embeddings
        
        Returns:
            Float between -1 and 1 (1 = identical, 0 = orthogonal, -1 = opposite)
        """
        vec1 = np.array(embedding1)
        vec2 = np.array(embedding2)
        
        dot_product = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return float(dot_product / (norm1 * norm2))
    
    @staticmethod
    def to_pgvector_string(embedding: List[float]) -> str:
        """
        Convert embedding list to pgvector format string
        
        Example: [0.1, 0.2, 0.3] -> '[0.1,0.2,0.3]'
        """
        return '[' + ','.join(map(str, embedding)) + ']'
    
    @staticmethod
    def from_pgvector_string(vector_string: str) -> List[float]:
        """
        Convert pgvector string to embedding list
        
        Example: '[0.1,0.2,0.3]' -> [0.1, 0.2, 0.3]
        """
        # Remove brackets and split
        values = vector_string.strip('[]').split(',')
        return [float(v) for v in values]

# Global embedding service instance
embedding_service = EmbeddingService()
```

### 4. Base Memory Interface

Create `app/services/memory/base.py`:
```python
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from asyncpg import Pool
import uuid

from app.services.memory.types import (
    Memory,
    MemoryType,
    MemoryOperation,
    MemorySearchResult
)

class BaseMemory(ABC):
    """
    Abstract base class for all memory types
    
    Provides common interface and utilities that all memory layers must implement
    """
    
    def __init__(self, db_pool: Pool):
        self.db_pool = db_pool
        self.memory_type: MemoryType = None  # Set by subclass
    
    @abstractmethod
    async def add(
        self,
        content: str,
        metadata: Dict[str, Any] = None
    ) -> str:
        """
        Add new memory
        
        Returns:
            Memory ID
        """
        pass
    
    @abstractmethod
    async def retrieve(
        self,
        query: str,
        top_k: int = 5,
        filters: Dict[str, Any] = None
    ) -> List[MemorySearchResult]:
        """
        Retrieve relevant memories based on query
        
        Args:
            query: Search query (will be embedded for semantic search)
            top_k: Number of results to return
            filters: Optional metadata filters
        
        Returns:
            List of memory search results with similarity scores
        """
        pass
    
    @abstractmethod
    async def update(
        self,
        memory_id: str,
        content: str = None,
        metadata: Dict[str, Any] = None
    ) -> bool:
        """
        Update existing memory
        
        Returns:
            True if updated, False if not found
        """
        pass
    
    @abstractmethod
    async def delete(self, memory_id: str) -> bool:
        """
        Delete memory
        
        Returns:
            True if deleted, False if not found
        """
        pass
    
    async def log_operation(
        self,
        operation: MemoryOperation,
        memory_id: Optional[uuid.UUID],
        user_id: str,
        conversation_id: Optional[uuid.UUID] = None,
        metadata: Dict[str, Any] = None
    ):
        """
        Log memory operation for analytics and debugging
        """
        async with self.db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO memory_operations (
                    operation_type,
                    memory_type,
                    memory_id,
                    user_id,
                    conversation_id,
                    metadata
                )
                VALUES ($1, $2, $3, $4, $5, $6)
            """, operation.value, self.memory_type.value, memory_id, user_id, conversation_id, metadata or {})
    
    @staticmethod
    def create_metadata_filter(filters: Dict[str, Any]) -> str:
        """
        Create SQL WHERE clause from metadata filters
        
        Example:
            {"source": "web", "date": "2024-01"} 
            -> "metadata @> '{\"source\":\"web\",\"date\":\"2024-01\"}'::jsonb"
        """
        if not filters:
            return ""
        
        import json
        filter_json = json.dumps(filters)
        return f"metadata @> '{filter_json}'::jsonb"
```

### 5. Database Helpers

Create `app/services/memory/db_helpers.py`:
```python
from typing import List, Dict, Any, Optional
from asyncpg import Pool
import uuid

async def fetch_with_similarity(
    pool: Pool,
    table: str,
    query_embedding: List[float],
    user_id: str,
    top_k: int = 5,
    metadata_filter: str = None
) -> List[Dict[str, Any]]:
    """
    Fetch records with vector similarity search
    
    Args:
        pool: Database connection pool
        table: Table name to query
        query_embedding: Query vector
        user_id: User to filter by
        top_k: Number of results
        metadata_filter: Optional SQL filter clause
    
    Returns:
        List of records with similarity scores
    """
    embedding_str = '[' + ','.join(map(str, query_embedding)) + ']'
    
    where_clause = f"WHERE user_id = $2"
    if metadata_filter:
        where_clause += f" AND {metadata_filter}"
    
    query = f"""
        SELECT 
            id,
            user_id,
            content,
            category,
            confidence,
            created_at,
            updated_at,
            metadata,
            1 - (embedding <=> $1::vector) AS similarity
        FROM {table}
        {where_clause}
        ORDER BY embedding <=> $1::vector
        LIMIT $3
    """
    
    async with pool.acquire() as conn:
        rows = await conn.fetch(query, embedding_str, user_id, top_k)
        return [dict(row) for row in rows]

async def update_embedding(
    pool: Pool,
    table: str,
    record_id: uuid.UUID,
    embedding: List[float]
):
    """Update embedding for a record"""
    embedding_str = '[' + ','.join(map(str, embedding)) + ']'
    
    query = f"""
        UPDATE {table}
        SET embedding = $1::vector
        WHERE id = $2
    """
    
    async with pool.acquire() as conn:
        await conn.execute(query, embedding_str, record_id)
```

## Testing

Create `tests/test_embeddings.py`:
```python
import pytest
from app.services.memory.embeddings import EmbeddingService

@pytest.mark.asyncio
async def test_embedding_generation():
    """Test generating single embedding"""
    service = EmbeddingService()
    
    text = "Margot uses Qwen3-235B as its main coordinator"
    embedding = await service.generate_embedding(text)
    
    assert len(embedding) == 1536
    assert all(isinstance(x, float) for x in embedding)

@pytest.mark.asyncio
async def test_embedding_caching():
    """Test embedding cache works"""
    service = EmbeddingService()
    
    text = "Test caching"
    
    # First call - generates embedding
    embedding1 = await service.generate_embedding(text, use_cache=True)
    
    # Second call - should use cache
    embedding2 = await service.generate_embedding(text, use_cache=True)
    
    # Should be identical (not just similar)
    assert embedding1 == embedding2

@pytest.mark.asyncio
async def test_batch_embeddings():
    """Test batch embedding generation"""
    service = EmbeddingService()
    
    texts = [
        "First text",
        "Second text",
        "Third text"
    ]
    
    embeddings = await service.generate_batch_embeddings(texts)
    
    assert len(embeddings) == 3
    assert all(len(emb) == 1536 for emb in embeddings)

def test_cosine_similarity():
    """Test cosine similarity calculation"""
    service = EmbeddingService()
    
    # Identical vectors -> similarity = 1
    vec1 = [1.0, 2.0, 3.0]
    vec2 = [1.0, 2.0, 3.0]
    similarity = service.cosine_similarity(vec1, vec2)
    assert abs(similarity - 1.0) < 0.001
    
    # Orthogonal vectors -> similarity = 0
    vec3 = [1.0, 0.0, 0.0]
    vec4 = [0.0, 1.0, 0.0]
    similarity = service.cosine_similarity(vec3, vec4)
    assert abs(similarity) < 0.001

def test_pgvector_conversion():
    """Test pgvector string conversion"""
    service = EmbeddingService()
    
    embedding = [0.1, 0.2, 0.3]
    
    # Convert to string
    vector_string = service.to_pgvector_string(embedding)
    assert vector_string == '[0.1,0.2,0.3]'
    
    # Convert back
    recovered = service.from_pgvector_string(vector_string)
    assert recovered == embedding
```

Run tests:
```bash
pytest tests/test_embeddings.py -v
```

## Success Criteria

- [ ] Base Memory interface defined
- [ ] EmbeddingService working with OpenAI API
- [ ] Embedding cache implemented
- [ ] Batch embedding generation working
- [ ] Vector similarity utilities functional
- [ ] pgvector conversion helpers working
- [ ] Type definitions complete
- [ ] All tests passing

## Integration Points

- **Previous**: `01-memory-002` - Uses database connection
- **Next**: `01-memory-004` onwards - All memory layers use these base classes

## Performance Notes

**Embedding Generation:**
- ~200ms latency per call to OpenAI
- Batch generation more efficient (amortized latency)
- Cache reduces redundant API calls

**Caching Strategy:**
- In-memory cache for session
- Consider Redis for cross-instance caching (later optimization)

## Cost Impact

**Per 1000 Embeddings:**
- Average 200 tokens per text
- 200K total tokens
- Cost: $0.004 (less than half a cent)

Very affordable for most use cases.

## References

- OpenAI Embeddings API: https://platform.openai.com/docs/guides/embeddings
- numpy documentation: https://numpy.org/doc/stable/
- pgvector data types: https://github.com/pgvector/pgvector#data-types

## Notes

**Why text-embedding-3-small?**
- Excellent quality-to-cost ratio
- 1536 dimensions is sufficient for most use cases
- Can upgrade to text-embedding-3-large if needed
- Much cheaper than ada-002
