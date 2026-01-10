"""
Deep Research V2 Module

Premium tier research with:
- 4 independent researchers with dynamic angle assignment
- Qualifying questions for ambiguous queries
- Cross-pollination between agents (Round 2)
- Required criticism searches and source credibility
- ~2-3 minutes, ~$0.02 per query
"""

from app.services.deep_research_v2.config import (
    DEEP_RESEARCH_V2_CONFIG,
    ORCHESTRATOR_CONFIG,
    RESEARCHER_CONFIGS,
    ORCHESTRATOR_MODEL,
    SYNTHESIS_MODEL,
)
from app.services.deep_research_v2.models import (
    AngleAssignment,
    ResearchAngles,
    ResearchComplexity,
    AgentStatus,
    ResearchPhase,
    AgentProgress,
    DeepResearchState,
    DeepResearchEvent,
    EventTypes,
    StartDeepResearchRequest,
    ContinueResearchRequest,
    DeepResearchResponse,
    # DRP3-002: Researcher models
    SearchType,
    ConfidenceLevel,
    SearchRecord,
    Source,
    Finding,
    CrossReference,
    ResearchReport,
    AgentSummary,
)
from app.services.deep_research_v2.orchestrator import (
    DeepResearchOrchestrator,
    generate_research_angles,
    needs_clarification,
)
from app.services.deep_research_v2.prompt_manager import (
    PromptManager,
    load_prompt,
)
from app.services.deep_research_v2.researcher_agent import (
    ResearcherAgent,
    create_researcher_agent,
)
from app.services.deep_research_v2.tool_access import (
    TOOL_ACCESS_CONFIG,
    ReadOnlyToolFilter,
    ToolExecutionGuard,
    BlockedAttempt,
    ToolResult,
    get_read_only_filter,
    get_allowed_tool_names,
    get_blocked_tool_names,
)
# DRP3-004: Research Methodology
from app.services.deep_research_v2.search_strategy import (
    SearchStrategyManager,
    ValidationResult,
    get_search_strategy_manager,
    generate_critical_queries,
    generate_discovery_queries,
)
from app.services.deep_research_v2.insight_generator import (
    InsightGenerator,
    InsightTechnique,
    get_insight_generator,
    get_all_insight_prompts,
    get_verification_prompts,
    get_synthesis_prompts,
)
from app.services.deep_research_v2.source_assessor import (
    SourceAssessor,
    SourceAssessment,
    TierInfo,
    get_source_assessor,
    assess_url,
    get_tier_for_domain,
)
from app.services.deep_research_v2.phase_executor import (
    ResearchPhaseExecutor,
    ResearchScope,
    DiscoveryResults,
    DeepDiveResults,
    CritiqueResults,
    PhaseProgress,
    create_phase_executor,
    get_methodology_prompt,
    validate_research_searches,
)
# DRP3-005: Cross-Pollination (Round 2)
from app.services.deep_research_v2.summary_extractor import (
    SummaryExtractor,
    get_summary_extractor,
)
from app.services.deep_research_v2.cross_pollination import (
    Round2Config,
    ROUND_2_CONFIG,
    CrossReferenceResult,
    CrossReferencePromptGenerator,
    Round2Executor,
    get_round2_executor,
    get_prompt_generator,
)
from app.services.deep_research_v2.report_merger import (
    ReportMerger,
    get_report_merger,
    merge_reports,
)
# DRP3-006: Main Orchestration
from app.services.deep_research_v2.main_orchestrator import (
    MainOrchestrator,
    ResearchStartResult,
    ResearchContinueResult,
    ResearchStateSnapshot,
    get_main_orchestrator,
    start_deep_research,
    continue_deep_research,
)
# DRP3-007: Synthesis Enhancement
from app.services.deep_research_v2.synthesis_service import (
    SynthesisService,
    SynthesisResult,
    SynthesisConfig,
    CrossReportAnalysis,
    ConsensusClaim,
    ConflictingClaims,
    get_synthesis_service,
    generate_synthesis,
)
# Worker Service (token compression)
from app.services.deep_research_v2.worker_service import (
    WorkerService,
    WorkerConfig,
    CompressedSource,
    AgentDigest,
    get_worker_service,
    reset_worker_service,
    WORKER_CONFIG,
)

__all__ = [
    # Config
    "DEEP_RESEARCH_V2_CONFIG",
    "ORCHESTRATOR_CONFIG",
    "RESEARCHER_CONFIGS",
    "ORCHESTRATOR_MODEL",
    "SYNTHESIS_MODEL",
    # Models - Core
    "AngleAssignment",
    "ResearchAngles",
    "ResearchComplexity",
    "AgentStatus",
    "ResearchPhase",
    "AgentProgress",
    "DeepResearchState",
    "DeepResearchEvent",
    "EventTypes",
    "StartDeepResearchRequest",
    "ContinueResearchRequest",
    "DeepResearchResponse",
    # Models - Researcher (DRP3-002)
    "SearchType",
    "ConfidenceLevel",
    "SearchRecord",
    "Source",
    "Finding",
    "CrossReference",
    "ResearchReport",
    "AgentSummary",
    # Orchestrator
    "DeepResearchOrchestrator",
    "generate_research_angles",
    "needs_clarification",
    # Prompt Manager
    "PromptManager",
    "load_prompt",
    # Researcher Agent (DRP3-002)
    "ResearcherAgent",
    "create_researcher_agent",
    # Tool Access (DRP3-003)
    "TOOL_ACCESS_CONFIG",
    "ReadOnlyToolFilter",
    "ToolExecutionGuard",
    "BlockedAttempt",
    "ToolResult",
    "get_read_only_filter",
    "get_allowed_tool_names",
    "get_blocked_tool_names",
    # Search Strategy (DRP3-004)
    "SearchStrategyManager",
    "ValidationResult",
    "get_search_strategy_manager",
    "generate_critical_queries",
    "generate_discovery_queries",
    # Insight Generator (DRP3-004)
    "InsightGenerator",
    "InsightTechnique",
    "get_insight_generator",
    "get_all_insight_prompts",
    "get_verification_prompts",
    "get_synthesis_prompts",
    # Source Assessor (DRP3-004)
    "SourceAssessor",
    "SourceAssessment",
    "TierInfo",
    "get_source_assessor",
    "assess_url",
    "get_tier_for_domain",
    # Phase Executor (DRP3-004)
    "ResearchPhaseExecutor",
    "ResearchScope",
    "DiscoveryResults",
    "DeepDiveResults",
    "CritiqueResults",
    "PhaseProgress",
    "create_phase_executor",
    "get_methodology_prompt",
    "validate_research_searches",
    # Summary Extractor (DRP3-005)
    "SummaryExtractor",
    "get_summary_extractor",
    # Cross-Pollination (DRP3-005)
    "Round2Config",
    "ROUND_2_CONFIG",
    "CrossReferenceResult",
    "CrossReferencePromptGenerator",
    "Round2Executor",
    "get_round2_executor",
    "get_prompt_generator",
    # Report Merger (DRP3-005)
    "ReportMerger",
    "get_report_merger",
    "merge_reports",
    # Main Orchestration (DRP3-006)
    "MainOrchestrator",
    "ResearchStartResult",
    "ResearchContinueResult",
    "ResearchStateSnapshot",
    "get_main_orchestrator",
    "start_deep_research",
    "continue_deep_research",
    # Synthesis Enhancement (DRP3-007)
    "SynthesisService",
    "SynthesisResult",
    "SynthesisConfig",
    "CrossReportAnalysis",
    "ConsensusClaim",
    "ConflictingClaims",
    "get_synthesis_service",
    "generate_synthesis",
    # Worker Service (token compression)
    "WorkerService",
    "WorkerConfig",
    "CompressedSource",
    "AgentDigest",
    "get_worker_service",
    "reset_worker_service",
    "WORKER_CONFIG",
]
