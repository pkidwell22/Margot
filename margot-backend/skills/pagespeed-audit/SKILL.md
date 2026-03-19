---
name: pagespeed-audit
description: Run standalone PageSpeed Insights audits on any URL — scores, Core Web Vitals, opportunities, and mobile vs desktop comparison
agent_types:
  - coordinator
triggers:
  - pagespeed
  - page speed
  - pagespeed insights
  - psi audit
  - psi analysis
  - core web vitals
  - web vitals
  - lighthouse
  - lighthouse audit
  - performance audit
  - site speed
  - page performance
  - speed test
  - run pagespeed
  - check page speed
  - how fast is
  - website performance
  - lcp
  - cls
  - fcp
  - largest contentful paint
  - cumulative layout shift
  - first contentful paint
  - total blocking time
allowed_tools:
  - pagespeed_run_analysis
  - pagespeed_compare_mobile_desktop
  - search_web
  - web_fetch
tags:
  - performance
  - seo
  - google
  - audit
  - web-vitals
max_context_tokens: 1400
success_criteria: PageSpeed scores and Core Web Vitals returned with actionable optimization recommendations
slash_commands:
  - pagespeed
  - psi

---

# Skill: PageSpeed Insights Audit

## Overview
Run Google PageSpeed Insights analysis on any publicly accessible URL. Returns Lighthouse scores, Core Web Vitals, optimization opportunities, and optional mobile vs desktop comparison.

## Tools Available

### `pagespeed_run_analysis`
Single-strategy analysis (mobile OR desktop).

**Parameters:**
- `url` (required): Publicly accessible URL to analyze
- `strategy`: `"mobile"` (default) or `"desktop"`
- `categories`: List of `["PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"]` — default is `["PERFORMANCE"]` only
- `locale`: Language for results (default `"en"`)

### `pagespeed_compare_mobile_desktop`
Runs both mobile and desktop in one call. Preferred when the user wants a full picture.

**Parameters:**
- `url` (required): URL to analyze
- `categories`: Same as above — default `["PERFORMANCE"]`

## Workflows

### Quick Performance Check
When the user asks about a single page's speed or performance:

1. Call `pagespeed_run_analysis` with `strategy="mobile"` and `categories=["PERFORMANCE"]`
2. Present results:
   - **Performance score** (0-100, color-coded: 90+ green, 50-89 orange, <50 red)
   - **Core Web Vitals**: FCP, LCP, TBT, CLS, Speed Index
   - **Top 3 opportunities** with estimated savings
3. If the score is poor (<50), highlight the biggest opportunities

### Full Audit (All Categories)
When the user asks for a comprehensive audit or mentions SEO/accessibility:

1. Call `pagespeed_compare_mobile_desktop` with `categories=["PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"]`
2. Present a comparison table:
   ```
   Category        | Mobile | Desktop
   Performance     |   72   |   89
   Accessibility   |   95   |   95
   Best Practices  |   83   |   83
   SEO             |   90   |   92
   ```
3. Highlight any category below 90
4. List top 5 optimization opportunities across both strategies

### Mobile vs Desktop Comparison
When the user specifically asks to compare mobile and desktop:

1. Call `pagespeed_compare_mobile_desktop` with `categories=["PERFORMANCE"]`
2. Present side-by-side Core Web Vitals comparison
3. Call out metrics where mobile is significantly worse than desktop (common: LCP, TBT)

### Multi-Page Audit
When the user wants to audit multiple pages (e.g., homepage + key landing pages):

1. Run `pagespeed_run_analysis` on each URL sequentially (rate limit: 25 per 100 seconds)
2. Present a summary table across all pages
3. Identify the worst-performing page and its top opportunities
4. If more than 5 URLs, warn about rate limits and suggest batching

## Response Formatting

### Score Interpretation
- **90-100**: Good (green) — minimal optimization needed
- **50-89**: Needs improvement (orange) — actionable opportunities exist
- **0-49**: Poor (red) — significant issues, prioritize fixes

### Core Web Vitals Thresholds (Google's standards)
| Metric | Good | Needs Improvement | Poor |
|--------|------|-------------------|------|
| LCP | < 2.5s | 2.5-4.0s | > 4.0s |
| FCP | < 1.8s | 1.8-3.0s | > 3.0s |
| CLS | < 0.1 | 0.1-0.25 | > 0.25 |
| TBT | < 200ms | 200-600ms | > 600ms |

### CrUX Data
If Chrome User Experience Report data is available in the response, mention it — these are real-user metrics from the field, not lab metrics. They carry more weight for actual user experience.

## Guardrails

- URLs must be publicly accessible — PSI cannot analyze localhost, staging behind auth, or private IPs
- If the user provides a URL without a protocol, prepend `https://`
- Rate limit: 25 queries per 100 seconds. For bulk audits, pace calls accordingly
- If analysis fails (timeout, unreachable URL), report the error clearly rather than retrying silently
- Do NOT fabricate scores or metrics — only report what the API returns
- When recommending fixes, be specific about what to do (e.g., "lazy-load below-fold images" not just "optimize images")
