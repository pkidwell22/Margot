# BROWSER-012: PageSpeed Insights Analysis Skill

**Priority**: Medium-High  
**Branch**: `browser-skills`  
**Estimated Effort**: 4-6 hours  
**Dependencies**: BROWSER-008, Google Sheets integration

---

## Summary

Create a skill for running PageSpeed Insights analyses on URLs and updating a spreadsheet with categorized issues (High/Medium/Low priority). Supports two modes:
1. **API Mode** (preferred): Uses existing `pagespeed_tools.py` for fast, reliable results
2. **Browser Mode** (fallback): Automates web.dev/measure when API unavailable

---

## Problem Evidence

From user testing without skill:
- Agent clicked random elements waiting for reports
- Didn't understand the loading/analysis phase
- Failed to extract structured data from results
- No clear workflow for spreadsheet updates

---

## Architecture

### Dual-Mode Approach

```
┌─────────────────────────────────────────────────────────────┐
│                    PSI Analysis Skill                        │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─────────────────┐     ┌─────────────────────────────┐   │
│  │  API Mode       │     │  Browser Mode (Fallback)    │   │
│  │  (Preferred)    │     │                             │   │
│  │                 │     │  web.dev/measure            │   │
│  │  pagespeed_     │     │  pagespeed.web.dev          │   │
│  │  tools.py       │     │                             │   │
│  └────────┬────────┘     └──────────────┬──────────────┘   │
│           │                             │                   │
│           └──────────┬──────────────────┘                   │
│                      ▼                                      │
│           ┌─────────────────────┐                          │
│           │  Result Parser      │                          │
│           │  (Standardized)     │                          │
│           └──────────┬──────────┘                          │
│                      ▼                                      │
│           ┌─────────────────────┐                          │
│           │  Issue Categorizer  │                          │
│           │  High/Medium/Low    │                          │
│           └──────────┬──────────┘                          │
│                      ▼                                      │
│           ┌─────────────────────┐                          │
│           │  Spreadsheet Writer │                          │
│           │  (Google Sheets)    │                          │
│           └─────────────────────┘                          │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## Skill File: `skills/pagespeed_insights.md`

```markdown
# Skill: PageSpeed Insights Analysis

## Overview
Run PageSpeed Insights analysis on URLs and export categorized results to a spreadsheet.

---

## Mode Selection

### API Mode (Preferred)
Use when:
- User has Google Cloud credentials configured
- Analyzing multiple URLs (faster, no rate limits from browser)
- Need structured data reliably

Tool: `pagespeed_run_analysis` (from pagespeed_tools.py)

### Browser Mode (Fallback)
Use when:
- API not configured
- Need to see visual report
- Debugging specific issues

Site: https://pagespeed.web.dev/ or https://web.dev/measure/

---

## API Mode Workflow

### Step 1: Run Analysis
```python
result = pagespeed_tools.run_analysis(
    url="https://example.com",
    strategy="mobile",  # or "desktop"
    categories=["PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"]
)
```

### Step 2: Parse Results
Extract from result:
- `categories`: Scores for each category (0-100)
- `metrics`: Core Web Vitals (LCP, FID, CLS, etc.)
- `opportunities`: Optimization suggestions with savings
- `diagnostics`: Additional insights

### Step 3: Categorize Issues
See CATEGORIZATION_RULES below.

### Step 4: Update Spreadsheet
Write to Google Sheets with standardized format.

---

## Browser Mode Workflow

### Step 1: Navigate
```
1. Go to https://pagespeed.web.dev/
2. Verify: Page loaded, input field visible
```

### Step 2: Enter URL
```
1. Find URL input field:
   - Input with placeholder containing "Enter a web page URL"
   - Or input[type="url"]
   
2. Clear existing text
3. Type target URL
4. Press Enter or click "Analyze" button
```

### Step 3: Wait for Analysis
**CRITICAL**: This is where agents fail without guidance.

```
Analysis takes 30-90 seconds. DO NOT:
- Click random elements
- Refresh the page
- Navigate away

DO:
- Wait for progress indicator to complete
- Look for score circles to appear
- Maximum wait: 120 seconds

Detection of completion:
- Performance score circle visible (shows 0-100)
- "Opportunities" section appears
- URL in results matches analyzed URL
```

### Step 4: Extract Results
```
After analysis completes:

1. Performance Score:
   - Large number in colored circle
   - Green (90-100), Orange (50-89), Red (0-49)

2. Core Web Vitals:
   - LCP (Largest Contentful Paint): Look for "LCP" label
   - FID/INP (First Input Delay/Interaction to Next Paint)
   - CLS (Cumulative Layout Shift)
   
3. Opportunities:
   - Each has title and estimated savings
   - E.g., "Eliminate render-blocking resources - 2.1s"
   
4. Diagnostics:
   - Additional issues without time savings
   - E.g., "Image elements do not have explicit width and height"
```

### Step 5: Expand Details (if needed)
```
For detailed recommendations:
1. Click on opportunity/diagnostic title
2. Wait for expansion
3. Extract specific elements/files mentioned
```

---

## Categorization Rules

### Priority Assignment

```
HIGH Priority (Fix immediately):
- Performance score < 50
- LCP > 4.0s
- CLS > 0.25
- INP > 500ms
- Any "Eliminate render-blocking resources" opportunity
- "Reduce unused JavaScript" > 500KB
- "Reduce unused CSS" > 100KB

MEDIUM Priority (Fix soon):
- Performance score 50-89
- LCP 2.5-4.0s
- CLS 0.1-0.25
- INP 200-500ms
- Image optimization opportunities
- Cache policy issues
- Font loading issues

LOW Priority (Nice to have):
- Performance score 90+
- Minor opportunities (< 0.5s savings)
- Best practice warnings
- Accessibility improvements (unless critical)
```

### Category Mapping

```python
ISSUE_PRIORITY = {
    # High
    "eliminate-render-blocking-resources": "HIGH",
    "reduce-unused-javascript": "HIGH",  # if > 500KB
    "reduce-unused-css": "HIGH",  # if > 100KB
    "server-response-time": "HIGH",  # if > 600ms
    "largest-contentful-paint": "HIGH",  # if > 4s
    
    # Medium
    "uses-optimized-images": "MEDIUM",
    "uses-webp-images": "MEDIUM",
    "efficient-animated-content": "MEDIUM",
    "uses-long-cache-ttl": "MEDIUM",
    "font-display": "MEDIUM",
    
    # Low
    "uses-rel-preconnect": "LOW",
    "uses-rel-preload": "LOW",
    "unminified-css": "LOW",
    "unminified-javascript": "LOW",
}
```

---

## Spreadsheet Format

### Sheet Structure

| Column | Description | Example |
|--------|-------------|---------|
| A | URL | https://example.com |
| B | Date Analyzed | 2025-01-08 |
| C | Strategy | mobile |
| D | Performance Score | 67 |
| E | LCP (s) | 3.2 |
| F | CLS | 0.15 |
| G | INP (ms) | 180 |
| H | Priority | HIGH |
| I | Issue | Eliminate render-blocking resources |
| J | Savings | 2.1s |
| K | Details | 3 scripts, 2 stylesheets |
| L | Status | Open |

### Multi-Issue Rows
Each issue gets its own row, grouped by URL:

```
| URL          | ... | Priority | Issue                    | Savings |
|--------------|-----|----------|--------------------------|---------|
| example.com  | ... | HIGH     | Render-blocking resources| 2.1s    |
| example.com  | ... | HIGH     | Unused JavaScript        | 1.8s    |
| example.com  | ... | MEDIUM   | Unoptimized images       | 0.9s    |
| other.com    | ... | HIGH     | Server response time     | 1.2s    |
```

### Summary Sheet (Optional)

Aggregate view:
```
| URL         | Score | High Issues | Medium Issues | Low Issues | Total Savings |
|-------------|-------|-------------|---------------|------------|---------------|
| example.com | 67    | 2           | 3             | 5          | 4.8s          |
| other.com   | 45    | 4           | 2             | 3          | 7.2s          |
```

---

## Multi-URL Workflow

```
1. Read URLs from input (list or spreadsheet column)

2. FOR each URL:
   a. Run PSI analysis (API or browser)
   b. Parse results
   c. Categorize issues
   d. Append to results list
   e. Delay 2-5 seconds (rate limiting)

3. Write all results to spreadsheet

4. Generate summary if requested

5. Return completion status with stats
```

---

## Edge Cases & Solutions

### Edge Case 1: URL Not Accessible
```
Detection:
- API returns error
- Browser shows "Unable to fetch" message

Action:
- Log: "URL not accessible: {url}"
- Mark as "Error" in spreadsheet
- Continue to next URL
```

### Edge Case 2: Analysis Timeout
```
Detection:
- Browser: No results after 120 seconds
- API: Request timeout

Action:
- Retry once
- If still fails, log as "Timeout"
- Continue to next URL
```

### Edge Case 3: Rate Limited
```
Detection:
- API: 429 error
- Browser: "Too many requests" message

Action:
- Wait 60 seconds
- Retry
- If persists, switch modes (API ↔ Browser)
```

### Edge Case 4: Invalid URL
```
Detection:
- URL doesn't start with http/https
- Malformed URL

Action:
- Skip URL
- Log: "Invalid URL format: {url}"
```

### Edge Case 5: Redirect Chain
```
Detection:
- Final URL differs from input URL

Action:
- Log both original and final URL
- Analyze final URL
- Note redirect in results
```

### Edge Case 6: Authentication Required
```
Detection:
- Page requires login
- PSI can't access content

Action:
- Log: "Authentication required"
- Cannot analyze protected pages
- Skip URL
```

---

## Browser Mode: Element Selectors

```
URL Input:
- Primary: input[type="url"]
- Fallback: input[placeholder*="Enter"]

Analyze Button:
- Primary: button:has-text("Analyze")
- Fallback: button[type="submit"]

Loading Indicator:
- Look for: "Analyzing", spinner, progress bar
- Absence of: score circles

Performance Score:
- Class containing "score" or "gauge"
- Large number (1-100) in colored element

Opportunities Section:
- Heading: "Opportunities"
- List items with titles and savings

Expand Details:
- Clickable row/accordion
- Usually has arrow or expand icon
```

---

## Integration with Margot

### Task Format
```
Task: Run PageSpeed analysis on Gate Depot pages and update spreadsheet

URLs:
- https://gatedepot.com
- https://gatedepot.com/collections/driveway-gates
- https://gatedepot.com/products/example-gate

Output:
- Spreadsheet: "Gate Depot PSI Audit" in Google Drive
- Include: All categories (Performance, Accessibility, SEO, Best Practices)
- Strategy: Both mobile and desktop
```

### Expected Output
```json
{
  "success": true,
  "urls_analyzed": 3,
  "total_issues": 24,
  "by_priority": {
    "HIGH": 8,
    "MEDIUM": 10,
    "LOW": 6
  },
  "spreadsheet_url": "https://docs.google.com/spreadsheets/d/...",
  "summary": "3 URLs analyzed. 8 high-priority issues found, estimated 12.5s total savings."
}
```

---

## API vs Browser Decision Tree

```
START
  │
  ├─ Is PageSpeed API configured?
  │    │
  │    ├─ YES → Use API Mode
  │    │         │
  │    │         └─ API fails? → Fall back to Browser Mode
  │    │
  │    └─ NO → Use Browser Mode
  │
  └─ Multiple URLs (> 5)?
       │
       ├─ YES → Strongly prefer API (faster, no browser overhead)
       │
       └─ NO → Either mode acceptable
```

---

## Success Indicators

| Action | Success Indicator |
|--------|-------------------|
| API analysis | Result contains "categories" and "metrics" |
| Browser navigation | URL input visible |
| Analysis start | Loading indicator appears |
| Analysis complete | Score circle visible with number |
| Data extraction | All required fields populated |
| Spreadsheet update | Row count increased, data visible |

---

## Performance Considerations

### API Mode
- ~5-10 seconds per URL
- Can run multiple strategies in parallel
- No browser overhead

### Browser Mode
- ~60-90 seconds per URL (analysis time)
- Sequential only (one browser tab)
- Higher failure rate

### Recommendation
For > 3 URLs, always prefer API mode if available.
```

---

## Files to Create/Modify

| File | Action |
|------|--------|
| `skills/pagespeed_insights.md` | Create new skill file |
| `tools.py` | Add `psi_run_analysis` internal tool wrapper |
| Existing `pagespeed_tools.py` | No changes needed |

---

## Testing Plan

### Test 1: API Mode Single URL
```
Input: https://gatedepot.com (mobile)
Expected: Results with scores, opportunities, diagnostics
```

### Test 2: Browser Mode Single URL
```
Input: Same URL, API disabled
Expected: Same results extracted from web UI
```

### Test 3: Multi-URL Batch
```
Input: 5 URLs
Expected: All analyzed, results in spreadsheet
```

### Test 4: Error Handling
```
Input: Invalid URL, unreachable URL, protected page
Expected: Graceful handling, errors logged, continues
```

---

## Success Criteria

1. ✅ API mode completes analysis and extracts all metrics
2. ✅ Browser mode handles analysis wait time correctly
3. ✅ Issues categorized correctly (High/Medium/Low)
4. ✅ Spreadsheet updated with proper format
5. ✅ Multi-URL batch processing works
6. ✅ Error handling for edge cases
