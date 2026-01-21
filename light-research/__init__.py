"""
Light Research V2 - Task-Based Research System

A multi-agent research system that decomposes queries into subtopics,
researches them in parallel, and synthesizes findings into a comprehensive report.

Quick Start:
    from light_research import LightResearchOrchestrator, OrchestrationResult

    async def handle_event(event: dict):
        print(f"[{event['data']['state']}] {event['data']['progress_percent']}%")

    orchestrator = LightResearchOrchestrator(
        user_id="user-123",
        emit_event=handle_event,
    )
    result = await orchestrator.run_parallel("AI coding agents 2025")

    print(f"Found {len(result.all_sources)} sources")
    print(result.report.to_markdown())
"""

try:
    # Main entry point
    from .orchestrator import (
        LightResearchOrchestrator,
        LightResearchConfig,
        create_light_research,
    )

    # Core models
    from .models import (
        # Enums and state
        ResearchPhase,
        ResearchState,
        ResearchEvent,

        # Report structures
        FinalReport,
        Citation,
        OrchestrationResult,  # Required for router compatibility

        # Planning
        ResearchPlan,
        Subtopic,

        # Research
        SubtopicFindings,
        Source,

        # Event factories
        create_planning_started_event,
        create_planning_complete_event,
        create_subtopic_started_event,
        create_subtopic_complete_event,
        create_synthesis_started_event,
        create_research_complete_event,
        create_error_event,
    )

    # Research agents
    from .research_agents import (
        ResearchConfig,
        ResearchPlanner,
        SubtopicResearcher,
        ResearchCoordinator,
        create_research_planner,
        create_subtopic_researcher,
        create_research_coordinator,
    )

    # Synthesis
    from .synthesis import (
        SynthesisConfig,
        ReportSynthesizer,
        create_synthesizer,
    )
except ImportError:
    # Direct import for testing
    from orchestrator import (
        LightResearchOrchestrator,
        LightResearchConfig,
        create_light_research,
    )

    from models import (
        ResearchPhase,
        ResearchState,
        ResearchEvent,
        FinalReport,
        Citation,
        OrchestrationResult,
        ResearchPlan,
        Subtopic,
        SubtopicFindings,
        Source,
        create_planning_started_event,
        create_planning_complete_event,
        create_subtopic_started_event,
        create_subtopic_complete_event,
        create_synthesis_started_event,
        create_research_complete_event,
        create_error_event,
    )

    from research_agents import (
        ResearchConfig,
        ResearchPlanner,
        SubtopicResearcher,
        ResearchCoordinator,
        create_research_planner,
        create_subtopic_researcher,
        create_research_coordinator,
    )

    from synthesis import (
        SynthesisConfig,
        ReportSynthesizer,
        create_synthesizer,
    )

__version__ = "2.0.0"

__all__ = [
    # Main entry point
    "LightResearchOrchestrator",
    "LightResearchConfig",
    "create_light_research",

    # Core models
    "ResearchPhase",
    "ResearchState",
    "ResearchEvent",
    "FinalReport",
    "Citation",
    "OrchestrationResult",  # Required for router

    # Planning
    "ResearchPlan",
    "Subtopic",

    # Research
    "SubtopicFindings",
    "Source",
    "ResearchConfig",
    "ResearchPlanner",
    "SubtopicResearcher",
    "ResearchCoordinator",

    # Synthesis
    "SynthesisConfig",
    "ReportSynthesizer",

    # Factory functions
    "create_research_planner",
    "create_subtopic_researcher",
    "create_research_coordinator",
    "create_synthesizer",

    # Event factories
    "create_planning_started_event",
    "create_planning_complete_event",
    "create_subtopic_started_event",
    "create_subtopic_complete_event",
    "create_synthesis_started_event",
    "create_research_complete_event",
    "create_error_event",

    # Version
    "__version__",
]
