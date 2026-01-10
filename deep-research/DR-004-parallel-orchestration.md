# DR-004: Parallel Orchestration & SSE Events

## Overview

Implement the main orchestrator that coordinates the entire deep research pipeline. This is the conductor that manages perspective discovery, spawns parallel subagents, aggregates results, and streams real-time updates to the UI.

## Estimated Time: 1.5 hours

## Dependencies
- DR-001: Research State Machine & Models
- DR-002: Perspective Discovery Service
- DR-003: Research Subagent Implementation

## Key Insight from Anthropic

> "On a set of difficult internal queries, we found a multi-agent system with Claude Opus 4 
> as the lead agent and Claude Sonnet 4 subagents outperformed single-agent Claude Opus 4 
> by 90.2% on our internal research evaluation."

> "Running more agents in parallel, and having each agent use more tools in parallel, 
> reduced research time by up to 90% for complex queries."

## Files to Create

### 1. `app/services/deep_research/orchestrator.py`

```python
"""
Deep Research Orchestrator

Coordinates the entire research pipeline:
1. Query analysis and clarification
2. Perspective discovery
3. Parallel subagent execution
4. Result aggregation
5. Report synthesis

Streams real-time progress via SSE events.
"""

import asyncio
import logging
from typing import Optional, AsyncGenerator, List, Dict, Any, Callable
from datetime import datetime

from app.models.research import (
    ResearchState, ResearchPhase, ResearchPlan,
    Perspective, SubagentTask, Source, Finding,
    KnowledgeGraph, ResearchEvent, ResearchEventType,
    ResearchRequest, ResearchOptions
)
from app.services.deep_research.perspective import PerspectiveDiscoveryService
from app.services.deep_research.subagent import ResearchSubagent, SubagentResult
from app.services.deep_research.synthesis import SynthesisService
from app.services.deep_research.citation import CitationAgent
from app.services.llm_service import LLMService
from app.services.search_service import SearchService
from app.services.memory.manager import MemoryManager

logger = logging.getLogger(__name__)


class DeepResearchOrchestrator:
    """
    Main orchestrator for deep research.
    
    Manages the full research pipeline with parallel execution
    and real-time progress streaming.
    """
    
    def __init__(
        self,
        llm_service: LLMService,
        search_service: SearchService,
        memory_manager: Optional[MemoryManager] = None,
        synthesis_service: Optional[SynthesisService] = None,
        citation_agent: Optional[CitationAgent] = None
    ):
        self.llm = llm_service
        self.search = search_service
        self.memory = memory_manager
        self.synthesis = synthesis_service or SynthesisService(llm_service)
        self.citations = citation_agent or CitationAgent(llm_service)
        
        # Subservices
        self.perspective_discovery = PerspectiveDiscoveryService(
            llm_service=llm_service,
            search_service=search_service
        )
    
    async def research(
        self,
        request: ResearchRequest
    ) -> AsyncGenerator[str, None]:
        """
        Execute deep research and stream SSE events.
        
        Args:
            request: Research request with query and options
        
        Yields:
            SSE-formatted event strings
        """
        # Initialize research state
        state = ResearchState(
            user_id=request.user_id,
            conversation_id=request.conversation_id,
            original_query=request.query,
            options=request.options.model_dump()
        )
        
        logger.info(f"[RESEARCH] Starting deep research: {request.query[:50]}...")
        
        # Event emitter helper
        async def emit(event: ResearchEvent):
            event.research_id = state.id
            yield event.to_sse()
        
        try:
            # ================================================================
            # PHASE 1: QUERY ANALYSIS (5-10 seconds)
            # ================================================================
            
            state.set_phase(ResearchPhase.ANALYZING, "Analyzing your query...", 5)
            async for sse in emit(ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=5,
                data={"message": "Analyzing your query..."}
            )):
                yield sse
            
            # Optional: Clarify query if ambiguous
            clarified = await self._maybe_clarify_query(state, request.query)
            state.clarified_query = clarified or request.query
            
            # Inject memory context if available
            if self.memory and request.options.include_memory:
                memory_context = await self._get_memory_context(request.user_id, state.clarified_query)
                if memory_context:
                    state.options["memory_context"] = memory_context
            
            # ================================================================
            # PHASE 2: PERSPECTIVE DISCOVERY (5-10 seconds)
            # ================================================================
            
            state.set_phase(ResearchPhase.DISCOVERING, "Discovering research perspectives...", 10)
            async for sse in emit(ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=10,
                data={"message": "Discovering research perspectives..."}
            )):
                yield sse
            
            # Create event emitter that yields SSE strings
            perspective_events = []
            async def perspective_emitter(event: ResearchEvent):
                event.research_id = state.id
                perspective_events.append(event)
            
            perspectives = await self.perspective_discovery.discover_perspectives(
                query=state.clarified_query,
                custom_perspectives=request.options.custom_perspectives,
                emit_event=perspective_emitter
            )
            
            # Yield accumulated perspective events
            for event in perspective_events:
                yield event.to_sse()
            
            # Create research plan
            state.plan = ResearchPlan(
                original_query=request.query,
                clarified_query=state.clarified_query,
                perspectives=perspectives,
                outline=await self._generate_outline(state.clarified_query, perspectives)
            )
            
            # ================================================================
            # PHASE 3: RESEARCH PLANNING (2-5 seconds)
            # ================================================================
            
            state.set_phase(ResearchPhase.PLANNING, "Creating research plan...", 20)
            async for sse in emit(ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=20,
                data={
                    "message": "Creating research plan...",
                    "perspectives_count": len(perspectives),
                    "outline": state.plan.outline
                }
            )):
                yield sse
            
            # Create subagent tasks
            for perspective in perspectives:
                task = SubagentTask(
                    perspective=perspective,
                    max_iterations=request.options.max_iterations_per_subagent
                )
                state.subagent_tasks.append(task)
            
            # ================================================================
            # PHASE 4: PARALLEL RESEARCH EXECUTION (30-120 seconds)
            # ================================================================
            
            state.set_phase(ResearchPhase.RESEARCHING, "Researching from multiple perspectives...", 25)
            async for sse in emit(ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=25,
                data={
                    "message": "Researching from multiple perspectives...",
                    "subagents_count": len(state.subagent_tasks)
                }
            )):
                yield sse
            
            # Execute subagents in parallel and stream their events
            async for sse in self._execute_subagents_parallel(state):
                yield sse
            
            # ================================================================
            # PHASE 5: SYNTHESIS (15-30 seconds)
            # ================================================================
            
            state.set_phase(ResearchPhase.SYNTHESIZING, "Synthesizing findings...", 75)
            async for sse in emit(ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=75,
                data={
                    "message": "Synthesizing findings...",
                    "sources_count": state.sources_count,
                    "findings_count": state.findings_count
                }
            )):
                yield sse
            
            # Identify gaps and optionally do additional research
            gaps = await self._identify_gaps(state)
            if gaps:
                async for sse in emit(ResearchEvent(
                    event_type=ResearchEventType.GAP_IDENTIFIED,
                    research_id=state.id,
                    phase=state.phase,
                    progress_percent=78,
                    data={"gaps": gaps}
                )):
                    yield sse
            
            # ================================================================
            # PHASE 6: REPORT WRITING (10-20 seconds)
            # ================================================================
            
            state.set_phase(ResearchPhase.WRITING, "Writing research report...", 80)
            async for sse in emit(ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=80,
                data={"message": "Writing research report..."}
            )):
                yield sse
            
            # Generate report sections
            async for section_event in self.synthesis.generate_report(state):
                yield section_event.to_sse()
            
            # ================================================================
            # PHASE 7: CITATION VERIFICATION (5-10 seconds)
            # ================================================================
            
            state.set_phase(ResearchPhase.CITING, "Verifying citations...", 90)
            async for sse in emit(ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=90,
                data={"message": "Verifying citations..."}
            )):
                yield sse
            
            # Verify citations
            citations = await self.citations.verify_citations(state)
            for citation in citations:
                state.citations[citation.id] = citation
                async for sse in emit(ResearchEvent(
                    event_type=ResearchEventType.CITATION_ADDED,
                    research_id=state.id,
                    phase=state.phase,
                    progress_percent=92,
                    data={
                        "citation": {
                            "id": citation.id,
                            "claim": citation.claim[:100],
                            "source_title": citation.source_title,
                            "verified": citation.verified
                        }
                    }
                )):
                    yield sse
            
            # ================================================================
            # COMPLETE
            # ================================================================
            
            state.complete(state.final_report or "Report generation failed")
            
            async for sse in emit(ResearchEvent(
                event_type=ResearchEventType.COMPLETE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=100,
                data={
                    "message": "Research complete",
                    "duration_seconds": state.duration_seconds,
                    "sources_count": state.sources_count,
                    "findings_count": state.findings_count,
                    "perspectives_explored": len(state.subagent_tasks),
                    "citations_count": len(state.citations),
                    "report": state.final_report
                }
            )):
                yield sse
            
            logger.info(f"[RESEARCH] Complete in {state.duration_seconds:.1f}s with {state.sources_count} sources")
            
        except Exception as e:
            logger.error(f"[RESEARCH] Failed: {e}")
            state.fail(str(e))
            
            async for sse in emit(ResearchEvent(
                event_type=ResearchEventType.ERROR,
                research_id=state.id,
                phase=state.phase,
                progress_percent=state.progress_percent,
                data={"error": str(e)}
            )):
                yield sse
    
    async def _maybe_clarify_query(
        self,
        state: ResearchState,
        query: str
    ) -> Optional[str]:
        """
        Check if query needs clarification and expand if needed.
        Returns clarified query or None if no clarification needed.
        """
        prompt = f"""Analyze this research query for clarity and completeness.

Query: "{query}"

If the query is clear and specific, respond with: CLEAR

If the query is ambiguous or could benefit from expansion, respond with:
CLARIFY: [expanded version of the query with assumed context]

Examples:
- "AI agents" → CLARIFY: "What are the latest developments in AI agents for enterprise applications, including architectures, leading companies, and implementation challenges?"
- "How does CRISPR work?" → CLEAR
- "Best practices" → CLARIFY: "What are the best practices for [specific domain - query too vague to clarify]"

Analyze the query:"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=200
            )
            
            content = response.get("content", "")
            
            if "CLARIFY:" in content:
                clarified = content.split("CLARIFY:")[1].strip()
                logger.info(f"[RESEARCH] Clarified query: {clarified[:50]}...")
                return clarified
            
            return None
            
        except Exception as e:
            logger.warning(f"[RESEARCH] Failed to clarify query: {e}")
            return None
    
    async def _get_memory_context(self, user_id: str, query: str) -> Optional[str]:
        """Get relevant memory context for the research."""
        if not self.memory:
            return None
        
        try:
            # Get relevant semantic memories
            from app.services.memory.semantic import SemanticMemory
            semantic = SemanticMemory(user_id=user_id)
            
            # This would use the actual database connection
            # For now, return None - will be implemented with full integration
            return None
            
        except Exception as e:
            logger.warning(f"[RESEARCH] Failed to get memory context: {e}")
            return None
    
    async def _generate_outline(
        self,
        query: str,
        perspectives: List[Perspective]
    ) -> List[str]:
        """Generate report outline based on perspectives."""
        perspective_names = [p.name for p in perspectives]
        
        prompt = f"""Generate a report outline for this research.

Research Query: "{query}"

Perspectives Being Explored:
{chr(10).join(f"- {name}" for name in perspective_names)}

Generate a logical outline for the research report. Include:
1. Executive Summary
2. Introduction
3-6. Sections based on the perspectives (combine related ones)
7. Analysis & Synthesis
8. Conclusions & Recommendations

Respond with just the section titles, one per line:"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=200
            )
            
            outline = []
            for line in response.get("content", "").strip().split("\n"):
                line = line.strip()
                if line and len(line) > 3:
                    # Remove numbering
                    for i in range(10):
                        if line.startswith(f"{i}. "):
                            line = line[3:]
                        elif line.startswith(f"{i}) "):
                            line = line[3:]
                    outline.append(line)
            
            return outline if outline else [
                "Executive Summary",
                "Introduction",
                "Key Findings",
                "Analysis",
                "Conclusions"
            ]
            
        except Exception as e:
            logger.warning(f"[RESEARCH] Failed to generate outline: {e}")
            return ["Executive Summary", "Key Findings", "Analysis", "Conclusions"]
    
    async def _execute_subagents_parallel(
        self,
        state: ResearchState
    ) -> AsyncGenerator[str, None]:
        """
        Execute all subagents in parallel and stream their events.
        
        This is where the magic happens - we run 3-5 research agents
        simultaneously, each exploring a different perspective.
        """
        # Create subagent instances
        subagents = []
        for task in state.subagent_tasks:
            subagent = ResearchSubagent(
                task=task,
                llm_service=self.llm,
                search_service=self.search,
                max_iterations=task.max_iterations,
                max_sources=state.options.get("max_sources_per_perspective", 15)
            )
            subagents.append(subagent)
        
        # Queue for collecting events from all subagents
        event_queue = asyncio.Queue()
        
        async def run_subagent(subagent: ResearchSubagent) -> SubagentResult:
            """Run a single subagent and put its events in the queue."""
            async def emit_to_queue(event: ResearchEvent):
                event.research_id = state.id
                await event_queue.put(event)
            
            return await subagent.research(
                emit_event=emit_to_queue,
                research_id=state.id
            )
        
        # Start all subagents as concurrent tasks
        tasks = [asyncio.create_task(run_subagent(sa)) for sa in subagents]
        
        # Also create a task that waits for all subagents to complete
        all_done = asyncio.create_task(asyncio.gather(*tasks, return_exceptions=True))
        
        # Stream events as they come in
        completed = 0
        total = len(subagents)
        
        while not all_done.done() or not event_queue.empty():
            try:
                # Wait for event with timeout
                event = await asyncio.wait_for(event_queue.get(), timeout=0.1)
                
                # Update progress based on subagent completion
                if event.event_type == ResearchEventType.SUBAGENT_COMPLETE:
                    completed += 1
                    progress = 25 + int((completed / total) * 50)  # 25-75%
                    event.progress_percent = progress
                
                yield event.to_sse()
                
            except asyncio.TimeoutError:
                # No event ready, check if we should continue
                continue
            except Exception as e:
                logger.warning(f"[RESEARCH] Event processing error: {e}")
                continue
        
        # Process results
        results = all_done.result()
        
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"[RESEARCH] Subagent failed: {result}")
                state.add_error(str(result))
                continue
            
            if isinstance(result, SubagentResult):
                # Aggregate sources
                for source in result.sources:
                    state.add_source(source)
                
                # Aggregate findings
                for finding in result.findings:
                    state.add_finding(finding)
                
                # Build knowledge graph
                for entity in result.entities:
                    state.knowledge_graph.add_node(entity)
        
        logger.info(f"[RESEARCH] Parallel research complete: {state.sources_count} sources, {state.findings_count} findings")
    
    async def _identify_gaps(self, state: ResearchState) -> List[str]:
        """Identify gaps in the research based on the original plan."""
        if not state.plan:
            return []
        
        # Check which key questions from each perspective were answered
        gaps = []
        
        for task in state.subagent_tasks:
            if task.coverage_score < 0.6:
                gaps.append(f"Limited coverage of {task.perspective.name} perspective")
        
        # Check if outline sections have supporting findings
        if state.findings_count < 5:
            gaps.append("Limited overall findings - may need additional research")
        
        return gaps


# ============================================================================
# FACTORY FUNCTION
# ============================================================================

def create_orchestrator(
    llm_service: LLMService,
    search_service: SearchService,
    memory_manager: Optional[MemoryManager] = None
) -> DeepResearchOrchestrator:
    """Factory function to create a configured orchestrator."""
    return DeepResearchOrchestrator(
        llm_service=llm_service,
        search_service=search_service,
        memory_manager=memory_manager
    )
```

### 2. `app/routers/research.py`

```python
"""
Deep Research API Router

Endpoints for initiating and managing deep research sessions.
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.models.research import ResearchRequest, ResearchSummary
from app.services.deep_research.orchestrator import DeepResearchOrchestrator, create_orchestrator
from app.services.llm_service import LLMService
from app.services.search_service import SearchService
from app.dependencies import get_llm_service, get_search_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/research", tags=["research"])


def get_orchestrator(
    llm: LLMService = Depends(get_llm_service),
    search: SearchService = Depends(get_search_service)
) -> DeepResearchOrchestrator:
    """Dependency to get research orchestrator."""
    return create_orchestrator(llm, search)


@router.post("/start")
async def start_research(
    request: ResearchRequest,
    orchestrator: DeepResearchOrchestrator = Depends(get_orchestrator)
):
    """
    Start a deep research session.
    
    Returns an SSE stream with real-time progress updates.
    """
    logger.info(f"[API] Starting research for user {request.user_id}: {request.query[:50]}...")
    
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
    """Get status of an ongoing research session."""
    # TODO: Implement research state storage
    raise HTTPException(status_code=501, detail="Not implemented yet")


@router.get("/history")
async def get_research_history(
    user_id: str,
    limit: int = 10,
    offset: int = 0
):
    """Get user's research history."""
    # TODO: Implement research history storage
    raise HTTPException(status_code=501, detail="Not implemented yet")
```

## SSE Event Format

All events follow this structure:

```
event: {event_type}
data: {"research_id": "...", "phase": "...", "progress_percent": N, "data": {...}}

```

### Event Types

| Event Type | When Emitted | Data Contents |
|------------|--------------|---------------|
| `phase_change` | Phase transitions | `{message, phase, progress}` |
| `perspective_discovered` | Each perspective found | `{perspective, index, total}` |
| `subagent_started` | Subagent begins work | `{subagent_id, perspective, questions_count}` |
| `subagent_update` | Subagent iteration | `{subagent_id, iteration, sources_count, findings_count, coverage}` |
| `subagent_complete` | Subagent finishes | `{subagent_id, sources_count, findings_count, coverage, iterations}` |
| `source_found` | New source discovered | `{subagent_id, source: {id, title, domain, relevance}}` |
| `fact_extracted` | New finding extracted | `{subagent_id, finding: {id, content, confidence, source_count}}` |
| `gap_identified` | Gaps in research | `{gaps: [...]}` |
| `synthesis_update` | Report generation | `{section, progress}` |
| `report_section` | Section complete | `{section: {id, title, content}}` |
| `citation_added` | Citation verified | `{citation: {id, claim, source_title, verified}}` |
| `error` | Error occurred | `{error: "message"}` |
| `complete` | Research done | `{duration, sources_count, findings_count, report}` |

## Progress Percentage Mapping

| Phase | Progress Range |
|-------|----------------|
| Analyzing | 0-10% |
| Discovering | 10-20% |
| Planning | 20-25% |
| Researching | 25-75% (distributed across subagents) |
| Synthesizing | 75-80% |
| Writing | 80-90% |
| Citing | 90-100% |

## Testing

```python
"""Tests for research orchestrator"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.deep_research.orchestrator import DeepResearchOrchestrator
from app.models.research import ResearchRequest, ResearchOptions


@pytest.fixture
def mock_services():
    llm = MagicMock()
    llm.get_completion = AsyncMock(return_value={"content": "Test response"})
    
    search = MagicMock()
    search.search_web = AsyncMock(return_value=[
        {"title": "Test", "url": "https://test.com", "snippet": "Test snippet"}
    ])
    
    return llm, search


class TestDeepResearchOrchestrator:
    """Tests for orchestrator"""
    
    @pytest.mark.asyncio
    async def test_research_streams_events(self, mock_services):
        """Test that research streams SSE events"""
        llm, search = mock_services
        
        # Mock perspective discovery
        with patch('app.services.deep_research.orchestrator.PerspectiveDiscoveryService') as mock_pd:
            mock_pd_instance = MagicMock()
            mock_pd_instance.discover_perspectives = AsyncMock(return_value=[])
            mock_pd.return_value = mock_pd_instance
            
            orchestrator = DeepResearchOrchestrator(
                llm_service=llm,
                search_service=search
            )
            
            request = ResearchRequest(
                query="What are AI agents?",
                user_id="test-user",
                options=ResearchOptions(max_perspectives=2)
            )
            
            events = []
            async for event in orchestrator.research(request):
                events.append(event)
                if len(events) > 5:  # Limit for test
                    break
            
            assert len(events) > 0
            assert "event:" in events[0]
            assert "data:" in events[0]
    
    @pytest.mark.asyncio
    async def test_query_clarification(self, mock_services):
        """Test query clarification logic"""
        llm, search = mock_services
        llm.get_completion = AsyncMock(return_value={
            "content": "CLARIFY: What are the latest developments in AI agents for enterprise?"
        })
        
        orchestrator = DeepResearchOrchestrator(
            llm_service=llm,
            search_service=search
        )
        
        from app.models.research import ResearchState
        state = ResearchState(user_id="test", original_query="AI agents")
        
        clarified = await orchestrator._maybe_clarify_query(state, "AI agents")
        
        assert clarified is not None
        assert "enterprise" in clarified.lower()
```

## Acceptance Criteria

- [ ] DeepResearchOrchestrator coordinates full pipeline
- [ ] SSE events streamed for each phase transition
- [ ] Parallel subagent execution with asyncio
- [ ] Event aggregation from multiple subagents
- [ ] Progress percentage updated appropriately
- [ ] Query clarification when needed
- [ ] Outline generation from perspectives
- [ ] Gap identification after research
- [ ] Error handling with graceful degradation
- [ ] API endpoint returns StreamingResponse
- [ ] All tests pass

## Notes

- The orchestrator is the "conductor" - it doesn't do research itself
- Parallel execution is key to performance
- Event queue pattern allows streaming from multiple concurrent tasks
- Progress mapping ensures smooth UI updates
- Memory integration is optional but enhances personalization
