"""
Knowledge Source Registry - Simple registry of available knowledge sources.

NO ROUTING LOGIC - Grok chooses which sources to use based on research context.
"""

import logging
from typing import Dict, Optional
from .base import KnowledgeSource
from .wikipedia import WikipediaSource
from .arxiv import ArxivSource
from .pubmed import PubMedSource
from .stackexchange import StackExchangeSource

logger = logging.getLogger(__name__)


class KnowledgeSourceRegistry:
    """
    Simple registry of available knowledge sources.

    NO routing logic - researcher agents have direct access to all tools
    and Grok decides which sources are relevant based on research context.
    """

    def __init__(
        self,
        pubmed_api_key: Optional[str] = None,
        stackexchange_key: Optional[str] = None,
    ):
        """Initialize registry with API keys."""
        self.sources: Dict[str, KnowledgeSource] = {}
        self._register_sources(pubmed_api_key, stackexchange_key)

        logger.info(
            f"[KNOWLEDGE_REGISTRY] Initialized with {len(self.sources)} sources: "
            f"{list(self.sources.keys())}"
        )

    def _register_sources(
        self,
        pubmed_api_key: Optional[str],
        stackexchange_key: Optional[str],
    ):
        """Register all available knowledge sources."""
        # Always available (no API key required)
        self.sources["wikipedia"] = WikipediaSource()
        self.sources["arxiv"] = ArxivSource()
        self.sources["stackexchange"] = StackExchangeSource(api_key=stackexchange_key)

        # PubMed (optional key increases rate limit)
        self.sources["pubmed"] = PubMedSource(api_key=pubmed_api_key)

    def get(self, name: str) -> Optional[KnowledgeSource]:
        """Get a specific source by name."""
        return self.sources.get(name)

    def all(self) -> Dict[str, KnowledgeSource]:
        """Get all registered sources."""
        return self.sources.copy()

    def available(self) -> list[str]:
        """Get list of available source names."""
        return list(self.sources.keys())


# Convenience function for one-off access
def get_registry(
    pubmed_api_key: Optional[str] = None,
) -> KnowledgeSourceRegistry:
    """Get a new registry instance."""
    return KnowledgeSourceRegistry(
        pubmed_api_key=pubmed_api_key,
    )
