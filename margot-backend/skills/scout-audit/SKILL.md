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
