"""
Wikipedia API client for encyclopedic knowledge.

No authentication required. Rate limit: 200 req/s (very generous).
"""

import aiohttp
import logging
from typing import List, Optional
from .base import KnowledgeSource, KnowledgeResult, CredibilityTier

logger = logging.getLogger(__name__)


class WikipediaSource(KnowledgeSource):
    """Wikipedia API client"""

    name = "wikipedia"
    credibility_tier = CredibilityTier.REPUTABLE
    rate_limit_delay = 0.05  # 20 req/s to be safe

    SEARCH_URL = "https://en.wikipedia.org/w/rest.php/v1/search/page"
    SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary"
    USER_AGENT = "Margot/1.0 (https://github.com/pkidwell22/margot)"

    async def search(self, query: str, max_results: int = 5) -> List[KnowledgeResult]:
        """Search Wikipedia for articles"""
        await self._respect_rate_limit()
        results = []

        try:
            async with aiohttp.ClientSession() as session:
                # Search for pages
                async with session.get(
                    self.SEARCH_URL,
                    params={"q": query, "limit": min(max_results, 10)},
                    headers={"User-Agent": self.USER_AGENT}
                ) as resp:
                    if resp.status != 200:
                        logger.warning(f"[WIKIPEDIA] Search failed: {resp.status}")
                        return []

                    data = await resp.json()
                    pages = data.get("pages", [])

                    # Get summaries for each page
                    for page in pages[:max_results]:
                        title = page.get("title", "")
                        if not title:
                            continue

                        summary = await self._get_summary(session, title)
                        if summary:
                            results.append(summary)

        except Exception as e:
            logger.error(f"[WIKIPEDIA] Error: {e}")

        return results

    async def _get_summary(self, session: aiohttp.ClientSession, title: str) -> Optional[KnowledgeResult]:
        """Get article summary"""
        await self._respect_rate_limit()

        try:
            url = f"{self.SUMMARY_URL}/{title.replace(' ', '_')}"
            async with session.get(
                url,
                headers={"User-Agent": self.USER_AGENT}
            ) as resp:
                if resp.status != 200:
                    return None

                data = await resp.json()

                return KnowledgeResult(
                    source=self.name,
                    title=data.get("title", title),
                    content=self._truncate(data.get("extract", "")),
                    url=data.get("content_urls", {}).get("desktop", {}).get("page", f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"),
                    credibility_tier=self.credibility_tier.value,
                    metadata={
                        "description": data.get("description", ""),
                        "type": data.get("type", ""),
                    }
                )
        except Exception as e:
            logger.warning(f"[WIKIPEDIA] Summary fetch failed for {title}: {e}")
            return None

    async def get_article(self, title: str) -> Optional[KnowledgeResult]:
        """Get specific article by title"""
        async with aiohttp.ClientSession() as session:
            return await self._get_summary(session, title)
