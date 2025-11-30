"""
Light Research Module

Fast, cost-effective multi-perspective research (~$0.01 per query).

Four specialized subagents:
- Explorer: Broad discovery
- Analyst: Fact verification
- Synthesizer: Pattern recognition
- Specialist: Domain expertise

Uses free/cheap models for fast parallel execution.
"""

# Part 1: Original perspective-based architecture
from .perspective import PerspectiveDiscoveryService
from .subagent import ResearchSubagent, SubagentResult
from .orchestrator import DeepResearchOrchestrator, create_orchestrator
from .synthesis import SynthesisService
from .citation import CitationAgent
from .memory_integration import ResearchMemoryIntegration
from .hybrid_sources import HybridSourceProvider, create_hybrid_subagent, get_recommended_sources

# Part 2: Four specialized subagent architecture
from .config import (
    SubagentConfig,
    SUBAGENT_CONFIGS,
    ORCHESTRATOR_MODEL,
    SYNTHESIS_MODEL,
    LIGHT_RESEARCH_CONFIG,
    get_system_prompt,
)
from .base_subagent import BaseResearchSubagent
from .model_client import (
    MultiModelClient,
    ModelResponse,
    get_multi_model_client,
    estimate_cost,
)
from .explorer import ExplorerAgent, run_explorer
from .analyst import AnalystAgent, run_analyst
from .synthesizer import SynthesizerAgent, run_synthesizer
from .specialist import SpecialistAgent, run_specialist

# Part 2: Orchestration, Synthesis, Knowledge Graph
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
    # Part 1: Perspective-based
    "PerspectiveDiscoveryService",
    "ResearchSubagent",
    "SubagentResult",
    "DeepResearchOrchestrator",
    "create_orchestrator",
    "SynthesisService",
    "CitationAgent",
    "ResearchMemoryIntegration",
    "HybridSourceProvider",
    "create_hybrid_subagent",
    "get_recommended_sources",
    # Part 2: Four specialized subagents
    "SubagentConfig",
    "SUBAGENT_CONFIGS",
    "ORCHESTRATOR_MODEL",
    "SYNTHESIS_MODEL",
    "LIGHT_RESEARCH_CONFIG",
    "get_system_prompt",
    "BaseResearchSubagent",
    "MultiModelClient",
    "ModelResponse",
    "get_multi_model_client",
    "estimate_cost",
    # Specialized Agents
    "ExplorerAgent",
    "run_explorer",
    "AnalystAgent",
    "run_analyst",
    "SynthesizerAgent",
    "run_synthesizer",
    "SpecialistAgent",
    "run_specialist",
    # Part 2: Orchestration & Synthesis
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
