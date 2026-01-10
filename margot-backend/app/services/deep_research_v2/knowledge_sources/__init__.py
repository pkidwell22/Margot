"""
Knowledge Sources for Deep Research V2.

Provides unified access to multiple knowledge APIs:
- Wikipedia: Encyclopedic knowledge
- arXiv: Academic preprints (CS, Physics, Math, etc.)
- PubMed: Biomedical literature
- Stack Exchange: Developer Q&A
- NewsAPI: Current events and news

IMPORTANT: No hardcoded routing - researcher agents have direct access to all
tools and Grok chooses which sources are relevant based on research context.

Usage:
    from app.services.deep_research_v2.knowledge_sources import WikipediaSource

    # Direct access - agent chooses which to use
    wiki = WikipediaSource()
    results = await wiki.search("machine learning")

    # Or use registry for centralized access
    from app.services.deep_research_v2.knowledge_sources import KnowledgeSourceRegistry
    registry = KnowledgeSourceRegistry(newsapi_key="...")
    arxiv = registry.get("arxiv")
"""

from .base import KnowledgeSource, KnowledgeResult, CredibilityTier
from .router import KnowledgeSourceRegistry, get_registry
from .wikipedia import WikipediaSource
from .arxiv import ArxivSource
from .pubmed import PubMedSource
from .stackexchange import StackExchangeSource
from .newsapi import NewsAPISource

__all__ = [
    # Base classes
    "KnowledgeSource",
    "KnowledgeResult",
    "CredibilityTier",
    # Registry (no routing logic)
    "KnowledgeSourceRegistry",
    "get_registry",
    # Individual sources - agents choose which to use
    "WikipediaSource",
    "ArxivSource",
    "PubMedSource",
    "StackExchangeSource",
    "NewsAPISource",
]
