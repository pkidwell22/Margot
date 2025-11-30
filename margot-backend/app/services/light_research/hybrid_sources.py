"""
Hybrid Source Integration

Enables research from multiple source types:
- Web search (default)
- Google Drive
- Gmail
- GA4/Analytics
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
from urllib.parse import urlparse

from app.models.research import Source, SourceType, Perspective, SubagentTask
from app.services.firecrawl_service import FirecrawlService
from app.mcp.google_cloud_client import GoogleCloudMCPClient

logger = logging.getLogger(__name__)


class HybridSourceProvider:
    """
    Provides search across multiple source types.

    Supported sources:
    - Web (Firecrawl)
    - Google Drive
    - Gmail
    - GA4 (for analytics queries)
    """

    def __init__(
        self,
        search_service: FirecrawlService,
        gcloud_client: Optional[GoogleCloudMCPClient] = None,
        user_id: Optional[str] = None
    ):
        self.search = search_service
        self.gcloud = gcloud_client
        self.user_id = user_id

    async def search_all(
        self,
        query: str,
        sources: List[SourceType],
        max_results_per_source: int = 5
    ) -> List[Source]:
        """
        Search across multiple source types in parallel.

        Args:
            query: Search query
            sources: List of source types to search
            max_results_per_source: Max results from each source

        Returns:
            Combined list of sources from all types
        """
        tasks = []

        for source_type in sources:
            if source_type == SourceType.WEB:
                tasks.append(self._search_web(query, max_results_per_source))
            elif source_type == SourceType.GOOGLE_DRIVE:
                tasks.append(self._search_drive(query, max_results_per_source))
            elif source_type == SourceType.GMAIL:
                tasks.append(self._search_gmail(query, max_results_per_source))
            elif source_type == SourceType.GA4:
                tasks.append(self._search_analytics(query, max_results_per_source))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_sources = []
        for result in results:
            if isinstance(result, Exception):
                logger.warning(f"[HYBRID] Source search failed: {result}")
            elif isinstance(result, list):
                all_sources.extend(result)

        return all_sources

    async def _search_web(
        self,
        query: str,
        max_results: int
    ) -> List[Source]:
        """Search web using Firecrawl."""
        try:
            results = await self.search.search(
                query=query,
                limit=max_results
            )

            sources = []
            for r in results:
                sources.append(Source(
                    type=SourceType.WEB,
                    title=r.get("title", "Untitled"),
                    url=r.get("url"),
                    domain=self._extract_domain(r.get("url", "")),
                    snippet=r.get("description") or r.get("snippet"),
                    relevance_score=0.7  # Default web relevance
                ))

            return sources

        except Exception as e:
            logger.warning(f"[HYBRID] Web search failed: {e}")
            return []

    async def _search_drive(
        self,
        query: str,
        max_results: int
    ) -> List[Source]:
        """Search Google Drive."""
        if not self.gcloud or not self.user_id:
            return []

        try:
            # Use Drive search tool
            result = await self.gcloud.call_tool(
                tool_name="drive_search_files",
                arguments={
                    "query": f"fullText contains '{query}'",
                    "max_results": max_results,
                    "user_id": self.user_id
                }
            )

            if not result.get("success"):
                logger.warning(f"[HYBRID] Drive search error: {result.get('error')}")
                return []

            sources = []
            # Parse the content response
            content = result.get("content", "")
            if isinstance(content, str):
                import json
                try:
                    data = json.loads(content)
                    files = data.get("files", [])
                except json.JSONDecodeError:
                    files = []
            else:
                files = content.get("files", []) if isinstance(content, dict) else []

            for f in files:
                sources.append(Source(
                    type=SourceType.GOOGLE_DRIVE,
                    title=f.get("name", "Untitled"),
                    url=f.get("webViewLink"),
                    snippet=f.get("description", ""),
                    relevance_score=0.8,  # Drive files are often highly relevant
                    metadata={
                        "file_id": f.get("id"),
                        "mime_type": f.get("mimeType"),
                        "modified_time": f.get("modifiedTime")
                    }
                ))

            logger.info(f"[HYBRID] Found {len(sources)} Drive files for: {query[:30]}...")
            return sources

        except Exception as e:
            logger.warning(f"[HYBRID] Drive search failed: {e}")
            return []

    async def _search_gmail(
        self,
        query: str,
        max_results: int
    ) -> List[Source]:
        """Search Gmail."""
        if not self.gcloud or not self.user_id:
            return []

        try:
            # Use Gmail search tool
            result = await self.gcloud.call_tool(
                tool_name="gmail_search_messages",
                arguments={
                    "query": query,
                    "max_results": max_results,
                    "user_id": self.user_id
                }
            )

            if not result.get("success"):
                logger.warning(f"[HYBRID] Gmail search error: {result.get('error')}")
                return []

            sources = []
            # Parse the content response
            content = result.get("content", "")
            if isinstance(content, str):
                import json
                try:
                    data = json.loads(content)
                    messages = data.get("messages", [])
                except json.JSONDecodeError:
                    messages = []
            else:
                messages = content.get("messages", []) if isinstance(content, dict) else []

            for m in messages:
                publish_date = None
                if m.get("date"):
                    try:
                        publish_date = datetime.fromisoformat(m["date"].replace("Z", "+00:00"))
                    except (ValueError, AttributeError):
                        pass

                sources.append(Source(
                    type=SourceType.GMAIL,
                    title=m.get("subject", "No Subject"),
                    snippet=m.get("snippet", ""),
                    relevance_score=0.75,
                    author=m.get("from", {}).get("email") if isinstance(m.get("from"), dict) else m.get("from"),
                    publish_date=publish_date,
                    metadata={
                        "message_id": m.get("id"),
                        "thread_id": m.get("threadId"),
                        "labels": m.get("labels", [])
                    }
                ))

            logger.info(f"[HYBRID] Found {len(sources)} emails for: {query[:30]}...")
            return sources

        except Exception as e:
            logger.warning(f"[HYBRID] Gmail search failed: {e}")
            return []

    async def _search_analytics(
        self,
        query: str,
        max_results: int
    ) -> List[Source]:
        """
        Get relevant analytics insights.

        This is special - instead of searching, we interpret the query
        and run appropriate GA4 reports.
        """
        if not self.gcloud or not self.user_id:
            return []

        # Only process analytics-related queries
        analytics_keywords = ["traffic", "revenue", "conversion", "visitors",
                             "analytics", "performance", "metrics", "sales"]

        if not any(kw in query.lower() for kw in analytics_keywords):
            return []

        try:
            # Get summary report
            result = await self.gcloud.call_tool(
                tool_name="run_ga4_report",
                arguments={
                    "property_id": "[CLIENT_PROPERTY_ID]",  # Gate Depot default
                    "date_ranges": [{"start_date": "30daysAgo", "end_date": "today"}],
                    "dimensions": ["date"],
                    "metrics": ["sessions", "totalRevenue", "transactions"],
                    "user_id": self.user_id
                }
            )

            if not result.get("success"):
                logger.warning(f"[HYBRID] GA4 report error: {result.get('error')}")
                return []

            sources = []

            # Parse the content response
            content = result.get("content", "")
            if isinstance(content, str):
                import json
                try:
                    data = json.loads(content)
                    rows = data.get("rows", [])
                except json.JSONDecodeError:
                    rows = []
            else:
                rows = content.get("rows", []) if isinstance(content, dict) else []

            # Create a source from the analytics data
            if rows:
                total_sessions = sum(int(r.get("sessions", 0)) for r in rows)
                total_revenue = sum(float(r.get("totalRevenue", 0)) for r in rows)
                total_transactions = sum(int(r.get("transactions", 0)) for r in rows)

                sources.append(Source(
                    type=SourceType.GA4,
                    title="GA4 Analytics Summary (Last 30 Days)",
                    snippet=f"Sessions: {total_sessions:,}, Revenue: ${total_revenue:,.2f}, Transactions: {total_transactions:,}",
                    relevance_score=0.9,
                    metadata={
                        "property_id": "[CLIENT_PROPERTY_ID]",
                        "date_range": "30daysAgo - today",
                        "sessions": total_sessions,
                        "revenue": total_revenue,
                        "transactions": total_transactions
                    }
                ))

            logger.info(f"[HYBRID] Retrieved GA4 analytics for: {query[:30]}...")
            return sources

        except Exception as e:
            logger.warning(f"[HYBRID] Analytics retrieval failed: {e}")
            return []

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        try:
            parsed = urlparse(url)
            domain = parsed.netloc
            if domain.startswith("www."):
                domain = domain[4:]
            return domain
        except Exception:
            return ""


# ============================================================================
# ENHANCED SUBAGENT WITH HYBRID SOURCES
# ============================================================================

async def create_hybrid_subagent(
    task: SubagentTask,
    llm_service,
    search_service: FirecrawlService,
    gcloud_client: Optional[GoogleCloudMCPClient] = None,
    user_id: Optional[str] = None,
    include_drive: bool = False,
    include_gmail: bool = False
):
    """
    Factory to create a subagent with hybrid source capabilities.

    Returns a configured ResearchSubagent that can search across
    multiple source types based on the perspective.
    """
    from app.services.light_research.subagent import ResearchSubagent

    # Determine which sources are appropriate for this perspective
    sources = [SourceType.WEB]  # Always include web

    # Get perspective type as string
    perspective_type = task.perspective.type
    type_str = perspective_type if isinstance(perspective_type, str) else perspective_type.value

    if include_drive:
        # Drive is good for internal context perspectives
        if type_str in ["industry", "technical", "historical"]:
            sources.append(SourceType.GOOGLE_DRIVE)

    if include_gmail:
        # Gmail is good for communication/business perspectives
        if type_str in ["industry", "user"]:
            sources.append(SourceType.GMAIL)

    # Create hybrid provider
    hybrid = HybridSourceProvider(
        search_service=search_service,
        gcloud_client=gcloud_client,
        user_id=user_id
    )

    # Create subagent with standard search
    subagent = ResearchSubagent(
        task=task,
        llm_service=llm_service,
        search_service=search_service,
    )

    # If we have additional sources, enhance the search method
    if len(sources) > 1:
        original_search = subagent._execute_searches

        async def hybrid_search(queries, emit_event, research_id):
            # First, do regular web search
            web_sources = await original_search(queries, emit_event, research_id)

            # Then search other sources
            other_sources = await hybrid.search_all(
                query=" ".join(queries),
                sources=[s for s in sources if s != SourceType.WEB],
                max_results_per_source=3
            )
            web_sources.extend(other_sources)

            return web_sources

        subagent._execute_searches = hybrid_search

    return subagent


def get_recommended_sources(
    perspective: Perspective,
    include_drive: bool = False,
    include_gmail: bool = False,
    include_analytics: bool = False
) -> List[SourceType]:
    """
    Get recommended source types for a perspective.

    Args:
        perspective: The research perspective
        include_drive: Whether Drive is available
        include_gmail: Whether Gmail is available
        include_analytics: Whether GA4 is available

    Returns:
        List of recommended source types
    """
    sources = [SourceType.WEB]

    # Get perspective type as string
    perspective_type = perspective.type
    type_str = perspective_type if isinstance(perspective_type, str) else perspective_type.value

    # Add Drive for document-heavy perspectives
    if include_drive and type_str in ["industry", "technical", "historical", "academic"]:
        sources.append(SourceType.GOOGLE_DRIVE)

    # Add Gmail for communication-based perspectives
    if include_gmail and type_str in ["industry", "user", "stakeholder"]:
        sources.append(SourceType.GMAIL)

    # Add GA4 for data-driven perspectives
    if include_analytics and type_str in ["industry", "user", "economic"]:
        sources.append(SourceType.GA4)

    return sources
