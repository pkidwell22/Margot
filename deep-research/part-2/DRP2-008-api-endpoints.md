# DRP2-008: API Endpoints & SSE Streaming

## Overview

Implement the REST API endpoints and Server-Sent Events (SSE) streaming for the deep research feature. This enables real-time progress updates to the frontend.

## Estimated Time: 1.5 hours

## Dependencies: DRP2-007

## API Design

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/research/start` | Start a new research task |
| GET | `/api/research/{id}/status` | Get research status |
| GET | `/api/research/{id}/report` | Get final report |
| GET | `/api/research/{id}/stream` | SSE stream for progress |
| DELETE | `/api/research/{id}` | Cancel/delete research |
| GET | `/api/research/history` | List past research |

### SSE Event Types

```typescript
// Progress update during research
interface ProgressEvent {
  type: "progress";
  data: {
    state: "initializing" | "exploring" | "analyzing" | "synthesizing" | "specializing" | "merging" | "generating_report";
    progress_percent: number;
    current_agent?: string;
    message: string;
    sources_found: number;
    facts_extracted: number;
  };
}

// Source discovered
interface SourceEvent {
  type: "source";
  data: {
    url: string;
    title: string;
    domain: string;
    credibility: "high" | "medium" | "low";
    agent: string;
  };
}

// Fact extracted
interface FactEvent {
  type: "fact";
  data: {
    claim: string;
    confidence: number;
    source_url: string;
    agent: string;
  };
}

// Agent completed
interface AgentCompleteEvent {
  type: "agent_complete";
  data: {
    agent: string;
    success: boolean;
    sources_count: number;
    facts_count: number;
    execution_time: number;
  };
}

// Report section generated
interface ReportSectionEvent {
  type: "report_section";
  data: {
    section_index: number;
    title: string;
    preview: string;
  };
}

// Research complete
interface CompleteEvent {
  type: "complete";
  data: {
    research_id: string;
    sources_count: number;
    facts_count: number;
    total_time: number;
    report_ready: boolean;
  };
}

// Error occurred
interface ErrorEvent {
  type: "error";
  data: {
    code: string;
    message: string;
    recoverable: boolean;
  };
}
```

## Implementation

### File: `app/routers/research.py`

```python
"""Deep Research API Endpoints"""
import asyncio
import json
import logging
from datetime import datetime
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.services.deep_research.orchestrator import ResearchOrchestrator
from app.services.deep_research.synthesis import ResearchSynthesizer
from app.models.research import (
    ResearchRequest, ResearchReport, ResearchState, ResearchProgress
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/research", tags=["research"])

# In-memory storage for active research (in production, use Redis)
active_research: dict[str, dict] = {}


class StartResearchRequest(BaseModel):
    """Request to start research"""
    query: str = Field(..., min_length=5, max_length=1000)
    user_id: str
    connection_id: Optional[str] = None
    options: Optional[dict] = Field(default_factory=dict)


class ResearchStatusResponse(BaseModel):
    """Response with research status"""
    research_id: str
    query: str
    state: ResearchState
    progress_percent: int
    sources_found: int
    facts_extracted: int
    started_at: datetime
    completed_at: Optional[datetime] = None
    error: Optional[str] = None


class ResearchHistoryItem(BaseModel):
    """Item in research history"""
    research_id: str
    query: str
    state: ResearchState
    sources_count: int
    facts_count: int
    started_at: datetime
    completed_at: Optional[datetime] = None


@router.post("/start")
async def start_research(
    request: StartResearchRequest,
    background_tasks: BackgroundTasks,
) -> dict:
    """
    Start a new deep research task.
    
    Returns immediately with research_id. Use /stream endpoint to follow progress.
    """
    research_id = str(uuid4())
    
    logger.info(f"[RESEARCH API] Starting research {research_id}: {request.query[:50]}...")
    
    # Initialize research state
    active_research[research_id] = {
        "id": research_id,
        "query": request.query,
        "user_id": request.user_id,
        "connection_id": request.connection_id,
        "state": ResearchState.INITIALIZING,
        "progress_percent": 0,
        "sources_found": 0,
        "facts_extracted": 0,
        "started_at": datetime.utcnow(),
        "completed_at": None,
        "report": None,
        "error": None,
        "event_queue": asyncio.Queue(),
    }
    
    # Start research in background
    background_tasks.add_task(
        run_research_background,
        research_id=research_id,
        query=request.query,
        user_id=request.user_id,
        connection_id=request.connection_id,
    )
    
    return {
        "research_id": research_id,
        "status": "started",
        "stream_url": f"/api/research/{research_id}/stream",
    }


async def run_research_background(
    research_id: str,
    query: str,
    user_id: str,
    connection_id: Optional[str],
) -> None:
    """
    Background task to run research.
    
    Updates active_research state and pushes events to queue.
    """
    research = active_research.get(research_id)
    if not research:
        return
    
    event_queue: asyncio.Queue = research["event_queue"]
    
    try:
        # Create orchestrator with progress callback
        orchestrator = ResearchOrchestrator(
            user_id=user_id,
            connection_id=connection_id,
        )
        
        async def progress_callback(progress: ResearchProgress):
            research["state"] = progress.state
            research["progress_percent"] = progress.progress_percent
            research["sources_found"] = progress.sources_found
            research["facts_extracted"] = progress.facts_extracted
            
            await event_queue.put({
                "type": "progress",
                "data": progress.model_dump()
            })
        
        orchestrator.add_progress_callback(progress_callback)
        
        # Run parallel research
        orchestration_result = await orchestrator.run_parallel(query)
        
        # Emit orchestration complete
        await event_queue.put({
            "type": "orchestration_complete",
            "data": {
                "success_count": orchestration_result.success_count,
                "sources_count": len(orchestration_result.all_sources),
                "facts_count": len(orchestration_result.all_facts),
            }
        })
        
        # Update progress for synthesis
        research["state"] = ResearchState.GENERATING_REPORT
        research["progress_percent"] = 75
        await event_queue.put({
            "type": "progress",
            "data": {
                "state": "generating_report",
                "progress_percent": 75,
                "message": "Generating final report...",
            }
        })
        
        # Synthesize report
        synthesizer = ResearchSynthesizer()
        synthesis_result = await synthesizer.synthesize(orchestration_result)
        
        # Store report
        research["report"] = synthesis_result.report
        research["state"] = ResearchState.COMPLETE
        research["progress_percent"] = 100
        research["completed_at"] = datetime.utcnow()
        research["sources_found"] = len(synthesis_result.report.sources)
        research["facts_extracted"] = len(synthesis_result.report.facts)
        
        # Emit complete event
        await event_queue.put({
            "type": "complete",
            "data": {
                "research_id": research_id,
                "sources_count": len(synthesis_result.report.sources),
                "facts_count": len(synthesis_result.report.facts),
                "total_time": synthesis_result.report.execution_time_seconds,
                "report_ready": True,
            }
        })
        
        logger.info(f"[RESEARCH API] Research {research_id} completed successfully")
        
    except Exception as e:
        logger.error(f"[RESEARCH API] Research {research_id} failed: {e}")
        
        research["state"] = ResearchState.ERROR
        research["error"] = str(e)
        
        await event_queue.put({
            "type": "error",
            "data": {
                "code": "research_failed",
                "message": str(e),
                "recoverable": False,
            }
        })
    
    finally:
        # Signal end of stream
        await event_queue.put(None)


@router.get("/{research_id}/stream")
async def stream_research(research_id: str):
    """
    SSE stream for research progress.
    
    Subscribe to real-time updates for a research task.
    """
    research = active_research.get(research_id)
    if not research:
        raise HTTPException(status_code=404, detail="Research not found")
    
    async def event_generator():
        event_queue: asyncio.Queue = research["event_queue"]
        
        # Send initial state
        yield f"event: connected\ndata: {json.dumps({'research_id': research_id})}\n\n"
        
        while True:
            try:
                event = await asyncio.wait_for(event_queue.get(), timeout=30)
                
                if event is None:
                    # End of stream
                    yield f"event: end\ndata: {json.dumps({'reason': 'complete'})}\n\n"
                    break
                
                event_type = event.get("type", "message")
                event_data = json.dumps(event.get("data", {}))
                
                yield f"event: {event_type}\ndata: {event_data}\n\n"
                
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
        }
    )


@router.get("/{research_id}/status")
async def get_research_status(research_id: str) -> ResearchStatusResponse:
    """Get current status of a research task."""
    research = active_research.get(research_id)
    if not research:
        raise HTTPException(status_code=404, detail="Research not found")
    
    return ResearchStatusResponse(
        research_id=research_id,
        query=research["query"],
        state=research["state"],
        progress_percent=research["progress_percent"],
        sources_found=research["sources_found"],
        facts_extracted=research["facts_extracted"],
        started_at=research["started_at"],
        completed_at=research.get("completed_at"),
        error=research.get("error"),
    )


@router.get("/{research_id}/report")
async def get_research_report(research_id: str) -> dict:
    """Get the final research report."""
    research = active_research.get(research_id)
    if not research:
        raise HTTPException(status_code=404, detail="Research not found")
    
    if research["state"] != ResearchState.COMPLETE:
        raise HTTPException(
            status_code=400, 
            detail=f"Research not complete. Current state: {research['state']}"
        )
    
    report = research.get("report")
    if not report:
        raise HTTPException(status_code=500, detail="Report not available")
    
    return report.model_dump()


@router.delete("/{research_id}")
async def cancel_research(research_id: str) -> dict:
    """Cancel or delete a research task."""
    if research_id not in active_research:
        raise HTTPException(status_code=404, detail="Research not found")
    
    research = active_research[research_id]
    
    # If still running, mark as cancelled
    if research["state"] not in [ResearchState.COMPLETE, ResearchState.ERROR]:
        research["state"] = ResearchState.ERROR
        research["error"] = "Cancelled by user"
        
        # Signal end of stream
        event_queue = research.get("event_queue")
        if event_queue:
            await event_queue.put({
                "type": "error",
                "data": {"code": "cancelled", "message": "Cancelled by user", "recoverable": False}
            })
            await event_queue.put(None)
    
    # Remove from active research
    del active_research[research_id]
    
    return {"status": "deleted", "research_id": research_id}


@router.get("/history")
async def get_research_history(
    user_id: str,
    limit: int = Query(default=10, le=50),
    offset: int = Query(default=0, ge=0),
) -> list[ResearchHistoryItem]:
    """Get research history for a user."""
    # Filter by user_id
    user_research = [
        r for r in active_research.values()
        if r.get("user_id") == user_id
    ]
    
    # Sort by started_at descending
    user_research.sort(key=lambda r: r["started_at"], reverse=True)
    
    # Paginate
    paginated = user_research[offset:offset + limit]
    
    return [
        ResearchHistoryItem(
            research_id=r["id"],
            query=r["query"],
            state=r["state"],
            sources_count=r["sources_found"],
            facts_count=r["facts_extracted"],
            started_at=r["started_at"],
            completed_at=r.get("completed_at"),
        )
        for r in paginated
    ]
```

### Register Router in `app/main.py`

```python
from app.routers import research

app.include_router(research.router)
```

## SSE Client Example (TypeScript)

```typescript
// hooks/useDeepResearch.ts
import { useState, useCallback, useRef } from 'react';

interface ResearchProgress {
  state: string;
  progress_percent: number;
  current_agent?: string;
  message: string;
  sources_found: number;
  facts_extracted: number;
}

interface ResearchResult {
  research_id: string;
  sources_count: number;
  facts_count: number;
  total_time: number;
  report_ready: boolean;
}

export function useDeepResearch() {
  const [isResearching, setIsResearching] = useState(false);
  const [progress, setProgress] = useState<ResearchProgress | null>(null);
  const [result, setResult] = useState<ResearchResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  
  const eventSourceRef = useRef<EventSource | null>(null);
  
  const startResearch = useCallback(async (query: string, userId: string) => {
    setIsResearching(true);
    setProgress(null);
    setResult(null);
    setError(null);
    
    try {
      // Start research
      const response = await fetch('/api/research/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, user_id: userId }),
      });
      
      if (!response.ok) throw new Error('Failed to start research');
      
      const { research_id, stream_url } = await response.json();
      
      // Connect to SSE stream
      const eventSource = new EventSource(stream_url);
      eventSourceRef.current = eventSource;
      
      eventSource.addEventListener('progress', (e) => {
        const data = JSON.parse(e.data);
        setProgress(data);
      });
      
      eventSource.addEventListener('source', (e) => {
        // Handle new source discovered
        const data = JSON.parse(e.data);
        console.log('New source:', data);
      });
      
      eventSource.addEventListener('fact', (e) => {
        // Handle new fact extracted
        const data = JSON.parse(e.data);
        console.log('New fact:', data);
      });
      
      eventSource.addEventListener('agent_complete', (e) => {
        const data = JSON.parse(e.data);
        console.log('Agent complete:', data);
      });
      
      eventSource.addEventListener('complete', (e) => {
        const data = JSON.parse(e.data);
        setResult(data);
        setIsResearching(false);
        eventSource.close();
      });
      
      eventSource.addEventListener('error', (e) => {
        const data = JSON.parse(e.data);
        setError(data.message);
        setIsResearching(false);
        eventSource.close();
      });
      
      eventSource.addEventListener('end', () => {
        eventSource.close();
        setIsResearching(false);
      });
      
      eventSource.onerror = () => {
        setError('Connection lost');
        setIsResearching(false);
        eventSource.close();
      };
      
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
      setIsResearching(false);
    }
  }, []);
  
  const cancelResearch = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    setIsResearching(false);
  }, []);
  
  return {
    startResearch,
    cancelResearch,
    isResearching,
    progress,
    result,
    error,
  };
}
```

## Acceptance Criteria

- [ ] POST /start endpoint initiates research
- [ ] GET /stream returns SSE stream
- [ ] Progress events emitted during research
- [ ] Source/fact events for real-time updates
- [ ] Complete event with final stats
- [ ] Error handling with proper events
- [ ] GET /status for polling fallback
- [ ] GET /report returns final report
- [ ] DELETE cancels/removes research
- [ ] GET /history lists past research
- [ ] Keepalive events every 30s

## Testing

```python
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_start_research():
    """Test starting research"""
    response = client.post("/api/research/start", json={
        "query": "What are AI agents?",
        "user_id": "test-user"
    })
    
    assert response.status_code == 200
    data = response.json()
    assert "research_id" in data
    assert "stream_url" in data

def test_get_status():
    """Test getting research status"""
    # First start research
    start_response = client.post("/api/research/start", json={
        "query": "Test query",
        "user_id": "test-user"
    })
    research_id = start_response.json()["research_id"]
    
    # Get status
    status_response = client.get(f"/api/research/{research_id}/status")
    assert status_response.status_code == 200
    
    data = status_response.json()
    assert data["research_id"] == research_id
    assert "state" in data

def test_sse_stream():
    """Test SSE streaming (basic connectivity)"""
    # Start research
    start_response = client.post("/api/research/start", json={
        "query": "Test query",
        "user_id": "test-user"
    })
    research_id = start_response.json()["research_id"]
    
    # Test stream endpoint exists
    # (Full SSE testing requires different approach)
    response = client.get(f"/api/research/{research_id}/stream")
    assert response.status_code == 200
```

## Notes

- In-memory storage for MVP (production should use Redis)
- SSE chosen over WebSocket for simplicity
- Keepalive prevents connection timeout
- Background tasks prevent blocking
- Event queue enables async progress updates
- Error events include recovery hints
