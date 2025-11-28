"""
Deep Research API Router

Endpoints for initiating and managing deep research sessions.
"""

import logging
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.research import ResearchRequest
from app.services.deep_research.orchestrator import DeepResearchOrchestrator, create_orchestrator
from app.services.llm_service import get_llm_service
from app.services.firecrawl_service import FirecrawlService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/research", tags=["research"])


def get_orchestrator() -> DeepResearchOrchestrator:
    """Get research orchestrator with required services."""
    llm = get_llm_service()
    search = FirecrawlService()
    return create_orchestrator(llm, search)


@router.post("/start")
async def start_research(request: ResearchRequest):
    """
    Start a deep research session.

    Returns an SSE stream with real-time progress updates.

    Event Types:
    - phase_change: Phase transitions (analyzing, discovering, researching, etc.)
    - perspective_discovered: Each research perspective identified
    - subagent_started: Subagent begins researching a perspective
    - subagent_update: Progress update from a subagent
    - subagent_complete: Subagent finished researching
    - source_found: New source discovered
    - fact_extracted: New finding extracted from sources
    - gap_identified: Gaps in research coverage identified
    - report_section: Report section generated
    - citation_added: Citation verified
    - error: Error occurred
    - complete: Research finished with full report
    """
    logger.info(f"[API] Starting research for user {request.user_id}: {request.query[:50]}...")

    orchestrator = get_orchestrator()

    return StreamingResponse(
        orchestrator.research(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@router.get("/status/{research_id}")
async def get_research_status(research_id: str):
    """
    Get status of an ongoing research session.

    Note: This endpoint requires research state storage to be implemented.
    Currently returns 501 Not Implemented.
    """
    # TODO: Implement research state storage
    raise HTTPException(status_code=501, detail="Research state storage not implemented yet")


@router.get("/history")
async def get_research_history(
    user_id: str,
    limit: int = 10,
    offset: int = 0
):
    """
    Get user's research history.

    Note: This endpoint requires research history storage to be implemented.
    Currently returns 501 Not Implemented.
    """
    # TODO: Implement research history storage
    raise HTTPException(status_code=501, detail="Research history storage not implemented yet")
