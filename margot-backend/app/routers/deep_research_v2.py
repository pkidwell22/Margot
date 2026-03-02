"""
Deep Research V2 API Endpoints

Premium tier research with 4 independent researchers, qualifying questions,
cross-pollination, and comprehensive synthesis.
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.utils.sse_helpers import safe_queue_put
from app.services.deep_research_v2.main_orchestrator import (
    get_main_orchestrator,
    start_deep_research,
    continue_deep_research,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/deep-research-v2", tags=["deep-research-v2"])


# =============================================================================
# REQUEST/RESPONSE MODELS
# =============================================================================


class StartResearchRequest(BaseModel):
    """Request to start deep research."""

    query: str = Field(..., min_length=5, description="Research query")
    user_id: str = Field(..., description="User ID")
    skip_clarification: bool = Field(
        default=False, description="Skip qualifying questions"
    )


class ContinueResearchRequest(BaseModel):
    """Request to continue research after answering questions."""

    research_id: str = Field(..., description="Research session ID")
    user_response: str = Field(
        ..., description="User's response to clarifying questions"
    )


# =============================================================================
# API ENDPOINTS
# =============================================================================


@router.post("/start")
async def start_research(request: StartResearchRequest):
    """
    Start a new Deep Research V2 session.

    Returns either:
    - status="qualifying" with clarification questions
    - status="started" with research angles and research_id
    """
    logger.info(
        f"[DEEP_RESEARCH_V2] Starting research for user {request.user_id}: {request.query[:50]}..."
    )

    try:
        result = await start_deep_research(
            query=request.query,
            user_id=request.user_id,
            skip_clarification=request.skip_clarification,
        )

        return {
            "research_id": result.research_id,
            "status": result.status,
            "needs_clarification": result.needs_clarification,
            "questions": result.questions,
            "message": result.message,
            "angles": [
                {
                    "angle_id": a.angle_id,
                    "title": a.title,
                    "description": a.description,
                    "key_questions": a.key_questions,
                    "assigned_agent": a.assigned_agent,
                }
                for a in result.angles
            ]
            if result.angles
            else [],
            "reasoning": result.reasoning,
        }

    except Exception as e:
        logger.error(f"[DEEP_RESEARCH_V2] Error starting research: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/continue")
async def continue_research(request: ContinueResearchRequest):
    """
    Continue research after answering clarifying questions.
    """
    logger.info(f"[DEEP_RESEARCH_V2] Continuing research {request.research_id}")

    try:
        result = await continue_deep_research(
            research_id=request.research_id,
            user_response=request.user_response,
        )

        if result.status == "error":
            raise HTTPException(status_code=400, detail=result.error)

        return {
            "research_id": request.research_id,
            "status": result.status,
            "needs_clarification": result.needs_clarification,
            "questions": result.questions,
            "message": result.message,
            "angles": [
                {
                    "angle_id": a.angle_id,
                    "title": a.title,
                    "description": a.description,
                    "key_questions": a.key_questions,
                    "assigned_agent": a.assigned_agent,
                }
                for a in result.angles
            ]
            if result.angles
            else [],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[DEEP_RESEARCH_V2] Error continuing research: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stream/{research_id}")
async def stream_research(research_id: str):
    """
    SSE stream for real-time research progress updates.

    Event types:
    - deep_v2_qualifying: Query is being analyzed
    - deep_v2_angles_generated: Research angles created
    - deep_v2_round1_started: Round 1 beginning
    - deep_v2_agent_started: Individual agent started
    - deep_v2_agent_search: Agent performed a search
    - deep_v2_agent_source: Agent found a source
    - deep_v2_agent_finding: Agent extracted a finding
    - deep_v2_agent_complete: Agent finished Round 1
    - deep_v2_round1_complete: All agents finished Round 1
    - deep_v2_round2_started: Cross-pollination starting
    - deep_v2_round2_complete: Cross-pollination complete
    - deep_v2_synthesizing: Final synthesis in progress
    - deep_v2_complete: Research complete
    - deep_v2_error: Error occurred
    """
    orchestrator = get_main_orchestrator()
    state = await orchestrator.get_state(research_id)

    if not state:
        raise HTTPException(status_code=404, detail="Research session not found")

    async def event_generator():
        """Generate SSE events from the orchestrator's event queue."""
        # Send initial state
        snapshot = await orchestrator.get_state_snapshot(research_id)
        if snapshot:
            yield f"data: {json.dumps({'type': 'deep_v2_state', **snapshot.model_dump()})}\n\n"

        # Drain any buffered events that occurred before SSE connected
        buffered_events = await orchestrator.drain_event_buffer(research_id)
        for event in buffered_events:
            yield f"data: {json.dumps(event)}\n\n"
            # Check if research is already complete
            if event.get("type") in ["deep_v2_complete", "deep_v2_error"]:
                return

        # Subscribe to events for this research
        event_queue = asyncio.Queue(maxsize=settings.sse_queue_maxsize)

        async def event_handler(event: dict):
            if event.get("research_id") == research_id:
                await safe_queue_put(event_queue, event, "deep_v2_stream")

        # Register handler
        original_emit = orchestrator.emit_event

        async def wrapped_emit(event: dict):
            await event_handler(event)
            if original_emit:
                await original_emit(event)

        orchestrator.emit_event = wrapped_emit

        try:
            while True:
                try:
                    # Wait for events with timeout
                    event = await asyncio.wait_for(event_queue.get(), timeout=30.0)
                    yield f"data: {json.dumps(event)}\n\n"

                    # Check if research is complete
                    if event.get("type") in ["deep_v2_complete", "deep_v2_error"]:
                        break

                except asyncio.TimeoutError:
                    # Send keepalive
                    yield f"data: {json.dumps({'type': 'keepalive'})}\n\n"

        finally:
            # Restore original emit
            orchestrator.emit_event = original_emit

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/status/{research_id}")
async def get_status(research_id: str):
    """Get current status of a research session."""
    orchestrator = get_main_orchestrator()
    snapshot = await orchestrator.get_state_snapshot(research_id)

    if not snapshot:
        raise HTTPException(status_code=404, detail="Research session not found")

    return snapshot.model_dump()


@router.get("/report/{research_id}")
async def get_report(research_id: str):
    """Get the final research report."""
    orchestrator = get_main_orchestrator()
    state = await orchestrator.get_state(research_id)

    if not state:
        raise HTTPException(status_code=404, detail="Research session not found")

    # Build report response - flatten ResearchReport fields for frontend
    agents = {}
    for agent_id, progress in state.agents.items():
        # Start with progress data
        agent_data = {
            "agent_id": progress.agent_id,
            "model": progress.model,
            "angle_title": progress.angle.title if progress.angle else "",
            "angle_description": progress.angle.description if progress.angle else "",
            "status": progress.status.value,
        }

        # Merge ResearchReport fields if available
        if progress.report:
            report = progress.report
            agent_data.update(
                {
                    "agent_model": report.agent_model,
                    "title": report.title,
                    "executive_summary": report.executive_summary,
                    "key_questions": report.key_questions,
                    "findings": [f.model_dump() for f in report.findings],
                    "contradictions": report.contradictions,
                    "information_gaps": report.information_gaps,
                    "novel_insights": report.novel_insights,
                    "sources": [s.model_dump() for s in report.sources],
                    "cross_references": [
                        cr.model_dump() for cr in report.cross_references
                    ],
                    "word_count": report.word_count,
                    "searches_performed": report.searches_performed,
                    "criticism_search_completed": report.criticism_search_completed,
                    "execution_time_seconds": report.execution_time_seconds,
                    "raw_report": report.raw_report,
                    "round_2_additions": report.round_2_additions,
                }
            )
        else:
            # Fallback to progress tracking data
            agent_data.update(
                {
                    "searches_performed": progress.searches_completed,
                    "sources": [],
                    "findings": [],
                    "word_count": progress.report_word_count,
                }
            )

        agents[agent_id] = agent_data

    return {
        "research_id": research_id,
        "query": state.original_query,
        "phase": state.current_phase.value,
        "agents": agents,
        "synthesis": state.synthesis,
        "consensus_points": state.consensus_points,
        "disagreements": state.disagreements,
        "key_insights": state.key_insights,
        "total_sources": len(state.all_sources),
        "total_facts": len(state.all_facts),
        "completed_at": state.completed_at.isoformat() if state.completed_at else None,
    }


@router.get("/health")
async def health_check():
    """Health check for Deep Research V2 service."""
    return {
        "status": "healthy",
        "service": "deep-research-v2",
        "timestamp": datetime.utcnow().isoformat(),
    }
