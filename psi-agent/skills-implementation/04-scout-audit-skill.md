# Ticket 04: Scout Audit Skill

## Summary

Create the core `scout-audit` skill that contains the complete PageSpeed audit workflow instructions. This skill is loaded whenever the coordinator needs to run an audit.

## Problem

The Scout audit workflow is currently hardcoded in `scout_service.py`. To enable runtime modifications, we need to extract the workflow logic into a skill that can be:
1. Edited without code changes
2. Loaded on demand by the coordinator
3. Extended with client-specific variations

## Solution

Create `skills/scout-audit/SKILL.md` containing:
- Complete audit workflow instructions
- Integration points with other skills (config, mappings)
- Reference to executable scripts for deterministic operations

## Implementation

### Directory Structure

```
skills/
└── scout-audit/
    ├── SKILL.md
    ├── scripts/
    │   ├── calculate_priority.py
    │   └── deduplicate_tasks.py
    └── references/
        └── psi_categories.md
```

### File: `skills/scout-audit/SKILL.md`

```markdown
---
name: scout-audit
description: Run PageSpeed Insights audits on client websites. Use when asked to audit a website for performance, accessibility, SEO, or best practices issues. Generates prioritized task lists, reports, and email summaries.
---

# Scout Audit Skill

Scout is a specialized agent for running comprehensive PageSpeed Insights audits on client websites.

## When This Skill Applies

- User asks to "run an audit" or "audit a website"
- User mentions "PageSpeed", "PSI", "performance analysis"
- User asks about "website issues", "performance problems"
- User requests a "monthly report" for a client

## Required Information

Before running an audit, ensure you have:

1. **Client name** — Which client to audit (e.g., "Gate Depot", "Light Exports")
2. **Scope** — Full audit or specific categories
3. **Output preferences** — Report format, email recipients

If any required information is missing, ask the user before proceeding.

## Workflow

### Step 1: Load Client Configuration

Load the appropriate client config skill:
```
load_skill(name="{client}-config")
```

This provides:
- Base URL for the website
- GA4 property ID
- Spreadsheet ID for task tracking
- Report folder ID
- Email recipient(s)

### Step 2: Discover Top Pages

Query GA4 for the client's top pages by sessions:

```
Tool: run_report
Args:
  property_id: {ga4_property_id}
  dimensions: ["pagePath"]
  metrics: ["sessions", "screenPageViews"]
  date_ranges: [{"start_date": "30daysAgo", "end_date": "yesterday"}]
  limit: 50
  order_bys: [{"metric": {"metric_name": "sessions"}, "desc": true}]
```

**Page Exclusions** — Skip these page patterns:
- `/cart`, `/checkout` — Transactional pages
- `/account`, `/login`, `/register` — Auth pages
- `/search`, `/api/` — Utility pages
- `/thank-you`, `/order-confirmation` — Confirmation pages

Target: Top 10 pages after exclusions.

### Step 3: Run PageSpeed Analysis

For each discovered page, run PageSpeed Insights:

```
Tool: pagespeed_analyze
Args:
  url: {base_url}{page_path}
  strategy: "mobile"  # Run for both mobile and desktop
  categories: ["PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"]
```

**Important**: Run mobile first (primary metric), then desktop.

Collect from each result:
- Category scores (0-100)
- Failed audits (score < 1.0)
- Savings estimates (bytes, milliseconds)

### Step 4: Load Audit Mappings

Load the audit-to-task mappings:
```
load_skill(name="audit-mappings")
```

This provides the mapping of PSI audit IDs to human-readable tasks.

### Step 5: Generate Tasks

For each failed audit across all pages:

1. **Map to task** — Use audit-mappings to get task name
2. **Calculate priority** — Based on worst score across pages:
   - Score < 0.5 → **High** priority
   - Score 0.5-0.75 → **Medium** priority  
   - Score ≥ 0.75 → **Low** priority
3. **Aggregate pages** — List all affected pages for each task
4. **Include savings** — If audit has savings data, include in task name

**Deduplication**: Group identical tasks, merge affected pages list.

### Step 6: Create Spreadsheet Tab

Update the client's task tracking spreadsheet:

```
Tool: sheets_batch_update
Args:
  spreadsheet_id: {spreadsheet_id}
  requests: [
    # Add new tab named "YYYY-MM Audit"
    # Populate with task data
    # Apply formatting and dropdowns
  ]
```

Tab structure:
| Task | Priority | Comment | Approval | Status | Est Hours | Owner |
|------|----------|---------|----------|--------|-----------|-------|

### Step 7: Generate Report

Create a Google Doc report in the client's folder:

```
Tool: docs_create
Args:
  title: "{client_name} Website Audit - {month} {year}"
  folder_id: {report_folder_id}
  content: {formatted_report}
```

Report sections:
1. Executive Summary (avg scores, key findings)
2. Performance Issues (High priority first)
3. Accessibility Issues
4. SEO Issues
5. Best Practices Issues
6. Recommendations

### Step 8: Send Email Summary

Send email with report link and summary:

```
Tool: gmail_send
Args:
  to: {email_recipient}
  subject: "{client_name} Monthly Website Audit - {month} {year}"
  body: {formatted_email}
  attachments: [{report_pdf}]
```

## Error Handling

- **GA4 query fails**: Report error, suggest checking property ID
- **PSI timeout**: Retry once, then skip page with note
- **Sheets API error**: Log error, continue with report generation
- **Email fails**: Log error, provide report link in response

## Success Response

After completing the audit, summarize:
1. Pages analyzed
2. Tasks generated (by priority)
3. Average scores (Performance, SEO, Accessibility, Best Practices)
4. Links to spreadsheet and report
5. Email confirmation

## Scripts

### Priority Calculation
Run `scripts/calculate_priority.py` for deterministic priority assignment.

### Task Deduplication
Run `scripts/deduplicate_tasks.py` to merge identical tasks across pages.
```

### File: `skills/scout-audit/scripts/calculate_priority.py`

```python
#!/usr/bin/env python3
"""
Calculate task priority from PSI scores.

Usage:
    python calculate_priority.py <score>
    
Args:
    score: Float between 0.0 and 1.0
    
Output:
    Priority string: "High", "Medium", or "Low"
"""

import sys

def calculate_priority(score: float) -> str:
    """Map PSI score to priority level."""
    if score < 0.5:
        return "High"
    elif score < 0.75:
        return "Medium"
    else:
        return "Low"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: calculate_priority.py <score>", file=sys.stderr)
        sys.exit(1)
    
    try:
        score = float(sys.argv[1])
        if not 0.0 <= score <= 1.0:
            raise ValueError("Score must be between 0.0 and 1.0")
        
        priority = calculate_priority(score)
        print(priority)
        
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
```

### File: `skills/scout-audit/scripts/deduplicate_tasks.py`

```python
#!/usr/bin/env python3
"""
Deduplicate tasks across pages.

Input (stdin): JSON array of task objects
Output (stdout): JSON array of deduplicated tasks

Task object format:
{
    "audit_id": "unused-css-rules",
    "task_name": "Remove unused CSS",
    "page": "/products",
    "score": 0.3,
    "savings_bytes": 102400
}
"""

import json
import sys
from collections import defaultdict


def deduplicate_tasks(tasks: list) -> list:
    """Merge identical tasks, aggregating pages and finding worst score."""
    
    # Group by audit_id
    grouped = defaultdict(lambda: {
        "pages": [],
        "worst_score": 1.0,
        "total_savings_bytes": 0,
        "total_savings_ms": 0
    })
    
    for task in tasks:
        audit_id = task["audit_id"]
        grouped[audit_id]["task_name"] = task.get("task_name", audit_id)
        grouped[audit_id]["pages"].append(task["page"])
        grouped[audit_id]["worst_score"] = min(
            grouped[audit_id]["worst_score"],
            task.get("score", 1.0)
        )
        grouped[audit_id]["total_savings_bytes"] += task.get("savings_bytes", 0)
        grouped[audit_id]["total_savings_ms"] += task.get("savings_ms", 0)
    
    # Convert to output format
    result = []
    for audit_id, data in grouped.items():
        result.append({
            "audit_id": audit_id,
            "task_name": data["task_name"],
            "affected_pages": list(set(data["pages"])),
            "page_count": len(set(data["pages"])),
            "worst_score": data["worst_score"],
            "total_savings_bytes": data["total_savings_bytes"],
            "total_savings_ms": data["total_savings_ms"]
        })
    
    # Sort by worst score (lowest first = highest priority)
    result.sort(key=lambda x: x["worst_score"])
    
    return result


if __name__ == "__main__":
    try:
        input_data = json.load(sys.stdin)
        output_data = deduplicate_tasks(input_data)
        json.dump(output_data, sys.stdout, indent=2)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON input: {e}", file=sys.stderr)
        sys.exit(1)
```

### File: `skills/scout-audit/references/psi_categories.md`

```markdown
# PageSpeed Insights Categories

## Performance (weight: 25%)
Measures how quickly content loads and becomes interactive.

Key metrics:
- First Contentful Paint (FCP)
- Largest Contentful Paint (LCP)
- Total Blocking Time (TBT)
- Cumulative Layout Shift (CLS)
- Speed Index

## Accessibility (weight: 25%)
Evaluates how accessible the page is to users with disabilities.

Categories:
- Color contrast
- ARIA attributes
- Keyboard navigation
- Screen reader compatibility

## Best Practices (weight: 25%)
Checks for modern web development best practices.

Categories:
- HTTPS usage
- Console errors
- Deprecated APIs
- Image aspect ratios

## SEO (weight: 25%)
Evaluates search engine optimization factors.

Categories:
- Meta descriptions
- Crawlability
- Mobile-friendliness
- Structured data
```

## Testing

### Manual Testing

1. Create the skill directory structure
2. Run skill discovery: `refresh_skills()`
3. Verify skill appears in system prompt
4. Test loading: `load_skill("scout-audit")`
5. Verify content includes all workflow steps

### Script Testing

```bash
# Test priority calculation
echo "0.3" | python skills/scout-audit/scripts/calculate_priority.py
# Expected: High

echo "0.6" | python skills/scout-audit/scripts/calculate_priority.py
# Expected: Medium

# Test deduplication
echo '[
  {"audit_id": "unused-css", "task_name": "Remove unused CSS", "page": "/", "score": 0.3},
  {"audit_id": "unused-css", "task_name": "Remove unused CSS", "page": "/products", "score": 0.4}
]' | python skills/scout-audit/scripts/deduplicate_tasks.py
# Expected: Single task with 2 affected pages, worst_score 0.3
```

## Acceptance Criteria

- [ ] `SKILL.md` contains complete audit workflow
- [ ] Frontmatter has valid name and description
- [ ] Workflow references other skills (config, mappings)
- [ ] Clear step-by-step instructions with tool calls
- [ ] Error handling documented
- [ ] Scripts are executable and tested
- [ ] References provide supporting context
- [ ] Skill loads successfully via `load_skill("scout-audit")`

## Dependencies

- Ticket 01: Skills Manager Core
- Ticket 02: System Prompt Integration
- Ticket 03: Skill Loading Tool

## Estimated Effort

3 hours
