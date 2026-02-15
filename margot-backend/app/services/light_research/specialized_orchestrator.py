"""
Deep Research Part 2 - Parallel Orchestration

Orchestrates parallel execution of four specialized subagents:
- Explorer (GLM-4.6): Broad discovery
- Analyst (Gemini 2.5 Flash): Fact verification
- Synthesizer (DeepSeek V3): Pattern recognition
- Specialist (MiniMax-M2): Domain expertise

All agents run in parallel via asyncio.gather with individual timeouts.
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List, Callable, Awaitable, AsyncGenerator
from uuid import uuid4

from app.models.research import (
    SpecializedResearchState,
    SpecializedResearchProgress,
    SpecializedAgentType,
    SubagentOutput,
    SpecializedSource,
    SpecializedFact,
    SpecializedEntity,
)
from app.services.light_research.explorer import ExplorerAgent
from app.services.light_research.analyst import AnalystAgent
from app.services.light_research.synthesizer import SynthesizerAgent
from app.services.light_research.specialist import SpecialistAgent

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """Result from a single agent execution"""
    agent_type: SpecializedAgentType
    output: Optional[SubagentOutput]
    success: bool
    error: Optional[str] = None
    execution_time: float = 0.0


@dataclass
class OrchestrationResult:
    """Combined results from all four specialized agents"""
    research_id: str
    query: str
    agent_results: List[AgentResult]
    all_sources: List[SpecializedSource]
    all_facts: List[SpecializedFact]
    all_entities: List[SpecializedEntity]
    contradictions: List[str]
    gaps: List[str]
    total_time: float
    success_count: int

    @property
    def is_successful(self) -> bool:
        """At least 2 agents succeeded"""
        return self.success_count >= 2

    def get_agent_output(self, agent_type: SpecializedAgentType) -> Optional[SubagentOutput]:
        """Get output from a specific agent"""
        for result in self.agent_results:
            if result.agent_type == agent_type and result.output:
                return result.output
        return None


class SpecializedResearchOrchestrator:
    """
    Orchestrates parallel execution of all four specialized research subagents.

    Manages timeouts, handles failures gracefully, and aggregates results
    for the synthesis phase.

    Architecture:
    1. Initialize all 4 agents
    2. Run in parallel via asyncio.gather
    3. Individual timeout per agent (225s)
    4. Total orchestration timeout (285s)
    5. Graceful failure handling - one failure doesn't stop others
    6. Result aggregation with deduplication
    """

    # Configuration
    AGENT_TIMEOUT = 225  # seconds per agent
    TOTAL_TIMEOUT = 285  # total orchestration timeout
    MIN_SUCCESSFUL_AGENTS = 2  # minimum agents needed for valid research

    def __init__(
        self,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        """
        Initialize the orchestrator.

        Args:
            user_id: User ID for authorization
            connection_id: Optional Google Cloud connection ID
            emit_event: Optional callback for SSE events
        """
        self.user_id = user_id
        self.connection_id = connection_id
        self.emit_event = emit_event
        self.research_id = str(uuid4())

        # Progress tracking
        self.current_state = SpecializedResearchState.INITIALIZING
        self.progress_callbacks: List[Callable] = []

        # Agents will be initialized per-run to ensure fresh state
        self.agents: dict = {}

    def _initialize_agents(self) -> None:
        """Initialize fresh agent instances for a research run"""
        self.agents = {
            SpecializedAgentType.EXPLORER: ExplorerAgent(
                user_id=self.user_id,
                connection_id=self.connection_id,
                emit_event=self.emit_event,
            ),
            SpecializedAgentType.ANALYST: AnalystAgent(
                user_id=self.user_id,
                connection_id=self.connection_id,
                emit_event=self.emit_event,
            ),
            SpecializedAgentType.SYNTHESIZER: SynthesizerAgent(
                user_id=self.user_id,
                connection_id=self.connection_id,
                emit_event=self.emit_event,
            ),
            SpecializedAgentType.SPECIALIST: SpecialistAgent(
                user_id=self.user_id,
                connection_id=self.connection_id,
                emit_event=self.emit_event,
            ),
        }

    def add_progress_callback(self, callback: Callable) -> None:
        """Add callback for progress updates"""
        self.progress_callbacks.append(callback)

    async def _emit_progress(
        self,
        state: SpecializedResearchState,
        message: str,
        progress_percent: int = 0,
        current_agent: Optional[SpecializedAgentType] = None,
        sources_found: int = 0,
        facts_extracted: int = 0,
    ) -> None:
        """Emit progress update to all callbacks and emit_event"""
        self.current_state = state

        progress = SpecializedResearchProgress(
            state=state,
            progress_percent=progress_percent,
            current_agent=current_agent,
            message=message,
            sources_found=sources_found,
            facts_extracted=facts_extracted,
        )

        # Call registered callbacks
        for callback in self.progress_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(progress)
                else:
                    callback(progress)
            except Exception as e:
                logger.error(f"Progress callback error: {e}")

        # Also emit via SSE if available
        if self.emit_event:
            try:
                await self.emit_event({
                    "type": "research_progress",
                    "data": progress.model_dump(),
                })
            except Exception as e:
                logger.error(f"SSE emit error: {e}")

    async def _run_agent_with_timeout(
        self,
        agent_type: SpecializedAgentType,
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
            state_map = {
                SpecializedAgentType.EXPLORER: SpecializedResearchState.EXPLORING,
                SpecializedAgentType.ANALYST: SpecializedResearchState.ANALYZING,
                SpecializedAgentType.SYNTHESIZER: SpecializedResearchState.SYNTHESIZING,
                SpecializedAgentType.SPECIALIST: SpecializedResearchState.SPECIALIZING,
            }
            await self._emit_progress(
                state=state_map.get(agent_type, SpecializedResearchState.INITIALIZING),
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

    async def run_parallel(self, query: str) -> OrchestrationResult:
        """
        Run all four agents in parallel and aggregate results.

        Args:
            query: The research query

        Returns:
            OrchestrationResult with aggregated findings from all agents
        """
        start_time = time.time()

        # Initialize fresh agents
        self._initialize_agents()

        logger.info(f"[ORCHESTRATOR] Starting parallel research: {query[:100]}...")
        await self._emit_progress(
            state=SpecializedResearchState.INITIALIZING,
            message="Starting parallel research with 4 specialized agents...",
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
        agent_results: List[AgentResult] = []
        for result in results:
            if isinstance(result, AgentResult):
                agent_results.append(result)
            elif isinstance(result, Exception):
                logger.error(f"[ORCHESTRATOR] Unexpected exception: {result}")

        # Aggregate findings
        all_sources: List[SpecializedSource] = []
        all_facts: List[SpecializedFact] = []
        all_entities: List[SpecializedEntity] = []
        all_contradictions: List[str] = []
        all_gaps: List[str] = []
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
            if source.url and source.url not in seen_urls:
                seen_urls.add(source.url)
                unique_sources.append(source)

        # Deduplicate entities by name (case-insensitive)
        seen_entities = set()
        unique_entities = []
        for entity in all_entities:
            name_lower = entity.name.lower()
            if name_lower not in seen_entities:
                seen_entities.add(name_lower)
                unique_entities.append(entity)

        total_time = time.time() - start_time

        logger.info(
            f"[ORCHESTRATOR] Complete: {success_count}/4 agents succeeded, "
            f"{len(unique_sources)} sources, {len(all_facts)} facts, "
            f"{total_time:.1f}s total"
        )

        await self._emit_progress(
            state=SpecializedResearchState.MERGING,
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
        """DEPRECATED: Not used by any router. Active SSE paths use bounded queues
        created in routers with safe_queue_put(). Retained for potential direct usage.

        Run research with streaming progress updates.

        Yields progress events suitable for SSE streaming.
        """
        # Queue for progress events
        event_queue: asyncio.Queue = asyncio.Queue()

        async def progress_callback(progress: SpecializedResearchProgress):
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

        # Yield agent completion events
        for ar in result.agent_results:
            yield {
                "type": "agent_complete",
                "data": {
                    "agent": ar.agent_type.value,
                    "success": ar.success,
                    "sources_count": len(ar.output.sources) if ar.output else 0,
                    "facts_count": len(ar.output.facts) if ar.output else 0,
                    "execution_time": ar.execution_time,
                    "error": ar.error,
                }
            }

        # Yield final result
        yield {
            "type": "orchestration_complete",
            "data": {
                "research_id": result.research_id,
                "success_count": result.success_count,
                "sources_count": len(result.all_sources),
                "facts_count": len(result.all_facts),
                "entities_count": len(result.all_entities),
                "total_time": result.total_time,
                "is_successful": result.is_successful,
            }
        }


async def run_research_parallel(
    query: str,
    user_id: str,
    connection_id: Optional[str] = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> OrchestrationResult:
    """
    Convenience function to run parallel research.

    Args:
        query: Research query
        user_id: User ID
        connection_id: Optional Google Cloud connection ID
        emit_event: Optional SSE event callback

    Returns:
        OrchestrationResult with all agent findings
    """
    orchestrator = SpecializedResearchOrchestrator(
        user_id=user_id,
        connection_id=connection_id,
        emit_event=emit_event,
    )
    return await orchestrator.run_parallel(query)
