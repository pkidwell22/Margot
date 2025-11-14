# Backend-036: Fix GA4 Metric Documentation - Remove Invalid "purchases" Metric

**Status:** Ready for Implementation  
**Priority:** Critical (Causing API errors)  
**Assignee:** Claude Code  
**Created:** 2024-11-13  
**Category:** Backend / MCP / Documentation

---

## Problem

Backend-034 introduced **incorrect metric documentation** that causes API errors:

### Issue 1: Invalid "purchases" Metric
```python
# What we documented:
metrics=["purchases"]  # ❌ GA4 API rejects this!

# API error:
"Field purchases is not a valid metric. Did you mean purchaserRate?"
```

**Root cause:** We assumed GA4 has a "purchases" metric based on the UI label "Purchases: 227", but the API doesn't have this metric.

### Issue 2: Wrong Date Format Guidance
```python
# What tool description says:
"date: YYYYMMDD format"  # ❌ Misleading!

# What happened:
start_date="20251025"  # ❌ API rejected this

# API error:
"Invalid startDate: 20251025. startDate must be YYYY-MM-DD, NdaysAgo, yesterday, or today."
```

**Root cause:** The DIMENSION EXAMPLES section said dates are YYYYMMDD, but that's the format **returned** by the API, not the format for **input parameters**.

---

## What Actually Works

### Correct Metrics:
```python
metrics=["totalRevenue"]  # ✅ Valid
metrics=["purchaseRevenue"]  # ✅ Valid  
metrics=["transactions"]  # ✅ Valid (count, not $)
metrics=["ecommercePurchases"]  # ✅ Valid (alternative to transactions)
```

### Correct Date Format:
```python
# Input parameters (what LLM sends):
start_date="2025-10-25"  # ✅ YYYY-MM-DD with dashes
end_date="2025-11-13"

# Output dimension values (what API returns):
"date": "20251025"  # YYYYMMDD without dashes
```

---

## Solution

### Part 1: Fix Tool Description

**File:** `app/mcp/google_cloud_mcp_server.py`  
**Line:** ~1362 (run_ga4_report tool description)

**Remove this line from COMMON METRICS:**
```
- purchases: Number of purchase events (count, not $)  ❌ DELETE THIS
```

**Update the description to:**
```json
"description": "Run basic GA4 report. Returns pre-calculated metric totals to avoid LLM arithmetic errors. 

CRITICAL REVENUE METRICS:
- Use 'totalRevenue' for revenue queries (NOT 'revenue'!)
- Use 'purchaseRevenue' for e-commerce purchase revenue specifically  
- Use 'transactions' for transaction counts (returns count, not $)

VALID GA4 METRICS (use these exact names):
- totalRevenue: Total revenue in USD (all sources)
- purchaseRevenue: E-commerce purchase revenue
- transactions: Number of completed transactions (count)
- ecommercePurchases: Count of purchase events (count)
- sessions: Number of sessions
- activeUsers: Number of active users  
- screenPageViews: Number of page views
- eventCount: Number of events
- averageSessionDuration: Average session length in seconds

PARAMETER FORMATS:
- start_date: YYYY-MM-DD format (e.g., '2025-10-25') or 'yesterday'/'today'/'NdaysAgo'
- end_date: YYYY-MM-DD format (e.g., '2025-11-13') or 'yesterday'/'today'/'NdaysAgo'
- dimensions: Array of dimension names (e.g., ['date', 'pagePath'])
- metrics: Array of metric names from the list above

DIMENSION EXAMPLES (for dimensions parameter):
- date: Daily breakdown (API returns YYYYMMDD format)
- pagePath: By page URL
- eventName: By event type
- country: By geographic region

For full GA4 API schema: https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema"
```

### Part 2: Fix Coordinator Prompt

**File:** `prompts/coordinator.txt`  
**Section:** GA4 METRIC REFERENCE

**Current (has bug):**
```markdown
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
```

**Replace with (fixed):**
```markdown
**VALID GA4 API METRICS (use these exact names):**
- `totalRevenue` - Total revenue from all sources (use for general revenue)
- `purchaseRevenue` - E-commerce purchase revenue (use for e-commerce revenue) 
- `transactions` - Number of completed transactions (count, not $)
- `ecommercePurchases` - Count of purchase events (alternative to transactions)
- `sessions` - Number of sessions
- `activeUsers` - Number of active users
- `screenPageViews` - Page view count
- `eventCount` - Total events
- `averageSessionDuration` - Average session length in seconds

**CRITICAL: DATE FORMATS**
- Input parameters: YYYY-MM-DD format (e.g., "2025-10-25")
- API returns: YYYYMMDD format (e.g., "20251025") 
- Valid inputs: "2025-10-25", "yesterday", "today", "7daysAgo"

**CRITICAL NOTE ON PURCHASE COUNTS:**
- GA4 UI may show "Purchases: 227" but there is NO "purchases" API metric!
- For purchase count queries, use `transactions` (most reliable API metric)
- For revenue queries, use `purchaseRevenue` or `totalRevenue`
- ❌ NEVER use metric name "purchases" - it doesn't exist in GA4 API!
```

---

## Implementation Steps

### Step 1: Fix MCP Server Tool Description

**File:** `app/mcp/google_cloud_mcp_server.py`

1. Find line ~1362 (run_ga4_report tool definition)
2. Replace description with the fixed version above
3. Key changes:
   - Remove "purchases" from metrics list
   - Add "PARAMETER FORMATS" section with date format clarification
   - Update "DIMENSION EXAMPLES" to clarify returned vs input format

### Step 2: Fix Coordinator Prompt

**File:** `prompts/coordinator.txt`

1. Find the "GA4 METRIC REFERENCE" section
2. Replace with the fixed version above
3. Key changes:
   - Change title to "VALID GA4 API METRICS"
   - Add "CRITICAL: DATE FORMATS" section
   - Update purchase count note to emphasize "purchases" doesn't exist
   - Add explicit "❌ NEVER use" warning

### Step 3: Restart Backend

```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
uvicorn app.main:app --reload
```

---

## Verification

### Test 1: Revenue Query (Should Work First Try)
```
User: "What was Gate Depot's revenue from October 25 to November 13, 2025?"

Expected behavior:
1. ✅ Calls gcloud_run_report with:
   - property_id="341922028"
   - start_date="2025-10-25"  (correct format!)
   - end_date="2025-11-13"
   - metrics=["purchaseRevenue", "totalRevenue"]  (no "purchases"!)
2. ✅ Success on first attempt (no retries)
3. ✅ Returns: "$99,813.33 in revenue"

Logs should show:
✅ Correct date format: YYYY-MM-DD
✅ Valid metrics only: totalRevenue, purchaseRevenue
❌ NO "purchases" metric attempts
❌ NO date format errors
```

### Test 2: Purchase Count Query
```
User: "How many purchases did Gate Depot have from Oct 25 to Nov 13?"

Expected behavior:
1. ✅ Uses metric="transactions" (not "purchases")
2. ✅ Success on first attempt
3. ✅ Returns: "142 transactions"

Logs should show:
✅ metrics=["transactions"]
❌ NO "purchases" metric attempt
```

### Test 3: Multi-Metric Query
```
User: "Show me Gate Depot's revenue and transaction count"

Expected behavior:
1. ✅ Uses metrics=["purchaseRevenue", "transactions"]
2. ✅ Correct date format YYYY-MM-DD
3. ✅ Success on first attempt
```

---

## Expected Impact

### Before Fix (Backend-034 with bugs):
```
Attempt 1: metrics=["purchases"] → ❌ API error
Attempt 2: start_date="20251025" → ❌ Date format error  
Attempt 3: Fixed by LLM trial-and-error → ✅ Success

Result: 3 attempts, 2 failures before success
```

### After Fix (Backend-036):
```
Attempt 1: 
- metrics=["purchaseRevenue", "totalRevenue"]  ✅
- start_date="2025-10-25"  ✅
- Result: Success immediately

Result: 1 attempt, 0 failures ✅
```

### Improvements:
- ❌ 2 error retries → ✅ 0 errors (100% success rate)
- 🚀 3 attempts → 1 attempt (67% reduction)
- 📊 $99,813.33 returned accurately on first try

---

## Root Cause Analysis

### Why Backend-034 Had These Bugs:

1. **"purchases" metric assumption:**
   - Saw GA4 UI show "Purchases: 227"
   - Assumed API has metric called "purchases"
   - Didn't verify against actual GA4 API documentation
   - **Lesson:** Always verify API schema, not UI labels

2. **Date format confusion:**
   - Mixed up input format (YYYY-MM-DD) with output format (YYYYMMDD)
   - Listed "YYYYMMDD" in examples without clarifying it's for returned data
   - **Lesson:** Clearly distinguish parameter format vs response format

### Prevention:

Going forward, always:
1. ✅ Test tool descriptions with actual API calls before documenting
2. ✅ Distinguish input parameter formats from response formats
3. ✅ Never assume API metric names match UI labels
4. ✅ Reference official API documentation for metric names

---

## Files Modified
- ✅ `app/mcp/google_cloud_mcp_server.py` - Fixed tool description
- ✅ `prompts/coordinator.txt` - Fixed GA4 metric reference

## Completion Criteria
- [ ] "purchases" metric removed from all documentation
- [ ] Date format clarified: input YYYY-MM-DD, output YYYYMMDD
- [ ] Tool description lists only VALID GA4 API metrics
- [ ] Coordinator prompt updated with correct metrics
- [ ] Backend restarted
- [ ] Test 1 passes: Revenue query succeeds on first attempt
- [ ] Test 2 passes: Transaction count query uses "transactions" not "purchases"
- [ ] Test 3 passes: Multi-metric query works
- [ ] Logs show NO "purchases" metric errors
- [ ] Logs show NO date format errors
- [ ] 100% success rate on first attempt

---

## Success Metrics

**Error Rate:**
```
Before: 66% error rate (2 failures out of 3 attempts)
After:  0% error rate (success on first try)
```

**Tool Call Efficiency:**
```
Before: 3 attempts per query
After:  1 attempt per query
Improvement: 67% reduction
```

**User Experience:**
```
Before: LLM tries "purchases" → error → tries wrong date format → error → finally works
After:  LLM uses correct metrics and format → immediate success
```

This fix ensures Margot gets it right the first time, every time! 🎯
