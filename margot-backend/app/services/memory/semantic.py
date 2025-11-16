"""Semantic memory service - facts, preferences, and knowledge."""
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import SemanticMemory
from .base import BaseMemory
from .embeddings import generate_embedding

logger = logging.getLogger(__name__)


class SemanticMemory(BaseMemory):
    """
    Semantic memory service - stores facts, preferences, and knowledge.

    Inspired by Mem0's memory update pipeline:
    - Supports add/update/delete/noop operations
    - Uses vector similarity for retrieval
    - Maintains confidence scores
    - Categorizes memories (preference, fact, context, entity)

    Storage: PostgreSQL + pgvector
    Retrieval: Hybrid (vector similarity + metadata filters)
    Performance target: <100ms retrieval (p95)
    """

    def __init__(self, user_id: str):
        """
        Initialize semantic memory service.

        Args:
            user_id: User identifier for user-specific memories
        """
        super().__init__(user_id)

    async def upsert(
        self,
        db: AsyncSession,
        content: str,
        category: str = "fact",
        confidence: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None,
        source_conversation_id: Optional[str] = None
    ) -> str:
        """
        Add or update a semantic memory.

        Implements Mem0-style upsert:
        1. Check for similar existing memory (vector similarity > 0.95)
        2. If exists and similar, update it
        3. Otherwise, create new memory

        Args:
            db: Database session
            content: Memory content/fact
            category: Memory category ('preference', 'fact', 'context', 'entity')
            confidence: Confidence score (0.0-1.0)
            metadata: Optional metadata
            source_conversation_id: Optional source conversation

        Returns:
            Memory ID (new or updated)
        """
        # Generate embedding
        embedding = await generate_embedding(content)

        # Check for similar existing memories
        similar_memory = await self._find_similar_memory(
            db, embedding, similarity_threshold=0.95
        )

        if similar_memory:
            # Update existing memory
            similar_memory.content = content
            similar_memory.category = category
            similar_memory.confidence = max(similar_memory.confidence, confidence)
            similar_memory.updated_at = datetime.utcnow()
            similar_memory.embedding = embedding

            if metadata:
                similar_memory.metadata.update(metadata)

            await db.flush()
            logger.info(f"Updated semantic memory {similar_memory.id} (similar content)")
            return str(similar_memory.id)

        else:
            # Create new memory
            memory = SemanticMemory(
                user_id=self.user_id,
                content=content,
                embedding=embedding,
                category=category,
                confidence=confidence,
                source_conversation_id=uuid.UUID(source_conversation_id) if source_conversation_id else None,
                metadata=metadata or {}
            )

            db.add(memory)
            await db.flush()
            logger.info(f"Created semantic memory {memory.id}")
            return str(memory.id)

    async def _find_similar_memory(
        self,
        db: AsyncSession,
        embedding: List[float],
        similarity_threshold: float = 0.95
    ) -> Optional[SemanticMemory]:
        """
        Find existing memory with high similarity.

        Args:
            db: Database session
            embedding: Query embedding
            similarity_threshold: Minimum similarity (default 0.95)

        Returns:
            Similar memory or None
        """
        # Convert embedding to pgvector format
        embedding_str = f"[{','.join(str(x) for x in embedding)}]"

        query = text("""
            SELECT id, user_id, content, embedding, category, confidence,
                   created_at, updated_at, source_conversation_id, metadata,
                   1 - (embedding <=> :embedding::vector) AS similarity
            FROM semantic_memories
            WHERE user_id = :user_id
                AND 1 - (embedding <=> :embedding::vector) > :threshold
            ORDER BY similarity DESC
            LIMIT 1
        """)

        result = await db.execute(
            query,
            {
                "user_id": self.user_id,
                "embedding": embedding_str,
                "threshold": similarity_threshold
            }
        )

        row = result.fetchone()
        if not row:
            return None

        # Convert to SemanticMemory object
        memory = SemanticMemory(
            id=row.id,
            user_id=row.user_id,
            content=row.content,
            embedding=row.embedding,
            category=row.category,
            confidence=row.confidence,
            created_at=row.created_at,
            updated_at=row.updated_at,
            source_conversation_id=row.source_conversation_id,
            metadata=row.metadata
        )

        return memory

    async def retrieve(
        self,
        query: str,
        db: AsyncSession,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant semantic memories using hybrid search.

        Combines:
        1. Vector similarity search (semantic)
        2. Metadata filtering (category, confidence, etc.)

        Args:
            query: Search query
            db: Database session
            top_k: Number of results
            filters: Optional filters (category, min_confidence, etc.)

        Returns:
            List of memories with similarity scores

        Performance target: <100ms
        """
        # Generate query embedding
        query_embedding = await generate_embedding(query)
        embedding_str = f"[{','.join(str(x) for x in query_embedding)}]"

        # Build filter conditions
        filter_conditions = ["user_id = :user_id"]
        params = {"user_id": self.user_id, "embedding": embedding_str, "top_k": top_k}

        if filters:
            if "category" in filters:
                filter_conditions.append("category = :category")
                params["category"] = filters["category"]

            if "min_confidence" in filters:
                filter_conditions.append("confidence >= :min_confidence")
                params["min_confidence"] = filters["min_confidence"]

        where_clause = " AND ".join(filter_conditions)

        # Hybrid search query
        query_sql = text(f"""
            SELECT id, user_id, content, category, confidence,
                   created_at, updated_at, metadata,
                   1 - (embedding <=> :embedding::vector) AS similarity
            FROM semantic_memories
            WHERE {where_clause}
            ORDER BY embedding <=> :embedding::vector
            LIMIT :top_k
        """)

        result = await db.execute(query_sql, params)
        rows = result.fetchall()

        memories = [
            {
                "id": str(row.id),
                "content": row.content,
                "category": row.category,
                "confidence": row.confidence,
                "similarity": float(row.similarity),
                "created_at": row.created_at.isoformat(),
                "updated_at": row.updated_at.isoformat(),
                "metadata": row.metadata,
            }
            for row in rows
        ]

        logger.debug(f"Retrieved {len(memories)} semantic memories for query")
        return memories

    async def add(
        self,
        db: AsyncSession,
        **kwargs
    ) -> str:
        """Add a semantic memory (wrapper for upsert)."""
        return await self.upsert(db, **kwargs)

    async def update(
        self,
        memory_id: str,
        db: AsyncSession,
        **kwargs
    ) -> bool:
        """
        Update a semantic memory.

        Args:
            memory_id: Memory ID
            db: Database session
            **kwargs: Fields to update

        Returns:
            True if successful
        """
        stmt = select(SemanticMemory).where(SemanticMemory.id == uuid.UUID(memory_id))
        result = await db.execute(stmt)
        memory = result.scalar_one_or_none()

        if not memory:
            return False

        # Update fields
        for key, value in kwargs.items():
            if key == "content":
                # Regenerate embedding if content changes
                memory.content = value
                memory.embedding = await generate_embedding(value)
            elif hasattr(memory, key) and key not in ['id', 'user_id', 'created_at']:
                setattr(memory, key, value)

        memory.updated_at = datetime.utcnow()
        await db.flush()

        logger.info(f"Updated semantic memory {memory_id}")
        return True

    async def delete(
        self,
        memory_id: str,
        db: AsyncSession
    ) -> bool:
        """
        Delete a semantic memory.

        Args:
            memory_id: Memory ID
            db: Database session

        Returns:
            True if successful
        """
        stmt = select(SemanticMemory).where(SemanticMemory.id == uuid.UUID(memory_id))
        result = await db.execute(stmt)
        memory = result.scalar_one_or_none()

        if not memory:
            return False

        await db.delete(memory)
        await db.flush()

        logger.info(f"Deleted semantic memory {memory_id}")
        return True

    async def get_by_category(
        self,
        db: AsyncSession,
        category: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Get all memories of a specific category.

        Args:
            db: Database session
            category: Memory category
            limit: Maximum results

        Returns:
            List of memories
        """
        stmt = (
            select(SemanticMemory)
            .where(
                SemanticMemory.user_id == self.user_id,
                SemanticMemory.category == category
            )
            .order_by(SemanticMemory.updated_at.desc())
            .limit(limit)
        )

        result = await db.execute(stmt)
        memories = result.scalars().all()

        return [
            {
                "id": str(mem.id),
                "content": mem.content,
                "category": mem.category,
                "confidence": mem.confidence,
                "created_at": mem.created_at.isoformat(),
                "updated_at": mem.updated_at.isoformat(),
                "metadata": mem.metadata,
            }
            for mem in memories
        ]
