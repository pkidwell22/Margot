"""
Scout Service — PageSpeed Insights Monthly Audit Agent

Orchestrates the complete PSI audit workflow:
1. Discover top pages from GA4
2. Run PageSpeed analysis on each page
3. Generate prioritized task list
4. (Sheets/Docs/Email handled by other components)
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Set, Any
import asyncio

from app.services.scout_state import ScoutStateManager, WorkflowStage
from app.services.scout_validator import ScoutValidator, PreflightReport
from app.services.scout_retry import (
    RetryHandler, RetryConfig, BatchProcessor, PartialResult
)
from app.services.scout_history import ScoutHistoryManager, HistoricalComparison
from app.services.scout_report_builder import (
    EnhancedReportBuilder, EnhancedEmailBuilder,
    build_enhanced_report, build_enhanced_email
)
from app.services.scout_logging import (
    ScoutLogger, RunHistoryManager, send_failure_alert, format_duration
)

logger = logging.getLogger(__name__)


class Priority(Enum):
    """Task priority based on PSI scores."""
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


@dataclass
class ScoutConfig:
    """Configuration for a Scout audit run."""
    client_name: str
    base_url: str
    ga4_property_id: str
    spreadsheet_id: str
    report_folder_id: str
    email_recipient: str
    max_pages: int = 10
    strategies: List[str] = field(default_factory=lambda: ["mobile", "desktop"])
    categories: List[str] = field(default_factory=lambda: [
        "PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"
    ])


@dataclass
class Task:
    """A generated task from PSI audit findings (legacy)."""
    task_name: str
    priority: Priority
    comment: str
    source_audit: str
    affected_pages: List[str]
    category: str
    approval: str = "Not Approved"
    status: str = "Not Started"
    est_hours: str = ""
    owner: str = ""
    # Historical context (added for compatibility with TaskDetail)
    is_recurring: bool = False
    months_open: int = 0


@dataclass
class TaskDetail:
    """Rich details extracted from PSI audit."""
    # Primary info
    task_name: str
    priority: Priority
    category: str

    # Resource details
    affected_files: List[Dict[str, Any]] = field(default_factory=list)  # [{url, wastedBytes, wastedMs}]
    affected_pages: List[str] = field(default_factory=list)

    # Impact metrics
    total_savings_bytes: int = 0
    total_savings_ms: int = 0

    # Context
    source_audit: str = ""
    implementation_hint: str = ""
    psi_link: str = ""  # Link to specific audit section

    # Status fields (left blank for user)
    approval: str = "Not Approved"
    status: str = "Not Started"
    est_hours: str = ""
    owner: str = ""

    # Historical context
    is_recurring: bool = False
    months_open: int = 0

    def format_task_name(self) -> str:
        """Format task name with recurring indicator."""
        name = self.task_name
        if self.is_recurring:
            if self.months_open > 1:
                name = f"[Recurring {self.months_open}mo] {name}"
            else:
                name = f"[Recurring] {name}"
        return name

    def format_savings(self) -> str:
        """Format savings for display."""
        parts = []

        if self.total_savings_bytes > 0:
            if self.total_savings_bytes >= 1024 * 1024:
                parts.append(f"{self.total_savings_bytes / (1024 * 1024):.1f} MB")
            elif self.total_savings_bytes >= 1024:
                parts.append(f"{self.total_savings_bytes / 1024:.0f} KB")
            else:
                parts.append(f"{self.total_savings_bytes} bytes")

        if self.total_savings_ms > 0:
            if self.total_savings_ms >= 1000:
                parts.append(f"{self.total_savings_ms / 1000:.1f}s")
            else:
                parts.append(f"{self.total_savings_ms:.0f}ms")

        return " + ".join(parts) if parts else ""

    def format_comment(self) -> str:
        """Format the comment field with all relevant details."""
        parts = []

        # Files section
        if self.affected_files:
            file_summaries = []
            for f in self.affected_files[:5]:  # Limit to 5 files
                name = self._extract_filename(f.get("url", ""))
                size = f.get("wastedBytes") or f.get("totalBytes", 0)
                if size >= 1024:
                    file_summaries.append(f"{name} ({size // 1024} KB)")
                elif name:
                    file_summaries.append(name)

            if file_summaries:
                if len(self.affected_files) > 5:
                    file_summaries.append(f"+{len(self.affected_files) - 5} more")
                parts.append(f"Files: {', '.join(file_summaries)}")

        # Savings section
        savings = self.format_savings()
        if savings:
            parts.append(f"Savings: {savings}")

        # Pages section
        if self.affected_pages:
            if len(self.affected_pages) <= 3:
                pages_str = ", ".join(self.affected_pages)
            else:
                pages_str = f"{', '.join(self.affected_pages[:2])} +{len(self.affected_pages) - 2} more"
            parts.append(f"Pages: {pages_str}")

        return " | ".join(parts)

    def _extract_filename(self, url: str) -> str:
        """Extract readable filename from URL."""
        if not url:
            return ""
        # Remove query params
        url = url.split("?")[0]
        # Get last path segment
        parts = url.rstrip("/").split("/")
        filename = parts[-1] if parts else url
        # Truncate if too long
        if len(filename) > 40:
            filename = filename[:37] + "..."
        return filename


# Audit ID → Task description mapping
AUDIT_TASK_MAP: Dict[str, Dict[str, Any]] = {
    # Performance audits
    "render-blocking-resources": {
        "task": "Remove render-blocking CSS/JS resources",
        "category": "PERFORMANCE"
    },
    "unused-css-rules": {
        "task": "Remove unused CSS rules",
        "category": "PERFORMANCE",
        "include_savings": True
    },
    "unused-javascript": {
        "task": "Remove unused JavaScript",
        "category": "PERFORMANCE",
        "include_savings": True
    },
    "uses-webp-images": {
        "task": "Convert images to WebP format",
        "category": "PERFORMANCE",
        "include_savings": True
    },
    "uses-optimized-images": {
        "task": "Optimize image compression",
        "category": "PERFORMANCE",
        "include_savings": True
    },
    "uses-responsive-images": {
        "task": "Implement responsive images with srcset",
        "category": "PERFORMANCE"
    },
    "offscreen-images": {
        "task": "Implement lazy loading for offscreen images",
        "category": "PERFORMANCE",
        "include_savings": True
    },
    "unminified-css": {
        "task": "Minify CSS files",
        "category": "PERFORMANCE",
        "include_savings": True
    },
    "unminified-javascript": {
        "task": "Minify JavaScript files",
        "category": "PERFORMANCE",
        "include_savings": True
    },
    "uses-text-compression": {
        "task": "Enable text compression (gzip/brotli)",
        "category": "PERFORMANCE",
        "include_savings": True
    },
    "uses-long-cache-ttl": {
        "task": "Implement efficient cache policy for static assets",
        "category": "PERFORMANCE"
    },
    "total-byte-weight": {
        "task": "Reduce total page weight",
        "category": "PERFORMANCE",
        "include_savings": True
    },
    "dom-size": {
        "task": "Reduce DOM size",
        "category": "PERFORMANCE"
    },
    "bootup-time": {
        "task": "Reduce JavaScript execution time",
        "category": "PERFORMANCE"
    },
    "mainthread-work-breakdown": {
        "task": "Minimize main thread work",
        "category": "PERFORMANCE"
    },
    "third-party-summary": {
        "task": "Reduce impact of third-party code",
        "category": "PERFORMANCE"
    },
    "largest-contentful-paint-element": {
        "task": "Optimize Largest Contentful Paint (LCP) element",
        "category": "PERFORMANCE"
    },
    "layout-shift-elements": {
        "task": "Fix Cumulative Layout Shift (CLS) issues",
        "category": "PERFORMANCE"
    },
    "long-tasks": {
        "task": "Break up long JavaScript tasks",
        "category": "PERFORMANCE"
    },
    "uses-rel-preconnect": {
        "task": "Add preconnect hints for required origins",
        "category": "PERFORMANCE"
    },
    "uses-rel-preload": {
        "task": "Preload key requests",
        "category": "PERFORMANCE"
    },
    "font-display": {
        "task": "Use font-display: swap for web fonts",
        "category": "PERFORMANCE"
    },
    "server-response-time": {
        "task": "Reduce server response time (TTFB)",
        "category": "PERFORMANCE"
    },
    "redirects": {
        "task": "Eliminate redirect chains",
        "category": "PERFORMANCE"
    },
    "efficient-animated-content": {
        "task": "Use video formats for animated content",
        "category": "PERFORMANCE"
    },
    "duplicated-javascript": {
        "task": "Remove duplicate JavaScript modules",
        "category": "PERFORMANCE"
    },
    "legacy-javascript": {
        "task": "Avoid serving legacy JavaScript to modern browsers",
        "category": "PERFORMANCE"
    },

    # Accessibility audits
    "color-contrast": {
        "task": "Fix color contrast accessibility issues",
        "category": "ACCESSIBILITY"
    },
    "image-alt": {
        "task": "Add alt text to images",
        "category": "ACCESSIBILITY"
    },
    "link-name": {
        "task": "Add descriptive text to links",
        "category": "ACCESSIBILITY"
    },
    "button-name": {
        "task": "Add accessible names to buttons",
        "category": "ACCESSIBILITY"
    },
    "html-has-lang": {
        "task": "Add lang attribute to html element",
        "category": "ACCESSIBILITY"
    },
    "document-title": {
        "task": "Add document title",
        "category": "ACCESSIBILITY"
    },
    "meta-viewport": {
        "task": "Fix viewport meta tag for accessibility",
        "category": "ACCESSIBILITY"
    },
    "heading-order": {
        "task": "Fix heading hierarchy order",
        "category": "ACCESSIBILITY"
    },
    "label": {
        "task": "Add labels to form elements",
        "category": "ACCESSIBILITY"
    },
    "tabindex": {
        "task": "Fix tabindex values for keyboard navigation",
        "category": "ACCESSIBILITY"
    },
    "aria-roles": {
        "task": "Fix invalid ARIA roles",
        "category": "ACCESSIBILITY"
    },
    "aria-required-attr": {
        "task": "Add required ARIA attributes",
        "category": "ACCESSIBILITY"
    },

    # SEO audits
    "meta-description": {
        "task": "Add/improve meta descriptions",
        "category": "SEO"
    },
    "crawlable-anchors": {
        "task": "Fix non-crawlable links",
        "category": "SEO"
    },
    "hreflang": {
        "task": "Implement hreflang for international pages",
        "category": "SEO"
    },
    "canonical": {
        "task": "Add canonical URLs",
        "category": "SEO"
    },
    "robots-txt": {
        "task": "Fix robots.txt issues",
        "category": "SEO"
    },
    "structured-data": {
        "task": "Add/fix structured data markup",
        "category": "SEO"
    },
    "http-status-code": {
        "task": "Fix HTTP status code issues",
        "category": "SEO"
    },
    "is-crawlable": {
        "task": "Fix page crawlability issues",
        "category": "SEO"
    },
    "link-text": {
        "task": "Use descriptive link text",
        "category": "SEO"
    },
    "plugins": {
        "task": "Avoid browser plugins (Flash, etc.)",
        "category": "SEO"
    },
    "tap-targets": {
        "task": "Fix tap target sizing for mobile",
        "category": "SEO"
    },
    "viewport": {
        "task": "Configure viewport for mobile",
        "category": "SEO"
    },

    # Best Practices audits
    "is-on-https": {
        "task": "Enable HTTPS",
        "category": "BEST_PRACTICES"
    },
    "uses-http2": {
        "task": "Upgrade to HTTP/2",
        "category": "BEST_PRACTICES"
    },
    "uses-passive-event-listeners": {
        "task": "Use passive event listeners for scroll performance",
        "category": "BEST_PRACTICES"
    },
    "no-document-write": {
        "task": "Remove document.write() calls",
        "category": "BEST_PRACTICES"
    },
    "geolocation-on-start": {
        "task": "Request geolocation permission on user gesture",
        "category": "BEST_PRACTICES"
    },
    "notification-on-start": {
        "task": "Request notification permission on user gesture",
        "category": "BEST_PRACTICES"
    },
    "deprecations": {
        "task": "Replace deprecated APIs",
        "category": "BEST_PRACTICES"
    },
    "errors-in-console": {
        "task": "Fix browser console errors",
        "category": "BEST_PRACTICES"
    },
    "valid-source-maps": {
        "task": "Fix invalid source maps",
        "category": "BEST_PRACTICES"
    },
    "image-aspect-ratio": {
        "task": "Fix image aspect ratio issues",
        "category": "BEST_PRACTICES"
    },
    "image-size-responsive": {
        "task": "Serve appropriately sized images",
        "category": "BEST_PRACTICES"
    },
    "inspector-issues": {
        "task": "Fix issues detected by Chrome DevTools",
        "category": "BEST_PRACTICES"
    },
    "csp-xss": {
        "task": "Implement Content Security Policy",
        "category": "BEST_PRACTICES"
    },
}

# Page paths to exclude from audit
EXCLUDED_PATHS = [
    "/cart",
    "/checkout",
    "/account",
    "/login",
    "/register",
    "/search",
    "/api/",
    "/thank-you",
    "/order-confirmation",
    "/wishlist",
    "/compare",
    "/password",
    "/reset",
    "/my-account",
    "/orders",
    "/addresses",
]


# Implementation hints for common audits
IMPLEMENTATION_HINTS: Dict[str, str] = {
    # Performance audits
    "unused-css-rules": "Consider PurgeCSS, uncss, or Chrome DevTools Coverage tab to identify unused selectors",
    "unused-javascript": "Use code splitting, tree shaking, or analyze with webpack-bundle-analyzer",
    "render-blocking-resources": "Inline critical CSS, defer non-critical JS with async/defer attributes",
    "offscreen-images": "Add loading='lazy' to img tags or use Intersection Observer API",
    "uses-webp-images": "Use <picture> element with WebP source and fallback, or serve via CDN with auto-format",
    "uses-optimized-images": "Compress images with tools like ImageOptim, Squoosh, or Sharp",
    "uses-responsive-images": "Add srcset and sizes attributes to img tags for different viewport widths",
    "unminified-css": "Run through cssnano, clean-css, or enable in your build tool (webpack, vite)",
    "unminified-javascript": "Use terser, uglify-js, or enable minification in your bundler",
    "uses-text-compression": "Enable gzip/brotli in nginx, Apache, or CDN settings",
    "uses-long-cache-ttl": "Set Cache-Control headers with max-age >= 1 year for static assets with hashed filenames",
    "bootup-time": "Break up long scripts, use web workers, defer non-critical initialization",
    "mainthread-work-breakdown": "Move heavy computation to web workers, optimize CSS selectors, reduce layout thrashing",
    "server-response-time": "Check database queries, add caching layer (Redis/Memcached), optimize backend code",
    "redirects": "Update links to final URLs, consolidate redirect chains, avoid redirect loops",
    "dom-size": "Use virtualization for long lists (react-window), simplify nested structures, lazy load content",
    "largest-contentful-paint-element": "Preload LCP image, optimize server response, reduce render-blocking resources",
    "layout-shift-elements": "Set explicit width/height on images and embeds, reserve space for dynamic content",
    "third-party-summary": "Load third-party scripts async, delay until user interaction, consider self-hosting",
    "font-display": "Add font-display: swap to @font-face rules, preload critical fonts with rel='preload'",
    "uses-rel-preconnect": "Add <link rel='preconnect'> for third-party origins used early in page load",
    "uses-rel-preload": "Preload critical resources (fonts, hero images) with <link rel='preload'>",
    "total-byte-weight": "Reduce page weight by optimizing images, removing unused code, using compression",
    "long-tasks": "Break up long JavaScript tasks into smaller chunks, use requestIdleCallback",
    "efficient-animated-content": "Replace GIFs with video formats (MP4, WebM) for large animations",
    "duplicated-javascript": "Check for duplicate modules in bundle, use webpack deduplication plugins",
    "legacy-javascript": "Use module/nomodule pattern, add browserslist config to avoid transpiling for modern browsers",

    # Accessibility audits
    "color-contrast": "Ensure text/background ratio meets WCAG AA (4.5:1 normal, 3:1 large text)",
    "image-alt": "Add descriptive alt text to images, use alt='' for decorative images",
    "link-name": "Add descriptive text to links, avoid 'click here' or 'read more' alone",
    "button-name": "Add visible text or aria-label to buttons, ensure icons have labels",
    "html-has-lang": "Add lang attribute to <html> element (e.g., lang='en')",
    "document-title": "Add unique, descriptive <title> element to each page",
    "meta-viewport": "Ensure viewport meta tag doesn't disable user scaling",
    "heading-order": "Use h1 once per page, follow sequential order (h1→h2→h3), don't skip levels",
    "label": "Add <label> elements to all form inputs with matching for/id attributes",
    "tabindex": "Avoid positive tabindex values, use 0 or -1 only",
    "aria-roles": "Ensure ARIA roles are valid and used correctly on appropriate elements",
    "aria-required-attr": "Add all required ARIA attributes when using ARIA roles",

    # SEO audits
    "meta-description": "Add unique meta description 150-160 characters, include target keywords",
    "crawlable-anchors": "Ensure links use <a href> with valid URLs, avoid JavaScript-only navigation",
    "hreflang": "Add hreflang link elements for international/multilingual pages",
    "canonical": "Add <link rel='canonical'> to specify preferred URL for duplicate content",
    "robots-txt": "Ensure robots.txt doesn't block important pages, test with Google Search Console",
    "structured-data": "Add JSON-LD structured data for products, reviews, organizations, etc.",
    "http-status-code": "Ensure pages return 200 status, fix 404/500 errors",
    "is-crawlable": "Remove noindex meta tag or X-Robots-Tag header if page should be indexed",
    "link-text": "Use descriptive anchor text that indicates link destination",
    "plugins": "Replace Flash/Java applets with HTML5 alternatives",
    "tap-targets": "Ensure touch targets are at least 48x48px with 8px spacing between",
    "viewport": "Add <meta name='viewport' content='width=device-width, initial-scale=1'>",

    # Best Practices audits
    "is-on-https": "Enable HTTPS with valid SSL certificate, redirect HTTP to HTTPS",
    "uses-http2": "Upgrade server to support HTTP/2, configure properly in nginx/Apache",
    "uses-passive-event-listeners": "Add {passive: true} to touchstart/wheel event listeners",
    "no-document-write": "Replace document.write() with modern DOM methods (appendChild, innerHTML)",
    "geolocation-on-start": "Request geolocation only after user interaction, not on page load",
    "notification-on-start": "Request notification permission only after user action",
    "deprecations": "Replace deprecated APIs with modern alternatives, check MDN for current APIs",
    "errors-in-console": "Fix JavaScript errors shown in browser console, check error tracking tools",
    "valid-source-maps": "Ensure source maps are valid and accessible for debugging",
    "image-aspect-ratio": "Set explicit width/height attributes on images to prevent layout shifts",
    "image-size-responsive": "Serve appropriately sized images for device, use srcset for responsive images",
    "inspector-issues": "Address issues flagged in Chrome DevTools Issues panel",
    "csp-xss": "Implement Content Security Policy headers to prevent XSS attacks",
}


class RichTaskExtractor:
    """Extract rich task details from PSI audit data."""

    def __init__(self, base_url: str):
        self.base_url = base_url

    def extract_task(
        self,
        audit_id: str,
        audit_config: Dict,
        findings: List[Dict]
    ) -> TaskDetail:
        """
        Extract rich task details from audit findings.

        Args:
            audit_id: PSI audit identifier
            audit_config: Mapping config from AUDIT_TASK_MAP
            findings: List of findings across pages

        Returns:
            TaskDetail with rich information
        """
        # Collect all affected files across findings
        all_files = []
        total_bytes = 0
        total_ms = 0
        affected_pages = set()
        worst_score = 1.0

        for finding in findings:
            affected_pages.add(finding["page"])
            worst_score = min(worst_score, finding.get("score", 1.0))

            details = finding.get("details", {})

            # Extract savings
            if "overallSavingsBytes" in details:
                total_bytes += details["overallSavingsBytes"]
            if "overallSavingsMs" in details:
                total_ms += details["overallSavingsMs"]

            # Extract file details from items
            items = details.get("items", [])
            for item in items:
                file_info = self._extract_file_info(item, audit_id)
                if file_info:
                    # Dedupe by URL
                    if not any(f.get("url") == file_info.get("url") for f in all_files):
                        all_files.append(file_info)

        # Sort files by wasted bytes (largest first)
        all_files.sort(key=lambda x: x.get("wastedBytes", 0), reverse=True)

        # Build task name with savings
        task_name = audit_config["task"]
        savings_str = self._format_savings_inline(total_bytes, total_ms)
        if savings_str:
            task_name = f"{task_name} ({savings_str})"

        # Generate PSI link
        # Format: https://pagespeed.web.dev/analysis?url=URL#audit-id
        first_page = list(affected_pages)[0] if affected_pages else "/"
        encoded_url = f"{self.base_url.rstrip('/')}{first_page}"
        psi_link = f"https://pagespeed.web.dev/analysis?url={encoded_url}#{audit_id}"

        return TaskDetail(
            task_name=task_name,
            priority=self._score_to_priority(worst_score),
            category=audit_config["category"],
            affected_files=all_files,
            affected_pages=list(affected_pages),
            total_savings_bytes=total_bytes,
            total_savings_ms=total_ms,
            source_audit=audit_id,
            implementation_hint=IMPLEMENTATION_HINTS.get(audit_id, ""),
            psi_link=psi_link
        )

    def _extract_file_info(self, item: Dict, audit_id: str) -> Optional[Dict]:
        """Extract file information from audit item."""
        file_info = {}

        # Common URL field (try different field names)
        url = item.get("url")
        if not url:
            source = item.get("source")
            if isinstance(source, dict):
                url = source.get("url")
            elif isinstance(source, str):
                url = source
        if url:
            file_info["url"] = url

        # Byte savings (multiple field names)
        for field_name in ["wastedBytes", "totalBytes", "transferSize"]:
            if field_name in item:
                file_info["wastedBytes"] = item[field_name]
                break

        # Time savings
        if "wastedMs" in item:
            file_info["wastedMs"] = item["wastedMs"]

        # For render-blocking, include blocking time
        if "wastedMs" in item and audit_id == "render-blocking-resources":
            file_info["blockingTime"] = item["wastedMs"]

        # For third-party, include entity name
        if "entity" in item:
            file_info["entity"] = item["entity"]

        return file_info if file_info.get("url") else None

    def _format_savings_inline(self, bytes_saved: int, ms_saved: int) -> str:
        """Format savings for inline display in task name."""
        if bytes_saved >= 1024 * 1024:
            return f"{bytes_saved / (1024 * 1024):.1f} MB savings"
        elif bytes_saved >= 1024:
            return f"{bytes_saved // 1024} KB savings"
        elif ms_saved >= 1000:
            return f"{ms_saved / 1000:.1f}s savings"
        elif ms_saved > 0:
            return f"{ms_saved:.0f}ms savings"
        elif bytes_saved > 0:
            return f"{bytes_saved} bytes savings"
        return ""

    def _score_to_priority(self, score: float) -> Priority:
        """Convert PSI score (0-1) to priority."""
        if score < 0.5:
            return Priority.HIGH
        elif score < 0.75:
            return Priority.MEDIUM
        else:
            return Priority.LOW


class ScoutService:
    """
    PageSpeed Insights audit service.

    Discovers top pages, analyzes with PSI, generates prioritized tasks.
    """

    def __init__(
        self,
        config: ScoutConfig,
        mcp_client: Any,
        state_dir: str = "data/scout/state",
        dry_run: bool = False
    ):
        """
        Initialize Scout service.

        Args:
            config: Audit configuration
            mcp_client: MCP client for tool invocation
            state_dir: Directory for state persistence
            dry_run: If True, skip all write operations (Sheets/Drive/Gmail)
        """
        self.config = config
        self.mcp_client = mcp_client
        self.dry_run = dry_run
        self.state_manager = ScoutStateManager(state_dir=state_dir)

        if dry_run:
            logger.info("[SCOUT] DRY-RUN MODE - No writes will be performed")

        # Configure retry behavior
        self.retry_config = RetryConfig(
            max_attempts=3,
            base_delay=2.0,
            max_delay=60.0,
            psi_rate_limit_delay=100.0
        )

        # PSI rate limiting: 25 requests per 100 seconds
        # With 2 strategies per page, we need ~4 seconds between pages
        self.batch_processor = BatchProcessor(
            retry_config=self.retry_config,
            rate_limit_delay=4.0
        )

        # Historical tracking
        self.history_manager = ScoutHistoryManager()
        self.comparison: Optional[HistoricalComparison] = None

        # Run logging and observability
        self._run_id = str(uuid.uuid4())[:8]
        self.scout_logger: Optional[ScoutLogger] = None
        self.run_history = RunHistoryManager()

        # Results stored during run
        self.discovered_pages: List[str] = []
        self.page_scores: Dict[str, Dict] = {}
        self.tasks: List[TaskDetail] = []
        self.audit_findings: Dict[str, List[Dict]] = {}  # audit_id -> [findings]
        self.failed_pages: List[Dict] = []  # Track failed page analyses

    async def discover_top_pages(self) -> List[str]:
        """
        Query GA4 for top pages by sessions in the last 30 days.

        Returns:
            List of page paths (e.g., ["/", "/collections/all", "/products/gate-123"])
        """
        logger.info(f"[SCOUT] Discovering top pages for {self.config.client_name}")

        # Query GA4 for top pages
        result = await self.mcp_client.call_tool(
            "run_report",
            property_id=self.config.ga4_property_id,
            dimensions=["pagePath"],
            metrics=["sessions", "screenPageViews", "engagementRate"],
            date_ranges=[{
                "start_date": "30daysAgo",
                "end_date": "yesterday"
            }],
            limit=50,  # Get extra to account for exclusions
            order_bys=[{
                "metric": {"metric_name": "sessions"},
                "desc": True
            }]
        )

        # Parse results and filter excluded paths
        pages = []
        rows = result.get("rows", [])

        for row in rows:
            page_path = row.get("dimensionValues", [{}])[0].get("value", "")

            # Skip excluded paths
            if self._should_exclude_path(page_path):
                logger.debug(f"[SCOUT] Excluding path: {page_path}")
                continue

            pages.append(page_path)

            if len(pages) >= self.config.max_pages:
                break

        logger.info(f"[SCOUT] Found {len(pages)} pages to analyze")
        return pages

    def _should_exclude_path(self, path: str) -> bool:
        """Check if path should be excluded from audit."""
        path_lower = path.lower()
        return any(excluded.lower() in path_lower for excluded in EXCLUDED_PATHS)

    async def analyze_pages(self, pages: List[str]) -> PartialResult:
        """
        Run PageSpeed Insights on each page with retry and partial results.

        Args:
            pages: List of page paths to analyze

        Returns:
            PartialResult with successful and failed analyses
        """
        logger.info(f"[SCOUT] Analyzing {len(pages)} pages with PageSpeed Insights")

        async def analyze_single_page(page_path: str) -> Dict:
            """Analyze a single page (both strategies)."""
            full_url = f"{self.config.base_url.rstrip('/')}{page_path}"
            results = {}

            for strategy in self.config.strategies:
                logger.info(f"[SCOUT] Analyzing {full_url} ({strategy})")

                result = await self.mcp_client.call_tool(
                    "pagespeed_run_analysis",
                    url=full_url,
                    strategy=strategy,
                    categories=self.config.categories
                )

                # PageSpeedTools returns pre-parsed format:
                # - categories: dict of category -> score (already 0-100)
                # - opportunities: list of optimization opportunities
                # - diagnostics: list of diagnostic findings
                categories = result.get("categories", {})

                # Normalize category keys and build scores dict
                scores = {}
                for cat_id, score in categories.items():
                    normalized_id = cat_id.upper().replace("-", "_")
                    scores[normalized_id] = score

                # Extract opportunities and diagnostics
                audits = {}
                opportunities = result.get("opportunities", [])
                for opp in opportunities:
                    audit_id = opp.get("id")
                    if not audit_id:
                        continue

                    # Convert score from 0-100 to 0-1 for priority calculation
                    score = opp.get("score", 0) / 100.0

                    audits[audit_id] = {
                        "score": score,
                        "title": opp.get("title"),
                        "description": opp.get("description"),
                        "displayValue": opp.get("display_value"),
                        "numericValue": None,
                        "details": {}
                    }

                # Extract diagnostics (score=0 failures)
                diagnostics = result.get("diagnostics", [])
                for diag in diagnostics:
                    audit_id = diag.get("id")
                    if not audit_id or audit_id in audits:
                        continue

                    audits[audit_id] = {
                        "score": 0,
                        "title": diag.get("title"),
                        "description": diag.get("description"),
                        "displayValue": None,
                        "numericValue": None,
                        "details": {}
                    }

                results[strategy] = {
                    "scores": scores,
                    "audits": audits
                }

                # Small delay between strategies for same page
                await asyncio.sleep(0.5)

            return {"page": page_path, "url": full_url, "results": results}

        # Process all pages with retry and partial results
        batch_result = await self.batch_processor.process_batch(
            items=pages,
            processor=analyze_single_page,
            item_name=lambda p: p
        )

        # Store successful results
        for item in batch_result.successful:
            page_data = item["result"]
            page_path = page_data["page"]
            full_url = page_data["url"]

            for strategy, data in page_data["results"].items():
                key = f"{page_path}:{strategy}"
                self.page_scores[key] = {
                    "page": page_path,
                    "url": full_url,
                    "strategy": strategy,
                    "categories": data["scores"],
                    "audits": data["audits"]
                }

                # Track audit findings for task generation
                for audit_id, audit_data in data["audits"].items():
                    if audit_id not in self.audit_findings:
                        self.audit_findings[audit_id] = []
                    self.audit_findings[audit_id].append({
                        "page": page_path,
                        "strategy": strategy,
                        "score": audit_data.get("score"),
                        "displayValue": audit_data.get("displayValue"),
                        "details": audit_data.get("details", {})
                    })

        # Track failures
        self.failed_pages = batch_result.failed

        # Log summary
        if batch_result.has_failures:
            logger.warning(
                f"[SCOUT] Analysis partially complete: {batch_result.summary()}"
            )
            for failure in batch_result.failed:
                logger.warning(f"[SCOUT] Failed: {failure['item']} - {failure['error']}")
        else:
            logger.info(f"[SCOUT] Analysis complete: {batch_result.summary()}")

        return batch_result

    def generate_tasks(self) -> List[TaskDetail]:
        """
        Generate prioritized task list with rich details and historical context.

        Returns:
            List of TaskDetail objects with full context
        """
        logger.info(f"[SCOUT] Generating tasks from {len(self.audit_findings)} audit types")

        extractor = RichTaskExtractor(self.config.base_url)
        self.tasks = []

        for audit_id, findings in self.audit_findings.items():
            if audit_id not in AUDIT_TASK_MAP:
                logger.debug(f"[SCOUT] No task mapping for audit: {audit_id}")
                continue

            task = extractor.extract_task(
                audit_id=audit_id,
                audit_config=AUDIT_TASK_MAP[audit_id],
                findings=findings
            )
            self.tasks.append(task)

        # Load historical comparison
        current_issues = list(self.audit_findings.keys())
        avg_scores = self._calculate_avg_scores()

        self.comparison = self.history_manager.get_comparison(
            self.config.client_name,
            avg_scores,
            current_issues
        )

        # Add recurring flag to tasks based on history
        for task in self.tasks:
            issue_history = self.history_manager.get_issue_history(
                self.config.client_name,
                task.source_audit
            )
            if issue_history and issue_history.is_recurring:
                task.is_recurring = True
                task.months_open = issue_history.months_open

        # Sort by priority (High first, then Medium, then Low)
        # Within same priority, recurring issues come first
        priority_order = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}
        self.tasks.sort(key=lambda t: (priority_order[t.priority], not t.is_recurring))

        recurring_count = len([t for t in self.tasks if t.is_recurring])
        logger.info(f"[SCOUT] Generated {len(self.tasks)} tasks ({recurring_count} recurring)")
        return self.tasks

    def _score_to_priority(self, score: float) -> Priority:
        """Convert PSI score (0-1) to priority."""
        if score < 0.5:
            return Priority.HIGH
        elif score < 0.75:
            return Priority.MEDIUM
        else:
            return Priority.LOW

    def _calculate_total_savings(self, findings: List[Dict]) -> Optional[str]:
        """Calculate total savings from audit findings."""
        total_bytes = 0
        total_ms = 0

        for finding in findings:
            details = finding.get("details", {})

            # Check for byte savings
            if "overallSavingsBytes" in details:
                total_bytes += details["overallSavingsBytes"]

            # Check for time savings
            if "overallSavingsMs" in details:
                total_ms += details["overallSavingsMs"]

        if total_bytes > 0:
            if total_bytes >= 1024 * 1024:
                return f"{total_bytes / (1024 * 1024):.1f} MB savings"
            elif total_bytes >= 1024:
                return f"{total_bytes / 1024:.0f} KB savings"
            else:
                return f"{total_bytes} bytes savings"
        elif total_ms > 0:
            if total_ms >= 1000:
                return f"{total_ms / 1000:.1f}s savings"
            else:
                return f"{total_ms:.0f}ms savings"

        return None

    def _calculate_avg_scores(self) -> Dict[str, int]:
        """Calculate average scores across mobile pages."""
        mobile_scores = [
            data["categories"]
            for key, data in self.page_scores.items()
            if data["strategy"] == "mobile"
        ]

        if not mobile_scores:
            return {}

        return {
            "PERFORMANCE": round(sum(s.get("PERFORMANCE", 0) for s in mobile_scores) / len(mobile_scores)),
            "SEO": round(sum(s.get("SEO", 0) for s in mobile_scores) / len(mobile_scores)),
            "ACCESSIBILITY": round(sum(s.get("ACCESSIBILITY", 0) for s in mobile_scores) / len(mobile_scores)),
            "BEST_PRACTICES": round(sum(s.get("BEST_PRACTICES", 0) for s in mobile_scores) / len(mobile_scores))
        }

    def get_summary_stats(self) -> Dict:
        """Get summary statistics for the audit."""
        high_count = len([t for t in self.tasks if t.priority == Priority.HIGH])
        medium_count = len([t for t in self.tasks if t.priority == Priority.MEDIUM])
        low_count = len([t for t in self.tasks if t.priority == Priority.LOW])

        # Calculate average scores (mobile only for primary metric)
        mobile_scores = [
            data["categories"]
            for key, data in self.page_scores.items()
            if data["strategy"] == "mobile"
        ]

        avg_performance = sum(s.get("PERFORMANCE", 0) for s in mobile_scores) / len(mobile_scores) if mobile_scores else 0
        avg_seo = sum(s.get("SEO", 0) for s in mobile_scores) / len(mobile_scores) if mobile_scores else 0
        avg_accessibility = sum(s.get("ACCESSIBILITY", 0) for s in mobile_scores) / len(mobile_scores) if mobile_scores else 0
        avg_best_practices = sum(s.get("BEST_PRACTICES", 0) for s in mobile_scores) / len(mobile_scores) if mobile_scores else 0

        # Count recurring tasks
        recurring_count = len([t for t in self.tasks if t.is_recurring])

        stats = {
            "client_name": self.config.client_name,
            "pages_analyzed": len(set(d["page"] for d in self.page_scores.values())),
            "total_tasks": len(self.tasks),
            "high_priority": high_count,
            "medium_priority": medium_count,
            "low_priority": low_count,
            "recurring_tasks": recurring_count,
            "avg_performance": round(avg_performance),
            "avg_seo": round(avg_seo),
            "avg_accessibility": round(avg_accessibility),
            "avg_best_practices": round(avg_best_practices),
            # Failure tracking
            "failed_pages": len(self.failed_pages),
            "failed_page_list": [f["item"] for f in self.failed_pages]
        }

        # Add historical comparison if available
        if self.comparison and self.comparison.has_previous:
            stats["comparison"] = {
                "previous_date": self.comparison.previous_date,
                "score_trends": [
                    {
                        "category": t.category,
                        "current": t.current,
                        "previous": t.previous,
                        "delta": t.delta,
                        "direction": t.direction.value,
                        "display": t.format()
                    }
                    for t in self.comparison.score_trends
                ],
                "new_issues": len(self.comparison.new_issues),
                "resolved_issues": len(self.comparison.resolved_issues),
                "recurring_issues": len(self.comparison.recurring_issues)
            }

        return stats

    # ========================================
    # Report Generation
    # ========================================

    async def create_report_document(self) -> Dict[str, Any]:
        """
        Create Google Doc report in client folder.

        Returns:
            Dict with id, name, webViewLink
        """
        from datetime import datetime
        import tempfile
        import os

        now = datetime.now()
        doc_name = f"{self.config.client_name} PSI Report — {now.strftime('%B %Y')}"

        logger.info(f"[SCOUT] Creating report document: {doc_name}")

        # Build HTML content
        html_content = self._build_report_html()

        # Save to temp file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as f:
            f.write(html_content)
            temp_path = f.name

        try:
            # Upload with Google Docs MIME type → auto-converts
            result = await self.mcp_client.call_tool(
                "drive_upload_file",
                file_path=temp_path,
                name=doc_name,
                parent_folder_id=self.config.report_folder_id,
                mime_type="application/vnd.google-apps.document"
            )

            logger.info(f"[SCOUT] Report created: {result.get('webViewLink')}")

            return {
                "id": result["id"],
                "name": result["name"],
                "webViewLink": result["webViewLink"]
            }
        finally:
            # Clean up temp file
            os.unlink(temp_path)

    def _build_report_html(self) -> str:
        """
        Build HTML content for Google Doc report using enhanced builder.

        Returns:
            HTML string with professional styling, score cards, and trends
        """
        stats = self.get_summary_stats()

        # Use the enhanced report builder
        return build_enhanced_report(
            client_name=self.config.client_name,
            summary_stats=stats,
            tasks=self.tasks,
            comparison=self.comparison,
            page_scores=self.page_scores
        )

    def _build_report_html_legacy(self) -> str:
        """
        Build HTML content for Google Doc report (legacy version).

        Returns:
            HTML string with professional styling
        """
        from datetime import datetime

        now = datetime.now()
        stats = self.get_summary_stats()

        # Build scores table rows
        score_rows = self._build_score_table_rows()

        # Build high priority list
        high_priority_html = self._build_high_priority_list()

        # Build category breakdown
        category_breakdown = self._build_category_breakdown()

        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {{
            font-family: 'Google Sans', Arial, sans-serif;
            max-width: 800px;
            margin: 0 auto;
            padding: 40px;
            color: #202124;
            line-height: 1.6;
        }}

        .header {{
            border-bottom: 3px solid #1a73e8;
            padding-bottom: 20px;
            margin-bottom: 30px;
        }}

        .client-name {{
            font-size: 32px;
            font-weight: 500;
            color: #202124;
            margin: 0;
        }}

        .report-title {{
            font-size: 18px;
            color: #5f6368;
            margin: 5px 0 0 0;
        }}

        .summary-box {{
            background: linear-gradient(135deg, #e8f0fe 0%, #f1f3f4 100%);
            padding: 25px;
            border-radius: 12px;
            margin: 25px 0;
            display: flex;
            flex-wrap: wrap;
            gap: 20px;
        }}

        .metric {{
            flex: 1;
            min-width: 120px;
            text-align: center;
        }}

        .metric-value {{
            font-size: 36px;
            font-weight: 500;
            color: #1a73e8;
        }}

        .metric-value.high {{
            color: #d93025;
        }}

        .metric-value.medium {{
            color: #f9ab00;
        }}

        .metric-value.low {{
            color: #1e8e3e;
        }}

        .metric-label {{
            font-size: 12px;
            color: #5f6368;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}

        h2 {{
            color: #202124;
            font-size: 20px;
            font-weight: 500;
            margin: 35px 0 15px 0;
            padding-bottom: 8px;
            border-bottom: 1px solid #e8eaed;
        }}

        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 15px 0;
            font-size: 14px;
        }}

        th {{
            background-color: #f8f9fa;
            font-weight: 500;
            text-align: left;
            padding: 12px;
            border-bottom: 2px solid #e8eaed;
        }}

        td {{
            padding: 12px;
            border-bottom: 1px solid #e8eaed;
        }}

        tr:hover {{
            background-color: #f8f9fa;
        }}

        .score {{
            font-weight: 500;
            text-align: center;
        }}

        .score-good {{
            color: #1e8e3e;
        }}

        .score-needs-improvement {{
            color: #f9ab00;
        }}

        .score-poor {{
            color: #d93025;
        }}

        .priority-list {{
            list-style: none;
            padding: 0;
        }}

        .priority-list li {{
            padding: 12px 15px;
            margin: 8px 0;
            background: #fce8e6;
            border-left: 4px solid #d93025;
            border-radius: 4px;
        }}

        .priority-list li strong {{
            color: #c5221f;
        }}

        .category-pills {{
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            margin: 15px 0;
        }}

        .category-pill {{
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 13px;
            font-weight: 500;
        }}

        .category-pill.performance {{
            background: #e8f0fe;
            color: #1967d2;
        }}

        .category-pill.accessibility {{
            background: #fef7e0;
            color: #e37400;
        }}

        .category-pill.seo {{
            background: #e6f4ea;
            color: #137333;
        }}

        .category-pill.best-practices {{
            background: #f3e8fd;
            color: #8430ce;
        }}

        .cta-box {{
            background: #1a73e8;
            color: white;
            padding: 20px;
            border-radius: 8px;
            margin: 25px 0;
            text-align: center;
        }}

        .cta-box a {{
            color: white;
            text-decoration: underline;
        }}

        .methodology {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            margin: 25px 0;
        }}

        .methodology ul {{
            margin: 10px 0;
            padding-left: 20px;
        }}

        .methodology li {{
            margin: 5px 0;
        }}

        .footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #e8eaed;
            color: #5f6368;
            font-size: 12px;
            text-align: center;
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1 class="client-name">{self.config.client_name}</h1>
        <p class="report-title">PageSpeed Insights Audit Report — {now.strftime('%B %Y')}</p>
    </div>

    <div class="summary-box">
        <div class="metric">
            <div class="metric-value">{stats['pages_analyzed']}</div>
            <div class="metric-label">Pages Analyzed</div>
        </div>
        <div class="metric">
            <div class="metric-value">{stats['total_tasks']}</div>
            <div class="metric-label">Issues Found</div>
        </div>
        <div class="metric">
            <div class="metric-value high">{stats['high_priority']}</div>
            <div class="metric-label">High Priority</div>
        </div>
        <div class="metric">
            <div class="metric-value medium">{stats['medium_priority']}</div>
            <div class="metric-label">Medium Priority</div>
        </div>
        <div class="metric">
            <div class="metric-value low">{stats['low_priority']}</div>
            <div class="metric-label">Low Priority</div>
        </div>
    </div>

    <h2>Overall Scores (Mobile)</h2>
    <table>
        <thead>
            <tr>
                <th>Page</th>
                <th>Performance</th>
                <th>SEO</th>
                <th>Accessibility</th>
                <th>Best Practices</th>
            </tr>
        </thead>
        <tbody>
            {score_rows}
        </tbody>
    </table>

    <h2>Average Scores</h2>
    <div class="category-pills">
        <span class="category-pill performance">Performance: {stats['avg_performance']}</span>
        <span class="category-pill seo">SEO: {stats['avg_seo']}</span>
        <span class="category-pill accessibility">Accessibility: {stats['avg_accessibility']}</span>
        <span class="category-pill best-practices">Best Practices: {stats['avg_best_practices']}</span>
    </div>

    <h2>High Priority Issues</h2>
    {high_priority_html}

    <h2>Issues by Category</h2>
    {category_breakdown}

    <div class="cta-box">
        <strong>View Full Task List</strong><br>
        <a href="https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}">Open in Google Sheets →</a>
    </div>

    <div class="methodology">
        <strong>Methodology</strong>
        <ul>
            <li><strong>Data Source:</strong> Google Analytics 4 (last 30 days)</li>
            <li><strong>Analysis:</strong> Google PageSpeed Insights API v5</li>
            <li><strong>Strategies:</strong> Mobile + Desktop</li>
            <li><strong>Categories:</strong> Performance, SEO, Accessibility, Best Practices</li>
        </ul>
    </div>

    <div class="footer">
        Report generated by Scout | Mountain Meadow Systems<br>
        {now.strftime('%Y-%m-%d %H:%M:%S')}
    </div>
</body>
</html>"""

        return html

    def _build_score_table_rows(self) -> str:
        """Build HTML table rows for page scores."""
        rows = []

        for key, data in self.page_scores.items():
            if data["strategy"] != "mobile":
                continue

            cats = data.get("categories", {})
            page = data["page"]
            if len(page) > 40:
                page = page[:37] + "..."

            perf = cats.get("PERFORMANCE", "N/A")
            seo = cats.get("SEO", "N/A")
            a11y = cats.get("ACCESSIBILITY", "N/A")
            bp = cats.get("BEST_PRACTICES", "N/A")

            rows.append(f"""
            <tr>
                <td>{page}</td>
                <td class="score {self._score_class(perf)}">{perf}</td>
                <td class="score {self._score_class(seo)}">{seo}</td>
                <td class="score {self._score_class(a11y)}">{a11y}</td>
                <td class="score {self._score_class(bp)}">{bp}</td>
            </tr>
            """)

        return "\n".join(rows)

    def _score_class(self, score) -> str:
        """Get CSS class for score value."""
        if score == "N/A":
            return ""
        if score >= 90:
            return "score-good"
        elif score >= 50:
            return "score-needs-improvement"
        else:
            return "score-poor"

    def _build_high_priority_list(self) -> str:
        """Build HTML list of high priority issues."""
        high_tasks = [t for t in self.tasks if t.priority == Priority.HIGH][:5]

        if not high_tasks:
            return "<p>No high priority issues found. Great job!</p>"

        items = []
        for task in high_tasks:
            items.append(f"<li><strong>{task.task_name}</strong></li>")

        return f'<ol class="priority-list">{"".join(items)}</ol>'

    def _build_category_breakdown(self) -> str:
        """Build category breakdown summary."""
        categories = {"PERFORMANCE": 0, "ACCESSIBILITY": 0, "SEO": 0, "BEST_PRACTICES": 0}

        for task in self.tasks:
            if task.category in categories:
                categories[task.category] += 1

        items = []
        for cat, count in categories.items():
            if count > 0:
                cat_name = cat.replace("_", " ").title()
                items.append(f"<li>{cat_name}: {count} issue(s)</li>")

        return f"<ul>{''.join(items)}</ul>" if items else "<p>No issues categorized.</p>"

    # ========================================
    # Email Summary
    # ========================================

    async def send_summary_email(self, doc_id: str, doc_name: str) -> Dict[str, Any]:
        """
        Send summary email with PDF attachment.

        Args:
            doc_id: Google Doc ID for PDF export
            doc_name: Document name for attachment filename

        Returns:
            Dict with email id and thread id
        """
        from datetime import datetime
        import tempfile
        import base64
        import os

        now = datetime.now()
        logger.info(f"[SCOUT] Sending summary email to {self.config.email_recipient}")

        # Step 1: Export Google Doc as PDF
        pdf_result = await self.mcp_client.call_tool(
            "drive_export_google_doc",
            file_id=doc_id,
            format="pdf"
        )

        # PDF content is base64 encoded
        pdf_content = pdf_result.get("content")

        # Save to temp file
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', delete=False) as f:
            f.write(base64.b64decode(pdf_content))
            pdf_path = f.name

        try:
            # Step 2: Build email content
            html_body = self._build_email_html(doc_id)

            # Step 3: Send email with attachment
            subject = f"[Scout] {self.config.client_name} PSI Audit — {now.strftime('%B %Y')}"

            result = await self.mcp_client.call_tool(
                "gmail_send_message",
                to=[self.config.email_recipient],  # Must be a list
                subject=subject,
                body=html_body,
                is_html=True,
                attachments=[{
                    "path": pdf_path,
                    "filename": f"{doc_name}.pdf"
                }]
            )

            logger.info(f"[SCOUT] Email sent: {result.get('id')}")

            return result

        finally:
            # Clean up temp file
            os.unlink(pdf_path)

    def _build_email_html(self, doc_id: str) -> str:
        """
        Build HTML email body with enhanced visual summary.

        Args:
            doc_id: Google Doc ID for link

        Returns:
            HTML string with visual score summary and trend indicators
        """
        stats = self.get_summary_stats()

        # Build URLs
        doc_url = f"https://docs.google.com/document/d/{doc_id}"
        sheet_url = f"https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}"

        # Use the enhanced email builder
        return build_enhanced_email(
            client_name=self.config.client_name,
            summary_stats=stats,
            comparison=self.comparison,
            doc_url=doc_url,
            sheet_url=sheet_url
        )

    def _build_email_html_legacy(self, doc_id: str) -> str:
        """
        Build HTML email body with summary (legacy version).

        Args:
            doc_id: Google Doc ID for link

        Returns:
            HTML string
        """
        from datetime import datetime

        now = datetime.now()
        stats = self.get_summary_stats()

        # Build high priority list
        high_tasks = [t for t in self.tasks if t.priority == Priority.HIGH][:3]
        high_priority_items = ""
        if high_tasks:
            for task in high_tasks:
                high_priority_items += f"<li>{task.task_name}</li>"
        else:
            high_priority_items = "<li>No high priority issues found</li>"

        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
        }}

        h1 {{
            color: #1a73e8;
            font-size: 24px;
            margin-bottom: 20px;
        }}

        .stats-grid {{
            display: table;
            width: 100%;
            margin: 20px 0;
            border-collapse: collapse;
        }}

        .stat-row {{
            display: table-row;
        }}

        .stat-cell {{
            display: table-cell;
            padding: 15px;
            text-align: center;
            border: 1px solid #e0e0e0;
            width: 33%;
        }}

        .stat-value {{
            font-size: 28px;
            font-weight: bold;
            color: #1a73e8;
        }}

        .stat-value.high {{
            color: #d93025;
        }}

        .stat-label {{
            font-size: 12px;
            color: #666;
            text-transform: uppercase;
        }}

        h2 {{
            color: #333;
            font-size: 18px;
            margin-top: 25px;
            margin-bottom: 10px;
        }}

        .key-findings {{
            background: #f5f5f5;
            padding: 15px;
            border-radius: 8px;
            margin: 15px 0;
        }}

        .key-findings ul {{
            margin: 10px 0;
            padding-left: 20px;
        }}

        .key-findings li {{
            margin: 5px 0;
        }}

        .cta-button {{
            display: inline-block;
            background: #1a73e8;
            color: white !important;
            padding: 12px 24px;
            text-decoration: none;
            border-radius: 4px;
            margin: 5px 10px 5px 0;
            font-weight: 500;
        }}

        .cta-secondary {{
            background: #f1f3f4;
            color: #333 !important;
        }}

        .footer {{
            margin-top: 30px;
            padding-top: 15px;
            border-top: 1px solid #e0e0e0;
            font-size: 12px;
            color: #666;
        }}

        .attachment-note {{
            background: #e8f0fe;
            padding: 10px 15px;
            border-radius: 4px;
            margin: 15px 0;
            font-size: 14px;
        }}
    </style>
</head>
<body>
    <h1>{self.config.client_name} PageSpeed Audit — {now.strftime('%B %Y')}</h1>

    <p>Hi,</p>

    <p>The monthly PageSpeed Insights audit for <strong>{self.config.client_name}</strong> is complete.</p>

    <div class="stats-grid">
        <div class="stat-row">
            <div class="stat-cell">
                <div class="stat-value">{stats['pages_analyzed']}</div>
                <div class="stat-label">Pages Analyzed</div>
            </div>
            <div class="stat-cell">
                <div class="stat-value">{stats['total_tasks']}</div>
                <div class="stat-label">Issues Found</div>
            </div>
            <div class="stat-cell">
                <div class="stat-value high">{stats['high_priority']}</div>
                <div class="stat-label">High Priority</div>
            </div>
        </div>
    </div>

    <div class="key-findings">
        <h2 style="margin-top: 0;">Key Findings</h2>
        <ul>
            <li><strong>Performance:</strong> Average score of {stats['avg_performance']} (mobile)</li>
            <li><strong>SEO:</strong> Average score of {stats['avg_seo']}</li>
            <li><strong>Accessibility:</strong> Average score of {stats['avg_accessibility']}</li>
        </ul>
    </div>

    <h2>Top Priority Issues</h2>
    <ol>
        {high_priority_items}
    </ol>

    <p style="margin-top: 25px;">
        <a href="https://docs.google.com/document/d/{doc_id}" class="cta-button">View Full Report</a>
        <a href="https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}" class="cta-button cta-secondary">View Task List</a>
    </p>

    <div class="attachment-note">
        PDF report attached for offline reference
    </div>

    <div class="footer">
        Report generated by Scout | Mountain Meadow Systems<br>
        {now.strftime('%Y-%m-%d %H:%M:%S')}
    </div>
</body>
</html>"""

        return html

    # ========================================
    # Main Workflow (with Checkpoint Support)
    # ========================================

    async def run_monthly_audit(
        self,
        resume: bool = True,
        skip_validation: bool = False,
        alert_recipient: Optional[str] = None,
        dry_run: Optional[bool] = None
    ) -> Dict:
        """
        Execute complete monthly audit workflow with checkpoint support.

        Args:
            resume: If True, attempt to resume from last checkpoint
            skip_validation: If True, skip pre-flight validation
            alert_recipient: Email for failure alerts (optional)
            dry_run: Override instance dry_run setting (if not None)

        Returns:
            Dict with run results

        Raises:
            ValueError: If pre-flight validation fails
        """
        # Determine dry-run mode (method param overrides instance setting)
        is_dry_run = dry_run if dry_run is not None else self.dry_run

        # Initialize structured logger for this run
        self.scout_logger = ScoutLogger(
            client_name=self.config.client_name,
            run_id=self._run_id
        )

        mode_str = " (DRY-RUN)" if is_dry_run else ""
        self.scout_logger.info("Run", f"Starting monthly audit{mode_str} (run_id={self._run_id})")

        # Pre-flight validation (skip if resuming from checkpoint)
        is_resuming = resume and self.state_manager.can_resume(self.config.client_name)

        if not skip_validation and not is_resuming:
            self.scout_logger.info("Preflight", "Running pre-flight validation...")
            report = await self._run_preflight()

            if not report.passed:
                raise ValueError(
                    f"Pre-flight validation failed:\n{report.summary()}"
                )

            if report.warnings:
                for warning in report.warnings:
                    self.scout_logger.warning("Preflight", warning)

        try:
            # Check for resumable state
            if is_resuming:
                self.scout_logger.info("Resume", "Resuming previous run")
                self.state_manager.load_state(self.config.client_name)
                self._restore_from_checkpoints()
            else:
                self.state_manager.start_new_run(self.config.client_name)

            # Stage 1: GA4 Discovery
            if not self.state_manager.should_skip_stage(WorkflowStage.GA4_COMPLETE):
                with self.scout_logger.stage("GA4 Discovery") as stage:
                    await self._stage_ga4_discovery()
                    stage.items_processed = len(self.discovered_pages)
            else:
                self.scout_logger.info("GA4 Discovery", "Skipping (already complete)")

            # Stage 2: PSI Analysis
            if not self.state_manager.should_skip_stage(WorkflowStage.PSI_COMPLETE):
                with self.scout_logger.stage("PSI Analysis") as stage:
                    await self._stage_psi_analysis()
                    stage.items_processed = len(self.page_scores)
                    stage.details["failed_pages"] = len(self.failed_pages)
            else:
                self.scout_logger.info("PSI Analysis", "Skipping (already complete)")

            # Stage 3: Task Generation
            if not self.state_manager.should_skip_stage(WorkflowStage.TASKS_COMPLETE):
                with self.scout_logger.stage("Task Generation") as stage:
                    self._stage_task_generation()
                    stage.items_processed = len(self.tasks)
                    stage.details["recurring"] = len([t for t in self.tasks if t.is_recurring])
            else:
                self.scout_logger.info("Task Generation", "Skipping (already complete)")

            # Stage 4: Sheets Update
            if not self.state_manager.should_skip_stage(WorkflowStage.SHEETS_COMPLETE):
                if is_dry_run:
                    self.scout_logger.info("Sheets Update", "SKIPPED (dry-run mode)")
                    # Create mock checkpoint data for dry-run
                    self.state_manager.checkpoint(WorkflowStage.SHEETS_COMPLETE, {
                        "sheet_name": "DRY-RUN-SHEET",
                        "dry_run": True
                    })
                else:
                    with self.scout_logger.stage("Sheets Update"):
                        await self._stage_sheets_update()
            else:
                self.scout_logger.info("Sheets Update", "Skipping (already complete)")

            # Stage 5: Doc Creation
            if not self.state_manager.should_skip_stage(WorkflowStage.DOC_COMPLETE):
                if is_dry_run:
                    self.scout_logger.info("Doc Creation", "SKIPPED (dry-run mode)")
                    # Create mock checkpoint data for dry-run
                    self.state_manager.checkpoint(WorkflowStage.DOC_COMPLETE, {
                        "doc_id": "DRY-RUN-DOC-ID",
                        "doc_url": f"https://docs.google.com/document/d/DRY-RUN-DOC-ID/edit",
                        "dry_run": True
                    })
                else:
                    with self.scout_logger.stage("Doc Creation"):
                        await self._stage_doc_creation()
            else:
                self.scout_logger.info("Doc Creation", "Skipping (already complete)")

            # Stage 6: Email
            if not self.state_manager.should_skip_stage(WorkflowStage.EMAIL_COMPLETE):
                if is_dry_run:
                    self.scout_logger.info("Email Send", "SKIPPED (dry-run mode)")
                    # Create mock checkpoint data for dry-run
                    self.state_manager.checkpoint(WorkflowStage.EMAIL_COMPLETE, {
                        "message_id": "DRY-RUN-MESSAGE-ID",
                        "dry_run": True
                    })
                else:
                    with self.scout_logger.stage("Email Send"):
                        await self._stage_email_send()
            else:
                self.scout_logger.info("Email Send", "Skipping (already complete)")

            # Record to history before marking complete
            self._finalize_audit()

            # Mark complete
            self.state_manager.mark_complete()

            # Build result
            stats = self.get_summary_stats()
            doc_data = self.state_manager.get_checkpoint_data(WorkflowStage.DOC_COMPLETE) or {}
            sheet_data = self.state_manager.get_checkpoint_data(WorkflowStage.SHEETS_COMPLETE) or {}
            email_data = self.state_manager.get_checkpoint_data(WorkflowStage.EMAIL_COMPLETE) or {}

            result = {
                "success": True,
                "dry_run": is_dry_run,
                "run_id": self._run_id,
                "client": self.config.client_name,
                "pages_analyzed": stats["pages_analyzed"],
                "tasks_generated": stats["total_tasks"],
                "high_priority": stats["high_priority"],
                "medium_priority": stats["medium_priority"],
                "low_priority": stats["low_priority"],
                "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}" + (" (DRY-RUN)" if is_dry_run else ""),
                "report_url": doc_data.get("doc_url", "") + (" (DRY-RUN)" if is_dry_run and doc_data.get("doc_url") else ""),
                "sheet_name": sheet_data.get("sheet_name", ""),
                "email_id": email_data.get("message_id", "")
            }

            # Complete logging and save to history
            run_metrics = self.scout_logger.complete(
                success=True,
                summary=stats
            )
            self.run_history.save_run(run_metrics)

            return result

        except Exception as e:
            logger.exception(f"[SCOUT] Workflow failed: {e}")
            self.state_manager.mark_failed(str(e))

            # Complete logging with failure
            if self.scout_logger:
                run_metrics = self.scout_logger.complete(
                    success=False,
                    error=str(e)
                )
                self.run_history.save_run(run_metrics)

                # Send failure alert if configured
                if alert_recipient:
                    await send_failure_alert(
                        mcp_client=self.mcp_client,
                        client_name=self.config.client_name,
                        run_id=self._run_id,
                        error=str(e),
                        recipient=alert_recipient
                    )

            raise

    def _finalize_audit(self) -> None:
        """Record audit to history after successful completion."""
        from datetime import datetime

        audit_date = datetime.now().strftime("%Y-%m")
        avg_scores = self._calculate_avg_scores()
        issue_ids = list(self.audit_findings.keys())

        self.history_manager.record_audit(
            self.config.client_name,
            audit_date,
            avg_scores,
            issue_ids
        )

        logger.info(f"[SCOUT] Recorded audit to history: {len(issue_ids)} issues, scores={avg_scores}")

    async def _stage_ga4_discovery(self) -> None:
        """Stage 1: Discover top pages from GA4."""
        logger.info("[SCOUT] Stage 1: GA4 Discovery")

        self.discovered_pages = await self.discover_top_pages()
        logger.info(f"[SCOUT] Found {len(self.discovered_pages)} pages to analyze")

        self.state_manager.checkpoint(
            WorkflowStage.GA4_COMPLETE,
            {"pages": self.discovered_pages}
        )

    async def _stage_psi_analysis(self) -> None:
        """Stage 2: Run PageSpeed Insights analysis."""
        logger.info("[SCOUT] Stage 2: PSI Analysis")

        batch_result = await self.analyze_pages(self.discovered_pages)

        # Serialize page_scores for checkpoint (including failure info)
        self.state_manager.checkpoint(
            WorkflowStage.PSI_COMPLETE,
            {
                "page_scores": self.page_scores,
                "audit_findings": self.audit_findings,
                "failed_pages": self.failed_pages,
                "success_rate": batch_result.success_rate
            }
        )

    def _stage_task_generation(self) -> None:
        """Stage 3: Generate tasks from audit findings."""
        logger.info("[SCOUT] Stage 3: Task Generation")

        self.tasks = self.generate_tasks()
        logger.info(f"[SCOUT] Generated {len(self.tasks)} tasks")

        # Serialize tasks for checkpoint
        tasks_data = [
            {
                "task_name": t.task_name,
                "priority": t.priority.value,
                "category": t.category,
                "implementation_hint": t.implementation_hint,
                "total_savings_bytes": t.total_savings_bytes,
                "total_savings_ms": t.total_savings_ms,
                "affected_pages": t.affected_pages,
                "source_audit": t.source_audit
            }
            for t in self.tasks
        ]

        self.state_manager.checkpoint(
            WorkflowStage.TASKS_COMPLETE,
            {"tasks": tasks_data, "task_count": len(self.tasks)}
        )

    async def _stage_sheets_update(self) -> None:
        """Stage 4: Update Google Sheets."""
        logger.info("[SCOUT] Stage 4: Sheets Update")

        sheet_result = await self._update_spreadsheet()

        self.state_manager.checkpoint(
            WorkflowStage.SHEETS_COMPLETE,
            {
                "sheet_name": sheet_result.get("sheet_name"),
                "sheet_url": f"https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}"
            }
        )

    async def _stage_doc_creation(self) -> None:
        """Stage 5: Create Google Doc report."""
        logger.info("[SCOUT] Stage 5: Doc Creation")

        doc_result = await self.create_report_document()
        logger.info(f"[SCOUT] Created report: {doc_result['webViewLink']}")

        self.state_manager.checkpoint(
            WorkflowStage.DOC_COMPLETE,
            {
                "doc_id": doc_result["id"],
                "doc_url": doc_result["webViewLink"],
                "doc_name": doc_result["name"]
            }
        )

    async def _stage_email_send(self) -> None:
        """Stage 6: Send summary email."""
        logger.info("[SCOUT] Stage 6: Email Send")

        # Get doc info from previous checkpoint
        doc_data = self.state_manager.get_checkpoint_data(WorkflowStage.DOC_COMPLETE)

        email_result = await self.send_summary_email(
            doc_id=doc_data.get("doc_id"),
            doc_name=doc_data.get("doc_name")
        )

        self.state_manager.checkpoint(
            WorkflowStage.EMAIL_COMPLETE,
            {"message_id": email_result.get("id")}
        )

    def _restore_from_checkpoints(self) -> None:
        """Restore instance state from saved checkpoints."""
        # Restore GA4 data
        ga4_data = self.state_manager.get_checkpoint_data(WorkflowStage.GA4_COMPLETE)
        if ga4_data:
            self.discovered_pages = ga4_data.get("pages", [])
            logger.info(f"[SCOUT] Restored {len(self.discovered_pages)} discovered pages")

        # Restore PSI data
        psi_data = self.state_manager.get_checkpoint_data(WorkflowStage.PSI_COMPLETE)
        if psi_data:
            self.page_scores = psi_data.get("page_scores", {})
            self.audit_findings = psi_data.get("audit_findings", {})
            self.failed_pages = psi_data.get("failed_pages", [])
            logger.info(f"[SCOUT] Restored {len(self.page_scores)} page scores, {len(self.failed_pages)} failed")

        # Restore tasks if available (for resume after sheets/doc/email failure)
        tasks_data = self.state_manager.get_checkpoint_data(WorkflowStage.TASKS_COMPLETE)
        if tasks_data and tasks_data.get("tasks"):
            # Re-generate tasks from audit_findings rather than deserializing
            # This ensures TaskDetail objects are properly created
            if self.audit_findings:
                self.tasks = self.generate_tasks()
                logger.info(f"[SCOUT] Regenerated {len(self.tasks)} tasks from findings")

        logger.info(
            f"[SCOUT] Restored state: {len(self.discovered_pages)} pages, "
            f"{len(self.page_scores)} scores, {len(self.tasks)} tasks"
        )

    async def _run_preflight(self) -> PreflightReport:
        """
        Run pre-flight validation checks.

        Returns:
            PreflightReport with validation results
        """
        validator = ScoutValidator(self.config, self.mcp_client)
        return await validator.validate_all()

    async def _update_spreadsheet(self) -> Dict[str, Any]:
        """
        Update Google Sheet with tasks.

        Returns:
            Dict with sheet_name and status
        """
        from app.services.sheets_formatter import SheetsFormatter, generate_sheet_name

        logger.info(f"[SCOUT] Updating spreadsheet {self.config.spreadsheet_id}")

        formatter = SheetsFormatter(self.config.spreadsheet_id)
        sheet_name = generate_sheet_name()

        # Create new sheet tab
        create_request = formatter.build_create_sheet_request(sheet_name)
        create_result = await self.mcp_client.call_tool(
            "sheets_spreadsheet_batch_update",
            spreadsheet_id=self.config.spreadsheet_id,
            requests=[create_request]
        )

        # Get sheet ID from response
        sheet_id = create_result["replies"][0]["addSheet"]["properties"]["sheetId"]

        # Build formatting requests
        formatting_requests = formatter.build_all_formatting_requests(
            sheet_id=sheet_id,
            task_count=len(self.tasks)
        )

        # Apply formatting
        await self.mcp_client.call_tool(
            "sheets_spreadsheet_batch_update",
            spreadsheet_id=self.config.spreadsheet_id,
            requests=formatting_requests
        )

        # Write header row
        headers = formatter.get_headers()
        await self.mcp_client.call_tool(
            "sheets_update_values",
            spreadsheet_id=self.config.spreadsheet_id,
            range=f"'{sheet_name}'!A1",
            values=[headers]
        )

        # Write task rows using TaskDetail format
        rows = [
            formatter.task_detail_to_row(task)
            for task in self.tasks
        ]

        if rows:
            await self.mcp_client.call_tool(
                "sheets_update_values",
                spreadsheet_id=self.config.spreadsheet_id,
                range=f"'{sheet_name}'!A2",
                values=rows
            )

        logger.info(f"[SCOUT] Created sheet '{sheet_name}' with {len(self.tasks)} tasks")

        return {
            "sheet_name": sheet_name,
            "sheet_id": sheet_id,
            "tasks_written": len(self.tasks)
        }


# Predefined configurations
GATE_DEPOT_CONFIG = ScoutConfig(
    client_name="Gate Depot",
    base_url="https://gatedepot.com",
    ga4_property_id="[CLIENT_PROPERTY_ID]",  # Just the numeric ID, MCP adds "properties/" prefix
    spreadsheet_id="1QY1jpRyD0UypdjgHLM4ubwVVIk7s8OD0tmC9p89hrXk",
    report_folder_id="12ucvIGXipEjExRzaUUjwtySRQBKoKFF0",
    email_recipient="[REDACTED_EMAIL]"
)
