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


@router.get("/tool-metrics")
async def get_tool_metrics():
    """
    Get tool execution metrics for parallel vs sequential execution.

    Returns:
        Tool execution statistics including:
        - total_executions: Total number of tool execution batches
        - parallel_executions: Number of parallel executions
        - sequential_executions: Number of sequential executions
        - total_tools: Total number of individual tools executed
        - parallel_tools: Tools executed in parallel batches
        - sequential_tools: Tools executed sequentially
        - parallel_percentage: Percentage of executions that were parallel
        - avg_parallel_time: Average time for parallel execution
        - avg_sequential_time: Average time for sequential execution
        - total_parallel_time: Total time spent in parallel execution
        - total_sequential_time: Total time spent in sequential execution
        - time_saved_estimate: Estimated time saved by parallel execution
    """
    from app.routers.chat import tool_metrics
    return tool_metrics.get_stats()
