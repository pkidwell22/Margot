"""Light Research V2 - Orchestrator"""
import logging
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional
from app.services.light_research.models_v2 import OrchestrationResult, ResearchEvent, ResearchState, create_error_event
from app.services.light_research.research_agents_v2 import ResearchConfig, ResearchCoordinator, create_research_coordinator
from app.services.light_research.synthesis_v2 import SynthesisConfig, ReportSynthesizer, create_synthesizer

logger = logging.getLogger(__name__)

@dataclass
class LightResearchConfig:
    planner_model: str = "x-ai/grok-4.1-fast"
    researcher_model: str = "x-ai/grok-4.1-fast"
    compressor_model: str = "openai/gpt-4o-mini"  # Cheap model for content compression
    synthesis_model: str = "x-ai/grok-4.1-fast"
    max_subtopics: int = 4
    min_subtopics: int = 2
    search_results_per_subtopic: int = 8
    max_urls_to_scrape: int = 5
    max_content_length: int = 12000
    max_facts_per_subtopic: int = 12
    max_concurrent_researchers: int = 4
    max_key_findings: int = 7
    max_sections: int = 5
    search_timeout: float = 30.0
    scrape_timeout: float = 30.0

    def to_research_config(self) -> ResearchConfig:
        return ResearchConfig(planner_model=self.planner_model, researcher_model=self.researcher_model, compressor_model=self.compressor_model, max_subtopics=self.max_subtopics, min_subtopics=self.min_subtopics, search_results_per_subtopic=self.search_results_per_subtopic, max_urls_to_scrape=self.max_urls_to_scrape, max_content_length=self.max_content_length, max_facts_per_subtopic=self.max_facts_per_subtopic, max_concurrent_researchers=self.max_concurrent_researchers, search_timeout=self.search_timeout, scrape_timeout=self.scrape_timeout)

    def to_synthesis_config(self) -> SynthesisConfig:
        return SynthesisConfig(synthesis_model=self.synthesis_model, max_key_findings=self.max_key_findings, max_sections=self.max_sections)

class LightResearchOrchestrator:
    def __init__(self, user_id: str, connection_id: Optional[str] = None, emit_event: Optional[Callable[[dict], Awaitable[None]]] = None, llm_service=None, firecrawl_service=None, config: Optional[LightResearchConfig] = None):
        self.user_id, self.connection_id, self.emit_event = user_id, connection_id, emit_event
        self.config = config or LightResearchConfig()
        if llm_service is None:
            from app.services.llm_service import get_llm_service
            llm_service = get_llm_service()
        if firecrawl_service is None:
            from app.services.firecrawl_service import FirecrawlService
            firecrawl_service = FirecrawlService()
        self.llm, self.firecrawl = llm_service, firecrawl_service
        self.coordinator = create_research_coordinator(self.llm, self.firecrawl, self.config.to_research_config())
        self.synthesizer = create_synthesizer(self.llm, self.config.to_synthesis_config())

    async def run_parallel(self, query: str) -> OrchestrationResult:
        state = ResearchState(query=query)
        cumulative_sources, cumulative_facts = 0, 0

        async def emit_and_track(event: ResearchEvent):
            nonlocal cumulative_sources, cumulative_facts
            cumulative_sources = max(cumulative_sources, event.data.get("sources_found", 0))
            cumulative_facts = max(cumulative_facts, event.data.get("facts_extracted", 0))
            event.data["sources_found"] = cumulative_sources
            event.data["facts_extracted"] = cumulative_facts
            if self.emit_event:
                await self.emit_event(event.to_dict())

        try:
            findings = await self.coordinator.plan_and_research(query=query, state=state, emit_event=emit_and_track)
            report = await self.synthesizer.synthesize(findings=findings, query=query, state=state, emit_event=emit_and_track)
            state.complete(report)
            return OrchestrationResult(findings=findings, report=report, state=state)
        except Exception as e:
            logger.error(f"[ORCHESTRATOR] Failed: {e}")
            state.fail(str(e))
            if self.emit_event:
                err = create_error_event(str(e))
                err.data["sources_found"] = cumulative_sources
                err.data["facts_extracted"] = cumulative_facts
                await self.emit_event(err.to_dict())
            return OrchestrationResult(findings=[], report=None, state=state)

def create_light_research(user_id: str, connection_id: Optional[str] = None, emit_event: Optional[Callable[[dict], Awaitable[None]]] = None, llm_service=None, firecrawl_service=None, config: Optional[LightResearchConfig] = None) -> LightResearchOrchestrator:
    return LightResearchOrchestrator(user_id, connection_id, emit_event, llm_service, firecrawl_service, config)
