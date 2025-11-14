# Backend-034: Fix GA4 Revenue Queries - Add Metric Documentation

**Status:** Ready for Implementation  
**Priority:** High (Incorrect revenue data)  
**Assignee:** Claude Code  
**Created:** 2024-11-13  
**Category:** Backend / MCP / Documentation

---

## Problem

Revenue queries are returning **transaction counts (142)** instead of **actual revenue ($145k)** because:

1. ❌ Tool description doesn't specify valid GA4 metric names
2. ❌ LLM tries "revenue" → fails (not a valid GA4 metric)
3. ❌ LLM falls back to "transactions" → returns count, not dollar amount
4. ❌ No guidance in coordinator prompt about GA4 metrics

**User Impact:**
```
User: "What was Gate Depot's revenue from Oct 25 - Nov 13?"
Margot: "142 transactions" ❌ (should be ~$145,000)
```

---

## Root Cause Analysis

### GA4 Valid Revenue Metrics
| Metric Name | Description | Use Case |
|-------------|-------------|----------|
| `totalRevenue` | All revenue (purchases + subscriptions + ads) | **Most common** |
| `purchaseRevenue` | E-commerce purchase revenue only | E-commerce only |
| `transactions` | Transaction count (NOT revenue!) | Order volume |

### What the LLM Is Doing Wrong
```python
# Attempt 1: LLM tries "revenue"
metrics=["revenue"]  # ❌ Not a valid GA4 metric → API error

# Attempt 2: LLM falls back to "transactions"  
metrics=["transactions"]  # ✅ Valid but wrong! Returns count, not $$$

# What it SHOULD do:
metrics=["totalRevenue"]  # ✅ Returns actual revenue in USD
```

---

## Solution

### Part 1: Update Tool Description
Add explicit metric examples to `run_ga4_report` description in `google_cloud_mcp_server.py`.

**File:** `app/mcp/google_cloud_mcp_server.py`  
**Line:** ~1362

**Current Description:**
```json
"description": "Run basic GA4 report. Returns pre-calculated metric totals to avoid LLM arithmetic errors."
```

**New Description:**
```json
"description": "Run basic GA4 report. Returns pre-calculated metric totals to avoid LLM arithmetic errors. 

CRITICAL REVENUE METRICS:
- Use 'totalRevenue' for revenue queries (NOT 'revenue'!)
- Use 'purchaseRevenue' for e-commerce purchase revenue specifically  
- Use 'transactions' ONLY for transaction counts (returns count, not $)

COMMON METRICS:
- totalRevenue: Total revenue in USD (all sources)
- purchaseRevenue: E-commerce purchase revenue (most common for e-commerce)
- purchases: Number of purchase events (count, not $)
- transactions: Number of transactions (count, not $)
- sessions: Number of sessions
- activeUsers: Number of active users
- screenPageViews: Number of page views
- eventCount: Number of events

DIMENSIONS EXAMPLES:
- date: YYYYMMDD format
- pagePath: URL path
- eventName: Event name
- country: Geographic country

For full GA4 API schema: https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema"
```

### Part 2: Update Coordinator Prompt
Add GA4 metric guidance to `prompts/coordinator.txt`.

**File:** `prompts/coordinator.txt`  
**Location:** Add new section after MODEL INFO

**Add This Section:**
```markdown
## GOOGLE ANALYTICS 4 (GA4) METRIC REFERENCE

When calling GA4 tools, use these EXACT metric names:

**REVENUE QUERIES** (Most Important!):
- "What's the revenue?" → Use `totalRevenue` metric
- "How much money did we make?" → Use `totalRevenue` metric  
- "What are sales?" → Use `totalRevenue` metric
- ❌ NEVER use "revenue" alone - it's not a valid GA4 metric!

**COMMON GA4 METRICS:**
- `totalRevenue` - Total revenue from all sources (use for general revenue)
- `purchaseRevenue` - E-commerce purchase revenue (use for e-commerce revenue) 
- `transactions` - Number of completed transactions (count, not $)
- `ecommercePurchases` - Count of purchase events (alternative to transactions)
- `sessions` - Number of sessions
- `activeUsers` - Number of users
- `screenPageViews` - Page view count
- `eventCount` - Total events
- `averageSessionDuration` - Avg session length

**CRITICAL NOTE ON PURCHASE COUNTS:**
- GA4 UI may show "Purchases: 227" but API `transactions` returns 142
- This can happen due to event-scoped vs item-scoped metrics
- For purchase count queries, use `transactions` (most reliable API metric)
- For revenue queries, use `purchaseRevenue` or `totalRevenue`

**NEVER guess metric names!** If unsure, use `totalRevenue` for revenue.

**DIMENSION EXAMPLES:**
- `date` - Daily breakdown (YYYYMMDD)
- `pagePath` - By page URL
- `eventName` - By event type
- `country` - By geographic region
```

---

## Implementation Steps

### Step 1: Update MCP Server Tool Description

**File:** `app/mcp/google_cloud_mcp_server.py`

1. Find line ~1362 (the `run_ga4_report` tool definition)
2. Replace the short description with the comprehensive one above
3. Save file

### Step 2: Update Coordinator Prompt

**File:** `prompts/coordinator.txt`

1. Find the MODEL INFO section
2. Add the new "GOOGLE ANALYTICS 4 (GA4) METRIC REFERENCE" section after it
3. Save file

### Step 3: Restart Backend

```bash
# Kill current server (Ctrl+C)
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
uvicorn app.main:app --reload

# System will reload new prompt automatically
```

---

## Verification Tests

### Test 1: Revenue Query (Primary Use Case)
```bash
# Via frontend or API:
User: "What was Gate Depot's revenue from October 25 to November 13, 2025?"

Expected behavior:
1. Margot calls gcloud_run_ga4_report with metrics=["totalRevenue"]
2. Tool returns: {"metric_totals": {"totalRevenue": 145000.50}}
3. Margot responds: "Gate Depot's revenue was $145,000.50"

❌ OLD: "142 transactions" (wrong!)
✅ NEW: "$145,000.50" (correct!)
```

### Test 2: Transaction Count Query
```bash
User: "How many transactions did Gate Depot have?"

Expected behavior:
1. Margot calls gcloud_run_ga4_report with metrics=["transactions"]
2. Tool returns: {"metric_totals": {"transactions": 142}}
3. Margot responds: "Gate Depot had 142 transactions"

✅ Correct usage of transactions metric (asking for count, not revenue)
```

### Test 3: Multi-Metric Query
```bash
User: "Show me Gate Depot's revenue, transactions, and sessions"

Expected behavior:
1. Margot calls gcloud_run_ga4_report with:
   metrics=["totalRevenue", "transactions", "sessions"]
2. Tool returns all three totals
3. Margot synthesizes: "Revenue: $145K, Transactions: 142, Sessions: 3,240"
```

### Test 4: Check Logs
After testing, verify logs show correct metrics:
```
✅ metrics=["totalRevenue"] for revenue queries
✅ NO attempts to use "revenue" metric
✅ "transactions" only used when asking for counts
```

---

## Expected Impact

### Before Fix:
```
User: "Revenue from Oct 25 - Nov 13?"
Tool call: metrics=["revenue"]     ❌ API error
Retry: metrics=["transactions"]    ❌ Wrong metric (142 count)
Response: "142 transactions"       ❌ Incorrect answer
```

### After Fix:
```
User: "Revenue from Oct 25 - Nov 13?"
Tool call: metrics=["totalRevenue"] ✅ Correct metric
Response: "$145,000.50"             ✅ Correct answer
```

### Accuracy Improvement:
- Revenue queries: **0% → 100% accuracy** 🎯
- Transaction queries: Already working, no change
- Multi-metric queries: New capability enabled

---

## Additional Notes

### Why This Happens
GA4's naming is non-intuitive:
- ❌ "revenue" sounds right but doesn't exist
- ✅ "totalRevenue" is the actual name
- 🤷 "transactions" exists but returns COUNT not $$$

### Other Common GA4 Metric Mistakes
```
❌ "users" → Use "activeUsers"
❌ "pageviews" → Use "screenPageViews"  
❌ "revenue" → Use "totalRevenue"
❌ "sessions" → Actually correct! ✅
```

### Prevention Strategy
**Always provide examples in tool descriptions** for:
- Ambiguous parameter names
- Domain-specific terminology
- Fields with multiple similar options
- Common mistakes LLMs make

### Related Documentation
- [GA4 API Schema](https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema)
- [GA4 Metrics Reference](https://support.google.com/analytics/answer/9143382)

---

## Files Modified
1. ✅ `app/mcp/google_cloud_mcp_server.py` - Enhanced tool description
2. ✅ `prompts/coordinator.txt` - Added GA4 metric reference

## Completion Criteria
- [ ] Tool description updated with revenue metric examples
- [ ] Coordinator prompt includes GA4 metric reference section
- [ ] Backend restarted and loads new prompt
- [ ] Test 1 passes: Revenue query returns dollar amount
- [ ] Test 2 passes: Transaction query returns count correctly
- [ ] Test 3 passes: Multi-metric query works
- [ ] Logs show correct metric names in tool calls
- [ ] No more "revenue" metric attempts in logs
- [ ] User query about revenue returns accurate dollar amount

---

## Success Metrics

**User Experience:**
```
Before: "Gate Depot had 142 transactions" ❌
After:  "Gate Depot's revenue was $145,000.50" ✅
```

**Accuracy:**
```
Revenue queries: 0% → 100% correct
Metric selection: Random guessing → Informed choice
User satisfaction: Confused → Confident
```

This fix transforms Margot from **confidently wrong** to **reliably accurate** for revenue queries! 🎯
