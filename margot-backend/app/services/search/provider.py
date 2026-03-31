"""Search provider protocol for pluggable web search backends."""

from typing import Protocol


class SearchProvider(Protocol):
    async def search_web(
        self,
        query: str,
        num_results: int = 10,
    ) -> dict:
        """Returns normalized shape:
        {
            "success": bool,
            "results": [{"title": str, "url": str, "snippet": str, "metadata": {...}}],
            "images": [],
            "query": str,
            "provider": str,  # "firecrawl" | "brave"
        }
        """
        ...
