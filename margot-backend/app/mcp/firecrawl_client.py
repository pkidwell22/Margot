"""Async client for Firecrawl API"""
import httpx
from typing import Dict, Any
from tenacity import retry, stop_after_attempt, wait_exponential


class FirecrawlClient:
    """Firecrawl API client with retry logic and error handling"""

    def __init__(self, api_key: str):
        if not api_key or not api_key.startswith('fc-'):
            raise ValueError("Invalid Firecrawl API key")

        self.api_key = api_key
        self.base_url = "https://api.firecrawl.dev/v1"
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    async def search(
        self,
        query: str,
        num_results: int = 10,
    ) -> Dict[str, Any]:
        """
        Search the web using Firecrawl

        Args:
            query: Search query
            num_results: Number of results (1-20)

        Returns:
            {"success": bool, "data": list, "error": str}
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                # Firecrawl only accepts: query, limit, scrape_options
                # No support for tbs or sources parameters
                search_params = {
                    "query": query,
                    "limit": min(num_results, 20),
                }

                response = await client.post(
                    f"{self.base_url}/search",
                    headers=self.headers,
                    json=search_params
                )

                if response.status_code == 200:
                    data = response.json()
                    return {
                        "success": True,
                        "data": data.get("data", []),
                        "query": query,
                    }
                elif response.status_code == 429:
                    return {
                        "success": False,
                        "error": "Rate limited. Try again in 60 seconds.",
                        "retry_after": 60,
                    }
                elif response.status_code == 401:
                    return {
                        "success": False,
                        "error": "Invalid API key",
                    }
                else:
                    return {
                        "success": False,
                        "error": f"API error: {response.status_code}",
                    }

            except httpx.TimeoutException:
                return {"success": False, "error": "Search timeout"}
            except Exception as e:
                return {"success": False, "error": str(e)}

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    async def scrape(self, url: str) -> Dict[str, Any]:
        """
        Scrape a URL and return markdown

        Returns:
            {"success": bool, "data": dict, "error": str}
        """
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/scrape",
                    headers=self.headers,
                    json={
                        "url": url,
                        "formats": ["markdown"],
                        "onlyMainContent": True,
                    }
                )

                if response.status_code == 200:
                    data = response.json()
                    return {
                        "success": True,
                        "data": data.get("data", {}),
                        "url": url,
                    }
                elif response.status_code == 429:
                    return {"success": False, "error": "Rate limited"}
                else:
                    return {"success": False, "error": f"Scrape failed: {response.status_code}"}

            except httpx.TimeoutException:
                return {"success": False, "error": "Scrape timeout"}
            except Exception as e:
                return {"success": False, "error": str(e)}
