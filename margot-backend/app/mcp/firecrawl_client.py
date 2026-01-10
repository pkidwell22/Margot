"""Async client for Firecrawl API"""
import asyncio
import httpx
import logging
from typing import Dict, Any
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

logger = logging.getLogger(__name__)

# Global semaphore to limit concurrent Firecrawl requests (avoid rate limiting)
# Reduced to 1 to minimize rate limit hits with 4 parallel agents
_search_semaphore = asyncio.Semaphore(1)  # Max 1 concurrent search


class RateLimitError(Exception):
    """Raised when API rate limit is hit"""
    pass


class FirecrawlClient:
    """Firecrawl API client with retry logic and error handling"""

    def __init__(self, api_key: str):
        if not api_key or not api_key.startswith('fc-'):
            raise ValueError("Invalid Firecrawl API key")

        self.api_key = api_key
        self.base_url = "https://api.firecrawl.dev/v2"  # v2 API for image support
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(min=2, max=30),
        retry=retry_if_exception_type(RateLimitError),
    )
    async def search(
        self,
        query: str,
        num_results: int = 10,
        include_images: bool = True,
        max_images: int = 5,
    ) -> Dict[str, Any]:
        """
        Search the web using Firecrawl v2

        Args:
            query: Search query
            num_results: Number of web results (1-20)
            include_images: Whether to include images in response
            max_images: Maximum number of images to return (default: 3)

        Returns:
            {"success": bool, "data": list, "images": list, "query": str, "error": str}
        """
        # Use semaphore to limit concurrent requests
        async with _search_semaphore:
            logger.info(f"[FIRECRAWL] Searching: {query[:60]}...")
            async with httpx.AsyncClient(timeout=30.0) as client:
                try:
                    search_params = {
                        "query": query,
                        "limit": min(num_results, 20),
                    }

                    # Request images alongside web results if enabled
                    if include_images:
                        search_params["sources"] = ["web", "images"]

                    response = await client.post(
                        f"{self.base_url}/search",
                        headers=self.headers,
                        json=search_params
                    )

                    if response.status_code == 200:
                        data = response.json()
                        response_data = data.get("data", {})

                        # v2 returns data as dict with "web", "images", "news" keys
                        # Handle both list (v1 style) and dict (v2 style) responses
                        if isinstance(response_data, list):
                            # Backward compatibility for v1-style responses
                            web_results = response_data
                            image_results = []
                        else:
                            web_results = response_data.get("web", [])
                            image_results = response_data.get("images", [])

                        result = {
                            "success": True,
                            "data": web_results,  # Keep backward compatible
                            "query": query,
                        }

                        # Add images if requested and available
                        if include_images and image_results:
                            result["images"] = image_results[:max_images]

                        logger.info(
                            f"[FIRECRAWL] Success: {len(web_results)} results, "
                            f"{len(image_results)} images for: {query[:40]}..."
                        )
                        return result

                    elif response.status_code == 429:
                        # Raise exception to trigger retry with backoff
                        logger.warning(f"Rate limited on search: {query[:50]}... Retrying...")
                        raise RateLimitError("Rate limited")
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

                except RateLimitError:
                    raise  # Re-raise for tenacity to catch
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
