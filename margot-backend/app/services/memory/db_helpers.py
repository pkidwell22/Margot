"""Database helper utilities for memory operations."""
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import uuid


async def fetch_with_similarity(
    db: AsyncSession,
    table: str,
    query_embedding: List[float],
    user_id: str,
    top_k: int = 5,
    metadata_filter: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Fetch records with vector similarity search.

    Args:
        db: Database session
        table: Table name to query
        query_embedding: Query vector
        user_id: User to filter by
        top_k: Number of results
        metadata_filter: Optional SQL filter clause

    Returns:
        List of records with similarity scores
    """
    # Convert embedding to pgvector format
    embedding_str = f"[{','.join(map(str, query_embedding))}]"

    # Build where clause
    where_clause = "WHERE user_id = :user_id"
    if metadata_filter:
        where_clause += f" AND {metadata_filter}"

    # Build query using CAST() for proper parameter binding
    # (avoids asyncpg issues with :: operator while enabling query plan caching)
    query_sql = f"""
        SELECT
            id,
            user_id,
            content,
            category,
            confidence,
            created_at,
            updated_at,
            metadata,
            1 - (embedding <=> CAST(:embedding AS vector)) AS similarity
        FROM {table}
        {where_clause}
        ORDER BY embedding <=> CAST(:embedding AS vector)
        LIMIT :top_k
    """

    result = await db.execute(
        text(query_sql),
        {
            "user_id": user_id,
            "top_k": top_k,
            "embedding": embedding_str
        }
    )

    rows = result.fetchall()
    return [dict(row._mapping) for row in rows]


async def update_embedding(
    db: AsyncSession,
    table: str,
    record_id: uuid.UUID,
    embedding: List[float]
):
    """
    Update embedding for a record.

    Args:
        db: Database session
        table: Table name
        record_id: Record UUID
        embedding: Embedding vector
    """
    embedding_str = f"[{','.join(map(str, embedding))}]"

    # Use CAST() instead of :: to avoid asyncpg parameter binding issues
    query = f"""
        UPDATE {table}
        SET embedding = CAST(:embedding AS vector)
        WHERE id = :record_id
    """

    await db.execute(
        text(query),
        {
            "embedding": embedding_str,
            "record_id": str(record_id)
        }
    )
    await db.commit()


def create_metadata_filter(filters: Dict[str, Any]) -> str:
    """
    Create SQL WHERE clause from metadata filters.

    Example:
        {"source": "web", "date": "2024-01"}
        -> "metadata @> '{\"source\":\"web\",\"date\":\"2024-01\"}'::jsonb"

    Args:
        filters: Dictionary of metadata key-value pairs

    Returns:
        SQL WHERE clause string
    """
    if not filters:
        return ""

    import json
    filter_json = json.dumps(filters)
    return f"metadata @> '{filter_json}'::jsonb"
