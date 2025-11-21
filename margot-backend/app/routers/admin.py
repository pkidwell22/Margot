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


@router.get("/context-stats")
async def get_context_stats():
    """
    Get context window management statistics across all conversations.

    Returns:
        Context management statistics including:
        - total_conversations: Total number of conversations tracked
        - total_tokens_saved: Cumulative tokens saved across all conversations
        - total_context_prunes: Total number of context pruning operations
        - avg_tokens_saved_per_conversation: Average tokens saved per conversation
        - conversations_with_pruning: Number of conversations that have been pruned
        - pruning_percentage: Percentage of conversations that needed pruning
    """
    from app.database import get_async_session

    async with get_async_session() as session:
        # Query aggregate stats from conversations table
        result = await session.execute(
            """
            SELECT
                COUNT(*) as total_conversations,
                COALESCE(SUM(tokens_saved), 0) as total_tokens_saved,
                COALESCE(SUM(context_pruned_count), 0) as total_context_prunes,
                COALESCE(AVG(tokens_saved), 0) as avg_tokens_saved_per_conversation,
                COUNT(*) FILTER (WHERE context_pruned_count > 0) as conversations_with_pruning
            FROM conversations
            """
        )
        row = result.fetchone()

        total_conversations = row[0] or 0
        total_tokens_saved = row[1] or 0
        total_context_prunes = row[2] or 0
        avg_tokens_saved = float(row[3] or 0)
        conversations_with_pruning = row[4] or 0

        pruning_percentage = (
            (conversations_with_pruning / total_conversations * 100)
            if total_conversations > 0
            else 0
        )

        return {
            "total_conversations": total_conversations,
            "total_tokens_saved": total_tokens_saved,
            "total_context_prunes": total_context_prunes,
            "avg_tokens_saved_per_conversation": round(avg_tokens_saved, 2),
            "conversations_with_pruning": conversations_with_pruning,
            "pruning_percentage": round(pruning_percentage, 2),
        }
