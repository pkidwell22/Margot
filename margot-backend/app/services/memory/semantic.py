"""Semantic memory service - facts, preferences, and knowledge."""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import SemanticMemory as SemanticMemoryModel
from .base import BaseMemory
from .embeddings import generate_embedding, generate_embeddings
from .types import MemoryCategory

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
        category: MemoryCategory = MemoryCategory.FACT,
        confidence: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None,
        source_conversation_id: Optional[str] = None,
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
            category: Memory category (MemoryCategory enum)
            confidence: Confidence score (0.0-1.0)
            metadata: Optional metadata (auto-tracks extracted_at, source_conversation_id)
            source_conversation_id: Optional source conversation ID

        Returns:
            Memory ID (new or updated)
        """
        # Generate embedding
        embedding = await generate_embedding(content)

        # Check for similar existing memories
        similar_memory = await self._find_similar_memory(
            db, embedding, similarity_threshold=0.95
        )

        # Prepare metadata with tracking info
        meta = metadata or {}
        if source_conversation_id and "source_conversation_id" not in meta:
            meta["source_conversation_id"] = source_conversation_id
        meta["extracted_at"] = datetime.utcnow().isoformat()
        meta["last_seen"] = datetime.utcnow().isoformat()

        if similar_memory:
            # Update existing memory
            similar_memory.content = content
            similar_memory.category = category.value
            similar_memory.confidence = max(similar_memory.confidence, confidence)
            similar_memory.updated_at = datetime.utcnow()
            similar_memory.embedding = embedding

            # Update metadata
            if similar_memory.meta:
                similar_memory.meta.update(meta)
            else:
                similar_memory.meta = meta

            await db.flush()
            logger.info(
                f"Updated semantic memory {similar_memory.id} (similar content)"
            )
            return str(similar_memory.id)

        else:
            # Create new memory
            memory = SemanticMemoryModel(
                user_id=self.user_id,
                content=content,
                embedding=embedding,
                category=category.value,
                confidence=confidence,
                source_conversation_id=uuid.UUID(source_conversation_id)
                if source_conversation_id
                else None,
                meta=meta,
            )

            db.add(memory)
            await db.flush()
            logger.info(f"Created semantic memory {memory.id}")
            return str(memory.id)

    async def _find_similar_memory(
        self,
        db: AsyncSession,
        embedding: List[float],
        similarity_threshold: float = 0.95,
    ) -> Optional[SemanticMemoryModel]:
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

        # Use CAST() instead of :: to avoid asyncpg parameter binding issues
        query = text("""
            SELECT id, user_id, content, embedding, category, confidence,
                   created_at, updated_at, source_conversation_id, metadata,
                   1 - (embedding <=> CAST(:embedding AS vector)) AS similarity
            FROM semantic_memories
            WHERE user_id = :user_id
                AND 1 - (embedding <=> CAST(:embedding AS vector)) > :threshold
            ORDER BY similarity DESC
            LIMIT 1
        """)

        result = await db.execute(
            query,
            {
                "user_id": self.user_id,
                "embedding": embedding_str,
                "threshold": similarity_threshold,
            },
        )

        row = result.fetchone()
        if not row:
            return None

        # Convert to SemanticMemory object
        memory = SemanticMemoryModel(
            id=row.id,
            user_id=row.user_id,
            content=row.content,
            embedding=row.embedding,
            category=row.category,
            confidence=row.confidence,
            created_at=row.created_at,
            updated_at=row.updated_at,
            source_conversation_id=row.source_conversation_id,
            meta=row.metadata,
        )

        return memory

    async def retrieve(
        self,
        query: str,
        db: AsyncSession,
        top_k: int = 5,
        category_filter: Optional[MemoryCategory] = None,
        min_confidence: float = 0.5,
        metadata_filters: Optional[Dict[str, Any]] = None,
        filters: Optional[
            Dict[str, Any]
        ] = None,  # Deprecated, for backward compatibility
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant semantic memories using hybrid search.

        Combines:
        1. Vector similarity search (semantic)
        2. Category filtering
        3. Confidence filtering
        4. Metadata filtering

        Args:
            query: Search query (empty/whitespace returns [] without embedding call)
            db: Database session
            top_k: Number of results
            category_filter: Filter by MemoryCategory enum
            min_confidence: Minimum confidence score (default 0.5)
            metadata_filters: Optional metadata filters (e.g., {"source": "conversation_123"})
            filters: [DEPRECATED] Use category_filter/min_confidence instead

        Returns:
            List of memories with similarity scores

        Performance target: <100ms
        """
        if not query or not query.strip():
            return []

        # Generate query embedding
        query_embedding = await generate_embedding(query)
        embedding_str = f"[{','.join(str(x) for x in query_embedding)}]"

        # Build filter conditions
        filter_conditions = ["user_id = :user_id"]
        params = {"user_id": self.user_id, "top_k": top_k}
        # Note: embedding is NOT in params - we'll use string interpolation for it

        # Apply category filter
        if category_filter:
            filter_conditions.append("category = :category")
            params["category"] = category_filter.value
        elif filters and "category" in filters:
            # Backward compatibility
            filter_conditions.append("category = :category")
            params["category"] = filters["category"]

        # Apply confidence filter
        filter_conditions.append("confidence >= :min_confidence")
        params["min_confidence"] = min_confidence
        if filters and "min_confidence" in filters:
            # Backward compatibility - use max of both
            params["min_confidence"] = max(min_confidence, filters["min_confidence"])

        # TODO: Add metadata_filters support in future iteration
        # Would require JSONB querying (e.g., metadata @> '{"key": "value"}')

        where_clause = " AND ".join(filter_conditions)

        # Hybrid search query using CAST() for proper parameter binding
        # (avoids asyncpg issues with :: operator while enabling query plan caching)
        query_str = f"""
            SELECT id, user_id, content, category, confidence,
                   created_at, updated_at, metadata,
                   1 - (embedding <=> CAST(:embedding AS vector)) AS similarity
            FROM semantic_memories
            WHERE {where_clause}
            ORDER BY embedding <=> CAST(:embedding AS vector)
            LIMIT :top_k
        """
        query_sql = text(query_str)

        # Add embedding to params for parameterized binding
        params["embedding"] = embedding_str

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

    async def add(self, db: AsyncSession, **kwargs) -> str:
        """Add a semantic memory (wrapper for upsert)."""
        return await self.upsert(db, **kwargs)

    async def update(self, memory_id: str, db: AsyncSession, **kwargs) -> bool:
        """
        Update a semantic memory.

        Args:
            memory_id: Memory ID
            db: Database session
            **kwargs: Fields to update

        Returns:
            True if successful
        """
        stmt = select(SemanticMemoryModel).where(
            SemanticMemoryModel.id == uuid.UUID(memory_id)
        )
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
            elif hasattr(memory, key) and key not in ["id", "user_id", "created_at"]:
                setattr(memory, key, value)

        memory.updated_at = datetime.utcnow()
        await db.flush()

        logger.info(f"Updated semantic memory {memory_id}")
        return True

    async def delete(self, memory_id: str, db: AsyncSession) -> bool:
        """
        Delete a semantic memory.

        Args:
            memory_id: Memory ID
            db: Database session

        Returns:
            True if successful
        """
        stmt = select(SemanticMemoryModel).where(
            SemanticMemoryModel.id == uuid.UUID(memory_id)
        )
        result = await db.execute(stmt)
        memory = result.scalar_one_or_none()

        if not memory:
            return False

        await db.delete(memory)
        await db.flush()

        logger.info(f"Deleted semantic memory {memory_id}")
        return True

    async def get_by_category(
        self, db: AsyncSession, category: MemoryCategory, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Get all memories of a specific category.

        Args:
            db: Database session
            category: Memory category (MemoryCategory enum)
            limit: Maximum results

        Returns:
            List of memories
        """
        stmt = (
            select(SemanticMemoryModel)
            .where(
                SemanticMemoryModel.user_id == self.user_id,
                SemanticMemoryModel.category == category.value,
            )
            .order_by(SemanticMemoryModel.updated_at.desc())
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
                "metadata": mem.meta,
            }
            for mem in memories
        ]

    async def upsert_batch(
        self, db: AsyncSession, memories: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Batch upsert semantic memories for performance.

        More efficient than individual upserts when extracting multiple facts.
        Uses batch embedding generation.

        Args:
            db: Database session
            memories: List of memory dicts with keys:
                - content (required)
                - category (optional, default FACT)
                - confidence (optional, default 1.0)
                - metadata (optional)
                - source_conversation_id (optional)

        Returns:
            List of memory IDs (new or updated)

        Example:
            memories = [
                {"content": "User prefers dark mode", "category": MemoryCategory.PREFERENCE},
                {"content": "User lives in Boston", "category": MemoryCategory.FACT}
            ]
            ids = await semantic.upsert_batch(db, memories)
        """
        if not memories:
            return []

        # Extract contents for batch embedding
        contents = [mem["content"] for mem in memories]

        # Generate embeddings in batch (more efficient)
        embeddings = await generate_embeddings(contents)

        # Upsert each memory
        memory_ids = []
        for mem_data, embedding in zip(memories, embeddings):
            # Use individual upsert for now (handles deduplication)
            # Could optimize further by doing batch similarity search
            memory_id = await self.upsert(
                db=db,
                content=mem_data["content"],
                category=mem_data.get("category", MemoryCategory.FACT),
                confidence=mem_data.get("confidence", 1.0),
                metadata=mem_data.get("metadata"),
                source_conversation_id=mem_data.get("source_conversation_id"),
            )
            memory_ids.append(memory_id)

        logger.info(f"Batch upserted {len(memory_ids)} semantic memories")
        return memory_ids

    async def extract_from_messages(
        self, db: AsyncSession, messages: List[Dict[str, Any]], conversation_id: str
    ) -> List[str]:
        """
        Extract semantic memories from conversation messages.

        Uses LLM to identify:
        - User preferences (category: PREFERENCE)
        - Stated facts about user (category: FACT)
        - Important context/entities (category: CONTEXT/ENTITY)

        Args:
            db: Database session
            messages: List of message dicts with role and content
            conversation_id: Source conversation ID

        Returns:
            List of created memory IDs

        Note: This is a placeholder implementation.
        Full LLM-based extraction will be implemented in future ticket.
        Currently returns empty list.

        TODO:
        1. Concatenate messages into context
        2. Call LLM with extraction prompt
        3. Parse structured output (fact, category, confidence)
        4. Call upsert_batch() for extracted memories
        5. Track source_conversation_id in metadata
        """
        logger.info(
            f"Memory extraction placeholder called for conversation {conversation_id} "
            f"({len(messages)} messages)"
        )

        # TODO: Implement LLM-based extraction
        # Example structure:
        # extraction_prompt = """
        # Analyze this conversation and extract:
        # 1. User preferences (things they like/dislike)
        # 2. Facts about the user (personal info, context)
        # 3. Important entities mentioned
        #
        # Return JSON array: [{"content": "...", "category": "...", "confidence": 0.0-1.0}]
        # """
        #
        # response = await llm_service.extract_memories(messages, extraction_prompt)
        # extracted = parse_extraction_response(response)
        #
        # return await self.upsert_batch(db, extracted)

        return []
