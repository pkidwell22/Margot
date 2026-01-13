"""Procedural memory service - skills, workflows, and learned procedures."""
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import uuid

from sqlalchemy import select, text, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import ProceduralMemory as ProceduralMemoryModel
from .base import BaseMemory
from .embeddings import generate_embedding

logger = logging.getLogger(__name__)


class ProceduralMemory(BaseMemory):
    """
    Procedural memory service - stores skills, workflows, and procedures.

    Features:
    - Structured workflow templates
    - Tag-based categorization
    - Usage tracking and success metrics
    - Versioning for workflow improvements
    - Vector search for semantic workflow discovery

    Storage: PostgreSQL + pgvector
    Retrieval: Hybrid (tags + vector similarity)
    """

    def __init__(self, user_id: Optional[str] = None):
        """
        Initialize procedural memory service.

        Args:
            user_id: Optional user identifier (None for global workflows)
        """
        super().__init__(user_id)

    async def create_workflow(
        self,
        db: AsyncSession,
        name: str,
        workflow_template: Dict[str, Any],
        description: Optional[str] = None,
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create a new procedural memory (workflow).

        Args:
            db: Database session
            name: Workflow name
            workflow_template: Structured workflow steps (JSON)
            description: Optional description
            tags: Optional categorization tags
            metadata: Optional metadata

        Returns:
            Procedural memory ID
        """
        # Generate embedding from name + description for semantic search
        embed_text = f"{name}\n{description or ''}"
        embedding = await generate_embedding(embed_text)

        memory = ProceduralMemoryModel(
            user_id=self.user_id,
            name=name,
            description=description,
            workflow_template=workflow_template,
            embedding=embedding,
            tags=tags or [],
            meta=metadata or {}
        )

        db.add(memory)
        await db.flush()

        logger.info(f"Created procedural memory {memory.id}: {name}")
        return str(memory.id)

    async def retrieve(
        self,
        query: str,
        db: AsyncSession,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant workflows using hybrid search.

        Combines:
        1. Tag matching (exact)
        2. Vector similarity (semantic)
        3. Success rate ranking

        Args:
            query: Search query
            db: Database session
            top_k: Number of results
            filters: Optional filters (tags, min_success_rate, etc.)

        Returns:
            List of workflows with similarity scores
        """
        # Generate query embedding
        query_embedding = await generate_embedding(query)
        embedding_str = f"[{','.join(str(x) for x in query_embedding)}]"

        # Build filter conditions
        filter_conditions = []
        params = {"top_k": top_k}
        # Note: embedding is NOT in params - we'll use string interpolation for it

        # User filter (include global workflows)
        if self.user_id:
            filter_conditions.append("(user_id = :user_id OR user_id IS NULL)")
            params["user_id"] = self.user_id
        else:
            filter_conditions.append("user_id IS NULL")

        # Tag filter
        if filters and "tags" in filters:
            filter_conditions.append("tags && :tags")
            params["tags"] = filters["tags"]

        # Success rate filter
        if filters and "min_success_rate" in filters:
            filter_conditions.append("success_rate >= :min_success_rate")
            params["min_success_rate"] = filters["min_success_rate"]

        where_clause = " AND ".join(filter_conditions) if filter_conditions else "TRUE"

        # Hybrid search with success rate weighting using CAST() for proper parameter binding
        # (avoids asyncpg issues with :: operator while enabling query plan caching)
        query_sql = text(f"""
            SELECT id, user_id, name, description, workflow_template,
                   tags, usage_count, success_rate, version, created_at, updated_at, metadata,
                   1 - (embedding <=> CAST(:embedding AS vector)) AS similarity,
                   (1 - (embedding <=> CAST(:embedding AS vector))) * success_rate AS weighted_score
            FROM procedural_memories
            WHERE {where_clause}
            ORDER BY weighted_score DESC
            LIMIT :top_k
        """)

        # Add embedding to params for parameterized binding
        params["embedding"] = embedding_str

        result = await db.execute(query_sql, params)
        rows = result.fetchall()

        workflows = [
            {
                "id": str(row.id),
                "name": row.name,
                "description": row.description,
                "workflow_template": row.workflow_template,
                "tags": row.tags,
                "usage_count": row.usage_count,
                "success_rate": row.success_rate,
                "version": row.version,
                "similarity": float(row.similarity),
                "weighted_score": float(row.weighted_score),
                "created_at": row.created_at.isoformat(),
                "updated_at": row.updated_at.isoformat(),
                "metadata": row.metadata,
            }
            for row in rows
        ]

        logger.debug(f"Retrieved {len(workflows)} workflows for query")
        return workflows

    async def get_by_tags(
        self,
        db: AsyncSession,
        tags: List[str],
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Get workflows by tags.

        Args:
            db: Database session
            tags: List of tags to match
            limit: Maximum results

        Returns:
            List of workflows matching any of the tags
        """
        # Build user filter
        if self.user_id:
            user_filter = or_(
                ProceduralMemoryModel.user_id == self.user_id,
                ProceduralMemoryModel.user_id.is_(None)
            )
        else:
            user_filter = ProceduralMemoryModel.user_id.is_(None)

        # Use PostgreSQL array overlap operator
        query_sql = text("""
            SELECT id, name, description, workflow_template, tags,
                   usage_count, success_rate, version, created_at, updated_at, metadata
            FROM procedural_memories
            WHERE (user_id = :user_id OR user_id IS NULL)
                AND tags && :tags
            ORDER BY success_rate DESC, usage_count DESC
            LIMIT :limit
        """)

        result = await db.execute(
            query_sql,
            {"user_id": self.user_id, "tags": tags, "limit": limit}
        )
        rows = result.fetchall()

        return [
            {
                "id": str(row.id),
                "name": row.name,
                "description": row.description,
                "workflow_template": row.workflow_template,
                "tags": row.tags,
                "usage_count": row.usage_count,
                "success_rate": row.success_rate,
                "version": row.version,
                "created_at": row.created_at.isoformat(),
                "updated_at": row.updated_at.isoformat(),
                "metadata": row.metadata,
            }
            for row in rows
        ]

    async def record_usage(
        self,
        memory_id: str,
        db: AsyncSession,
        success: bool = True
    ) -> bool:
        """
        Record workflow usage and update success metrics.

        Args:
            memory_id: Workflow ID
            db: Database session
            success: Whether execution was successful

        Returns:
            True if successful
        """
        stmt = select(ProceduralMemoryModel).where(ProceduralMemoryModel.id == uuid.UUID(memory_id))
        result = await db.execute(stmt)
        memory = result.scalar_one_or_none()

        if not memory:
            return False

        # Update usage count
        memory.usage_count += 1

        # Update success rate (running average)
        total_executions = memory.usage_count
        current_success_rate = memory.success_rate

        # Calculate new success rate
        # success_rate = (previous_successes + new_success) / total_executions
        previous_successes = current_success_rate * (total_executions - 1)
        new_successes = previous_successes + (1 if success else 0)
        memory.success_rate = new_successes / total_executions

        memory.updated_at = datetime.utcnow()
        await db.flush()

        logger.info(
            f"Recorded usage for workflow {memory_id} "
            f"(success={success}, success_rate={memory.success_rate:.2f})"
        )
        return True

    async def add(
        self,
        db: AsyncSession,
        **kwargs
    ) -> str:
        """Add procedural memory (wrapper for create_workflow)."""
        return await self.create_workflow(db, **kwargs)

    async def update(
        self,
        memory_id: str,
        db: AsyncSession,
        increment_version: bool = False,
        **kwargs
    ) -> bool:
        """
        Update a procedural memory.

        Args:
            memory_id: Memory ID
            db: Database session
            increment_version: Whether to increment version number
            **kwargs: Fields to update

        Returns:
            True if successful
        """
        stmt = select(ProceduralMemoryModel).where(ProceduralMemoryModel.id == uuid.UUID(memory_id))
        result = await db.execute(stmt)
        memory = result.scalar_one_or_none()

        if not memory:
            return False

        # Update fields
        for key, value in kwargs.items():
            if key in ["name", "description"]:
                setattr(memory, key, value)
                # Regenerate embedding
                embed_text = f"{memory.name}\n{memory.description or ''}"
                memory.embedding = await generate_embedding(embed_text)
            elif hasattr(memory, key) and key not in ['id', 'user_id', 'created_at', 'usage_count']:
                setattr(memory, key, value)

        if increment_version:
            memory.version += 1

        memory.updated_at = datetime.utcnow()
        await db.flush()

        logger.info(f"Updated procedural memory {memory_id} (version={memory.version})")
        return True

    async def delete(
        self,
        memory_id: str,
        db: AsyncSession
    ) -> bool:
        """
        Delete a procedural memory.

        Args:
            memory_id: Memory ID
            db: Database session

        Returns:
            True if successful
        """
        stmt = select(ProceduralMemoryModel).where(ProceduralMemoryModel.id == uuid.UUID(memory_id))
        result = await db.execute(stmt)
        memory = result.scalar_one_or_none()

        if not memory:
            return False

        await db.delete(memory)
        await db.flush()

        logger.info(f"Deleted procedural memory {memory_id}")
        return True

    async def retrieve_by_tags(
        self,
        db: AsyncSession,
        tags: List[str],
        match_all: bool = False,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Find workflows by tags with AND/OR logic.

        Args:
            db: Database session
            tags: List of tags to match
            match_all: If True, match ALL tags (AND). If False, match ANY tag (OR)
            limit: Maximum results

        Returns:
            List of workflows matching the tag criteria
        """
        # Build user filter
        user_condition = "(user_id = :user_id OR user_id IS NULL)" if self.user_id else "user_id IS NULL"

        # Build tag condition
        if match_all:
            # AND logic: all tags must be present
            tag_condition = "tags @> :tags"  # PostgreSQL array contains operator
        else:
            # OR logic: any tag matches
            tag_condition = "tags && :tags"  # PostgreSQL array overlap operator

        query_sql = text(f"""
            SELECT id, name, description, workflow_template, tags,
                   usage_count, success_rate, version, created_at, updated_at, metadata
            FROM procedural_memories
            WHERE {user_condition}
                AND {tag_condition}
            ORDER BY success_rate DESC, usage_count DESC
            LIMIT :limit
        """)

        result = await db.execute(
            query_sql,
            {"user_id": self.user_id, "tags": tags, "limit": limit}
        )
        rows = result.fetchall()

        logger.debug(
            f"Retrieved {len(rows)} workflows by tags (match_all={match_all})"
        )

        return [
            {
                "id": str(row.id),
                "name": row.name,
                "description": row.description,
                "workflow_template": row.workflow_template,
                "tags": row.tags,
                "usage_count": row.usage_count,
                "success_rate": row.success_rate,
                "version": row.version,
                "created_at": row.created_at.isoformat(),
                "updated_at": row.updated_at.isoformat(),
                "metadata": row.metadata,
            }
            for row in rows
        ]

    async def retrieve_by_query(
        self,
        query: str,
        db: AsyncSession,
        top_k: int = 2
    ) -> List[Dict[str, Any]]:
        """
        Semantic search for applicable workflows.

        Args:
            query: Search query (e.g., "deploy application", "write report")
            db: Database session
            top_k: Number of results

        Returns:
            List of workflows ranked by weighted_score (similarity * success_rate)
        """
        return await self.retrieve(query, db, top_k=top_k)

    async def update_workflow(
        self,
        memory_id: str,
        db: AsyncSession,
        workflow_template: Optional[Dict[str, Any]] = None,
        increment_version: bool = True,
        **kwargs
    ) -> bool:
        """
        Update workflow and optionally increment version.

        Args:
            memory_id: Workflow ID
            db: Database session
            workflow_template: New workflow template (optional)
            increment_version: Whether to increment version (default True)
            **kwargs: Other fields to update (name, description, tags, etc.)

        Returns:
            True if successful
        """
        # Add workflow_template to kwargs if provided
        if workflow_template is not None:
            kwargs["workflow_template"] = workflow_template

        return await self.update(
            memory_id=memory_id,
            db=db,
            increment_version=increment_version,
            **kwargs
        )
