"""Google PageSpeed Insights API tools for Margot."""

from typing import Dict, List, Optional, Any
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials
import logging

logger = logging.getLogger(__name__)

class PageSpeedTools:
    """Tools for Google PageSpeed Insights API operations."""

    def __init__(self, credentials: Credentials):
        """Initialize PageSpeed tools with credentials.

        Args:
            credentials: Google OAuth2 credentials
        """
        self.service = build('pagespeedonline', 'v5', credentials=credentials)

    def run_analysis(
        self,
        url: str,
        strategy: str = "mobile",
        categories: Optional[List[str]] = None,
        locale: str = "en"
    ) -> Dict[str, Any]:
        """Run PageSpeed analysis on a URL.

        Args:
            url: URL to analyze (must be publicly accessible)
            strategy: Analysis strategy - "mobile" or "desktop"
            categories: List of categories to analyze
                Options: ["PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"]
                Default: ["PERFORMANCE"] only
            locale: Locale for formatted results (e.g., "en", "es", "fr")

        Returns:
            Dict containing:
                - url: Final URL after redirects
                - strategy: Analysis strategy used
                - lighthouse_version: Lighthouse version
                - fetch_time: Analysis timestamp
                - categories: Dict of category scores (0-100)
                - metrics: Core performance metrics
                - opportunities: List of optimization opportunities
                - diagnostics: List of diagnostic insights
                - crux_metrics: Real user experience data (if available)

        Raises:
            HttpError: If API request fails
            ValueError: If URL is invalid or not publicly accessible
        """
        if not url.startswith(('http://', 'https://')):
            raise ValueError(f"Invalid URL format: {url}. Must start with http:// or https://")

        # Default to Performance only if no categories specified
        if categories is None:
            categories = ["PERFORMANCE"]

        # Validate categories
        valid_categories = ["PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"]
        for cat in categories:
            if cat not in valid_categories:
                raise ValueError(f"Invalid category: {cat}. Must be one of {valid_categories}")

        # Validate strategy
        if strategy not in ["mobile", "desktop"]:
            raise ValueError(f"Invalid strategy: {strategy}. Must be 'mobile' or 'desktop'")

        try:
            # Build request
            request = self.service.pagespeedapi().runpagespeed(
                url=url,
                strategy=strategy.upper(),
                category=categories,
                locale=locale
            )

            # Execute request
            logger.info(f"Running PageSpeed analysis: {url} ({strategy})")
            response = request.execute()

            # Extract key data
            result = self._parse_response(response, strategy)

            logger.info(f"PageSpeed analysis complete: {url} - Performance score: {result['categories'].get('PERFORMANCE', 'N/A')}")

            return result

        except HttpError as e:
            if e.resp.status == 429:
                raise HttpError(e.resp, e.content, "Rate limit exceeded. PageSpeed API allows 25 queries per 100 seconds.")
            elif e.resp.status == 400:
                raise ValueError(f"Invalid request: {e._get_reason()}")
            else:
                logger.error(f"PageSpeed API error: {e}")
                raise

    def compare_mobile_desktop(
        self,
        url: str,
        categories: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Run PageSpeed analysis for both mobile and desktop.

        Args:
            url: URL to analyze
            categories: List of categories to analyze (default: ["PERFORMANCE"])

        Returns:
            Dict containing:
                - url: URL analyzed
                - mobile: Mobile analysis results
                - desktop: Desktop analysis results
                - comparison: Side-by-side metric comparison
        """
        logger.info(f"Running mobile + desktop comparison for {url}")

        # Run both analyses
        mobile_result = self.run_analysis(url, strategy="mobile", categories=categories)
        desktop_result = self.run_analysis(url, strategy="desktop", categories=categories)

        # Build comparison
        comparison = {
            "categories": {},
            "metrics": {}
        }

        # Compare category scores
        for category in mobile_result.get("categories", {}):
            if category in desktop_result.get("categories", {}):
                comparison["categories"][category] = {
                    "mobile": mobile_result["categories"][category],
                    "desktop": desktop_result["categories"][category],
                    "difference": desktop_result["categories"][category] - mobile_result["categories"][category]
                }

        # Compare key metrics
        mobile_metrics = mobile_result.get("metrics", {})
        desktop_metrics = desktop_result.get("metrics", {})

        common_metrics = set(mobile_metrics.keys()) & set(desktop_metrics.keys())
        for metric in common_metrics:
            comparison["metrics"][metric] = {
                "mobile": mobile_metrics[metric],
                "desktop": desktop_metrics[metric]
            }

        return {
            "url": url,
            "mobile": mobile_result,
            "desktop": desktop_result,
            "comparison": comparison
        }

    def _parse_response(self, response: Dict[str, Any], strategy: str) -> Dict[str, Any]:
        """Parse PageSpeed API response into structured format.

        Args:
            response: Raw API response
            strategy: Analysis strategy used

        Returns:
            Structured result dict
        """
        lighthouse = response.get("lighthouseResult", {})

        # Extract category scores
        categories = {}
        for cat_name, cat_data in lighthouse.get("categories", {}).items():
            score = cat_data.get("score")
            if score is not None:
                categories[cat_name.upper()] = round(score * 100)  # Convert 0-1 to 0-100

        # Extract core metrics
        audits = lighthouse.get("audits", {})
        metrics = self._extract_metrics(audits)

        # Extract opportunities (potential improvements)
        opportunities = self._extract_opportunities(lighthouse)

        # Extract diagnostics
        diagnostics = self._extract_diagnostics(lighthouse)

        # Extract CrUX data (real user experience)
        crux_metrics = self._extract_crux_metrics(response.get("loadingExperience", {}))

        return {
            "url": response.get("id"),
            "strategy": strategy,
            "lighthouse_version": lighthouse.get("lighthouseVersion"),
            "fetch_time": response.get("analysisUTCTimestamp"),
            "categories": categories,
            "metrics": metrics,
            "opportunities": opportunities,
            "diagnostics": diagnostics,
            "crux_metrics": crux_metrics
        }

    def _extract_metrics(self, audits: Dict[str, Any]) -> Dict[str, Any]:
        """Extract core performance metrics from audits.

        Returns dict with metric names and values in human-readable format.
        """
        metric_keys = {
            "first-contentful-paint": "first_contentful_paint",
            "largest-contentful-paint": "largest_contentful_paint",
            "total-blocking-time": "total_blocking_time",
            "cumulative-layout-shift": "cumulative_layout_shift",
            "speed-index": "speed_index",
            "interactive": "time_to_interactive"
        }

        metrics = {}
        for audit_key, metric_name in metric_keys.items():
            audit = audits.get(audit_key, {})
            if "numericValue" in audit:
                value = audit["numericValue"]
                # Convert milliseconds to seconds for time metrics
                if metric_name != "cumulative_layout_shift":
                    value = round(value / 1000, 2)  # ms to seconds
                else:
                    value = round(value, 3)  # CLS is unitless

                metrics[metric_name] = {
                    "value": value,
                    "display_value": audit.get("displayValue", str(value)),
                    "score": round(audit.get("score", 0) * 100) if audit.get("score") is not None else None
                }

        return metrics

    def _extract_opportunities(self, lighthouse: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract optimization opportunities from Lighthouse result.

        Returns list of opportunities with potential savings.
        """
        opportunities = []

        for category_data in lighthouse.get("categories", {}).values():
            for audit_ref in category_data.get("auditRefs", []):
                audit_id = audit_ref.get("id")
                audit = lighthouse.get("audits", {}).get(audit_id, {})

                # Only include opportunities (score < 1 and has details)
                score = audit.get("score")
                if score is not None and score < 1 and audit.get("details"):
                    opportunities.append({
                        "id": audit_id,
                        "title": audit.get("title"),
                        "description": audit.get("description"),
                        "score": round((score or 0) * 100),
                        "display_value": audit.get("displayValue"),
                        "num_items": len(audit.get("details", {}).get("items", []))
                    })

        # Sort by score (worst first)
        opportunities.sort(key=lambda x: x["score"])

        return opportunities[:10]  # Return top 10 opportunities

    def _extract_diagnostics(self, lighthouse: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract diagnostic insights from Lighthouse result.

        Returns list of diagnostic findings.
        """
        diagnostics = []

        for category_data in lighthouse.get("categories", {}).values():
            for audit_ref in category_data.get("auditRefs", []):
                audit_id = audit_ref.get("id")
                audit = lighthouse.get("audits", {}).get(audit_id, {})

                # Only include failed diagnostics
                if audit.get("score") == 0:
                    diagnostics.append({
                        "id": audit_id,
                        "title": audit.get("title"),
                        "description": audit.get("description")
                    })

        return diagnostics[:10]  # Return top 10 diagnostics

    def _extract_crux_metrics(self, loading_experience: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Extract Chrome UX Report (CrUX) real user experience metrics.

        Returns dict with CrUX metrics if available, else None.
        """
        if not loading_experience or not loading_experience.get("metrics"):
            return None

        crux = {}
        metrics_map = {
            "FIRST_CONTENTFUL_PAINT_MS": "first_contentful_paint",
            "LARGEST_CONTENTFUL_PAINT_MS": "largest_contentful_paint",
            "CUMULATIVE_LAYOUT_SHIFT_SCORE": "cumulative_layout_shift",
            "FIRST_INPUT_DELAY_MS": "first_input_delay"
        }

        for metric_key, metric_name in metrics_map.items():
            metric_data = loading_experience.get("metrics", {}).get(metric_key)
            if metric_data:
                crux[metric_name] = {
                    "category": metric_data.get("category"),
                    "percentile": metric_data.get("percentile"),
                    "distributions": metric_data.get("distributions", [])
                }

        return crux if crux else None


def get_pagespeed_tools(user_id: str, connection_id: Optional[str] = None) -> PageSpeedTools:
    """Get PageSpeedTools instance for specific user/connection.

    Args:
        user_id: User ID for connection lookup
        connection_id: Optional specific connection ID (defaults to productivity)

    Returns:
        PageSpeedTools instance with authenticated credentials
    """
    from app.mcp.google_cloud_mcp_server import load_credentials

    credentials = load_credentials(
        user_id=user_id,
        connection_id=connection_id
    )

    return PageSpeedTools(credentials=credentials)
