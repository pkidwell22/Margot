"""
Light Research Module (v2)

Fast, cost-effective multi-perspective research (~$0.01 per query).
Uses planning → parallel subtopic research → synthesis pipeline.
"""

from .orchestrator_v2 import (
    LightResearchConfig,
    LightResearchOrchestrator,
    create_light_research,
)
from .models_v2 import (
    ResearchPhase,
    Subtopic,
    ResearchPlan,
    Source,
    SubtopicFindings,
    Citation,
    FinalReport,
    ResearchState,
    ResearchEvent,
    OrchestrationResult,
)
from .research_agents_v2 import (
    ResearchConfig,
    ResearchPlanner,
    SubtopicResearcher,
    ResearchCoordinator,
    create_research_coordinator,
)
from .synthesis_v2 import (
    SynthesisConfig,
    ReportSynthesizer,
    create_synthesizer,
)

__all__ = [
    "LightResearchConfig",
    "LightResearchOrchestrator",
    "create_light_research",
    "ResearchPhase",
    "Subtopic",
    "ResearchPlan",
    "Source",
    "SubtopicFindings",
    "Citation",
    "FinalReport",
    "ResearchState",
    "ResearchEvent",
    "OrchestrationResult",
    "ResearchConfig",
    "ResearchPlanner",
    "SubtopicResearcher",
    "ResearchCoordinator",
    "create_research_coordinator",
    "SynthesisConfig",
    "ReportSynthesizer",
    "create_synthesizer",
]
