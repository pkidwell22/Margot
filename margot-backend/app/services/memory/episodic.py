"""Episodic memory service - summaries of past conversations."""
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import uuid

from sqlalchemy import select, text, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import EpisodicMemory
from .base import BaseMemory
from .embeddings import generate_embedding

logger = logging.getLogger(__name__)


class EpisodicMemory(BaseMemory):
    """
    Episodic memory service - stores summaries of past conversations.

    Features:
    - Conversation summaries with key topics
    - Temporal + semantic search (when + what)
    - Importance scoring
    - Vector similarity for related conversations

    Storage: PostgreSQL + pgvector
    Retrieval: Hybrid (temporal + vector similarity)
    """

    def __init__(self, user_id: str):
        """
        Initialize episodic memory service.

        Args:
            user_id: User identifier
        """
        super().__init__(user_id)

    async def create_summary(
        self,
        db: AsyncSession,
        conversation_id: str,
        summary: str,
        key_topics: Optional[List[str]] = None,
        importance_score: float = 0.5,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create an episodic memory (conversation summary).

        Args:
            db: Database session
            conversation_id: Source conversation ID
            summary: Conversation summary text
            key_topics: List of main topics discussed
            importance_score: Importance score (0.0-1.0)
            metadata: Optional metadata

        Returns:
            Episodic memory ID
        """
        # Generate embedding for semantic search
        embedding = await generate_embedding(summary)

        memory = EpisodicMemory(
            user_id=self.user_id,
            conversation_id=uuid.UUID(conversation_id),
            summary=summary,
            embedding=embedding,
            key_topics=key_topics or [],
            importance_score=importance_score,
            metadata=metadata or {}
        )

        db.add(memory)
        await db.flush()

        logger.info(
            f"Created episodic memory {memory.id} for conversation {conversation_id} "
            f"(importance={importance_score})"
        )
        return str(memory.id)

    async def retrieve(
        self,
        query: str,
        db: AsyncSession,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant episodic memories using hybrid search.

        Combines:
        1. Vector similarity (semantic: what was discussed)
        2. Temporal filtering (when it happened)
        3. Importance ranking

        Args:
            query: Search query
            db: Database session
            top_k: Number of results
            filters: Optional filters (days_ago, min_importance, etc.)

        Returns:
            List of episodic memories with similarity scores
        """
        # Generate query embedding
        query_embedding = await generate_embedding(query)
        embedding_str = f"[{','.join(str(x) for x in query_embedding)}]"

        # Build filter conditions
        filter_conditions = ["user_id = :user_id"]
        params = {"user_id": self.user_id, "embedding": embedding_str, "top_k": top_k}

        # Temporal filter
        if filters and "days_ago" in filters:
            cutoff_date = datetime.utcnow() - timedelta(days=filters["days_ago"])
            filter_conditions.append("created_at >= :cutoff_date")
            params["cutoff_date"] = cutoff_date

        # Importance filter
        if filters and "min_importance" in filters:
            filter_conditions.append("importance_score >= :min_importance")
            params["min_importance"] = filters["min_importance"]

        where_clause = " AND ".join(filter_conditions)

        # Hybrid search with importance weighting
        query_sql = text(f"""
            SELECT id, user_id, conversation_id, summary, key_topics,
                   importance_score, created_at, metadata,
                   1 - (embedding <=> :embedding::vector) AS similarity,
                   (1 - (embedding <=> :embedding::vector)) * importance_score AS weighted_score
            FROM episodic_memories
            WHERE {where_clause}
            ORDER BY weighted_score DESC
            LIMIT :top_k
        """)

        result = await db.execute(query_sql, params)
        rows = result.fetchall()

        memories = [
            {
                "id": str(row.id),
                "conversation_id": str(row.conversation_id),
                "summary": row.summary,
                "key_topics": row.key_topics,
                "importance_score": row.importance_score,
                "similarity": float(row.similarity),
                "weighted_score": float(row.weighted_score),
                "created_at": row.created_at.isoformat(),
                "metadata": row.metadata,
            }
            for row in rows
        ]

        logger.debug(f"Retrieved {len(memories)} episodic memories for query")
        return memories

    async def retrieve_temporal(
        self,
        db: AsyncSession,
        days_ago: int = 7,
        min_importance: float = 0.3,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Retrieve recent important conversations.

        Args:
            db: Database session
            days_ago: Look back N days
            min_importance: Minimum importance score
            limit: Maximum results

        Returns:
            List of recent episodic memories
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days_ago)

        stmt = (
            select(EpisodicMemory)
            .where(
                and_(
                    EpisodicMemory.user_id == self.user_id,
                    EpisodicMemory.created_at >= cutoff_date,
                    EpisodicMemory.importance_score >= min_importance
                )
            )
            .order_by(EpisodicMemory.importance_score.desc(), EpisodicMemory.created_at.desc())
            .limit(limit)
        )

        result = await db.execute(stmt)
        memories = result.scalars().all()

        return [
            {
                "id": str(mem.id),
                "conversation_id": str(mem.conversation_id),
                "summary": mem.summary,
                "key_topics": mem.key_topics,
                "importance_score": mem.importance_score,
                "created_at": mem.created_at.isoformat(),
                "metadata": mem.metadata,
            }
            for mem in memories
        ]

    async def add(
        self,
        db: AsyncSession,
        **kwargs
    ) -> str:
        """Add episodic memory (wrapper for create_summary)."""
        return await self.create_summary(db, **kwargs)

    async def update(
        self,
        memory_id: str,
        db: AsyncSession,
        **kwargs
    ) -> bool:
        """
        Update an episodic memory.

        Args:
            memory_id: Memory ID
            db: Database session
            **kwargs: Fields to update

        Returns:
            True if successful
        """
        stmt = select(EpisodicMemory).where(EpisodicMemory.id == uuid.UUID(memory_id))
        result = await db.execute(stmt)
        memory = result.scalar_one_or_none()

        if not memory:
            return False

        # Update fields
        for key, value in kwargs.items():
            if key == "summary":
                # Regenerate embedding if summary changes
                memory.summary = value
                memory.embedding = await generate_embedding(value)
            elif hasattr(memory, key) and key not in ['id', 'user_id', 'conversation_id', 'created_at']:
                setattr(memory, key, value)

        await db.flush()
        logger.info(f"Updated episodic memory {memory_id}")
        return True

    async def delete(
        self,
        memory_id: str,
        db: AsyncSession
    ) -> bool:
        """
        Delete an episodic memory.

        Args:
            memory_id: Memory ID
            db: Database session

        Returns:
            True if successful
        """
        stmt = select(EpisodicMemory).where(EpisodicMemory.id == uuid.UUID(memory_id))
        result = await db.execute(stmt)
        memory = result.scalar_one_or_none()

        if not memory:
            return False

        await db.delete(memory)
        await db.flush()

        logger.info(f"Deleted episodic memory {memory_id}")
        return True

    async def get_by_topic(
        self,
        db: AsyncSession,
        topic: str,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Get episodic memories that include a specific topic.

        Args:
            db: Database session
            topic: Topic to search for
            limit: Maximum results

        Returns:
            List of memories containing the topic
        """
        # Use PostgreSQL array contains operator
        query_sql = text("""
            SELECT id, conversation_id, summary, key_topics,
                   importance_score, created_at, metadata
            FROM episodic_memories
            WHERE user_id = :user_id
                AND :topic = ANY(key_topics)
            ORDER BY importance_score DESC, created_at DESC
            LIMIT :limit
        """)

        result = await db.execute(
            query_sql,
            {"user_id": self.user_id, "topic": topic, "limit": limit}
        )
        rows = result.fetchall()

        return [
            {
                "id": str(row.id),
                "conversation_id": str(row.conversation_id),
                "summary": row.summary,
                "key_topics": row.key_topics,
                "importance_score": row.importance_score,
                "created_at": row.created_at.isoformat(),
                "metadata": row.metadata,
            }
            for row in rows
        ]
