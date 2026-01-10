"""
Stack Exchange API client for developer Q&A.

No authentication required for read-only. Rate limit: 300 req/day without key.
"""

import aiohttp
import logging
from typing import List, Optional
from .base import KnowledgeSource, KnowledgeResult, CredibilityTier

logger = logging.getLogger(__name__)


class StackExchangeSource(KnowledgeSource):
    """Stack Exchange API client"""

    name = "stackexchange"
    credibility_tier = CredibilityTier.COMMUNITY
    rate_limit_delay = 0.5  # Conservative to stay under limits

    SEARCH_URL = "https://api.stackexchange.com/2.3/search/advanced"

    # Site options
    SITES = {
        "stackoverflow": "Stack Overflow",
        "serverfault": "Server Fault",
        "superuser": "Super User",
        "askubuntu": "Ask Ubuntu",
        "math": "Mathematics",
        "stats": "Cross Validated",
        "physics": "Physics",
    }

    def __init__(self, api_key: Optional[str] = None):
        super().__init__()
        self.api_key = api_key

    async def search(
        self,
        query: str,
        max_results: int = 5,
        site: str = "stackoverflow",
        tags: Optional[List[str]] = None,
    ) -> List[KnowledgeResult]:
        """Search Stack Exchange for questions"""
        await self._respect_rate_limit()
        results = []

        try:
            params = {
                "q": query,
                "site": site,
                "order": "desc",
                "sort": "relevance",
                "pagesize": min(max_results, 10),
                "filter": "withbody",  # Include body content
            }

            if tags:
                params["tagged"] = ";".join(tags[:5])

            if self.api_key:
                params["key"] = self.api_key

            async with aiohttp.ClientSession() as session:
                async with session.get(self.SEARCH_URL, params=params) as resp:
                    if resp.status != 200:
                        logger.warning(f"[STACKEXCHANGE] Search failed: {resp.status}")
                        return []

                    data = await resp.json()

                    # Check for API errors
                    if "error_id" in data:
                        logger.warning(
                            f"[STACKEXCHANGE] API error: {data.get('error_message')}"
                        )
                        return []

                    for item in data.get("items", [])[:max_results]:
                        # Parse question data
                        title = item.get("title", "")
                        body = item.get("body", "")
                        link = item.get("link", "")
                        creation_date = item.get("creation_date")
                        score = item.get("score", 0)
                        answer_count = item.get("answer_count", 0)
                        is_answered = item.get("is_answered", False)
                        question_id = item.get("question_id")

                        # Get owner info
                        owner = item.get("owner", {})
                        author = owner.get("display_name", "Anonymous")

                        # Get tags
                        question_tags = item.get("tags", [])

                        # Build content - strip HTML
                        content = self._strip_html(body)

                        # Format date
                        pub_date = None
                        if creation_date:
                            from datetime import datetime

                            pub_date = datetime.fromtimestamp(creation_date).strftime(
                                "%Y-%m-%d"
                            )

                        results.append(
                            KnowledgeResult(
                                source=self.name,
                                title=self._unescape_html(title),
                                content=self._truncate(content),
                                url=link,
                                credibility_tier=self.credibility_tier.value,
                                published_date=pub_date,
                                authors=[author] if author else None,
                                metadata={
                                    "question_id": question_id,
                                    "site": site,
                                    "score": score,
                                    "answer_count": answer_count,
                                    "is_answered": is_answered,
                                    "tags": question_tags,
                                },
                            )
                        )

        except Exception as e:
            logger.error(f"[STACKEXCHANGE] Error: {e}")

        return results

    async def get_answers(
        self, question_id: int, site: str = "stackoverflow", max_answers: int = 3
    ) -> List[KnowledgeResult]:
        """Get answers for a specific question"""
        await self._respect_rate_limit()
        results = []

        try:
            url = f"https://api.stackexchange.com/2.3/questions/{question_id}/answers"
            params = {
                "site": site,
                "order": "desc",
                "sort": "votes",
                "pagesize": min(max_answers, 5),
                "filter": "withbody",
            }

            if self.api_key:
                params["key"] = self.api_key

            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params) as resp:
                    if resp.status != 200:
                        return []

                    data = await resp.json()

                    for item in data.get("items", []):
                        body = item.get("body", "")
                        score = item.get("score", 0)
                        is_accepted = item.get("is_accepted", False)
                        answer_id = item.get("answer_id")
                        creation_date = item.get("creation_date")

                        owner = item.get("owner", {})
                        author = owner.get("display_name", "Anonymous")

                        content = self._strip_html(body)

                        pub_date = None
                        if creation_date:
                            from datetime import datetime

                            pub_date = datetime.fromtimestamp(creation_date).strftime(
                                "%Y-%m-%d"
                            )

                        results.append(
                            KnowledgeResult(
                                source=self.name,
                                title=f"Answer (score: {score})"
                                + (" ✓ Accepted" if is_accepted else ""),
                                content=self._truncate(content),
                                url=f"https://{site}.stackexchange.com/a/{answer_id}",
                                credibility_tier=self.credibility_tier.value,
                                published_date=pub_date,
                                authors=[author] if author else None,
                                metadata={
                                    "answer_id": answer_id,
                                    "question_id": question_id,
                                    "score": score,
                                    "is_accepted": is_accepted,
                                },
                            )
                        )

        except Exception as e:
            logger.error(f"[STACKEXCHANGE] Error fetching answers: {e}")

        return results

    def _strip_html(self, html: str) -> str:
        """Remove HTML tags from text"""
        import re

        # Remove code blocks first (preserve content)
        text = re.sub(r"<code>(.*?)</code>", r"`\1`", html, flags=re.DOTALL)
        text = re.sub(r"<pre>(.*?)</pre>", r"\n```\n\1\n```\n", text, flags=re.DOTALL)

        # Remove remaining HTML tags
        text = re.sub(r"<[^>]+>", "", text)

        # Unescape HTML entities
        text = self._unescape_html(text)

        return text.strip()

    def _unescape_html(self, text: str) -> str:
        """Unescape HTML entities"""
        import html

        return html.unescape(text)
