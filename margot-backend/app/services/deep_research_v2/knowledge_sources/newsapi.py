"""
NewsAPI client for current events and news.

API key required. Rate limit: 100 req/day (free tier).
"""

import aiohttp
import logging
from typing import List, Optional
from datetime import datetime, timedelta
from .base import KnowledgeSource, KnowledgeResult, CredibilityTier

logger = logging.getLogger(__name__)


class NewsAPISource(KnowledgeSource):
    """NewsAPI client for news articles"""

    name = "newsapi"
    credibility_tier = CredibilityTier.REPUTABLE
    rate_limit_delay = 1.0  # Conservative for free tier

    EVERYTHING_URL = "https://newsapi.org/v2/everything"
    TOP_HEADLINES_URL = "https://newsapi.org/v2/top-headlines"

    # Reputable sources to prioritize
    TRUSTED_SOURCES = [
        "bbc-news",
        "reuters",
        "associated-press",
        "the-washington-post",
        "the-new-york-times",
        "bloomberg",
        "financial-times",
        "the-wall-street-journal",
        "techcrunch",
        "wired",
        "ars-technica",
        "the-verge",
    ]

    def __init__(self, api_key: str):
        super().__init__()
        self.api_key = api_key

    async def search(
        self,
        query: str,
        max_results: int = 5,
        days_back: int = 30,
        language: str = "en",
        sort_by: str = "relevancy",
    ) -> List[KnowledgeResult]:
        """Search news articles"""
        await self._respect_rate_limit()
        results = []

        try:
            # Calculate date range
            to_date = datetime.now()
            from_date = to_date - timedelta(days=days_back)

            params = {
                "q": query,
                "from": from_date.strftime("%Y-%m-%d"),
                "to": to_date.strftime("%Y-%m-%d"),
                "language": language,
                "sortBy": sort_by,
                "pageSize": min(max_results, 20),
                "apiKey": self.api_key,
            }

            async with aiohttp.ClientSession() as session:
                async with session.get(self.EVERYTHING_URL, params=params) as resp:
                    if resp.status == 401:
                        logger.error("[NEWSAPI] Invalid API key")
                        return []
                    elif resp.status == 429:
                        logger.warning("[NEWSAPI] Rate limit exceeded")
                        return []
                    elif resp.status != 200:
                        logger.warning(f"[NEWSAPI] Search failed: {resp.status}")
                        return []

                    data = await resp.json()

                    if data.get("status") != "ok":
                        logger.warning(f"[NEWSAPI] Error: {data.get('message')}")
                        return []

                    for article in data.get("articles", [])[:max_results]:
                        results.append(self._parse_article(article))

        except Exception as e:
            logger.error(f"[NEWSAPI] Error: {e}")

        return results

    async def get_top_headlines(
        self,
        category: Optional[str] = None,
        country: str = "us",
        max_results: int = 5,
    ) -> List[KnowledgeResult]:
        """Get top headlines by category"""
        await self._respect_rate_limit()
        results = []

        try:
            params = {
                "country": country,
                "pageSize": min(max_results, 20),
                "apiKey": self.api_key,
            }

            if category:
                # Valid: business, entertainment, general, health, science, sports, technology
                params["category"] = category

            async with aiohttp.ClientSession() as session:
                async with session.get(self.TOP_HEADLINES_URL, params=params) as resp:
                    if resp.status != 200:
                        logger.warning(f"[NEWSAPI] Headlines failed: {resp.status}")
                        return []

                    data = await resp.json()

                    if data.get("status") != "ok":
                        return []

                    for article in data.get("articles", [])[:max_results]:
                        results.append(self._parse_article(article))

        except Exception as e:
            logger.error(f"[NEWSAPI] Error: {e}")

        return results

    def _parse_article(self, article: dict) -> KnowledgeResult:
        """Parse article data into KnowledgeResult"""
        title = article.get("title", "")
        description = article.get("description", "")
        content = article.get("content", "")
        url = article.get("url", "")
        published_at = article.get("publishedAt", "")
        author = article.get("author")
        source = article.get("source", {})
        source_name = source.get("name", "")
        source_id = source.get("id", "")

        # Build content from available fields
        full_content = description or ""
        if content:
            # NewsAPI truncates content with "[+N chars]"
            clean_content = content.split("[+")[0].strip()
            if clean_content and clean_content != description:
                full_content = f"{description}\n\n{clean_content}" if description else clean_content

        # Parse date
        pub_date = None
        if published_at:
            pub_date = published_at[:10]  # YYYY-MM-DD

        # Determine credibility based on source
        credibility = self.credibility_tier
        if source_id in self.TRUSTED_SOURCES:
            credibility = CredibilityTier.REPUTABLE

        return KnowledgeResult(
            source=self.name,
            title=title,
            content=self._truncate(full_content),
            url=url,
            credibility_tier=credibility.value,
            published_date=pub_date,
            authors=[author] if author else None,
            metadata={
                "source_name": source_name,
                "source_id": source_id,
                "image_url": article.get("urlToImage"),
            },
        )
