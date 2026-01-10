# Ticket 01: Rich Task Details

## Summary

Extract detailed, actionable information from PSI responses instead of generic audit names. Tasks should tell developers exactly what to fix, where, and why.

## Problem

Current output:
```
Task: Remove unused CSS rules
Comment: Affects 3 page(s): /, /gates-fencing/steel-driveway-gates, /catalogsearch/result/
```

This tells a developer almost nothing. They have to:
1. Re-run PSI themselves to find which files
2. Guess at the impact
3. Figure out what "remove unused CSS" actually means in their codebase

## Solution

Extract the rich detail that PSI already provides:

```
Task: Remove unused CSS (124 KB potential savings)
Comment: Files: styles.min.css (89 KB unused), slick.css (35 KB unused) | Pages: /, /steel-driveway-gates, /catalogsearch/result/
Hint: Consider using PurgeCSS or uncss to remove unused selectors
```

## Implementation

### Update: `app/services/scout_service.py`

```python
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field


@dataclass
class TaskDetail:
    """Rich details extracted from PSI audit."""
    # Primary info
    task_name: str
    priority: Priority
    category: str
    
    # Resource details
    affected_files: List[Dict[str, Any]]  # [{url, size, wastedBytes, wastedMs}]
    affected_pages: List[str]
    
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


# Implementation hints for common audits
IMPLEMENTATION_HINTS: Dict[str, str] = {
    "unused-css-rules": "Consider PurgeCSS, uncss, or Chrome DevTools Coverage tab to identify unused selectors",
    "unused-javascript": "Use code splitting, tree shaking, or analyze with webpack-bundle-analyzer",
    "render-blocking-resources": "Inline critical CSS, defer non-critical JS with async/defer attributes",
    "offscreen-images": "Add loading='lazy' to img tags or use Intersection Observer API",
    "uses-webp-images": "Use <picture> element with WebP source and fallback, or serve via CDN with auto-format",
    "unminified-css": "Run through cssnano, clean-css, or enable in your build tool (webpack, vite)",
    "unminified-javascript": "Use terser, uglify-js, or enable minification in your bundler",
    "uses-text-compression": "Enable gzip/brotli in nginx, Apache, or CDN settings",
    "uses-long-cache-ttl": "Set Cache-Control headers with max-age >= 1 year for static assets",
    "bootup-time": "Break up long scripts, use web workers, defer non-critical initialization",
    "mainthread-work-breakdown": "Move heavy computation to web workers, optimize CSS selectors",
    "server-response-time": "Check database queries, add caching layer, optimize backend code",
    "redirects": "Update links to final URLs, consolidate redirect chains",
    "dom-size": "Use virtualization for long lists, simplify nested structures",
    "largest-contentful-paint-element": "Preload LCP image, optimize server response, reduce render-blocking resources",
    "layout-shift-elements": "Set explicit width/height on images and embeds, reserve space for dynamic content",
    "third-party-summary": "Load third-party scripts async, delay until user interaction, consider self-hosting",
    "font-display": "Add font-display: swap to @font-face rules, preload critical fonts",
    "uses-rel-preconnect": "Add <link rel='preconnect'> for third-party origins used early in page load",
    "color-contrast": "Ensure text/background ratio meets WCAG AA (4.5:1 normal, 3:1 large text)",
    "image-alt": "Add descriptive alt text, use alt='' for decorative images",
    "heading-order": "Use h1 once per page, follow sequential order (h1→h2→h3)",
    "meta-description": "Add unique meta description 150-160 characters, include target keywords",
    "tap-targets": "Ensure touch targets are at least 48x48px with 8px spacing",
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
        psi_link = f"https://pagespeed.web.dev/analysis?url={self.base_url}{first_page}#{audit_id}"
        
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
        # Different audits structure items differently
        file_info = {}
        
        # Common URL field
        url = item.get("url") or item.get("source", {}).get("url")
        if url:
            file_info["url"] = url
        
        # Byte savings (multiple field names)
        for field in ["wastedBytes", "totalBytes", "transferSize"]:
            if field in item:
                file_info["wastedBytes"] = item[field]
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
```

### Update `generate_tasks()` in ScoutService

```python
def generate_tasks(self) -> List[TaskDetail]:
    """
    Generate prioritized task list with rich details from audit findings.
    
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
    
    # Sort by priority (High first, then Medium, then Low)
    priority_order = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}
    self.tasks.sort(key=lambda t: priority_order[t.priority])
    
    logger.info(f"[SCOUT] Generated {len(self.tasks)} tasks with rich details")
    return self.tasks
```

### Update Sheets Output Format

The sheets formatter needs to handle the new `TaskDetail.format_comment()` output and optionally add hyperlinks:

```python
# In sheets_formatter.py

def format_task_row(self, task: TaskDetail) -> List[Any]:
    """Format a TaskDetail as a spreadsheet row."""
    return [
        task.approval,           # A: Approval dropdown
        task.status,             # B: Status dropdown
        task.priority.value,     # C: Priority dropdown
        task.est_hours,          # D: Est. Hours (blank)
        task.task_name,          # E: Task name with savings
        task.owner,              # F: Owner (blank)
        task.format_comment(),   # G: Rich comment with files/savings/pages
        task.implementation_hint # H: Implementation hint (NEW column)
    ]
```

## Example Output

### Before (Part One)
```
| Task name                 | Comment                                              |
|---------------------------|------------------------------------------------------|
| Remove unused CSS rules   | Affects 3 page(s): /, /steel-driveway-gates, /cat... |
| Minify JavaScript files   | Affects 1 page(s): /                                 |
```

### After (Part Two)
```
| Task name                              | Comment                                                                  | Hint                                    |
|----------------------------------------|--------------------------------------------------------------------------|-----------------------------------------|
| Remove unused CSS (124 KB savings)     | Files: styles.min.css (89 KB), slick.css (35 KB) | Savings: 124 KB | Pages: /, /steel-... | Consider PurgeCSS or uncss to identify... |
| Minify JavaScript files (47 KB savings)| Files: app.bundle.js (47 KB) | Savings: 47 KB | Pages: /                            | Use terser, uglify-js, or enable minif... |
```

## Testing

```python
# tests/test_rich_task_details.py

import pytest
from app.services.scout_service import RichTaskExtractor, TaskDetail, Priority, AUDIT_TASK_MAP


class TestRichTaskExtractor:
    
    def test_extracts_file_details(self):
        extractor = RichTaskExtractor("https://example.com")
        
        findings = [{
            "page": "/",
            "score": 0.4,
            "details": {
                "overallSavingsBytes": 102400,
                "items": [
                    {"url": "https://example.com/styles.min.css", "wastedBytes": 89000},
                    {"url": "https://example.com/slick.css", "wastedBytes": 35000}
                ]
            }
        }]
        
        task = extractor.extract_task(
            "unused-css-rules",
            AUDIT_TASK_MAP["unused-css-rules"],
            findings
        )
        
        assert len(task.affected_files) == 2
        assert task.total_savings_bytes == 102400
        assert "100 KB" in task.task_name or "99 KB" in task.task_name
    
    def test_deduplicates_files_across_pages(self):
        extractor = RichTaskExtractor("https://example.com")
        
        findings = [
            {
                "page": "/",
                "score": 0.5,
                "details": {
                    "items": [{"url": "https://example.com/app.js", "wastedBytes": 50000}]
                }
            },
            {
                "page": "/products",
                "score": 0.5,
                "details": {
                    "items": [{"url": "https://example.com/app.js", "wastedBytes": 50000}]
                }
            }
        ]
        
        task = extractor.extract_task(
            "unused-javascript",
            AUDIT_TASK_MAP["unused-javascript"],
            findings
        )
        
        # Same file appearing on multiple pages should not be duplicated
        assert len(task.affected_files) == 1
        assert len(task.affected_pages) == 2
    
    def test_generates_psi_link(self):
        extractor = RichTaskExtractor("https://gatedepot.com")
        
        findings = [{"page": "/steel-gates", "score": 0.3, "details": {}}]
        
        task = extractor.extract_task(
            "color-contrast",
            AUDIT_TASK_MAP["color-contrast"],
            findings
        )
        
        assert "pagespeed.web.dev" in task.psi_link
        assert "color-contrast" in task.psi_link
    
    def test_includes_implementation_hint(self):
        extractor = RichTaskExtractor("https://example.com")
        
        findings = [{"page": "/", "score": 0.5, "details": {}}]
        
        task = extractor.extract_task(
            "offscreen-images",
            AUDIT_TASK_MAP["offscreen-images"],
            findings
        )
        
        assert "lazy" in task.implementation_hint.lower()


class TestTaskDetailFormatting:
    
    def test_format_comment_with_files(self):
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[
                {"url": "https://example.com/app.js", "wastedBytes": 50000},
                {"url": "https://example.com/vendor.js", "wastedBytes": 30000}
            ],
            affected_pages=["/", "/products"],
            total_savings_bytes=80000
        )
        
        comment = task.format_comment()
        
        assert "Files:" in comment
        assert "app.js" in comment
        assert "Savings:" in comment
        assert "Pages:" in comment
    
    def test_format_comment_truncates_many_files(self):
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[{"url": f"https://example.com/file{i}.js", "wastedBytes": 1000} for i in range(10)],
            affected_pages=["/"]
        )
        
        comment = task.format_comment()
        
        # Should only show 5 files + "more" indicator
        assert "+5 more" in comment
    
    def test_format_savings_bytes(self):
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"],
            total_savings_bytes=1500000  # ~1.5 MB
        )
        
        assert "1.4 MB" in task.format_savings() or "1.5 MB" in task.format_savings()
    
    def test_format_savings_milliseconds(self):
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"],
            total_savings_ms=2500
        )
        
        assert "2.5s" in task.format_savings()
```

## Acceptance Criteria

- [ ] Tasks include specific file names causing issues
- [ ] Savings shown in human-readable format (KB/MB/s)
- [ ] Files deduplicated across pages
- [ ] PSI direct links generated for each audit
- [ ] Implementation hints included for 20+ common audits
- [ ] Comment field has structured format: Files | Savings | Pages
- [ ] Unit tests pass with >90% coverage on extractor

## Dependencies

- Part One complete (core ScoutService)

## Estimated Effort

4 hours
