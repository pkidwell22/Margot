"""
Deep Research Part 2 - API Endpoints

REST API and SSE streaming for the specialized four-agent research system.
Provides real-time progress updates during research.
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Optional, Dict, Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.models.research import (
    SpecializedResearchState,
    SpecializedResearchProgress,
    SpecializedResearchReport,
)
from app.services.deep_research.specialized_orchestrator import (
    SpecializedResearchOrchestrator,
    OrchestrationResult,
)
from app.services.deep_research.specialized_synthesis import (
    ResearchSynthesizer,
    SynthesisResult,
)
from app.config import settings
from app.utils.sse_helpers import safe_queue_put
from app.services.research.memory_store import InMemorySessionStore

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/specialized-research", tags=["specialized-research"])

# Session store (swap to Redis adapter via config in the future)
_store: InMemorySessionStore[Dict[str, Any]] = InMemorySessionStore()

_TERMINAL_STATES = {
    SpecializedResearchState.COMPLETE.value,
    SpecializedResearchState.ERROR.value,
}


def _is_terminal_state(entry: Dict[str, Any]) -> bool:
    return entry.get("state") in _TERMINAL_STATES


def _entry_completed_at(entry: Dict[str, Any]) -> datetime:
    return entry.get("completed_at") or entry.get("started_at") or datetime.utcnow()


def _entry_started_at(entry: Dict[str, Any]) -> datetime:
    return entry.get("started_at") or datetime.utcnow()


async def prune_expired_entries(now: Optional[datetime] = None) -> int:
    now = now or datetime.utcnow()
    ttl_hours = max(1, settings.runtime_registry_ttl_hours)
    cutoff = now.timestamp() - (ttl_hours * 3600)

    expired_ids = []
    for research_id, entry in await _store.items():
        if not _is_terminal_state(entry):
            continue
        if _entry_completed_at(entry).timestamp() < cutoff:
            expired_ids.append(research_id)

    for research_id in expired_ids:
        await _store.delete(research_id)

    return len(expired_ids)


async def enforce_max_entries(reserve_slots: int = 0) -> int:
    max_entries = max(1, settings.runtime_registry_max_entries)
    target_size = max(max_entries - max(0, reserve_slots), 0)
    removed = 0

    while await _store.size() > target_size:
        terminal_entries = [
            (research_id, entry)
            for research_id, entry in await _store.items()
            if _is_terminal_state(entry)
        ]
        if not terminal_entries:
            break

        oldest_research_id, _ = min(
            terminal_entries,
            key=lambda item: (_entry_completed_at(item[1]), _entry_started_at(item[1])),
        )
        await _store.delete(oldest_research_id)
        removed += 1

    return removed


async def _run_registry_maintenance(context: str, reserve_slots: int = 0) -> None:
    expired_removed = await prune_expired_entries()
    max_removed = await enforce_max_entries(reserve_slots=reserve_slots)
    if expired_removed or max_removed:
        logger.info(
            "[SPECIALIZED_RESEARCH_REGISTRY_PRUNE] context=%s expired_removed=%s max_removed=%s size=%s",
            context,
            expired_removed,
            max_removed,
            await _store.size(),
        )


# =============================================================================
# REQUEST/RESPONSE MODELS
# =============================================================================


class StartResearchRequest(BaseModel):
    """Request to start specialized research"""

    query: str = Field(..., min_length=5, max_length=2000, description="Research query")
    user_id: str = Field(..., description="User ID for authorization")
    connection_id: Optional[str] = Field(None, description="Google Cloud connection ID")
    options: Optional[dict] = Field(
        default_factory=dict, description="Additional options"
    )


class StartResearchResponse(BaseModel):
    """Response when research is started"""

    research_id: str
    status: str
    stream_url: str
    status_url: str
    report_url: str


class ResearchStatusResponse(BaseModel):
    """Response with research status"""

    research_id: str
    query: str
    state: str
    progress_percent: int
    sources_found: int
    facts_extracted: int
    entities_found: int
    started_at: datetime
    completed_at: Optional[datetime] = None
    error: Optional[str] = None


class ResearchHistoryItem(BaseModel):
    """Item in research history"""

    research_id: str
    query: str
    state: str
    sources_count: int
    facts_count: int
    started_at: datetime
    completed_at: Optional[datetime] = None
    execution_time_seconds: Optional[float] = None


# =============================================================================
# ENDPOINTS
# =============================================================================


@router.post("/start", response_model=StartResearchResponse)
async def start_research(
    request: StartResearchRequest,
    background_tasks: BackgroundTasks,
) -> StartResearchResponse:
    """
    Start a new specialized deep research task.

    Runs four specialized agents in parallel:
    - Explorer (GLM-4.6): Broad discovery
    - Analyst (Gemini 2.5 Flash): Fact verification
    - Synthesizer (DeepSeek V3): Pattern recognition
    - Specialist (MiniMax-M2): Domain expertise

    Returns immediately with research_id. Use /stream endpoint to follow progress.
    """
    research_id = str(uuid4())

    logger.info(
        f"[SPECIALIZED RESEARCH] Starting research {research_id}: {request.query[:50]}..."
    )

    await _run_registry_maintenance(context="start", reserve_slots=1)
    if await _store.size() >= max(1, settings.runtime_registry_max_entries):
        raise HTTPException(
            status_code=503,
            detail="Research capacity reached. Please retry shortly.",
        )

    # Initialize research state
    await _store.set(research_id, {
        "id": research_id,
        "query": request.query,
        "user_id": request.user_id,
        "connection_id": request.connection_id,
        "state": SpecializedResearchState.INITIALIZING.value,
        "progress_percent": 0,
        "sources_found": 0,
        "facts_extracted": 0,
        "entities_found": 0,
        "started_at": datetime.utcnow(),
        "completed_at": None,
        "report": None,
        "knowledge_graph": None,
        "orchestration_result": None,
        "error": None,
        "event_queue": asyncio.Queue(maxsize=settings.sse_queue_maxsize),
    })

    # Start research in background
    background_tasks.add_task(
        run_research_background,
        research_id=research_id,
        query=request.query,
        user_id=request.user_id,
        connection_id=request.connection_id,
    )

    return StartResearchResponse(
        research_id=research_id,
        status="started",
        stream_url=f"/api/specialized-research/{research_id}/stream",
        status_url=f"/api/specialized-research/{research_id}/status",
        report_url=f"/api/specialized-research/{research_id}/report",
    )


async def run_research_background(
    research_id: str,
    query: str,
    user_id: str,
    connection_id: Optional[str],
) -> None:
    """
    Background task to run specialized research.

    Updates research state and pushes events to queue.
    """
    research = await _store.get(research_id)
    if not research:
        return

    event_queue: asyncio.Queue = research["event_queue"]

    try:
        # Create event emitter for SSE
        async def emit_event(event: dict) -> None:
            await safe_queue_put(event_queue, event, "specialized_research")

            # Update research state from progress events
            if event.get("type") == "research_progress":
                data = event.get("data", {})
                research["state"] = data.get("state", research["state"])
                research["progress_percent"] = data.get(
                    "progress_percent", research["progress_percent"]
                )
                research["sources_found"] = data.get(
                    "sources_found", research["sources_found"]
                )
                research["facts_extracted"] = data.get(
                    "facts_extracted", research["facts_extracted"]
                )

        # Create orchestrator with progress callback
        orchestrator = SpecializedResearchOrchestrator(
            user_id=user_id,
            connection_id=connection_id,
            emit_event=emit_event,
        )

        # Run parallel research
        orchestration_result = await orchestrator.run_parallel(query)
        research["orchestration_result"] = orchestration_result

        # Emit orchestration complete
        await safe_queue_put(
            event_queue,
            {
                "type": "orchestration_complete",
                "data": {
                    "success_count": orchestration_result.success_count,
                    "sources_count": len(orchestration_result.all_sources),
                    "facts_count": len(orchestration_result.all_facts),
                    "entities_count": len(orchestration_result.all_entities),
                    "total_time": orchestration_result.total_time,
                },
            },
            "specialized_research",
        )

        # Emit agent results
        for ar in orchestration_result.agent_results:
            await safe_queue_put(
                event_queue,
                {
                    "type": "agent_complete",
                    "data": {
                        "agent": ar.agent_type.value,
                        "success": ar.success,
                        "sources_count": len(ar.output.sources) if ar.output else 0,
                        "facts_count": len(ar.output.facts) if ar.output else 0,
                        "execution_time": ar.execution_time,
                        "error": ar.error,
                    },
                },
                "specialized_research",
            )

        # Update progress for synthesis
        research["state"] = SpecializedResearchState.GENERATING_REPORT.value
        research["progress_percent"] = 75
        await safe_queue_put(
            event_queue,
            {
                "type": "progress",
                "data": {
                    "state": "generating_report",
                    "progress_percent": 75,
                    "message": "Generating final report with Grok...",
                    "sources_found": len(orchestration_result.all_sources),
                    "facts_extracted": len(orchestration_result.all_facts),
                },
            },
            "specialized_research",
        )

        # Synthesize report with Grok
        synthesizer = ResearchSynthesizer()
        synthesis_result = await synthesizer.synthesize(orchestration_result)

        # Store results
        research["report"] = synthesis_result.report
        research["knowledge_graph"] = synthesis_result.knowledge_graph
        research["state"] = SpecializedResearchState.COMPLETE.value
        research["progress_percent"] = 100
        research["completed_at"] = datetime.utcnow()
        research["sources_found"] = len(synthesis_result.report.sources)
        research["facts_extracted"] = len(synthesis_result.report.facts)
        research["entities_found"] = len(synthesis_result.report.entities)

        # Emit complete event
        await safe_queue_put(
            event_queue,
            {
                "type": "complete",
                "data": {
                    "research_id": research_id,
                    "sources_count": len(synthesis_result.report.sources),
                    "facts_count": len(synthesis_result.report.facts),
                    "entities_count": len(synthesis_result.report.entities),
                    "sections_count": len(synthesis_result.report.sections),
                    "total_time": synthesis_result.report.execution_time_seconds,
                    "report_ready": True,
                },
            },
            "specialized_research_complete",
        )

        logger.info(
            f"[SPECIALIZED RESEARCH] Research {research_id} completed successfully"
        )

    except Exception as e:
        logger.error(f"[SPECIALIZED RESEARCH] Research {research_id} failed: {e}")

        research["state"] = SpecializedResearchState.ERROR.value
        research["error"] = str(e)
        research["completed_at"] = datetime.utcnow()

        await safe_queue_put(
            event_queue,
            {
                "type": "error",
                "data": {
                    "code": "research_failed",
                    "message": str(e),
                    "recoverable": False,
                },
            },
            "specialized_research_error",
        )

    finally:
        # Signal end of stream (None sentinel — always force through)
        try:
            event_queue.put_nowait(None)
        except asyncio.QueueFull:
            try:
                event_queue.get_nowait()
                event_queue.put_nowait(None)
            except (asyncio.QueueEmpty, asyncio.QueueFull):
                pass
        await _run_registry_maintenance(context="background_finally")


@router.get("/{research_id}/stream")
async def stream_research(research_id: str):
    """
    SSE stream for research progress.

    Subscribe to real-time updates for a research task.
    Events include: progress, source, fact, agent_complete, complete, error
    """
    research = await _store.get(research_id)
    if not research:
        raise HTTPException(status_code=404, detail="Research not found")

    async def event_generator():
        event_queue: asyncio.Queue = research["event_queue"]

        # Send initial state
        yield f"event: connected\ndata: {json.dumps({'research_id': research_id, 'query': research['query']})}\n\n"

        while True:
            try:
                event = await asyncio.wait_for(event_queue.get(), timeout=30)

                if event is None:
                    # End of stream
                    yield f"event: end\ndata: {json.dumps({'reason': 'complete'})}\n\n"
                    break

                event_type = event.get("type", "message")
                event_data = json.dumps(event.get("data", {}), default=str)

                yield f"event: {event_type}\ndata: {event_data}\n\n"

                # Break on terminal events (belt-and-suspenders with None sentinel)
                if event_type in ("error", "complete", "research_complete", "research_error"):
                    break

            except asyncio.TimeoutError:
                # Send keepalive
                yield f"event: keepalive\ndata: {json.dumps({'timestamp': datetime.utcnow().isoformat()})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{research_id}/status", response_model=ResearchStatusResponse)
async def get_research_status(research_id: str) -> ResearchStatusResponse:
    """Get current status of a research task."""
    await _run_registry_maintenance(context="status")

    research = await _store.get(research_id)
    if not research:
        raise HTTPException(status_code=404, detail="Research not found")

    return ResearchStatusResponse(
        research_id=research_id,
        query=research["query"],
        state=research["state"],
        progress_percent=research["progress_percent"],
        sources_found=research["sources_found"],
        facts_extracted=research["facts_extracted"],
        entities_found=research.get("entities_found", 0),
        started_at=research["started_at"],
        completed_at=research.get("completed_at"),
        error=research.get("error"),
    )


@router.get("/{research_id}/report")
async def get_research_report(research_id: str) -> dict:
    """
    Get the final research report.

    Returns the complete SpecializedResearchReport including:
    - Executive summary
    - Sections with citations
    - All sources, facts, and entities
    - Contradictions and gaps identified
    """
    research = await _store.get(research_id)
    if not research:
        raise HTTPException(status_code=404, detail="Research not found")

    if research["state"] != SpecializedResearchState.COMPLETE.value:
        raise HTTPException(
            status_code=400,
            detail=f"Research not complete. Current state: {research['state']}",
        )

    report = research.get("report")
    if not report:
        raise HTTPException(status_code=500, detail="Report not available")

    return report.model_dump()


@router.get("/{research_id}/knowledge-graph")
async def get_knowledge_graph(research_id: str) -> dict:
    """
    Get the knowledge graph from the research.

    Returns nodes (entities) and edges (relationships)
    in a format suitable for visualization.
    """
    research = await _store.get(research_id)
    if not research:
        raise HTTPException(status_code=404, detail="Research not found")

    if research["state"] != SpecializedResearchState.COMPLETE.value:
        raise HTTPException(
            status_code=400,
            detail=f"Research not complete. Current state: {research['state']}",
        )

    kg = research.get("knowledge_graph")
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")

    return kg.to_dict()


@router.get("/{research_id}/knowledge-graph/mermaid")
async def get_knowledge_graph_mermaid(research_id: str) -> dict:
    """
    Get the knowledge graph as Mermaid diagram syntax.

    Useful for rendering the graph in markdown.
    """
    research = await _store.get(research_id)
    if not research:
        raise HTTPException(status_code=404, detail="Research not found")

    if research["state"] != SpecializedResearchState.COMPLETE.value:
        raise HTTPException(
            status_code=400,
            detail=f"Research not complete. Current state: {research['state']}",
        )

    kg = research.get("knowledge_graph")
    if not kg:
        raise HTTPException(status_code=500, detail="Knowledge graph not available")

    return {"mermaid": kg.to_mermaid()}


@router.delete("/{research_id}")
async def cancel_research(research_id: str) -> dict:
    """Cancel or delete a research task."""
    await _run_registry_maintenance(context="cancel_pre")

    research = await _store.get(research_id)
    if not research:
        raise HTTPException(status_code=404, detail="Research not found")

    # If still running, mark as cancelled
    if research["state"] not in [
        SpecializedResearchState.COMPLETE.value,
        SpecializedResearchState.ERROR.value,
    ]:
        research["state"] = SpecializedResearchState.ERROR.value
        research["error"] = "Cancelled by user"
        research["completed_at"] = datetime.utcnow()

        # Signal end of stream
        event_queue = research.get("event_queue")
        if event_queue:
            await safe_queue_put(event_queue, {
                "type": "error",
                "data": {
                    "code": "cancelled",
                    "message": "Cancelled by user",
                    "recoverable": False,
                },
            }, "cancel")
            try:
                event_queue.put_nowait(None)
            except asyncio.QueueFull:
                pass

    # Remove from store
    await _store.delete(research_id)
    await _run_registry_maintenance(context="cancel_post")

    return {"status": "deleted", "research_id": research_id}


@router.get("/history", response_model=list[ResearchHistoryItem])
async def get_research_history(
    user_id: str = Query(..., description="User ID to filter by"),
    limit: int = Query(default=10, le=50, description="Max items to return"),
    offset: int = Query(default=0, ge=0, description="Offset for pagination"),
) -> list[ResearchHistoryItem]:
    """Get research history for a user."""
    await _run_registry_maintenance(context="history")

    # Filter by user_id
    all_entries = await _store.items()
    user_research = [r for _, r in all_entries if r.get("user_id") == user_id]

    # Sort by started_at descending
    user_research.sort(key=lambda r: r["started_at"], reverse=True)

    # Paginate
    paginated = user_research[offset : offset + limit]

    return [
        ResearchHistoryItem(
            research_id=r["id"],
            query=r["query"],
            state=r["state"],
            sources_count=r["sources_found"],
            facts_count=r["facts_extracted"],
            started_at=r["started_at"],
            completed_at=r.get("completed_at"),
            execution_time_seconds=(
                r["report"].execution_time_seconds if r.get("report") else None
            ),
        )
        for r in paginated
    ]


# =============================================================================
# HEALTH CHECK
# =============================================================================


@router.get("/health")
async def health_check() -> dict:
    """Health check for the specialized research service."""
    return {
        "status": "healthy",
        "service": "specialized-research",
        "active_research_count": await _store.size(),
        "timestamp": datetime.utcnow().isoformat(),
    }
