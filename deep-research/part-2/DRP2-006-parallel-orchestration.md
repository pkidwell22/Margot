# DRP2-006: Parallel Orchestration

## Overview

Implement the orchestration layer that runs all four specialized subagents in parallel, manages timeouts, handles failures gracefully, and collects results for synthesis.

## Estimated Time: 2 hours

## Dependencies: DRP2-002, DRP2-003, DRP2-004, DRP2-005

## Architecture

```
┌────────────────────────────────────────────────────────────────────┐
│                    RESEARCH ORCHESTRATOR                            │
│                  (Grok 4.1 Fast - FREE)                            │
├────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  User Query                                                         │
│      │                                                              │
│      ▼                                                              │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              PARALLEL EXECUTION (asyncio.gather)             │   │
│  │                                                               │   │
│  │   ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │   │
│  │   │ Explorer │  │ Analyst  │  │Synthesizer│  │Specialist│    │   │
│  │   │ GLM-4.6  │  │ Gemini   │  │ DeepSeek │  │ MiniMax  │    │   │
│  │   │          │  │ 2.5 Lite │  │   V3     │  │   M2     │    │   │
│  │   │ 30s max  │  │ 30s max  │  │ 30s max  │  │ 30s max  │    │   │
│  │   └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘    │   │
│  │        │             │             │             │           │   │
│  │        └─────────────┴──────┬──────┴─────────────┘           │   │
│  │                             │                                 │   │
│  └─────────────────────────────┼─────────────────────────────────┘   │
│                                │                                     │
│                                ▼                                     │
│                    ┌───────────────────────┐                        │
│                    │   Results Collector    │                        │
│                    │   • Merge outputs      │                        │
│                    │   • Handle failures    │                        │
│                    │   • Emit SSE events    │                        │
│                    └───────────────────────┘                        │
│                                │                                     │
│                                ▼                                     │
│                         To Synthesis (DRP2-007)                      │
└────────────────────────────────────────────────────────────────────┘
```

## Key Features

1. **True Parallel Execution**: All 4 agents run simultaneously via asyncio.gather
2. **Individual Timeouts**: Each agent has 45s max, total orchestration capped at 60s
3. **Graceful Failure Handling**: If one agent fails, others continue
4. **Progress Events**: SSE events emitted as agents complete
5. **Result Aggregation**: Merge all SubagentOutput into unified format

## Implementation

### File: `app/services/deep_research/orchestrator.py`

```python
"""Deep Research Orchestrator - Parallel Subagent Execution"""
import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, AsyncGenerator, Optional
from uuid import uuid4

from app.models.research import (
    ResearchState, ResearchProgress, SubagentOutput, AgentType,
    ResearchSource, ResearchFact, ResearchEntity
)
from app.services.deep_research.explorer import ExplorerAgent
from app.services.deep_research.analyst import AnalystAgent
from app.services.deep_research.synthesizer_agent import SynthesizerAgent
from app.services.deep_research.specialist import SpecialistAgent

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """Result from a single agent execution"""
    agent_type: AgentType
    output: Optional[SubagentOutput]
    success: bool
    error: Optional[str] = None
    execution_time: float = 0.0


@dataclass
class OrchestrationResult:
    """Combined results from all agents"""
    research_id: str
    query: str
    agent_results: list[AgentResult]
    all_sources: list[ResearchSource]
    all_facts: list[ResearchFact]
    all_entities: list[ResearchEntity]
    contradictions: list[str]
    gaps: list[str]
    total_time: float
    success_count: int
    
    @property
    def is_successful(self) -> bool:
        """At least 2 agents succeeded"""
        return self.success_count >= 2


class ResearchOrchestrator:
    """
    Orchestrates parallel execution of all four research subagents.
    
    Manages timeouts, handles failures, and aggregates results.
    """
    
    # Configuration
    AGENT_TIMEOUT = 45  # seconds per agent
    TOTAL_TIMEOUT = 60  # total orchestration timeout
    MIN_SUCCESSFUL_AGENTS = 2  # minimum agents needed for valid research
    
    def __init__(
        self,
        user_id: str,
        connection_id: Optional[str] = None,
    ):
        self.user_id = user_id
        self.connection_id = connection_id
        self.research_id = str(uuid4())
        
        # Initialize agents
        self.agents = {
            AgentType.EXPLORER: ExplorerAgent(user_id, connection_id),
            AgentType.ANALYST: AnalystAgent(user_id, connection_id),
            AgentType.SYNTHESIZER: SynthesizerAgent(user_id, connection_id),
            AgentType.SPECIALIST: SpecialistAgent(user_id, connection_id),
        }
        
        # Progress tracking
        self.current_state = ResearchState.INITIALIZING
        self.progress_callbacks: list[callable] = []
    
    def add_progress_callback(self, callback: callable) -> None:
        """Add callback for progress updates"""
        self.progress_callbacks.append(callback)
    
    async def _emit_progress(self, state: ResearchState, message: str, **kwargs) -> None:
        """Emit progress update to all callbacks"""
        self.current_state = state
        progress = ResearchProgress(
            state=state,
            message=message,
            **kwargs
        )
        for callback in self.progress_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(progress)
                else:
                    callback(progress)
            except Exception as e:
                logger.error(f"Progress callback error: {e}")
    
    async def _run_agent_with_timeout(
        self,
        agent_type: AgentType,
        query: str,
    ) -> AgentResult:
        """
        Run a single agent with timeout protection.
        
        Returns AgentResult regardless of success/failure.
        """
        agent = self.agents[agent_type]
        start_time = time.time()
        
        try:
            # Emit start event
            await self._emit_progress(
                state=self._agent_to_state(agent_type),
                message=f"Starting {agent_type.value} agent...",
                current_agent=agent_type,
            )
            
            # Run with timeout
            output = await asyncio.wait_for(
                agent.run(query),
                timeout=self.AGENT_TIMEOUT
            )
            
            execution_time = time.time() - start_time
            
            logger.info(
                f"[ORCHESTRATOR] {agent_type.value} completed: "
                f"{len(output.sources)} sources, {len(output.facts)} facts, "
                f"{execution_time:.1f}s"
            )
            
            return AgentResult(
                agent_type=agent_type,
                output=output,
                success=True,
                execution_time=execution_time,
            )
            
        except asyncio.TimeoutError:
            execution_time = time.time() - start_time
            logger.warning(f"[ORCHESTRATOR] {agent_type.value} timed out after {execution_time:.1f}s")
            
            # Return partial results if available
            partial_output = SubagentOutput(
                agent=agent_type,
                summary=f"{agent_type.value} timed out - partial results",
                sources=agent.sources_found,
                facts=agent.facts_extracted,
                entities=agent.entities_discovered,
                gaps=[f"Agent timed out after {self.AGENT_TIMEOUT}s"],
                contradictions=[],
            )
            
            return AgentResult(
                agent_type=agent_type,
                output=partial_output,
                success=False,
                error="Timeout",
                execution_time=execution_time,
            )
            
        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(f"[ORCHESTRATOR] {agent_type.value} failed: {e}")
            
            return AgentResult(
                agent_type=agent_type,
                output=None,
                success=False,
                error=str(e),
                execution_time=execution_time,
            )
    
    def _agent_to_state(self, agent_type: AgentType) -> ResearchState:
        """Map agent type to research state"""
        mapping = {
            AgentType.EXPLORER: ResearchState.EXPLORING,
            AgentType.ANALYST: ResearchState.ANALYZING,
            AgentType.SYNTHESIZER: ResearchState.SYNTHESIZING,
            AgentType.SPECIALIST: ResearchState.SPECIALIZING,
        }
        return mapping.get(agent_type, ResearchState.INITIALIZING)
    
    async def run_parallel(self, query: str) -> OrchestrationResult:
        """
        Run all agents in parallel and aggregate results.
        
        Args:
            query: The research query
            
        Returns:
            OrchestrationResult with aggregated findings
        """
        start_time = time.time()
        
        logger.info(f"[ORCHESTRATOR] Starting parallel research: {query[:100]}...")
        await self._emit_progress(
            state=ResearchState.INITIALIZING,
            message="Starting parallel research...",
            progress_percent=5,
        )
        
        # Create tasks for all agents
        tasks = [
            self._run_agent_with_timeout(agent_type, query)
            for agent_type in self.agents.keys()
        ]
        
        # Run all agents in parallel with total timeout
        try:
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=self.TOTAL_TIMEOUT
            )
        except asyncio.TimeoutError:
            logger.error("[ORCHESTRATOR] Total orchestration timeout")
            results = []
        
        # Process results
        agent_results: list[AgentResult] = []
        for result in results:
            if isinstance(result, AgentResult):
                agent_results.append(result)
            elif isinstance(result, Exception):
                logger.error(f"[ORCHESTRATOR] Unexpected exception: {result}")
        
        # Aggregate findings
        all_sources: list[ResearchSource] = []
        all_facts: list[ResearchFact] = []
        all_entities: list[ResearchEntity] = []
        all_contradictions: list[str] = []
        all_gaps: list[str] = []
        success_count = 0
        
        for ar in agent_results:
            if ar.output:
                all_sources.extend(ar.output.sources)
                all_facts.extend(ar.output.facts)
                all_entities.extend(ar.output.entities)
                all_contradictions.extend(ar.output.contradictions)
                all_gaps.extend(ar.output.gaps)
                if ar.success:
                    success_count += 1
        
        # Deduplicate sources by URL
        seen_urls = set()
        unique_sources = []
        for source in all_sources:
            if source.url not in seen_urls:
                seen_urls.add(source.url)
                unique_sources.append(source)
        
        # Deduplicate entities by name
        seen_entities = set()
        unique_entities = []
        for entity in all_entities:
            if entity.name.lower() not in seen_entities:
                seen_entities.add(entity.name.lower())
                unique_entities.append(entity)
        
        total_time = time.time() - start_time
        
        logger.info(
            f"[ORCHESTRATOR] Complete: {success_count}/4 agents succeeded, "
            f"{len(unique_sources)} sources, {len(all_facts)} facts, "
            f"{total_time:.1f}s total"
        )
        
        await self._emit_progress(
            state=ResearchState.MERGING,
            message="Merging results from all agents...",
            progress_percent=70,
            sources_found=len(unique_sources),
            facts_extracted=len(all_facts),
        )
        
        return OrchestrationResult(
            research_id=self.research_id,
            query=query,
            agent_results=agent_results,
            all_sources=unique_sources,
            all_facts=all_facts,
            all_entities=unique_entities,
            contradictions=list(set(all_contradictions)),  # Dedupe
            gaps=list(set(all_gaps)),  # Dedupe
            total_time=total_time,
            success_count=success_count,
        )
    
    async def run_streaming(self, query: str) -> AsyncGenerator[dict, None]:
        """
        Run research with streaming progress updates.
        
        Yields progress events suitable for SSE streaming.
        """
        # Queue for progress events
        event_queue: asyncio.Queue = asyncio.Queue()
        
        async def progress_callback(progress: ResearchProgress):
            await event_queue.put({
                "type": "progress",
                "data": progress.model_dump()
            })
        
        self.add_progress_callback(progress_callback)
        
        # Start research in background
        research_task = asyncio.create_task(self.run_parallel(query))
        
        # Yield progress events while research runs
        while not research_task.done():
            try:
                event = await asyncio.wait_for(event_queue.get(), timeout=0.5)
                yield event
            except asyncio.TimeoutError:
                continue
        
        # Get final result
        result = await research_task
        
        # Yield final result
        yield {
            "type": "orchestration_complete",
            "data": {
                "research_id": result.research_id,
                "success_count": result.success_count,
                "sources_count": len(result.all_sources),
                "facts_count": len(result.all_facts),
                "total_time": result.total_time,
                "is_successful": result.is_successful,
            }
        }


async def run_research_parallel(
    query: str,
    user_id: str,
    connection_id: Optional[str] = None,
) -> OrchestrationResult:
    """
    Convenience function to run parallel research.
    
    Returns OrchestrationResult with all agent findings.
    """
    orchestrator = ResearchOrchestrator(
        user_id=user_id,
        connection_id=connection_id,
    )
    return await orchestrator.run_parallel(query)
```

## SSE Event Types

```typescript
// TypeScript types for frontend

interface ProgressEvent {
  type: "progress";
  data: {
    state: "initializing" | "exploring" | "analyzing" | "synthesizing" | "specializing" | "merging";
    message: string;
    progress_percent: number;
    current_agent?: "explorer" | "analyst" | "synthesizer" | "specialist";
    sources_found?: number;
    facts_extracted?: number;
  };
}

interface AgentCompleteEvent {
  type: "agent_complete";
  data: {
    agent: "explorer" | "analyst" | "synthesizer" | "specialist";
    success: boolean;
    sources_count: number;
    facts_count: number;
    execution_time: number;
  };
}

interface OrchestrationCompleteEvent {
  type: "orchestration_complete";
  data: {
    research_id: string;
    success_count: number;
    sources_count: number;
    facts_count: number;
    total_time: number;
    is_successful: boolean;
  };
}
```

## Acceptance Criteria

- [ ] All 4 agents run truly in parallel (asyncio.gather)
- [ ] Individual agent timeout (45s)
- [ ] Total orchestration timeout (60s)
- [ ] Graceful handling of agent failures
- [ ] Partial results preserved on timeout
- [ ] Source deduplication by URL
- [ ] Entity deduplication by name
- [ ] Progress callbacks for SSE streaming
- [ ] Minimum 2 successful agents for valid research
- [ ] Comprehensive logging with [ORCHESTRATOR] prefix

## Testing

```python
import pytest
import asyncio
from app.services.deep_research.orchestrator import (
    ResearchOrchestrator, run_research_parallel
)

@pytest.mark.asyncio
async def test_parallel_execution():
    """Test that all agents run in parallel"""
    result = await run_research_parallel(
        query="What are AI agents?",
        user_id="test-user"
    )
    
    # Should have results from all agents
    assert len(result.agent_results) == 4
    # Should complete in reasonable time (parallel, not serial)
    assert result.total_time < 90  # If serial would be ~120s+
    # Should have aggregated sources
    assert len(result.all_sources) > 0

@pytest.mark.asyncio
async def test_agent_failure_handling():
    """Test graceful failure handling"""
    # This test would mock a failing agent
    pass

@pytest.mark.asyncio
async def test_timeout_handling():
    """Test timeout produces partial results"""
    pass

@pytest.mark.asyncio
async def test_source_deduplication():
    """Test duplicate URLs are removed"""
    from app.models.research import ResearchSource, SourceType, Credibility
    
    # Create orchestrator and manually add duplicate sources
    orchestrator = ResearchOrchestrator(user_id="test")
    
    # Simulate duplicate sources from different agents
    # (This would be tested through integration test)

@pytest.mark.asyncio
async def test_streaming_progress():
    """Test SSE streaming events"""
    orchestrator = ResearchOrchestrator(user_id="test")
    
    events = []
    async for event in orchestrator.run_streaming("test query"):
        events.append(event)
    
    # Should have progress events
    progress_events = [e for e in events if e["type"] == "progress"]
    assert len(progress_events) > 0
    
    # Should have final complete event
    complete_events = [e for e in events if e["type"] == "orchestration_complete"]
    assert len(complete_events) == 1
```

## Notes

- Total time target: <60 seconds (parallel execution)
- Deduplication happens at orchestration level, not in synthesis
- Progress events enable real-time UI updates
- Failed agents don't block successful ones
- At least 2 successful agents required for valid research
- Results feed into Grok synthesis (DRP2-007)
