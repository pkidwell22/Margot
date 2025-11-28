"""
Deep Research Module

Cutting-edge research system inspired by:
- OpenAI Deep Research
- Anthropic's multi-agent research system
- Stanford STORM
"""

from .perspective import PerspectiveDiscoveryService
from .subagent import ResearchSubagent, SubagentResult
from .orchestrator import DeepResearchOrchestrator, create_orchestrator
from .synthesis import SynthesisService
from .citation import CitationAgent
from .memory_integration import ResearchMemoryIntegration
from .hybrid_sources import HybridSourceProvider, create_hybrid_subagent, get_recommended_sources

__all__ = [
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
]
