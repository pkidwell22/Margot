"""Admin endpoints for monitoring and management."""
from fastapi import APIRouter
from app.services.llm_service import get_llm_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/cache-stats")
async def get_cache_stats():
    """
    Get LLM prompt cache statistics.

    Returns:
        Cache performance metrics including:
        - enabled: Whether caching is enabled
        - total_entries: Total number of cached entries
        - valid_entries: Number of non-expired entries
        - ttl_seconds: Time-to-live for cache entries
        - cache_hits: Number of cache hits
        - cache_misses: Number of cache misses
        - hit_rate_percent: Cache hit rate percentage
    """
    llm_service = get_llm_service()
    return llm_service.get_cache_stats()
