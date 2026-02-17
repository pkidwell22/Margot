"""
Base classes for knowledge source clients.

Provides unified interface and result format for all knowledge APIs.
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from enum import IntEnum
from typing import Optional, List
from pydantic import BaseModel, ConfigDict

logger = logging.getLogger(__name__)


class CredibilityTier(IntEnum):
    """Source credibility tiers matching Deep Research V2 system"""
    PRIMARY = 1        # Official docs, research papers, computational facts
    REPUTABLE = 2      # Expert blogs, reputable news, Wikipedia
    COMMUNITY = 3      # Forums, Stack Exchange, user content
    UNRELIABLE = 4     # Unknown sources, suspected bias


class KnowledgeResult(BaseModel):
    """Unified result format for all knowledge sources"""
    source: str                          # "wikipedia", "arxiv", etc.
    title: str
    content: str                         # Main text/summary
    url: str
    credibility_tier: int                # 1-4
    published_date: Optional[str] = None
    authors: Optional[List[str]] = None
    metadata: dict = {}                  # Source-specific extra data

    model_config = ConfigDict(extra="allow")


class KnowledgeSource(ABC):
    """Abstract base class for knowledge source clients"""

    name: str = "unknown"
    credibility_tier: CredibilityTier = CredibilityTier.UNRELIABLE
    rate_limit_delay: float = 0.0  # Seconds between requests

    def __init__(self):
        self._last_request_time: float = 0

    @abstractmethod
    async def search(self, query: str, max_results: int = 5) -> List[KnowledgeResult]:
        """Search for relevant content"""
        pass

    async def get_article(self, identifier: str) -> Optional[KnowledgeResult]:
        """Get specific article by ID/title. Override if supported."""
        return None

    async def _respect_rate_limit(self):
        """Sleep if rate limiting required"""
        if self.rate_limit_delay > 0:
            import time
            now = time.time()
            elapsed = now - self._last_request_time
            if elapsed < self.rate_limit_delay:
                await asyncio.sleep(self.rate_limit_delay - elapsed)
            self._last_request_time = time.time()

    def _truncate(self, text: str, max_length: int = 2000) -> str:
        """Truncate text to max length"""
        if len(text) <= max_length:
            return text
        return text[:max_length - 3] + "..."
