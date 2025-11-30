"""
Deep Research V2 - Research Phase Executor

Executes each phase of the research methodology, coordinating
search strategies, insight generation, and source assessment.
"""

import logging
from typing import Any, List, Optional, Dict, Callable, Awaitable
from datetime import datetime
from pydantic import BaseModel, Field

from app.services.deep_research_v2.models import (
    AngleAssignment,
    SearchRecord,
    Source,
    Finding,
    ResearchReport,
    SearchType,
    ConfidenceLevel,
)
from app.services.deep_research_v2.search_strategy import (
    SearchStrategyManager,
    ValidationResult,
)
from app.services.deep_research_v2.insight_generator import (
    InsightGenerator,
)
from app.services.deep_research_v2.source_assessor import (
    SourceAssessor,
    SourceAssessment,
)

logger = logging.getLogger(__name__)


# =============================================================================
# PHASE RESULT MODELS
# =============================================================================

class ResearchScope(BaseModel):
    """Result of Phase 1 - Scope Definition."""
    specific_questions: List[str] = Field(default_factory=list)
    success_criteria: str = ""
    priority_source_types: List[str] = Field(default_factory=list)
    priority_strategies: List[str] = Field(default_factory=list)


class DiscoveryResults(BaseModel):
    """Result of Phase 2 - Broad Discovery."""
    searches: List[SearchRecord] = Field(default_factory=list)
    sources: List[Source] = Field(default_factory=list)
    discovered_entities: List[str] = Field(default_factory=list)
    key_terms: List[str] = Field(default_factory=list)

    def add_search_result(self, search: SearchRecord) -> None:
        """Add a search result."""
        self.searches.append(search)

    def to_markdown(self) -> str:
        """Convert to markdown summary."""
        lines = ["### Discovery Phase\n"]
        lines.append(f"Searches performed: {len(self.searches)}")
        lines.append(f"Sources found: {len(self.sources)}")
        if self.discovered_entities:
            lines.append(f"\nKey entities discovered:")
            for entity in self.discovered_entities[:5]:
                lines.append(f"- {entity}")
        return "\n".join(lines)


class DeepDiveResults(BaseModel):
    """Result of Phase 3 - Deep Dive."""
    searches: List[SearchRecord] = Field(default_factory=list)
    sources: List[Source] = Field(default_factory=list)
    preliminary_findings: List[Finding] = Field(default_factory=list)
    stakeholders_identified: List[str] = Field(default_factory=list)

    def add_search_result(self, search: SearchRecord) -> None:
        """Add a search result."""
        self.searches.append(search)

    def to_markdown(self) -> str:
        """Convert to markdown summary."""
        lines = ["### Deep Dive Phase\n"]
        lines.append(f"Searches performed: {len(self.searches)}")
        lines.append(f"Sources found: {len(self.sources)}")
        lines.append(f"Preliminary findings: {len(self.preliminary_findings)}")
        return "\n".join(lines)


class CritiqueResults(BaseModel):
    """Result of Phase 4 - Verification & Critique."""
    searches: List[SearchRecord] = Field(default_factory=list)
    sources: List[Source] = Field(default_factory=list)
    criticism_search_done: bool = False
    contradictions_found: List[str] = Field(default_factory=list)
    verified_claims: List[str] = Field(default_factory=list)
    unverified_claims: List[str] = Field(default_factory=list)

    def add_search_result(self, search: SearchRecord) -> None:
        """Add a search result."""
        self.searches.append(search)

    def to_markdown(self) -> str:
        """Convert to markdown summary."""
        lines = ["### Critique & Verification Phase\n"]
        lines.append(f"Searches performed: {len(self.searches)}")
        lines.append(f"Criticism search completed: {self.criticism_search_done}")
        lines.append(f"Contradictions found: {len(self.contradictions_found)}")
        return "\n".join(lines)


class PhaseProgress(BaseModel):
    """Progress tracking for research phases."""
    current_phase: int = 1
    phase_1_complete: bool = False
    phase_2_complete: bool = False
    phase_3_complete: bool = False
    phase_4_complete: bool = False
    phase_5_complete: bool = False
    total_searches: int = 0
    criticism_done: bool = False


# =============================================================================
# RESEARCH PHASE EXECUTOR
# =============================================================================

class ResearchPhaseExecutor:
    """
    Executes each phase of the research methodology.

    Coordinates between:
    - SearchStrategyManager for query generation
    - InsightGenerator for analysis prompts
    - SourceAssessor for credibility rating
    """

    def __init__(
        self,
        angle: AngleAssignment,
        search_manager: Optional[SearchStrategyManager] = None,
        insight_generator: Optional[InsightGenerator] = None,
        source_assessor: Optional[SourceAssessor] = None,
    ):
        """
        Initialize the phase executor.

        Args:
            angle: The research angle being investigated
            search_manager: Optional custom SearchStrategyManager
            insight_generator: Optional custom InsightGenerator
            source_assessor: Optional custom SourceAssessor
        """
        self.angle = angle
        self.search_manager = search_manager or SearchStrategyManager()
        self.insight_generator = insight_generator or InsightGenerator()
        self.source_assessor = source_assessor or SourceAssessor()

        # Progress tracking
        self.progress = PhaseProgress()

        # Accumulated results
        self.scope: Optional[ResearchScope] = None
        self.discovery: Optional[DiscoveryResults] = None
        self.deep_dive: Optional[DeepDiveResults] = None
        self.critique: Optional[CritiqueResults] = None

        logger.info(
            f"[PHASE_EXEC] Initialized for angle: {angle.title}"
        )

    def get_phase_1_prompt(self) -> str:
        """
        Generate Phase 1 (Scope Definition) prompt.

        No searches - just planning.
        """
        return f"""## Phase 1: Scope Definition

Given this research angle:

**Title**: {self.angle.title}
**Description**: {self.angle.description}
**Key Questions**: {', '.join(self.angle.key_questions)}

Define your research scope by answering:
1. What specific questions will you answer?
2. What would "success" look like for this angle?
3. What types of sources are most relevant?
4. Which search strategies will you prioritize?

Output a brief scope statement (2-3 sentences) before proceeding to Phase 2.
"""

    def get_phase_2_prompt(self) -> str:
        """
        Generate Phase 2 (Broad Discovery) prompt.

        Returns suggested queries based on definitional and initial strategies.
        """
        # Get suggested queries
        definitional_queries = self.search_manager.generate_queries(
            "definitional", self.angle.title
        )[:2]

        expert_queries = self.search_manager.generate_queries(
            "expert", self.angle.title
        )[:1]

        suggested = definitional_queries + expert_queries

        return f"""## Phase 2: Broad Discovery (2-4 searches)

Cast a wide net to understand the landscape:

**Suggested starting queries:**
{chr(10).join(f'- "{q}"' for q in suggested)}

Goals for this phase:
- Identify key entities, people, and organizations
- Note terminology that will help with refined searches
- Map the landscape before going deep

After your discovery searches, summarize:
- Key entities discovered
- Important terminology learned
- Most promising threads to follow
"""

    def get_phase_3_prompt(self, discovered_entities: Optional[List[str]] = None) -> str:
        """
        Generate Phase 3 (Deep Dive) prompt.

        Args:
            discovered_entities: Entities found in Phase 2 for entity-specific searches
        """
        # Get varied deep dive queries
        evidential = self.search_manager.generate_queries(
            "evidential", self.angle.title
        )[:2]

        temporal = self.search_manager.generate_queries(
            "temporal", self.angle.title
        )[:1]

        stakeholder = self.search_manager.generate_queries(
            "stakeholder", self.angle.title
        )[:1]

        # Entity-specific if we have entities
        entity_queries = []
        if discovered_entities:
            entity_queries = self.search_manager.generate_queries(
                "entity_specific",
                self.angle.title,
                entities=discovered_entities[:2]
            )[:2]

        all_suggested = evidential + temporal + stakeholder + entity_queries

        return f"""## Phase 3: Deep Dive (2-5 searches)

Follow the most promising threads from your discovery:

**Suggested queries:**
{chr(10).join(f'- "{q}"' for q in all_suggested)}

Goals for this phase:
- Find primary sources when possible
- Look for data, statistics, and quantitative evidence
- Cross-reference claims across multiple sources
- Search for specific entities, people, or organizations identified

Document findings with:
- Specific claims with evidence
- Source credibility ratings
- Preliminary confidence assessments
"""

    def get_phase_4_prompt(self, findings_so_far: Optional[List[Finding]] = None) -> str:
        """
        Generate Phase 4 (Verification & Critique) prompt.

        REQUIRED: At least one criticism search.
        """
        # Critical queries are REQUIRED
        critical_queries = self.search_manager.generate_queries(
            "critical", self.angle.title
        )[:3]

        # Comparative queries
        comparative = self.search_manager.generate_queries(
            "comparative", self.angle.title
        )[:1]

        # Get insight prompts for verification
        verification_prompts = self.insight_generator.get_technique_prompts([
            "triangulation", "contradiction_mining"
        ])

        return f"""## Phase 4: Verification & Critique (1-3 searches)

**REQUIRED: At least ONE search MUST look for criticism or counterarguments.**

**Criticism search queries (pick at least one):**
{chr(10).join(f'- "{q}"' for q in critical_queries)}

**Comparative queries (optional):**
{chr(10).join(f'- "{q}"' for q in comparative)}

{verification_prompts}

After this phase, you should have:
- At least one criticism/counterargument search completed
- Verified major claims from multiple sources
- Documented any contradictions found
"""

    def get_phase_5_prompt(self) -> str:
        """
        Generate Phase 5 (Synthesis) prompt.

        Combines all insight generation techniques.
        """
        # Get full insight guidance
        insight_prompts = self.insight_generator.get_all_technique_prompts()
        insight_checklist = self.insight_generator.generate_insight_checklist()
        insight_summary = self.insight_generator.format_technique_summary()

        return f"""## Phase 5: Report Synthesis

Now synthesize all your findings into a comprehensive report.

{insight_summary}

{insight_prompts}

{insight_checklist}

Your report should:
- Be 500-1500 words
- Include 3-5 major findings with evidence and confidence levels
- Document contradictions and information gaps
- Provide NOVEL insights that go beyond simple summarization
- Rate all sources using credibility tiers (1-4)

Follow the exact report format specified in your system prompt.
"""

    def get_current_phase_prompt(self) -> str:
        """Get the prompt for the current research phase."""
        phase = self.progress.current_phase

        if phase == 1:
            return self.get_phase_1_prompt()
        elif phase == 2:
            return self.get_phase_2_prompt()
        elif phase == 3:
            entities = self.discovery.discovered_entities if self.discovery else None
            return self.get_phase_3_prompt(entities)
        elif phase == 4:
            findings = self.deep_dive.preliminary_findings if self.deep_dive else None
            return self.get_phase_4_prompt(findings)
        elif phase == 5:
            return self.get_phase_5_prompt()
        else:
            return "Research complete."

    def advance_phase(self) -> None:
        """Advance to the next research phase."""
        if self.progress.current_phase < 5:
            self.progress.current_phase += 1
            logger.info(f"[PHASE_EXEC] Advanced to Phase {self.progress.current_phase}")

    def record_search(
        self,
        query: str,
        search_type: SearchType,
        results_count: int = 0
    ) -> SearchRecord:
        """
        Record a search performed during research.

        Args:
            query: The search query
            search_type: Type of search (BROAD, DEEP, CRITICISM, VERIFICATION)
            results_count: Number of results found

        Returns:
            The SearchRecord created
        """
        record = SearchRecord(
            query=query,
            search_type=search_type,
            phase=self.progress.current_phase,
            results_count=results_count,
        )

        self.progress.total_searches += 1

        if search_type == SearchType.CRITICISM:
            self.progress.criticism_done = True

        return record

    def assess_source(
        self,
        url: str,
        content: str = "",
    ) -> SourceAssessment:
        """
        Assess a source's credibility.

        Args:
            url: Source URL
            content: Page content for deeper analysis

        Returns:
            SourceAssessment with tier and rationale
        """
        return self.source_assessor.assess_source(
            url=url,
            content=content,
            topic=self.angle.title,
        )

    def validate_research(
        self,
        searches: List[SearchRecord]
    ) -> ValidationResult:
        """
        Validate that research meets quality requirements.

        Args:
            searches: List of all searches performed

        Returns:
            ValidationResult with any issues found
        """
        return self.search_manager.validate_search_coverage(searches)

    def get_strategy_guidance(self) -> str:
        """Get search strategy guidance for prompts."""
        return self.search_manager.get_strategy_prompt_guidance()

    def get_insight_guidance(self) -> str:
        """Get insight generation guidance for prompts."""
        return self.insight_generator.format_technique_summary()

    def get_source_tier_guidance(self) -> str:
        """Get source credibility tier guidance."""
        return self.source_assessor.format_tier_guidance()

    def get_full_methodology_prompt(self) -> str:
        """
        Get comprehensive methodology guidance for system prompt.

        Combines search strategies, insight techniques, and source assessment.
        """
        strategy_guidance = self.get_strategy_guidance()
        insight_guidance = self.get_insight_guidance()
        source_guidance = self.get_source_tier_guidance()

        return f"""
{strategy_guidance}

{insight_guidance}

{source_guidance}
""".strip()


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

def create_phase_executor(angle: AngleAssignment) -> ResearchPhaseExecutor:
    """Create a new ResearchPhaseExecutor for an angle."""
    return ResearchPhaseExecutor(angle=angle)


def get_methodology_prompt(angle: AngleAssignment) -> str:
    """Quick function to get full methodology prompt for an angle."""
    executor = ResearchPhaseExecutor(angle=angle)
    return executor.get_full_methodology_prompt()


def validate_research_searches(searches: List[SearchRecord]) -> ValidationResult:
    """Quick function to validate a list of searches."""
    manager = SearchStrategyManager()
    return manager.validate_search_coverage(searches)
