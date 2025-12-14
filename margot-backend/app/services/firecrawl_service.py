"""Firecrawl service for web search and scraping"""
from app.mcp.firecrawl_client import FirecrawlClient
from app.config import settings
from typing import Dict, Any, List
from datetime import datetime
from urllib.parse import urlparse
import logging

logger = logging.getLogger(__name__)


def classify_search_query(query: str) -> Dict[str, Any]:
    """
    Classify query to determine best search parameters.

    Returns:
        dict with:
        - use_news: bool (should use news source)
        - time_filter: str or None (tbs parameter)
    """
    query_lower = query.lower()

    # Temporal indicators
    temporal_patterns = {
        "last night": "qdr:d",
        "yesterday": "qdr:d",
        "today": "qdr:d",
        "this morning": "qdr:d",
        "recent": "qdr:w",
        "latest": "qdr:w",
        "this week": "qdr:w",
        "current": "qdr:d",
    }

    # Check for temporal patterns
    time_filter = None
    for pattern, tbs_value in temporal_patterns.items():
        if pattern in query_lower:
            time_filter = tbs_value
            break

    # Use news source for current events
    news_indicators = [
        "last night", "yesterday", "today", "latest", "recent",
        "who won", "what happened", "breaking", "news about"
    ]
    use_news = any(indicator in query_lower for indicator in news_indicators)

    return {
        "use_news": use_news,
        "time_filter": time_filter
    }


class FirecrawlService:
    """Service layer for Firecrawl operations"""

    # Trusted news domains for confidence boosting
    TRUSTED_DOMAINS = {
        'espn.com', 'nfl.com', 'nba.com', 'mlb.com',  # Sports
        'nytimes.com', 'washingtonpost.com', 'wsj.com',  # News
        'reuters.com', 'apnews.com', 'bbc.com', 'cnn.com',  # International
        'techcrunch.com', 'theverge.com', 'arstechnica.com',  # Tech
        'bloomberg.com', 'marketwatch.com', 'cnbc.com',  # Finance
    }

    def __init__(self):
        self.client = FirecrawlClient(settings.firecrawl_api_key)

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        try:
            parsed = urlparse(url)
            return parsed.netloc.replace('www.', '')
        except Exception:
            return ""

    def _calculate_confidence(self, result: Dict[str, Any], query: str) -> float:
        """
        Calculate confidence score based on result quality

        Factors:
        - Title relevance to query (30%)
        - Presence of metadata (10%)
        - Domain authority (15%)
        - Content length (5%)

        Returns:
            float: Confidence score 0.0-1.0
        """
        score = 0.5  # Base score

        # Title relevance (simple keyword matching)
        query_words = set(query.lower().split())
        title = result.get("title", "")
        title_words = set(title.lower().split())

        if query_words and title_words:
            overlap = len(query_words & title_words) / len(query_words)
            score += overlap * 0.3

        # Has metadata?
        metadata = result.get("metadata", {})
        if metadata.get("published_date") or metadata.get("lastModified"):
            score += 0.1

        # Known news domains get boost
        url = result.get("url", "")
        domain = self._extract_domain(url)
        if any(trusted in domain for trusted in self.TRUSTED_DOMAINS):
            score += 0.15

        # Content length check (snippet/description)
        description = result.get("description", "")
        if len(description) > 100:
            score += 0.05

        return min(score, 1.0)  # Cap at 1.0

    async def search_web(
        self,
        query: str,
        num_results: int = 10,
        include_metadata: bool = True,
        include_images: bool = True,
        max_images: int = 3,
    ) -> Dict[str, Any]:
        """
        Search the web and return formatted results with enhanced metadata

        Args:
            query: Search query
            num_results: Number of results (1-20)
            include_metadata: Include publish dates and confidence scores
            include_images: Include relevant images from search (default: True)
            max_images: Maximum number of images to include (default: 3)

        Returns:
            {
                "success": bool,
                "results": [{
                    "title": str,
                    "url": str,
                    "snippet": str,
                    "metadata": {
                        "published_date": str,  # ISO format if available
                        "last_modified": str,   # ISO format if available
                        "source_domain": str,
                        "crawl_timestamp": str,
                        "confidence_score": float  # 0-1
                    }
                }],
                "images": [{  # Optional - from Firecrawl v2
                    "title": str,
                    "imageUrl": str,
                    "imageWidth": int,
                    "imageHeight": int,
                    "sourceUrl": str
                }],
                "query": str,
                "error": str
            }
        """
        logger.info(f"Web search: {query} (limit: {num_results}, images: {include_images})")

        # Classify query to determine best parameters (for analytics)
        query_type = classify_search_query(query)

        # Log what was detected (Firecrawl doesn't support these params, but useful for analytics)
        if query_type["use_news"] or query_type["time_filter"]:
            logger.info(
                f"[WEB] Query classification: "
                f"use_news={query_type['use_news']}, "
                f"time_filter={query_type['time_filter']} "
                f"(analytics only)"
            )

        # Search with image support
        result = await self.client.search(
            query,
            num_results,
            include_images=include_images,
            max_images=max_images
        )

        if result["success"]:
            # Format results for LLM consumption with metadata
            formatted_results = []
            for item in result["data"]:
                base_result = {
                    "title": item.get("title", "No title"),
                    "url": item.get("url", ""),
                    "snippet": item.get("description", "No description"),
                }

                if include_metadata:
                    # Extract metadata from Firecrawl response
                    item_metadata = item.get("metadata", {})

                    # Build metadata object
                    metadata = {
                        "published_date": item_metadata.get("publishedTime") or item_metadata.get("ogPublishedTime"),
                        "last_modified": item_metadata.get("lastModified") or item_metadata.get("modifiedTime"),
                        "source_domain": self._extract_domain(item.get("url", "")),
                        "crawl_timestamp": datetime.now().isoformat(),
                        "confidence_score": self._calculate_confidence(item, query),
                    }

                    base_result["metadata"] = metadata

                formatted_results.append(base_result)

            # Calculate average confidence
            avg_confidence = (
                sum(r.get("metadata", {}).get("confidence_score", 0) for r in formatted_results)
                / len(formatted_results)
                if formatted_results else 0
            )

            logger.info(f"Search successful: {len(formatted_results)} results (avg confidence: {avg_confidence:.2f})")

            response = {
                "success": True,
                "results": formatted_results,
                "query": query,
                "num_results": len(formatted_results),
                "avg_confidence": avg_confidence,
                "query_type": query_type,
            }

            # Add formatted images if present (cap at 3 for display)
            if "images" in result and result["images"]:
                formatted_images = []
                for img in result["images"][:3]:  # Display first 3
                    formatted_images.append({
                        "title": img.get("title", ""),
                        "imageUrl": img.get("imageUrl", ""),
                        "imageWidth": img.get("imageWidth"),
                        "imageHeight": img.get("imageHeight"),
                        "sourceUrl": img.get("url", ""),
                    })
                response["images"] = formatted_images
                logger.info(f"Including {len(formatted_images)} images with search results")

            return response
        else:
            logger.error(f"Search failed: {result.get('error')}")
            return {
                "success": False,
                "error": result.get("error", "Unknown error"),
                "retry_after": result.get("retry_after"),
            }

    async def scrape_url(self, url: str) -> Dict[str, Any]:
        """
        Scrape a URL and return markdown content

        Args:
            url: URL to scrape

        Returns:
            {
                "success": bool,
                "title": str,
                "markdown": str,
                "url": str,
                "error": str
            }
        """
        logger.info(f"Scraping URL: {url}")

        result = await self.client.scrape(url)

        if result["success"]:
            data = result["data"]
            markdown = data.get("markdown", "")

            logger.info(f"Scrape successful: {len(markdown)} characters")
            return {
                "success": True,
                "title": data.get("metadata", {}).get("title", ""),
                "markdown": markdown,
                "url": url,
            }
        else:
            logger.error(f"Scrape failed: {result.get('error')}")
            return {
                "success": False,
                "error": result.get("error", "Unknown error"),
            }
