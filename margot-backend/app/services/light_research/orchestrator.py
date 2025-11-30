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
from typing import Optional, AsyncGenerator, List
from datetime import datetime

from app.models.research import (
    ResearchState, ResearchPhase, ResearchPlan,
    Perspective, SubagentTask,
    ResearchEvent, ResearchEventType,
    ResearchRequest
)
from app.services.light_research.perspective import PerspectiveDiscoveryService
from app.services.light_research.subagent import ResearchSubagent, SubagentResult
from app.services.light_research.memory_integration import ResearchMemoryIntegration
from app.services.light_research.hybrid_sources import create_hybrid_subagent, HybridSourceProvider
from app.services.llm_service import LLMService
from app.services.firecrawl_service import FirecrawlService
from app.services.memory.memory_manager import MemoryManager
from app.mcp.google_cloud_client import GoogleCloudMCPClient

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
        search_service: FirecrawlService,
        memory_manager: Optional[MemoryManager] = None,
        gcloud_client: Optional[GoogleCloudMCPClient] = None,
        db=None
    ):
        self.llm = llm_service
        self.search = search_service
        self.memory = memory_manager
        self.gcloud = gcloud_client
        self.db = db

        # Memory integration (set per-request with user_id)
        self.memory_integration: Optional[ResearchMemoryIntegration] = None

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

        try:
            # ================================================================
            # PHASE 1: QUERY ANALYSIS (5-10 seconds)
            # ================================================================

            state.set_phase(ResearchPhase.ANALYZING, "Analyzing your query...", 5)
            yield ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=5,
                data={"message": "Analyzing your query..."}
            ).to_sse()

            # Optional: Clarify query if ambiguous
            clarified = await self._maybe_clarify_query(state, request.query)
            state.clarified_query = clarified or request.query

            # Inject memory context if available
            if request.options.include_memory and request.user_id and self.db:
                self.memory_integration = ResearchMemoryIntegration(user_id=request.user_id)
                memory_context = await self.memory_integration.get_research_context(
                    query=state.clarified_query,
                    db=self.db
                )
                if memory_context and memory_context.get("memory_count", 0) > 0:
                    state.options["memory_context"] = memory_context
                    # Format for logging
                    formatted = self.memory_integration.format_context_for_prompt(memory_context)
                    if formatted:
                        logger.info(f"[RESEARCH] Injected memory context:\n{formatted[:200]}...")

            # ================================================================
            # PHASE 2: PERSPECTIVE DISCOVERY (5-10 seconds)
            # ================================================================

            state.set_phase(ResearchPhase.DISCOVERING, "Discovering research perspectives...", 10)
            yield ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=10,
                data={"message": "Discovering research perspectives..."}
            ).to_sse()

            # Create event emitter that collects events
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
            yield ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=20,
                data={
                    "message": "Creating research plan...",
                    "perspectives_count": len(perspectives),
                    "outline": state.plan.outline
                }
            ).to_sse()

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
            yield ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=25,
                data={
                    "message": "Researching from multiple perspectives...",
                    "subagents_count": len(state.subagent_tasks)
                }
            ).to_sse()

            # Execute subagents in parallel and stream their events
            async for sse in self._execute_subagents_parallel(state):
                yield sse

            # ================================================================
            # PHASE 5: SYNTHESIS (15-30 seconds)
            # ================================================================

            state.set_phase(ResearchPhase.SYNTHESIZING, "Synthesizing findings...", 75)
            yield ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=75,
                data={
                    "message": "Synthesizing findings...",
                    "sources_count": state.sources_count,
                    "findings_count": state.findings_count
                }
            ).to_sse()

            # Identify gaps
            gaps = await self._identify_gaps(state)
            if gaps:
                yield ResearchEvent(
                    event_type=ResearchEventType.GAP_IDENTIFIED,
                    research_id=state.id,
                    phase=state.phase,
                    progress_percent=78,
                    data={"gaps": gaps}
                ).to_sse()

            # ================================================================
            # PHASE 6: REPORT WRITING (10-20 seconds)
            # ================================================================

            state.set_phase(ResearchPhase.WRITING, "Writing research report...", 80)
            yield ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=80,
                data={"message": "Writing research report..."}
            ).to_sse()

            # Generate report
            report = await self._generate_report(state)
            state.final_report = report

            yield ResearchEvent(
                event_type=ResearchEventType.REPORT_SECTION,
                research_id=state.id,
                phase=state.phase,
                progress_percent=88,
                data={
                    "section": {
                        "id": "full-report",
                        "title": "Research Report",
                        "content": report[:500] + "..." if len(report) > 500 else report
                    }
                }
            ).to_sse()

            # ================================================================
            # PHASE 7: CITATION VERIFICATION (5-10 seconds)
            # ================================================================

            state.set_phase(ResearchPhase.CITING, "Verifying citations...", 90)
            yield ResearchEvent(
                event_type=ResearchEventType.PHASE_CHANGE,
                research_id=state.id,
                phase=state.phase,
                progress_percent=90,
                data={"message": "Verifying citations..."}
            ).to_sse()

            # For now, skip citation verification (will be in DR-005)
            # Citations would be verified and added here

            # ================================================================
            # COMPLETE
            # ================================================================

            state.complete(state.final_report or "Report generation failed")

            # Save research session to memory (async, non-blocking)
            if self.memory_integration and self.db:
                try:
                    await self.memory_integration.save_research_session(state, self.db)
                    logger.info("[RESEARCH] Research session saved to memory")
                except Exception as e:
                    logger.warning(f"[RESEARCH] Failed to save to memory: {e}")

            yield ResearchEvent(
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
            ).to_sse()

            logger.info(f"[RESEARCH] Complete in {state.duration_seconds:.1f}s with {state.sources_count} sources")

        except Exception as e:
            logger.error(f"[RESEARCH] Failed: {e}")
            state.fail(str(e))

            yield ResearchEvent(
                event_type=ResearchEventType.ERROR,
                research_id=state.id,
                phase=state.phase,
                progress_percent=state.progress_percent,
                data={"error": str(e)}
            ).to_sse()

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
        include_drive = state.options.get("include_drive", False)
        include_gmail = state.options.get("include_gmail", False)

        for task in state.subagent_tasks:
            # Use hybrid subagent if Google Cloud sources are enabled
            if (include_drive or include_gmail) and self.gcloud:
                subagent = await create_hybrid_subagent(
                    task=task,
                    llm_service=self.llm,
                    search_service=self.search,
                    gcloud_client=self.gcloud,
                    user_id=state.user_id,
                    include_drive=include_drive,
                    include_gmail=include_gmail
                )
            else:
                subagent = ResearchSubagent(
                    task=task,
                    llm_service=self.llm,
                    search_service=self.search,
                    max_iterations=task.max_iterations,
                    max_sources=state.options.get("max_sources_per_perspective", 15)
                )
            subagents.append(subagent)

        # Queue for collecting events from all subagents
        event_queue: asyncio.Queue[ResearchEvent] = asyncio.Queue()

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

    async def _generate_report(self, state: ResearchState) -> str:
        """Generate the final research report from findings."""
        if not state.findings:
            return "# Research Report\n\nNo findings were discovered during the research process."

        # Prepare findings summary
        findings_text = "\n".join([
            f"- {f.content}" for f in list(state.findings.values())[:20]
        ])

        # Prepare sources summary
        sources_text = "\n".join([
            f"- [{s.title}]({s.url})" for s in list(state.sources.values())[:15] if s.url
        ])

        prompt = f"""Generate a comprehensive research report based on these findings.

Research Query: "{state.original_query}"
{f'Clarified Query: "{state.clarified_query}"' if state.clarified_query != state.original_query else ''}

Key Findings:
{findings_text}

Sources:
{sources_text}

Report Outline:
{chr(10).join(f"- {section}" for section in (state.plan.outline if state.plan else ["Executive Summary", "Key Findings", "Conclusions"]))}

Generate a well-structured research report in Markdown format with:
1. Executive Summary (2-3 paragraphs)
2. Detailed sections based on the outline
3. Key takeaways and recommendations
4. Source references

Write in a professional, informative tone. Include specific findings and cite sources where appropriate."""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.4,
                max_tokens=2000
            )

            return response.get("content", "Report generation failed")

        except Exception as e:
            logger.error(f"[RESEARCH] Failed to generate report: {e}")
            return f"# Research Report\n\nReport generation failed: {e}\n\n## Findings\n\n{findings_text}"


# ============================================================================
# FACTORY FUNCTION
# ============================================================================

def create_orchestrator(
    llm_service: LLMService,
    search_service: FirecrawlService,
    memory_manager: Optional[MemoryManager] = None,
    gcloud_client: Optional[GoogleCloudMCPClient] = None,
    db=None
) -> DeepResearchOrchestrator:
    """Factory function to create a configured orchestrator."""
    return DeepResearchOrchestrator(
        llm_service=llm_service,
        search_service=search_service,
        memory_manager=memory_manager,
        gcloud_client=gcloud_client,
        db=db
    )
