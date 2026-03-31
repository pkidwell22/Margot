"""Brave Search API client — web search only (v1)."""

import re
import httpx
import logging
from typing import Dict, Any

from app.config import settings

logger = logging.getLogger(__name__)

# Simple regex to strip HTML tags from Brave description fields
_HTML_TAG_RE = re.compile(r"<[^>]+>")


class BraveSearchService:
    """Brave Search provider — web search only, no image search in v1."""

    API_URL = "https://api.search.brave.com/res/v1/web/search"

    async def search_web(
        self,
        query: str,
        num_results: int = 10,
    ) -> Dict[str, Any]:
        headers = {
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": settings.brave_search_api_key,
        }
        params = {
            "q": query,
            "count": min(num_results, 20),  # Brave max is 20
            "search_lang": "en",
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(self.API_URL, headers=headers, params=params)
                resp.raise_for_status()
                data = resp.json()

            web_results = (data.get("web") or {}).get("results") or []

            normalized: list[dict] = []
            for r in web_results:
                description = r.get("description", "")
                # Strip HTML tags from description
                snippet = _HTML_TAG_RE.sub("", description)

                metadata: Dict[str, Any] = {}
                if r.get("age"):
                    metadata["published_date"] = r["age"]
                if r.get("extra_snippets"):
                    metadata["extra_snippets"] = r["extra_snippets"]

                normalized.append(
                    {
                        "title": r.get("title", ""),
                        "url": r.get("url", ""),
                        "snippet": snippet,
                        "metadata": metadata,
                    }
                )

            return {
                "success": True,
                "results": normalized,
                "images": [],  # No image search in v1
                "query": query,
                "provider": "brave",
            }

        except httpx.HTTPStatusError as e:
            logger.error(
                "[SEARCH] brave_http_error status=%d query=%s",
                e.response.status_code,
                query[:80],
            )
            return {
                "success": False,
                "results": [],
                "images": [],
                "query": query,
                "provider": "brave",
                "error": f"Brave API error: {e.response.status_code}",
            }
        except Exception as e:
            logger.error(
                "[SEARCH] brave_error error=%s query=%s",
                str(e)[:200],
                query[:80],
            )
            return {
                "success": False,
                "results": [],
                "images": [],
                "query": query,
                "provider": "brave",
                "error": str(e)[:200],
            }
