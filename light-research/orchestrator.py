"""
Light Research V2 - Main Orchestrator

Entry point for the Light Research V2 system with production-compatible signature:
- LightResearchConfig: Unified pipeline configuration
- LightResearchOrchestrator: Main orchestrator class
- create_light_research: Factory function
"""

import logging
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional

try:
    from .models import (
        OrchestrationResult,
        ResearchEvent,
        ResearchPhase,
        ResearchState,
        create_error_event,
    )
    from .research_agents import (
        ResearchConfig,
        ResearchCoordinator,
        create_research_coordinator,
    )
    from .synthesis import (
        SynthesisConfig,
        ReportSynthesizer,
        create_synthesizer,
    )
except ImportError:
    # Direct import for testing
    from models import (
        OrchestrationResult,
        ResearchEvent,
        ResearchPhase,
        ResearchState,
        create_error_event,
    )
    from research_agents import (
        ResearchConfig,
        ResearchCoordinator,
        create_research_coordinator,
    )
    from synthesis import (
        SynthesisConfig,
        ReportSynthesizer,
        create_synthesizer,
    )

logger = logging.getLogger(__name__)


@dataclass
class LightResearchConfig:
    """
    Unified configuration for the Light Research V2 pipeline.

    Combines settings for planning, research, and synthesis phases.
    """
    # Model settings - using Grok 4.1 Fast
    planner_model: str = "x-ai/grok-4.1-fast"
    researcher_model: str = "x-ai/grok-4.1-fast"
    synthesis_model: str = "x-ai/grok-4.1-fast"

    # Planning settings
    max_subtopics: int = 4
    min_subtopics: int = 2

    # Research settings
    search_results_per_subtopic: int = 5
    max_urls_to_scrape: int = 3
    max_content_length: int = 8000
    max_facts_per_subtopic: int = 8
    max_concurrent_researchers: int = 4

    # Synthesis settings
    max_key_findings: int = 7
    max_sections: int = 5
    include_methodology: bool = True
    include_limitations: bool = True

    # Timeout settings
    search_timeout: float = 30.0
    scrape_timeout: float = 30.0
    llm_timeout: float = 60.0

    def to_research_config(self) -> ResearchConfig:
        """Convert to ResearchConfig for research agents"""
        return ResearchConfig(
            planner_model=self.planner_model,
            researcher_model=self.researcher_model,
            max_subtopics=self.max_subtopics,
            min_subtopics=self.min_subtopics,
            search_results_per_subtopic=self.search_results_per_subtopic,
            max_urls_to_scrape=self.max_urls_to_scrape,
            max_content_length=self.max_content_length,
            max_facts_per_subtopic=self.max_facts_per_subtopic,
            max_concurrent_researchers=self.max_concurrent_researchers,
            search_timeout=self.search_timeout,
            scrape_timeout=self.scrape_timeout,
            llm_timeout=self.llm_timeout,
        )

    def to_synthesis_config(self) -> SynthesisConfig:
        """Convert to SynthesisConfig for synthesis phase"""
        return SynthesisConfig(
            synthesis_model=self.synthesis_model,
            max_key_findings=self.max_key_findings,
            max_sections=self.max_sections,
            include_methodology=self.include_methodology,
            include_limitations=self.include_limitations,
        )


class LightResearchOrchestrator:
    """
    Main orchestrator for Light Research V2.

    Production-compatible signature:
    - user_id: User identifier
    - connection_id: Optional connection/session ID
    - emit_event: Optional callback for progress events (receives dict)
    - llm_service: Optional LLM service (auto-created if not provided)
    - firecrawl_service: Optional Firecrawl service (auto-created if not provided)
    - config: Optional pipeline configuration

    Usage:
        # With event callback
        async def handle_event(event: dict):
            print(f"[{event['data']['state']}] {event['data']['progress_percent']}%")

        orchestrator = LightResearchOrchestrator(
            user_id="user-123",
            emit_event=handle_event,
        )
        result = await orchestrator.run_parallel("AI agents 2025")

        # With mocks for testing
        orchestrator = LightResearchOrchestrator(
            user_id="test",
            llm_service=mock_llm,
            firecrawl_service=mock_firecrawl,
        )
    """

    def __init__(
        self,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
        llm_service=None,
        firecrawl_service=None,
        config: Optional[LightResearchConfig] = None,
    ):
        self.user_id = user_id
        self.connection_id = connection_id
        self.emit_event = emit_event
        self.config = config or LightResearchConfig()

        # Use provided services or create defaults
        if llm_service is None:
            from app.services.llm_service import LLMService
            llm_service = LLMService()
        if firecrawl_service is None:
            from app.services.firecrawl_service import FirecrawlService
            firecrawl_service = FirecrawlService()

        self.llm = llm_service
        self.firecrawl = firecrawl_service

        # Initialize pipeline components
        self.coordinator = create_research_coordinator(
            self.llm,
            self.firecrawl,
            self.config.to_research_config(),
        )
        self.synthesizer = create_synthesizer(
            self.llm,
            self.config.to_synthesis_config(),
        )

        logger.info(
            f"[ORCHESTRATOR] Initialized for user={user_id}, "
            f"connection={connection_id or 'none'}"
        )

    async def run_parallel(self, query: str) -> OrchestrationResult:
        """
        Main entry point matching production interface.

        Runs the full research pipeline:
        1. Planning - Decompose query into subtopics
        2. Research - Parallel research of subtopics
        3. Synthesis - Generate final report

        Args:
            query: Research query string

        Returns:
            OrchestrationResult with findings, report, and state
        """
        logger.info(f"[ORCHESTRATOR] Starting research: {query[:100]}...")

        state = ResearchState(query=query)

        # Track cumulative stats for events
        cumulative_sources = 0
        cumulative_facts = 0

        # Wrapper to emit events via callback and track stats
        async def emit_and_track(event: ResearchEvent):
            nonlocal cumulative_sources, cumulative_facts

            # Update cumulative counters from event data
            if "sources_found" in event.data:
                # Use the value from event if it's cumulative
                cumulative_sources = max(
                    cumulative_sources,
                    event.data.get("sources_found", 0)
                )
            if "facts_extracted" in event.data:
                cumulative_facts = max(
                    cumulative_facts,
                    event.data.get("facts_extracted", 0)
                )

            # Ensure cumulative counters are in event data
            event.data["sources_found"] = cumulative_sources
            event.data["facts_extracted"] = cumulative_facts

            # Emit as dict via callback
            if self.emit_event:
                await self.emit_event(event.to_dict())

        try:
            # Phase 1 & 2: Planning and Research
            findings = await self.coordinator.plan_and_research(
                query=query,
                state=state,
                emit_event=emit_and_track,
            )

            # Phase 3: Synthesis
            final_report = await self.synthesizer.synthesize(
                findings=findings,
                query=query,
                state=state,
                emit_event=emit_and_track,
            )

            # Mark complete
            state.complete(final_report)

            logger.info(
                f"[ORCHESTRATOR] Research complete: "
                f"{len(findings)} subtopics, "
                f"{len(final_report.citations)} sources, "
                f"{state.duration_seconds:.1f}s"
            )

            return OrchestrationResult(
                findings=findings,
                report=final_report,
                state=state,
            )

        except Exception as e:
            logger.error(f"[ORCHESTRATOR] Research failed: {e}")
            state.fail(str(e))

            # Emit error event
            if self.emit_event:
                error_event = create_error_event(str(e))
                error_event.data["sources_found"] = cumulative_sources
                error_event.data["facts_extracted"] = cumulative_facts
                await self.emit_event(error_event.to_dict())

            return OrchestrationResult(
                findings=[],
                report=None,
                state=state,
            )


# Factory function

def create_light_research(
    user_id: str,
    connection_id: Optional[str] = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    llm_service=None,
    firecrawl_service=None,
    config: Optional[LightResearchConfig] = None,
) -> LightResearchOrchestrator:
    """
    Factory function to create a LightResearchOrchestrator.

    Args:
        user_id: User identifier
        connection_id: Optional connection/session ID
        emit_event: Optional callback for progress events
        llm_service: Optional LLM service instance
        firecrawl_service: Optional Firecrawl service instance
        config: Optional pipeline configuration

    Returns:
        Configured LightResearchOrchestrator instance
    """
    return LightResearchOrchestrator(
        user_id=user_id,
        connection_id=connection_id,
        emit_event=emit_event,
        llm_service=llm_service,
        firecrawl_service=firecrawl_service,
        config=config,
    )
