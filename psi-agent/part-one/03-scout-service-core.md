# Ticket 03: Scout Service Core

## Summary

Create the main `ScoutService` class that orchestrates the complete PageSpeed audit workflow: GA4 discovery → PSI analysis → task generation.

## Problem

Scout needs a central service to:
1. Query GA4 for top pages (excluding cart/checkout/account)
2. Run PageSpeed Insights on each page (mobile + desktop)
3. Map PSI audit findings to actionable tasks
4. Prioritize and deduplicate tasks across pages

## Solution

Create `app/services/scout_service.py` with `ScoutService` class containing the core audit logic.

## Implementation

### File: `app/services/scout_service.py`

```python
"""
Scout Service — PageSpeed Insights Monthly Audit Agent

Orchestrates the complete PSI audit workflow:
1. Discover top pages from GA4
2. Run PageSpeed analysis on each page
3. Generate prioritized task list
4. (Sheets/Docs/Email handled by other components)
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Set, Any
import asyncio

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
    """A generated task from PSI audit findings."""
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


class ScoutService:
    """
    PageSpeed Insights audit service.
    
    Discovers top pages, analyzes with PSI, generates prioritized tasks.
    """
    
    def __init__(self, config: ScoutConfig, mcp_client: Any):
        """
        Initialize Scout service.
        
        Args:
            config: Audit configuration
            mcp_client: MCP client for tool invocation
        """
        self.config = config
        self.mcp_client = mcp_client
        self.page_scores: Dict[str, Dict] = {}
        self.tasks: List[Task] = []
        self.audit_findings: Dict[str, List[Dict]] = {}  # audit_id -> [findings]
    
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
    
    async def analyze_pages(self, pages: List[str]) -> None:
        """
        Run PageSpeed Insights on each page.
        
        Args:
            pages: List of page paths to analyze
        """
        logger.info(f"[SCOUT] Analyzing {len(pages)} pages with PageSpeed Insights")
        
        for page_path in pages:
            full_url = f"{self.config.base_url.rstrip('/')}{page_path}"
            
            for strategy in self.config.strategies:
                logger.info(f"[SCOUT] Analyzing {full_url} ({strategy})")
                
                try:
                    result = await self.mcp_client.call_tool(
                        "pagespeed_analyze",
                        url=full_url,
                        strategy=strategy,
                        categories=self.config.categories
                    )
                    
                    # Store scores
                    key = f"{page_path}:{strategy}"
                    self.page_scores[key] = {
                        "page": page_path,
                        "url": full_url,
                        "strategy": strategy,
                        "categories": {},
                        "audits": {}
                    }
                    
                    # Extract category scores
                    lighthouse = result.get("lighthouseResult", {})
                    categories = lighthouse.get("categories", {})
                    
                    for cat_id, cat_data in categories.items():
                        score = cat_data.get("score", 0)
                        self.page_scores[key]["categories"][cat_id.upper()] = int(score * 100)
                    
                    # Extract audit details
                    audits = lighthouse.get("audits", {})
                    for audit_id, audit_data in audits.items():
                        score = audit_data.get("score")
                        if score is not None and score < 1:
                            # This audit has room for improvement
                            self.page_scores[key]["audits"][audit_id] = {
                                "score": score,
                                "title": audit_data.get("title"),
                                "description": audit_data.get("description"),
                                "displayValue": audit_data.get("displayValue"),
                                "numericValue": audit_data.get("numericValue"),
                                "details": audit_data.get("details", {})
                            }
                            
                            # Track for task generation
                            if audit_id not in self.audit_findings:
                                self.audit_findings[audit_id] = []
                            self.audit_findings[audit_id].append({
                                "page": page_path,
                                "strategy": strategy,
                                "score": score,
                                "displayValue": audit_data.get("displayValue"),
                                "details": audit_data.get("details", {})
                            })
                    
                except Exception as e:
                    logger.error(f"[SCOUT] Error analyzing {full_url} ({strategy}): {e}")
                    # Continue with other pages
    
    def generate_tasks(self) -> List[Task]:
        """
        Generate prioritized task list from audit findings.
        
        Returns:
            List of Task objects
        """
        logger.info(f"[SCOUT] Generating tasks from {len(self.audit_findings)} audit types")
        
        self.tasks = []
        
        for audit_id, findings in self.audit_findings.items():
            if audit_id not in AUDIT_TASK_MAP:
                logger.debug(f"[SCOUT] No task mapping for audit: {audit_id}")
                continue
            
            task_config = AUDIT_TASK_MAP[audit_id]
            
            # Calculate priority based on worst score across all findings
            worst_score = min(f["score"] for f in findings)
            priority = self._score_to_priority(worst_score)
            
            # Get affected pages (deduplicated)
            affected_pages = list(set(f["page"] for f in findings))
            
            # Build task name
            task_name = task_config["task"]
            
            # Include savings if available
            if task_config.get("include_savings"):
                savings = self._calculate_total_savings(findings)
                if savings:
                    task_name = f"{task_name} ({savings})"
            
            # Build comment
            if len(affected_pages) <= 3:
                pages_str = ", ".join(affected_pages)
            else:
                pages_str = f"{', '.join(affected_pages[:3])} (+{len(affected_pages) - 3} more)"
            
            comment = f"Affects {len(affected_pages)} page(s): {pages_str}"
            
            task = Task(
                task_name=task_name,
                priority=priority,
                comment=comment,
                source_audit=audit_id,
                affected_pages=affected_pages,
                category=task_config["category"]
            )
            
            self.tasks.append(task)
        
        # Sort by priority (High first, then Medium, then Low)
        priority_order = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}
        self.tasks.sort(key=lambda t: priority_order[t.priority])
        
        logger.info(f"[SCOUT] Generated {len(self.tasks)} tasks")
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
        
        return {
            "client_name": self.config.client_name,
            "pages_analyzed": len(set(d["page"] for d in self.page_scores.values())),
            "total_tasks": len(self.tasks),
            "high_priority": high_count,
            "medium_priority": medium_count,
            "low_priority": low_count,
            "avg_performance": round(avg_performance),
            "avg_seo": round(avg_seo),
            "avg_accessibility": round(avg_accessibility),
            "avg_best_practices": round(avg_best_practices)
        }


# Predefined configurations
GATE_DEPOT_CONFIG = ScoutConfig(
    client_name="Gate Depot",
    base_url="https://gatedepot.com",
    ga4_property_id="properties/XXXXXXXXX",  # TODO: Look up actual ID
    spreadsheet_id="1QY1jpRyD0UypdjgHLM4ubwVVIk7s8OD0tmC9p89hrXk",
    report_folder_id="12ucvIGXipEjExRzaUUjwtySRQBKoKFF0",
    email_recipient="[REDACTED_EMAIL]"
)
```

## Testing

### File: `tests/test_scout_service.py`

```python
import pytest
from unittest.mock import Mock, AsyncMock, patch
from app.services.scout_service import (
    ScoutService, ScoutConfig, Task, Priority,
    AUDIT_TASK_MAP, EXCLUDED_PATHS
)


class TestScoutConfig:
    def test_default_values(self):
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        
        assert config.max_pages == 10
        assert config.strategies == ["mobile", "desktop"]
        assert "PERFORMANCE" in config.categories


class TestPathExclusion:
    def test_excludes_cart(self):
        service = ScoutService(Mock(), Mock())
        assert service._should_exclude_path("/cart") == True
        assert service._should_exclude_path("/cart/items") == True
    
    def test_excludes_checkout(self):
        service = ScoutService(Mock(), Mock())
        assert service._should_exclude_path("/checkout") == True
        assert service._should_exclude_path("/checkout/shipping") == True
    
    def test_excludes_account(self):
        service = ScoutService(Mock(), Mock())
        assert service._should_exclude_path("/account") == True
        assert service._should_exclude_path("/my-account") == True
    
    def test_allows_product_pages(self):
        service = ScoutService(Mock(), Mock())
        assert service._should_exclude_path("/products/gate-123") == False
        assert service._should_exclude_path("/collections/all") == False
        assert service._should_exclude_path("/") == False


class TestPriorityMapping:
    def test_high_priority(self):
        service = ScoutService(Mock(), Mock())
        assert service._score_to_priority(0.0) == Priority.HIGH
        assert service._score_to_priority(0.49) == Priority.HIGH
    
    def test_medium_priority(self):
        service = ScoutService(Mock(), Mock())
        assert service._score_to_priority(0.5) == Priority.MEDIUM
        assert service._score_to_priority(0.74) == Priority.MEDIUM
    
    def test_low_priority(self):
        service = ScoutService(Mock(), Mock())
        assert service._score_to_priority(0.75) == Priority.LOW
        assert service._score_to_priority(1.0) == Priority.LOW


class TestSavingsCalculation:
    def test_byte_savings_mb(self):
        service = ScoutService(Mock(), Mock())
        findings = [{"details": {"overallSavingsBytes": 1500000}}]
        result = service._calculate_total_savings(findings)
        assert "MB" in result
    
    def test_byte_savings_kb(self):
        service = ScoutService(Mock(), Mock())
        findings = [{"details": {"overallSavingsBytes": 50000}}]
        result = service._calculate_total_savings(findings)
        assert "KB" in result
    
    def test_time_savings_seconds(self):
        service = ScoutService(Mock(), Mock())
        findings = [{"details": {"overallSavingsMs": 2500}}]
        result = service._calculate_total_savings(findings)
        assert "s" in result
    
    def test_no_savings(self):
        service = ScoutService(Mock(), Mock())
        findings = [{"details": {}}]
        result = service._calculate_total_savings(findings)
        assert result is None


class TestTaskGeneration:
    def test_generates_tasks_from_findings(self):
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        service = ScoutService(config, Mock())
        
        # Simulate findings
        service.audit_findings = {
            "unused-css-rules": [
                {"page": "/", "strategy": "mobile", "score": 0.3, "displayValue": "100 KB", "details": {"overallSavingsBytes": 102400}},
                {"page": "/products", "strategy": "mobile", "score": 0.4, "displayValue": "80 KB", "details": {"overallSavingsBytes": 81920}}
            ]
        }
        
        tasks = service.generate_tasks()
        
        assert len(tasks) == 1
        assert tasks[0].priority == Priority.HIGH  # 0.3 < 0.5
        assert "unused CSS" in tasks[0].task_name.lower()
        assert len(tasks[0].affected_pages) == 2
    
    def test_tasks_sorted_by_priority(self):
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        service = ScoutService(config, Mock())
        
        service.audit_findings = {
            "unused-css-rules": [{"page": "/", "strategy": "mobile", "score": 0.8, "displayValue": "", "details": {}}],
            "render-blocking-resources": [{"page": "/", "strategy": "mobile", "score": 0.2, "displayValue": "", "details": {}}],
            "uses-webp-images": [{"page": "/", "strategy": "mobile", "score": 0.6, "displayValue": "", "details": {}}],
        }
        
        tasks = service.generate_tasks()
        
        assert tasks[0].priority == Priority.HIGH
        assert tasks[1].priority == Priority.MEDIUM
        assert tasks[2].priority == Priority.LOW


class TestAuditTaskMap:
    def test_all_mappings_have_required_fields(self):
        for audit_id, config in AUDIT_TASK_MAP.items():
            assert "task" in config, f"Missing 'task' for {audit_id}"
            assert "category" in config, f"Missing 'category' for {audit_id}"
            assert config["category"] in ["PERFORMANCE", "ACCESSIBILITY", "SEO", "BEST_PRACTICES"]
    
    def test_performance_audits_exist(self):
        performance_audits = [k for k, v in AUDIT_TASK_MAP.items() if v["category"] == "PERFORMANCE"]
        assert len(performance_audits) >= 20
    
    def test_accessibility_audits_exist(self):
        a11y_audits = [k for k, v in AUDIT_TASK_MAP.items() if v["category"] == "ACCESSIBILITY"]
        assert len(a11y_audits) >= 10
    
    def test_seo_audits_exist(self):
        seo_audits = [k for k, v in AUDIT_TASK_MAP.items() if v["category"] == "SEO"]
        assert len(seo_audits) >= 10
```

## Acceptance Criteria

- [ ] `ScoutConfig` dataclass with all required fields
- [ ] `ScoutService` class with `discover_top_pages()`, `analyze_pages()`, `generate_tasks()`
- [ ] Path exclusion filters work correctly
- [ ] Priority mapping (score → High/Medium/Low) works correctly
- [ ] Task deduplication across pages
- [ ] Savings calculation (bytes, milliseconds)
- [ ] `AUDIT_TASK_MAP` covers 40+ common PSI audits
- [ ] Unit tests pass with >80% coverage

## Dependencies

None — this is the core service that other tickets build upon.

## Estimated Effort

6 hours
