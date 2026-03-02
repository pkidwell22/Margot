"""
Deep Research V2 - Main Orchestrator

Coordinates the complete deep research process including:
1. Qualifying questions (if needed)
2. Angle generation
3. Round 1 parallel research
4. Summary extraction
5. Round 2 cross-pollination
6. Final synthesis
"""

import asyncio
import json
import logging
import uuid
from typing import Dict, List, Optional, Any, Callable, Awaitable, Tuple, cast
from datetime import datetime

from pydantic import BaseModel, Field

from app.config import settings
from app.services.llm_service import get_llm_service
from app.services.deep_research_v2.config import (
    DEEP_RESEARCH_V2_CONFIG,
    ORCHESTRATOR_MODEL,
    SYNTHESIS_MODEL,
    RESEARCHER_CONFIGS,
)
from app.services.deep_research_v2.models import (
    AngleAssignment,
    ResearchAngles,
    ResearchPhase,
    ResearchReport,
    AgentSummary,
    DeepResearchState,
    AgentProgress,
    AgentStatus,
    EventTypes,
)
from app.services.deep_research_v2.orchestrator import (
    DeepResearchOrchestrator as AngleOrchestrator,
)
from app.services.deep_research_v2.researcher_agent import create_researcher_agent
from app.services.deep_research_v2.summary_extractor import get_summary_extractor
from app.services.deep_research_v2.cross_pollination import (
    Round2Config,
    ROUND_2_CONFIG,
    get_round2_executor,
)
from app.services.deep_research_v2.report_merger import get_report_merger
from app.services.deep_research_v2.synthesis_service import (
    SynthesisService,
    SynthesisResult,
    get_synthesis_service,
)
from app.services.deep_research_v2.worker_service import (
    get_worker_service,
    reset_worker_service,
    WORKER_CONFIG,
)
from app.services.research.memory_store import (
    InMemorySessionStore,
    InMemoryEventBufferStore,
)

logger = logging.getLogger(__name__)


# =============================================================================
# RESULT MODELS
# =============================================================================


class ResearchStartResult(BaseModel):
    """Result of starting a research session."""

    research_id: str
    status: str  # "qualifying", "started", "error"
    needs_clarification: bool = False
    questions: Optional[List[str]] = None
    angles: Optional[List[AngleAssignment]] = None
    reasoning: Optional[str] = None
    message: Optional[str] = None
    error: Optional[str] = None


class ResearchContinueResult(BaseModel):
    """Result of continuing a research session."""

    research_id: str
    status: str  # "qualifying", "started", "error"
    needs_clarification: bool = False
    questions: Optional[List[str]] = None
    angles: Optional[List[AngleAssignment]] = None
    message: Optional[str] = None
    error: Optional[str] = None


class ResearchStateSnapshot(BaseModel):
    """Snapshot of research state for API responses."""

    research_id: str
    phase: ResearchPhase
    progress_percent: int = 0
    agents: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    elapsed_seconds: float = 0.0
    estimated_remaining_seconds: float = 0.0


# =============================================================================
# MAIN ORCHESTRATOR
# =============================================================================


class MainOrchestrator:
    """
    Main orchestrator for deep research process.

    Manages state, coordinates agents, handles multi-turn conversation.
    """

    def __init__(
        self,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        """
        Initialize the main orchestrator.

        Args:
            emit_event: Optional callback for SSE events
        """
        self.emit_event = emit_event
        self.llm = get_llm_service()
        self.angle_orchestrator = AngleOrchestrator()
        self.config = DEEP_RESEARCH_V2_CONFIG

        # State storage (backed by pluggable stores; in-memory default)
        self._session_store: InMemorySessionStore[DeepResearchState] = (
            InMemorySessionStore()
        )

        # Per-session event buffers (for events emitted before SSE connects)
        self._buffer_store: InMemoryEventBufferStore = InMemoryEventBufferStore()

        # Round 2 configuration
        self.round2_config = Round2Config(
            enabled=self.config["round_2"]["enabled"],
            summary_max_words=self.config["round_2"]["summary_length"],
            max_searches=self.config["round_2"]["max_additional_searches"],
            timeout_seconds=self.config["round_2"]["timeout_seconds"],
        )

        logger.info("[MAIN_ORCH] Initialized")

    async def start_research(
        self,
        query: str,
        user_id: str,
        conversation_id: Optional[str] = None,
        skip_clarification: bool = False,
    ) -> ResearchStartResult:
        """
        Start a new deep research session.

        Args:
            query: The user's research query
            user_id: User identifier
            conversation_id: Optional conversation ID
            skip_clarification: If True, skip qualifying questions

        Returns:
            ResearchStartResult with status and next steps
        """
        # Run maintenance before creating new session
        await self._run_maintenance("start", reserve_slots=1)

        research_id = str(uuid.uuid4())

        logger.info(f"[MAIN_ORCH] Starting research {research_id}: {query[:100]}...")

        # Create initial state
        state = DeepResearchState(
            research_id=research_id,
            user_id=user_id,
            conversation_id=conversation_id,
            original_query=query,
            current_phase=ResearchPhase.QUALIFYING,
            started_at=datetime.utcnow(),
        )
        await self._session_store.set(research_id, state)

        # Emit start event
        await self._emit_event(
            {
                "type": EventTypes.QUALIFYING,
                "research_id": research_id,
                "query": query,
            }
        )

        try:
            # Process query through angle orchestrator
            angles_result = await self.angle_orchestrator.process_query(
                query=query,
                clarifications=None,
                skip_clarification=skip_clarification
                or not self.config["enable_qualifying_questions"],
            )

            if angles_result.needs_clarification:
                # Need clarifying questions
                state.current_phase = ResearchPhase.QUALIFYING

                return ResearchStartResult(
                    research_id=research_id,
                    status="qualifying",
                    needs_clarification=True,
                    questions=angles_result.questions,
                    message="I'd like to understand your research needs better before starting.",
                )

            else:
                # Ready to start research with angles
                return await self._start_with_angles(state, angles_result)

        except Exception as e:
            logger.error(f"[MAIN_ORCH] Error starting research: {e}", exc_info=True)
            state.current_phase = ResearchPhase.ERROR
            state.completed_at = datetime.utcnow()
            state.error = str(e)

            return ResearchStartResult(
                research_id=research_id,
                status="error",
                error=str(e),
            )

    async def continue_research(
        self,
        research_id: str,
        user_response: str,
    ) -> ResearchContinueResult:
        """
        Continue research after user answers qualifying questions.

        Args:
            research_id: The research session ID
            user_response: User's response to qualifying questions

        Returns:
            ResearchContinueResult with next steps
        """
        state = await self._session_store.get(research_id)
        if not state:
            return ResearchContinueResult(
                research_id=research_id,
                status="error",
                error=f"Research session {research_id} not found",
            )

        if state.current_phase != ResearchPhase.QUALIFYING:
            return ResearchContinueResult(
                research_id=research_id,
                status="error",
                error=f"Research is in phase {state.current_phase.value}, not qualifying",
            )

        logger.info(f"[MAIN_ORCH] Continuing research {research_id} with user response")

        # Store clarification
        if state.clarification_responses is None:
            state.clarification_responses = {}
        state.clarification_responses["user_response"] = user_response

        try:
            # Re-process query with clarifications
            angles_result = await self.angle_orchestrator.process_query(
                query=state.original_query,
                clarifications=state.clarification_responses,
                skip_clarification=False,  # May need more clarification
            )

            if angles_result.needs_clarification:
                # Still needs more clarification
                return ResearchContinueResult(
                    research_id=research_id,
                    status="qualifying",
                    needs_clarification=True,
                    questions=angles_result.questions,
                    message="A few more questions to ensure accurate research:",
                )

            else:
                # Ready to start
                result = await self._start_with_angles(state, angles_result)
                return ResearchContinueResult(
                    research_id=research_id,
                    status=result.status,
                    needs_clarification=False,
                    angles=result.angles,
                    message=result.message,
                    error=result.error,
                )

        except Exception as e:
            logger.error(f"[MAIN_ORCH] Error continuing research: {e}", exc_info=True)
            state.current_phase = ResearchPhase.ERROR
            state.completed_at = datetime.utcnow()
            state.error = str(e)

            return ResearchContinueResult(
                research_id=research_id,
                status="error",
                error=str(e),
            )

    async def _start_with_angles(
        self,
        state: DeepResearchState,
        angles_result: ResearchAngles,
    ) -> ResearchStartResult:
        """
        Start research execution with generated angles.

        Args:
            state: Current research state
            angles_result: Generated angles from orchestrator

        Returns:
            ResearchStartResult indicating research has started
        """
        # Store angles
        state.angles = angles_result
        state.current_phase = ResearchPhase.ANGLE_GENERATION

        # Emit angles event
        await self._emit_event(
            {
                "type": EventTypes.ANGLES_GENERATED,
                "research_id": state.research_id,
                "angles": [
                    {
                        "angle_id": a.angle_id,
                        "title": a.title,
                        "description": a.description,
                        "model": a.assigned_agent,
                    }
                    for a in angles_result.angles or []
                ],
            }
        )

        # Initialize agent progress tracking
        for i, angle in enumerate(angles_result.angles or []):
            agent_key = f"agent_{i + 1}"
            config = RESEARCHER_CONFIGS.get(agent_key)
            state.agents[agent_key] = AgentProgress(
                agent_id=agent_key,
                model=config.model if config else "unknown",
                angle=angle,
                status=AgentStatus.PENDING,
            )

        # Start research execution in background
        asyncio.create_task(self._execute_research(state))

        # Format message for user
        message = self._format_angles_message(angles_result.angles or [])

        return ResearchStartResult(
            research_id=state.research_id,
            status="started",
            needs_clarification=False,
            angles=angles_result.angles,
            reasoning=angles_result.reasoning,
            message=message,
        )

    async def _execute_research(self, state: DeepResearchState):
        """
        Execute the complete research pipeline.

        This runs in the background after angles are generated.
        """

        # Create a research-specific event wrapper that injects research_id
        async def research_emit_event(event: dict):
            """Wrapper that ensures research_id is included in all events."""
            if "research_id" not in event:
                event["research_id"] = state.research_id
            await self._emit_event(event)

        try:
            # =========================================================
            # WORKER INITIALIZATION
            # =========================================================
            # Reset worker metrics for this research session
            reset_worker_service()
            if WORKER_CONFIG.enabled:
                logger.info(
                    f"[MAIN_ORCH] {state.research_id}: Worker compression enabled "
                    f"(model: {WORKER_CONFIG.model})"
                )

            # =========================================================
            # ROUND 1: Parallel Independent Research
            # =========================================================
            state.current_phase = ResearchPhase.ROUND_1

            await self._emit_event(
                {
                    "type": EventTypes.ROUND1_STARTED,
                    "research_id": state.research_id,
                    "agent_count": len(state.agents),
                }
            )

            logger.info(f"[MAIN_ORCH] {state.research_id}: Starting Round 1")

            round1_reports = await self._execute_round_1(state, research_emit_event)

            await self._emit_event(
                {
                    "type": EventTypes.ROUND1_COMPLETE,
                    "research_id": state.research_id,
                    "report_count": len(round1_reports),
                    "total_searches": sum(r.searches_performed for r in round1_reports),
                }
            )

            logger.info(
                f"[MAIN_ORCH] {state.research_id}: Round 1 complete, "
                f"{len(round1_reports)} reports"
            )

            # =========================================================
            # SUMMARY EXTRACTION
            # =========================================================
            state.current_phase = ResearchPhase.SUMMARY_EXTRACTION

            extractor = get_summary_extractor(emit_event=research_emit_event)
            summaries = await extractor.extract_all_summaries(round1_reports)

            await self._emit_event(
                {
                    "type": EventTypes.SUMMARIES_EXTRACTED,
                    "research_id": state.research_id,
                    "summary_count": len(summaries),
                }
            )

            logger.info(
                f"[MAIN_ORCH] {state.research_id}: Extracted {len(summaries)} summaries"
            )

            # =========================================================
            # ROUND 2: Cross-Pollination
            # =========================================================
            if self.round2_config.enabled:
                state.current_phase = ResearchPhase.ROUND_2

                await self._emit_event(
                    {
                        "type": EventTypes.ROUND2_STARTED,
                        "research_id": state.research_id,
                    }
                )

                logger.info(f"[MAIN_ORCH] {state.research_id}: Starting Round 2")

                # Recreate agents for Round 2
                round2_angles: List[AngleAssignment] = []
                round2_angles_data = state.angles
                if round2_angles_data is not None:
                    if round2_angles_data.angles:
                        round2_angles = cast(
                            List[AngleAssignment], round2_angles_data.angles
                        )
                agents = []
                for i, angle in enumerate(round2_angles):
                    agent = create_researcher_agent(
                        agent_id=i + 1,
                        angle=angle,
                        user_id=state.user_id,
                        emit_event=research_emit_event,
                    )
                    agents.append(agent)

                # Execute Round 2
                round2_executor = get_round2_executor(
                    config=self.round2_config,
                    emit_event=research_emit_event,
                )

                round2_results = await round2_executor.execute(
                    agents=agents,
                    round1_reports=round1_reports,
                    summaries=summaries,
                )

                # Merge Round 2 into reports
                merger = get_report_merger()
                final_reports = merger.merge_all(round1_reports, round2_results)

                total_connections = sum(len(r.connections) for r in round2_results)

                await self._emit_event(
                    {
                        "type": EventTypes.ROUND2_COMPLETE,
                        "research_id": state.research_id,
                        "total_connections": total_connections,
                    }
                )

                logger.info(
                    f"[MAIN_ORCH] {state.research_id}: Round 2 complete, "
                    f"{total_connections} connections"
                )

                # Store cross-references
                state.cross_references = [
                    {
                        "agent_id": r.agent_id,
                        "connections": len(r.connections),
                        "success": r.success,
                    }
                    for r in round2_results
                ]

            else:
                final_reports = round1_reports

            # =========================================================
            # FINAL SYNTHESIS
            # =========================================================
            state.current_phase = ResearchPhase.SYNTHESIS

            await self._emit_event(
                {
                    "type": EventTypes.SYNTHESIZING,
                    "research_id": state.research_id,
                }
            )

            logger.info(f"[MAIN_ORCH] {state.research_id}: Generating synthesis")

            synthesis_result = await self._generate_synthesis(
                state, final_reports, research_emit_event
            )

            # Store synthesis components from SynthesisResult
            state.synthesis = synthesis_result.synthesis_text
            state.consensus_points = [
                f.get("statement", str(f)) for f in synthesis_result.consensus_findings
            ]
            state.disagreements = [
                f.get("topic", str(f)) for f in synthesis_result.disagreements
            ]
            state.key_insights = synthesis_result.cross_cutting_insights

            # =========================================================
            # COMPLETE
            # =========================================================
            state.current_phase = ResearchPhase.COMPLETE
            state.completed_at = datetime.utcnow()

            elapsed = (
                (state.completed_at - state.started_at).total_seconds()
                if state.started_at
                else 0
            )

            # Build agent reports for the complete event
            agent_reports = {}
            for agent_key, progress in state.agents.items():
                agent_reports[agent_key] = {
                    "agent_id": progress.agent_id,
                    "model": progress.model,
                    "angle_title": progress.angle.title if progress.angle else "",
                    "status": progress.status.value,
                    "report": progress.report or "",  # Include the full report
                    "word_count": progress.report_word_count,
                    "searches_completed": progress.searches_completed,
                    "sources_found": progress.sources_found,
                }

            # Get worker metrics for the complete event
            worker_metrics = {}
            if WORKER_CONFIG.enabled:
                worker = get_worker_service()
                worker_metrics = worker.get_metrics()
                logger.info(
                    f"[MAIN_ORCH] {state.research_id}: Worker compression summary: "
                    f"{worker_metrics['total_compressions']} compressions, "
                    f"{worker_metrics['chars_saved']:,} chars saved, "
                    f"{worker_metrics['compression_ratio']:.1%} ratio"
                )

            # Deduplicate and rank collected images
            deduped_images = self._dedupe_and_rank_images(
                state.collected_images, state.original_query
            )
            logger.info(
                f"[MAIN_ORCH] {state.research_id}: {len(state.collected_images)} images "
                f"-> {len(deduped_images)} after deduplication"
            )

            await self._emit_event(
                {
                    "type": EventTypes.COMPLETE,
                    "research_id": state.research_id,
                    "total_time_seconds": elapsed,
                    "total_sources": sum(len(r.sources) for r in final_reports),
                    "total_findings": sum(len(r.findings) for r in final_reports),
                    "synthesis": state.synthesis,
                    "consensus_points": state.consensus_points,
                    "disagreements": state.disagreements,
                    "key_insights": state.key_insights,
                    "agent_reports": agent_reports,  # Include all agent reports
                    "worker_metrics": worker_metrics,  # Worker compression stats
                    "collected_images": deduped_images[:8],  # Top 8 images for essay
                }
            )

            logger.info(f"[MAIN_ORCH] {state.research_id}: Complete in {elapsed:.1f}s")

        except Exception as e:
            logger.error(
                f"[MAIN_ORCH] {state.research_id}: Error during research: {e}",
                exc_info=True,
            )
            state.current_phase = ResearchPhase.ERROR
            state.completed_at = datetime.utcnow()
            state.error = str(e)

            await self._emit_event(
                {
                    "type": EventTypes.ERROR,
                    "research_id": state.research_id,
                    "error": str(e),
                    "phase": state.current_phase.value,
                }
            )

    async def _execute_round_1(
        self,
        state: DeepResearchState,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ) -> List[ResearchReport]:
        """
        Execute Round 1: Parallel independent research.

        Args:
            state: Current research state
            emit_event: Optional event emitter with research_id injection

        Returns:
            List of research reports from all agents
        """
        # Create agents
        round1_angles: List[AngleAssignment] = []
        round1_angles_data = state.angles
        if round1_angles_data is not None:
            if round1_angles_data.angles:
                round1_angles = cast(List[AngleAssignment], round1_angles_data.angles)
        agents = []
        for i, angle in enumerate(round1_angles):
            agent = create_researcher_agent(
                agent_id=i + 1,
                angle=angle,
                user_id=state.user_id,
                emit_event=emit_event or self._emit_event_wrapper,
            )
            agents.append(agent)

            # Update agent progress
            agent_key = f"agent_{i + 1}"
            if agent_key in state.agents:
                state.agents[agent_key].status = AgentStatus.RUNNING
                state.agents[agent_key].started_at = datetime.utcnow()

        # Execute in parallel
        timeout = self.config.get("per_agent_timeout_seconds", 120)

        async def research_with_timeout(agent, agent_key):
            try:
                report = await asyncio.wait_for(
                    agent.research(),
                    timeout=timeout,
                )
                # Update progress
                if agent_key in state.agents:
                    state.agents[agent_key].status = AgentStatus.COMPLETE
                    state.agents[agent_key].completed_at = datetime.utcnow()
                    state.agents[
                        agent_key
                    ].searches_completed = report.searches_performed
                    state.agents[agent_key].sources_found = len(report.sources)
                    state.agents[agent_key].facts_extracted = len(report.findings)
                    state.agents[agent_key].report_word_count = report.word_count
                    state.agents[
                        agent_key
                    ].report = report.raw_report  # Store the full report
                # Return report and collected images
                return report, agent.collected_images
            except asyncio.TimeoutError:
                logger.warning(f"[MAIN_ORCH] Agent {agent_key} timed out")
                if agent_key in state.agents:
                    state.agents[agent_key].status = AgentStatus.ERROR
                    state.agents[agent_key].error = "Timeout"
                return self._create_failed_report(
                    agent, "Timeout"
                ), agent.collected_images
            except Exception as e:
                logger.error(f"[MAIN_ORCH] Agent {agent_key} error: {e}")
                if agent_key in state.agents:
                    state.agents[agent_key].status = AgentStatus.ERROR
                    state.agents[agent_key].error = str(e)
                return self._create_failed_report(agent, str(e)), agent.collected_images

        # Run all agents in parallel
        tasks = [
            research_with_timeout(agent, f"agent_{i + 1}")
            for i, agent in enumerate(agents)
        ]
        results = await asyncio.gather(*tasks)

        # Separate reports and images
        reports = [r[0] for r in results]
        all_images = []
        for r in results:
            all_images.extend(r[1] if len(r) > 1 else [])

        # Store collected images in state for later use
        state.collected_images = all_images

        logger.info(f"[MAIN_ORCH] Collected {len(all_images)} images from all agents")

        return reports

    def _create_failed_report(self, agent, error: str) -> ResearchReport:
        """Create a placeholder report for a failed agent."""
        return ResearchReport(
            agent_id=agent.agent_id,
            agent_model=agent.config.model,
            angle_title=agent.angle.title,
            angle_description=agent.angle.description,
            title=f"Research Failed: {agent.angle.title}",
            executive_summary=f"Research could not be completed: {error}",
            key_questions=agent.angle.key_questions,
            findings=[],
            contradictions=[],
            information_gaps=["Research incomplete due to error"],
            novel_insights=[],
            sources=[],
            word_count=0,
            searches_performed=len(agent.searches_performed),
            criticism_search_completed=False,
            execution_time_seconds=0.0,
            raw_report=f"# Research Error\n\n{error}",
        )

    def _dedupe_and_rank_images(
        self, images: List[Dict[str, Any]], query: str
    ) -> List[Dict[str, Any]]:
        """
        Remove duplicate images and rank by relevance.

        Args:
            images: List of image dicts from all agents
            query: Original research query for relevance scoring

        Returns:
            Deduplicated and ranked list of images
        """
        if not images:
            return []

        seen_urls = set()
        unique = []

        # Keywords to filter out (icons, logos, tracking pixels, etc.)
        SKIP_PATTERNS = [
            "icon",
            "logo",
            "avatar",
            "pixel",
            "tracking",
            "1x1",
            "spinner",
            "loading",
            "button",
            "arrow",
            "badge",
            "favicon",
            "emoji",
            "placeholder",
        ]

        for img in images:
            url = img.get("url", "")

            # Skip empty or invalid URLs
            if not url or not url.startswith("http"):
                continue

            # Skip duplicates
            if url in seen_urls:
                continue

            # Skip small images, icons, tracking pixels
            url_lower = url.lower()
            if any(pattern in url_lower for pattern in SKIP_PATTERNS):
                continue

            # Skip very small images (likely icons)
            width = img.get("width")
            height = img.get("height")
            if width and height:
                if width < 100 or height < 100:
                    continue

            seen_urls.add(url)

            # Calculate relevance score
            score = 0
            alt = (img.get("alt") or "").lower()
            source_title = (img.get("source_title") or "").lower()
            query_terms = query.lower().split()

            for term in query_terms:
                if len(term) > 2:  # Skip short words
                    if term in alt:
                        score += 2
                    if term in source_title:
                        score += 1

            # Bonus for having descriptive alt text
            if len(alt) > 10:
                score += 1

            img["relevance_score"] = score
            unique.append(img)

        # Sort by relevance score (highest first)
        unique.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)

        return unique

    async def _generate_synthesis(
        self,
        state: DeepResearchState,
        reports: List[ResearchReport],
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ) -> SynthesisResult:
        """
        Generate final synthesis combining all agent reports.

        Uses the enhanced SynthesisService for better cross-report analysis,
        consensus detection, and structured output.

        Args:
            state: Current research state
            reports: All research reports
            emit_event: Optional event emitter with research_id injection

        Returns:
            SynthesisResult with full synthesis and parsed components
        """
        # Get angles from state
        angles: List[AngleAssignment] = []
        synthesis_angles_data = state.angles
        if synthesis_angles_data is not None:
            if synthesis_angles_data.angles:
                angles = cast(List[AngleAssignment], synthesis_angles_data.angles)

        # Get clarifications
        clarifications = state.clarification_responses or {}

        # Create synthesis service with event emitter
        synthesis_service = get_synthesis_service(
            emit_event=emit_event or self._emit_event_wrapper
        )

        try:
            result = await synthesis_service.generate_synthesis(
                original_query=state.original_query,
                angles=cast(List[AngleAssignment], angles),
                reports=reports,
                clarifications=clarifications,
            )

            logger.info(
                f"[MAIN_ORCH] Synthesis complete: {result.word_count} words, "
                f"{len(result.consensus_findings)} consensus, "
                f"{len(result.disagreements)} disagreements"
            )

            return result

        except Exception as e:
            logger.error(f"[MAIN_ORCH] Synthesis error: {e}")
            return SynthesisResult(
                synthesis_text=f"# Synthesis Error\n\nFailed to generate synthesis: {e}",
                word_count=0,
                generation_time=0.0,
            )

    def _format_report_for_synthesis(self, report: ResearchReport) -> str:
        """Format a report for synthesis."""
        sections = [
            f"## Agent {report.agent_id}: {report.angle_title}",
            "",
            f"**Executive Summary**: {report.executive_summary}",
            "",
        ]

        if report.findings:
            sections.append("**Key Findings:**")
            for f in report.findings[:3]:
                sections.append(f"- {f.claim} (Confidence: {f.confidence.value})")
            sections.append("")

        if report.contradictions:
            sections.append("**Contradictions:**")
            for c in report.contradictions[:2]:
                sections.append(f"- {c}")
            sections.append("")

        if report.novel_insights:
            sections.append("**Novel Insights:**")
            for i in report.novel_insights[:2]:
                sections.append(f"- {i}")
            sections.append("")

        if report.cross_references:
            sections.append("**Connections to Other Angles:**")
            for cr in report.cross_references[:3]:
                sections.append(
                    f"- Agent {cr.other_agent_id}: {cr.connection_type} - {cr.description[:100]}..."
                )
            sections.append("")

        sections.append(
            f"*{report.searches_performed} searches, {len(report.sources)} sources, "
            f"{report.word_count} words*"
        )

        return "\n".join(sections)

    def _format_angles_message(self, angles: List[AngleAssignment]) -> str:
        """Format angles for display to user."""
        if not angles:
            return "No angles generated."

        lines = ["I'll research this from 4 angles:\n"]

        for angle in angles:
            lines.append(f"**{angle.angle_id}. {angle.title}**")
            lines.append(angle.description)
            if angle.key_questions:
                lines.append("Key questions:")
                for q in angle.key_questions[:3]:
                    lines.append(f"  - {q}")
            lines.append("")

        lines.append("Starting research now. This will take approximately 2-3 minutes.")

        return "\n".join(lines)

    async def _emit_event(self, event: dict):
        """Emit an SSE event, buffering if no callback is set."""
        event_type = event.get("type", "unknown")
        research_id = event.get("research_id")

        if self.emit_event:
            try:
                await self.emit_event(event)
                logger.info(f"[MAIN_ORCH] Event emitted: {event_type}")
            except Exception as e:
                logger.warning(f"[MAIN_ORCH] Event emission error: {e}")
        else:
            # Buffer the event for later delivery when SSE connects
            if research_id:
                await self._buffer_store.append(research_id, event)
                await self._cap_event_buffer(research_id)
                buffered_count = await self._buffer_store.size(research_id)
                logger.info(
                    f"[MAIN_ORCH] Event BUFFERED: {event_type} "
                    f"(total buffered: {buffered_count})"
                )
            else:
                logger.warning(
                    f"[MAIN_ORCH] Event DROPPED (no research_id): {event_type}"
                )

    async def _emit_event_wrapper(self, event: dict):
        """Wrapper for emit_event that can be passed to sub-components."""
        event_type = event.get("type", "unknown")
        logger.info(f"[MAIN_ORCH] _emit_event_wrapper received: {event_type}")
        await self._emit_event(event)

    # =========================================================================
    # STATE ACCESS
    # =========================================================================

    async def get_state(self, research_id: str) -> Optional[DeepResearchState]:
        """Get current state of a research session."""
        await self._run_maintenance("get_state")
        return await self._session_store.get(research_id)

    async def drain_event_buffer(self, research_id: str) -> List[dict]:
        """
        Get and clear all buffered events for a research session.

        Called when SSE client connects to deliver any events
        that occurred before the connection was established.

        Args:
            research_id: The research session ID

        Returns:
            List of buffered events (now cleared from buffer)
        """
        events = await self._buffer_store.drain(research_id)
        if events:
            logger.info(
                f"[MAIN_ORCH] Draining {len(events)} buffered events for {research_id}"
            )
        return events

    async def get_state_snapshot(
        self, research_id: str
    ) -> Optional[ResearchStateSnapshot]:
        """Get a snapshot of research state for API responses."""
        await self._run_maintenance("status_snapshot")

        state = await self._session_store.get(research_id)
        if not state:
            return None

        # Calculate elapsed time
        elapsed = 0.0
        if state.started_at:
            end = state.completed_at or datetime.utcnow()
            elapsed = (end - state.started_at).total_seconds()

        # Calculate progress
        progress = self._calculate_progress(state)

        # Estimate remaining time
        estimated_remaining = 0.0
        if progress > 0 and progress < 100:
            total_estimated = elapsed / (progress / 100)
            estimated_remaining = max(0, total_estimated - elapsed)

        return ResearchStateSnapshot(
            research_id=research_id,
            phase=state.current_phase,
            progress_percent=progress,
            agents={
                k: {
                    "status": v.status.value,
                    "searches": v.searches_completed,
                    "sources": v.sources_found,
                    "facts": v.facts_extracted,
                }
                for k, v in state.agents.items()
            },
            elapsed_seconds=elapsed,
            estimated_remaining_seconds=estimated_remaining,
        )

    def _calculate_progress(self, state: DeepResearchState) -> int:
        """Calculate research progress as percentage."""
        phase_weights = {
            ResearchPhase.QUALIFYING: 0,
            ResearchPhase.ANGLE_GENERATION: 5,
            ResearchPhase.ROUND_1: 40,
            ResearchPhase.SUMMARY_EXTRACTION: 50,
            ResearchPhase.ROUND_2: 75,
            ResearchPhase.SYNTHESIS: 90,
            ResearchPhase.COMPLETE: 100,
            ResearchPhase.ERROR: 0,
        }
        return phase_weights.get(state.current_phase, 0)

    async def get_final_report(self, research_id: str) -> Optional[Dict[str, Any]]:
        """
        Get final report if research is complete.

        Returns:
            Full research report or None if not complete
        """
        await self._run_maintenance("report")
        state = await self._session_store.get(research_id)
        if not state or state.current_phase != ResearchPhase.COMPLETE:
            return None

        elapsed = 0.0
        if state.started_at and state.completed_at:
            elapsed = (state.completed_at - state.started_at).total_seconds()

        return {
            "research_id": state.research_id,
            "query": state.original_query,
            "angles": [
                {
                    "angle_id": a.angle_id,
                    "title": a.title,
                    "description": a.description,
                }
                for a in (state.angles.angles or [])
            ]
            if state.angles
            else [],
            "agents": {
                k: {
                    "status": v.status.value,
                    "searches": v.searches_completed,
                    "sources": v.sources_found,
                    "facts": v.facts_extracted,
                    "word_count": v.report_word_count,
                }
                for k, v in state.agents.items()
            },
            "synthesis": state.synthesis,
            "consensus_points": state.consensus_points,
            "disagreements": state.disagreements,
            "key_insights": state.key_insights,
            "timing": {
                "total_seconds": elapsed,
            },
            "sources": [
                {
                    "url": s.url,
                    "title": s.title,
                    "credibility_tier": s.credibility_tier.value,
                }
                for s in state.all_sources
            ],
        }

    # =========================================================================
    # LIFECYCLE & MAINTENANCE
    # =========================================================================

    def _is_terminal(self, state: DeepResearchState) -> bool:
        """Check if a research session is in a terminal phase."""
        return state.current_phase in (ResearchPhase.COMPLETE, ResearchPhase.ERROR)

    async def _cap_event_buffer(self, research_id: str) -> int:
        """Trim buffer to max_buffered_events, preserving terminal events at the tail."""
        buf = await self._buffer_store.peek(research_id)
        if not buf or len(buf) <= settings.deep_v2_max_buffered_events:
            return 0
        excess = len(buf) - settings.deep_v2_max_buffered_events
        trimmed = buf[excess:]
        await self._buffer_store.clear(research_id)
        for event in trimmed:
            await self._buffer_store.append(research_id, event)
        return excess

    async def cleanup_old_sessions(
        self, max_age_hours: Optional[int] = None
    ) -> Tuple[int, int]:
        """TTL prune + max-size enforce for active_research AND _event_buffers."""
        now = datetime.utcnow()
        if max_age_hours is not None:
            ttl_hours = max_age_hours
        else:
            ttl_hours = max(1, settings.deep_v2_registry_ttl_hours)
        cutoff = now.timestamp() - (ttl_hours * 3600)

        # Phase 1: TTL prune terminal sessions
        session_items = await self._session_store.items()

        expired_ids = [
            rid
            for rid, state in session_items
            if self._is_terminal(state)
            and (state.completed_at or state.created_at).timestamp() < cutoff
        ]
        for rid in expired_ids:
            await self._session_store.delete(rid)
            await self._buffer_store.clear(rid)

        # Phase 2: Max-size enforce (evict oldest terminal first)
        max_entries = max(1, settings.deep_v2_registry_max_entries)
        evicted = 0
        while await self._session_store.size() > max_entries:
            current_items = await self._session_store.items()
            terminal = [(rid, s) for rid, s in current_items if self._is_terminal(s)]
            if not terminal:
                break
            oldest_id, _ = min(
                terminal,
                key=lambda x: (x[1].completed_at or x[1].created_at),
            )
            await self._session_store.delete(oldest_id)
            await self._buffer_store.clear(oldest_id)
            evicted += 1

        # Phase 3: Clean orphaned event buffers
        active_ids = set(await self._session_store.list_ids())
        buffer_ids = await self._buffer_store.list_ids()
        orphaned = [rid for rid in buffer_ids if rid not in active_ids]
        for rid in orphaned:
            await self._buffer_store.clear(rid)

        total_removed = len(expired_ids) + evicted + len(orphaned)
        if total_removed:
            active_size = await self._session_store.size()
            buffer_size = len(await self._buffer_store.list_ids())
            logger.info(
                "[DEEP_V2_REGISTRY_PRUNE] expired=%d evicted=%d orphaned_buffers=%d "
                "active_research_size=%d event_buffers_size=%d",
                len(expired_ids),
                evicted,
                len(orphaned),
                active_size,
                buffer_size,
            )
        return len(expired_ids), evicted

    async def _run_maintenance(self, context: str, reserve_slots: int = 0):
        """Run cleanup and cap all event buffers."""
        await self.cleanup_old_sessions()
        for rid in await self._buffer_store.list_ids():
            await self._cap_event_buffer(rid)


# =============================================================================
# SINGLETON & CONVENIENCE FUNCTIONS
# =============================================================================

_orchestrator: Optional[MainOrchestrator] = None


def get_main_orchestrator(
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> MainOrchestrator:
    """
    Get or create the main orchestrator singleton.

    Args:
        emit_event: Optional SSE event callback

    Returns:
        MainOrchestrator instance
    """
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = MainOrchestrator(emit_event=emit_event)
    elif emit_event is not None:
        # Update emit_event if provided
        _orchestrator.emit_event = emit_event
    return _orchestrator


async def start_deep_research(
    query: str,
    user_id: str,
    conversation_id: Optional[str] = None,
    skip_clarification: bool = False,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> ResearchStartResult:
    """
    Convenience function to start deep research.

    Args:
        query: Research query
        user_id: User identifier
        conversation_id: Optional conversation ID
        skip_clarification: Skip qualifying questions
        emit_event: Optional SSE callback

    Returns:
        ResearchStartResult
    """
    orchestrator = get_main_orchestrator(emit_event=emit_event)
    return await orchestrator.start_research(
        query=query,
        user_id=user_id,
        conversation_id=conversation_id,
        skip_clarification=skip_clarification,
    )


async def continue_deep_research(
    research_id: str,
    user_response: str,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> ResearchContinueResult:
    """
    Convenience function to continue deep research.

    Args:
        research_id: Research session ID
        user_response: User's response to qualifying questions
        emit_event: Optional SSE callback

    Returns:
        ResearchContinueResult
    """
    orchestrator = get_main_orchestrator(emit_event=emit_event)
    return await orchestrator.continue_research(
        research_id=research_id,
        user_response=user_response,
    )
