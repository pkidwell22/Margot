"""
Deep Research Module

Four specialized subagent architecture (Explorer, Analyst, Synthesizer, Specialist)
with orchestration, synthesis, and knowledge graph support.
"""

from .config import (
    SubagentConfig,
    SUBAGENT_CONFIGS,
    ORCHESTRATOR_MODEL,
    SYNTHESIS_MODEL,
    DEEP_RESEARCH_CONFIG,
    get_system_prompt,
)
from .base_subagent import BaseResearchSubagent
from .explorer import ExplorerAgent, run_explorer
from .analyst import AnalystAgent, run_analyst
from .synthesizer import SynthesizerAgent, run_synthesizer
from .specialist import SpecialistAgent, run_specialist
from .specialized_orchestrator import (
    SpecializedResearchOrchestrator,
    OrchestrationResult,
    AgentResult,
    run_research_parallel,
)
from .knowledge_graph import (
    KnowledgeGraph,
    KGNode,
    KGEdge,
)
from .specialized_synthesis import (
    ResearchSynthesizer,
    SynthesisResult,
    synthesize_research,
    run_full_research,
)

__all__ = [
    "SubagentConfig",
    "SUBAGENT_CONFIGS",
    "ORCHESTRATOR_MODEL",
    "SYNTHESIS_MODEL",
    "DEEP_RESEARCH_CONFIG",
    "get_system_prompt",
    "BaseResearchSubagent",
    "ExplorerAgent",
    "run_explorer",
    "AnalystAgent",
    "run_analyst",
    "SynthesizerAgent",
    "run_synthesizer",
    "SpecialistAgent",
    "run_specialist",
    "SpecializedResearchOrchestrator",
    "OrchestrationResult",
    "AgentResult",
    "run_research_parallel",
    "KnowledgeGraph",
    "KGNode",
    "KGEdge",
    "ResearchSynthesizer",
    "SynthesisResult",
    "synthesize_research",
    "run_full_research",
]
