"""RAG system for coding best practices and patterns.

This service provides vector-based retrieval of coding best practices
to augment the Coding Subagent (Freya) with relevant patterns and guidelines.
"""
import json
import logging
from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.models.coding_practice import (
    PracticeCategory,
    CodingPracticeCreate,
    CodingPracticeResponse,
    CodingPracticeUpdate,
    PracticeSearchRequest,
    PracticeSearchResponse
)
from app.services.memory.embeddings import generate_embedding, embedding_to_pgvector

logger = logging.getLogger(__name__)


class CodingRAGSystem:
    """RAG system for coding best practices and patterns."""

    async def upsert_practice(
        self,
        db: AsyncSession,
        practice: CodingPracticeCreate
    ) -> UUID:
        """
        Store coding best practice with vector embedding.

        Args:
            db: Database session
            practice: Practice to store

        Returns:
            UUID of created/updated practice
        """
        # Generate embedding
        embedding = await generate_embedding(practice.content)
        embedding_str = embedding_to_pgvector(embedding)

        # Check for duplicates (high similarity)
        existing = await self._find_similar_practice(
            db=db,
            content=practice.content,
            user_id=practice.user_id,
            category=practice.category,
            threshold=0.95
        )

        if existing:
            # Update existing practice
            practice_id = existing['id']
            logger.info(f"Updating existing practice {practice_id}")

            await db.execute(
                text("""
                    UPDATE coding_practices
                    SET content = :content,
                        embedding = CAST(:embedding AS vector),
                        confidence = GREATEST(confidence, :confidence),
                        updated_at = NOW()
                    WHERE id = :practice_id
                """),
                {
                    "content": practice.content,
                    "embedding": embedding_str,
                    "confidence": practice.confidence,
                    "practice_id": practice_id
                }
            )
        else:
            # Insert new practice
            result = await db.execute(
                text("""
                    INSERT INTO coding_practices (
                        user_id, category, title, content, embedding,
                        language, framework, confidence, metadata
                    )
                    VALUES (
                        :user_id, :category, :title, :content,
                        CAST(:embedding AS vector),
                        :language, :framework, :confidence, :metadata
                    )
                    RETURNING id
                """),
                {
                    "user_id": practice.user_id,
                    "category": practice.category.value,
                    "title": practice.title,
                    "content": practice.content,
                    "embedding": embedding_str,
                    "language": practice.language,
                    "framework": practice.framework,
                    "confidence": practice.confidence,
                    "metadata": json.dumps(practice.metadata or {})
                }
            )
            row = result.fetchone()
            practice_id = row[0]
            logger.info(f"Created new practice {practice_id}")

        return practice_id

    async def retrieve(
        self,
        db: AsyncSession,
        request: PracticeSearchRequest
    ) -> PracticeSearchResponse:
        """
        Retrieve relevant best practices using hybrid search.

        Hybrid approach:
        1. Vector similarity (semantic)
        2. Category/language/framework filters
        3. User-specific + global practices
        4. Confidence threshold

        Args:
            db: Database session
            request: Search request parameters

        Returns:
            PracticeSearchResponse with ranked results
        """
        # Generate query embedding
        query_embedding = await generate_embedding(request.query)
        embedding_str = embedding_to_pgvector(query_embedding)

        # Build filter conditions dynamically
        filters = ["confidence >= :min_confidence"]
        params = {
            "embedding": embedding_str,
            "top_k": request.top_k,
            "min_confidence": request.min_confidence
        }

        # User scope filter
        if request.user_id and request.include_global:
            filters.append("(user_id = :user_id OR user_id IS NULL)")
            params["user_id"] = request.user_id
        elif request.user_id:
            filters.append("user_id = :user_id")
            params["user_id"] = request.user_id
        elif not request.include_global:
            filters.append("user_id IS NOT NULL")

        # Category filter
        if request.category:
            filters.append("category = :category")
            params["category"] = request.category.value

        # Language filter
        if request.language:
            filters.append("language = :language")
            params["language"] = request.language.lower()

        # Framework filter
        if request.framework:
            filters.append("framework = :framework")
            params["framework"] = request.framework.lower()

        filter_clause = " AND ".join(filters)

        # Execute hybrid search
        result = await db.execute(
            text(f"""
                SELECT
                    id, user_id, category, title, content,
                    language, framework, confidence, usage_count,
                    success_rate, metadata, created_at, updated_at,
                    1 - (embedding <=> CAST(:embedding AS vector)) as similarity
                FROM coding_practices
                WHERE {filter_clause}
                ORDER BY
                    (1 - (embedding <=> CAST(:embedding AS vector))) * confidence DESC,
                    success_rate DESC
                LIMIT :top_k
            """),
            params
        )
        rows = result.fetchall()

        # Convert to response models
        practices = []
        for row in rows:
            practices.append(CodingPracticeResponse(
                id=row.id,
                user_id=row.user_id,
                category=PracticeCategory(row.category),
                title=row.title,
                content=row.content,
                language=row.language,
                framework=row.framework,
                confidence=row.confidence,
                usage_count=row.usage_count,
                success_rate=row.success_rate,
                metadata=row.metadata,
                similarity=row.similarity,
                created_at=row.created_at,
                updated_at=row.updated_at
            ))

        # Get total count for metadata (using same filters, minus top_k)
        count_result = await db.execute(
            text(f"""
                SELECT COUNT(*)
                FROM coding_practices
                WHERE {filter_clause}
            """),
            params
        )
        total_count = count_result.scalar() or 0

        logger.info(
            f"Retrieved {len(practices)}/{total_count} practices for query: "
            f"{request.query[:50]}..."
        )

        return PracticeSearchResponse(
            practices=practices,
            total_count=total_count,
            query=request.query
        )

    async def update_practice_metrics(
        self,
        db: AsyncSession,
        practice_id: UUID,
        success: bool
    ) -> None:
        """
        Update usage count and success rate for a practice.

        Running average calculation:
        new_rate = (old_rate * count + (1 if success else 0)) / (count + 1)

        Args:
            db: Database session
            practice_id: Practice to update
            success: Whether the practice led to successful code
        """
        await db.execute(
            text("""
                UPDATE coding_practices
                SET
                    usage_count = usage_count + 1,
                    success_rate = (
                        (success_rate * usage_count + :success_value) / (usage_count + 1)
                    ),
                    updated_at = NOW()
                WHERE id = :practice_id
            """),
            {
                "practice_id": practice_id,
                "success_value": 1.0 if success else 0.0
            }
        )

        logger.info(
            f"Updated metrics for practice {practice_id}: "
            f"success={success}"
        )

    async def get_practice(
        self,
        db: AsyncSession,
        practice_id: UUID
    ) -> Optional[CodingPracticeResponse]:
        """Get single practice by ID."""
        result = await db.execute(
            text("""
                SELECT
                    id, user_id, category, title, content,
                    language, framework, confidence, usage_count,
                    success_rate, metadata, created_at, updated_at
                FROM coding_practices
                WHERE id = :practice_id
            """),
            {"practice_id": practice_id}
        )
        row = result.fetchone()

        if not row:
            return None

        return CodingPracticeResponse(
            id=row.id,
            user_id=row.user_id,
            category=PracticeCategory(row.category),
            title=row.title,
            content=row.content,
            language=row.language,
            framework=row.framework,
            confidence=row.confidence,
            usage_count=row.usage_count,
            success_rate=row.success_rate,
            metadata=row.metadata,
            created_at=row.created_at,
            updated_at=row.updated_at
        )

    async def update_practice(
        self,
        db: AsyncSession,
        practice_id: UUID,
        updates: CodingPracticeUpdate,
        user_id: Optional[str] = None
    ) -> bool:
        """
        Update practice fields.

        Args:
            db: Database session
            practice_id: Practice to update
            updates: Fields to update
            user_id: User making update (authorization)

        Returns:
            True if updated, False if not found or unauthorized
        """
        # Authorization check
        if user_id:
            auth_result = await db.execute(
                text("""
                    SELECT EXISTS(
                        SELECT 1 FROM coding_practices
                        WHERE id = :practice_id AND (user_id = :user_id OR user_id IS NULL)
                    )
                """),
                {"practice_id": practice_id, "user_id": user_id}
            )
            authorized = auth_result.scalar()

            if not authorized:
                logger.warning(f"Unauthorized update attempt: {practice_id}")
                return False

        # Build update query dynamically
        update_fields = []
        params = {"practice_id": practice_id}

        if updates.title is not None:
            update_fields.append("title = :title")
            params["title"] = updates.title

        if updates.content is not None:
            update_fields.append("content = :content")
            params["content"] = updates.content

            # Regenerate embedding if content changed
            embedding = await generate_embedding(updates.content)
            embedding_str = embedding_to_pgvector(embedding)
            update_fields.append("embedding = CAST(:embedding AS vector)")
            params["embedding"] = embedding_str

        if updates.confidence is not None:
            update_fields.append("confidence = :confidence")
            params["confidence"] = updates.confidence

        if updates.metadata is not None:
            update_fields.append("metadata = :metadata")
            params["metadata"] = json.dumps(updates.metadata)

        if not update_fields:
            return True  # No updates needed

        update_fields.append("updated_at = NOW()")

        result = await db.execute(
            text(f"""
                UPDATE coding_practices
                SET {", ".join(update_fields)}
                WHERE id = :practice_id
            """),
            params
        )

        return result.rowcount > 0

    async def delete_practice(
        self,
        db: AsyncSession,
        practice_id: UUID,
        user_id: Optional[str] = None
    ) -> bool:
        """
        Delete practice (with authorization).

        Args:
            db: Database session
            practice_id: Practice to delete
            user_id: User making deletion (authorization)

        Returns:
            True if deleted, False if not found or unauthorized
        """
        if user_id:
            result = await db.execute(
                text("""
                    DELETE FROM coding_practices
                    WHERE id = :practice_id AND (user_id = :user_id OR user_id IS NULL)
                """),
                {"practice_id": practice_id, "user_id": user_id}
            )
        else:
            result = await db.execute(
                text("""
                    DELETE FROM coding_practices
                    WHERE id = :practice_id
                """),
                {"practice_id": practice_id}
            )

        return result.rowcount > 0

    async def _find_similar_practice(
        self,
        db: AsyncSession,
        content: str,
        user_id: Optional[str],
        category: PracticeCategory,
        threshold: float = 0.95
    ) -> Optional[Dict[str, Any]]:
        """Find very similar existing practice for deduplication."""
        embedding = await generate_embedding(content)
        embedding_str = embedding_to_pgvector(embedding)

        # Handle NULL user_id comparison correctly
        if user_id is None:
            user_filter = "user_id IS NULL"
            params = {
                "category": category.value,
                "embedding": embedding_str,
                "threshold": threshold
            }
        else:
            user_filter = "user_id = :user_id"
            params = {
                "user_id": user_id,
                "category": category.value,
                "embedding": embedding_str,
                "threshold": threshold
            }

        result = await db.execute(
            text(f"""
                SELECT id, confidence
                FROM coding_practices
                WHERE {user_filter}
                    AND category = :category
                    AND (1 - (embedding <=> CAST(:embedding AS vector))) >= :threshold
                ORDER BY (1 - (embedding <=> CAST(:embedding AS vector))) DESC
                LIMIT 1
            """),
            params
        )
        row = result.fetchone()

        if row:
            return {"id": row.id, "confidence": row.confidence}
        return None

    async def get_all_practices(
        self,
        db: AsyncSession,
        user_id: Optional[str] = None,
        category: Optional[PracticeCategory] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[CodingPracticeResponse]:
        """
        Get all practices with optional filtering.

        Args:
            db: Database session
            user_id: Filter by user (None includes global)
            category: Filter by category
            limit: Max results
            offset: Pagination offset

        Returns:
            List of practices
        """
        filters = []
        params = {"limit": limit, "offset": offset}

        if user_id:
            filters.append("(user_id = :user_id OR user_id IS NULL)")
            params["user_id"] = user_id

        if category:
            filters.append("category = :category")
            params["category"] = category.value

        filter_clause = " AND ".join(filters) if filters else "1=1"

        result = await db.execute(
            text(f"""
                SELECT
                    id, user_id, category, title, content,
                    language, framework, confidence, usage_count,
                    success_rate, metadata, created_at, updated_at
                FROM coding_practices
                WHERE {filter_clause}
                ORDER BY confidence DESC, usage_count DESC
                LIMIT :limit OFFSET :offset
            """),
            params
        )
        rows = result.fetchall()

        return [
            CodingPracticeResponse(
                id=row.id,
                user_id=row.user_id,
                category=PracticeCategory(row.category),
                title=row.title,
                content=row.content,
                language=row.language,
                framework=row.framework,
                confidence=row.confidence,
                usage_count=row.usage_count,
                success_rate=row.success_rate,
                metadata=row.metadata,
                created_at=row.created_at,
                updated_at=row.updated_at
            )
            for row in rows
        ]
