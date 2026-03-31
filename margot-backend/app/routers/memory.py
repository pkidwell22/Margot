"""API routes for memory management (IDES-002A).

Extracted from chat.py to provide canonical memory endpoints.
"""

import logging
import uuid
from datetime import datetime
from typing import Optional, cast

from fastapi import APIRouter

from app.database import get_db_session
from app.services.memory import MemoryManager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/memory", tags=["memory"])


@router.get("/stats")
async def get_memory_stats(user_id: str):
    """
    Get memory statistics for user.

    Args:
        user_id: User ID

    Returns:
        Memory statistics
    """
    try:
        memory_manager = MemoryManager(user_id=user_id)

        async with get_db_session() as db:
            stats = await memory_manager.get_memory_stats(db)
            return stats

    except Exception as e:
        logger.error(f"Error getting memory stats: {e}")
        return {"error": str(e)}


@router.get("/semantic")
async def get_semantic_memories(
    user_id: str, category: Optional[str] = None, limit: int = 50
):
    """
    Get user's semantic memories.

    Args:
        user_id: User ID
        category: Optional category filter
        limit: Maximum number of memories to return

    Returns:
        List of semantic memories
    """
    try:
        memory_manager = MemoryManager(user_id=user_id)

        async with get_db_session() as db:
            from sqlalchemy import select, desc
            from app.models.memory import SemanticMemory as SemanticMemoryModel
            from app.services.memory.types import MemoryCategory

            stmt = (
                select(SemanticMemoryModel)
                .where(SemanticMemoryModel.user_id == user_id)
                .order_by(desc(SemanticMemoryModel.created_at))
                .limit(limit)
            )

            # Add category filter if specified
            if category:
                try:
                    cat_enum = MemoryCategory[category.upper()]
                    stmt = stmt.where(SemanticMemoryModel.category == cat_enum)
                except KeyError:
                    return {"error": f"Invalid category: {category}"}

            result = await db.execute(stmt)
            memories = result.scalars().all()

            memory_items = []
            for mem in memories:
                created_at = cast(
                    Optional[datetime], getattr(mem, "created_at", None)
                )
                memory_items.append(
                    {
                        "id": str(mem.id),
                        "content": mem.content,
                        "category": mem.category.value
                        if hasattr(mem.category, "value")
                        else str(mem.category),
                        "confidence": mem.confidence,
                        "created_at": created_at.isoformat()
                        if created_at is not None
                        else None,
                        "metadata": mem.meta,
                    }
                )

            return {
                "memories": memory_items,
                "total": len(memories),
            }

    except Exception as e:
        logger.error(f"Error getting semantic memories: {e}")
        return {"error": str(e), "memories": [], "total": 0}


@router.delete("/semantic/{memory_id}")
async def delete_semantic_memory(memory_id: str, user_id: str):
    """
    Delete a specific semantic memory.

    Args:
        memory_id: Memory ID
        user_id: User ID

    Returns:
        Deletion status
    """
    try:
        async with get_db_session() as db:
            from sqlalchemy import delete
            from app.models.memory import SemanticMemory as SemanticMemoryModel

            stmt = delete(SemanticMemoryModel).where(
                SemanticMemoryModel.id == uuid.UUID(memory_id),
                SemanticMemoryModel.user_id == user_id,
            )
            result = await db.execute(stmt)
            await db.commit()

            deleted = result.rowcount > 0

            return {"deleted": deleted, "memory_id": memory_id}

    except Exception as e:
        logger.error(f"Error deleting semantic memory: {e}")
        return {"error": str(e), "deleted": False}
