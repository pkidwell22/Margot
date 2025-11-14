# Backend-030: Fix Google Cloud Tool Filtering (Polaris Alpha Provider Limits)

## Problem
When querying Gate Depot revenue, Margot loads 16/36 tools which causes a 400 Bad Request from the underlying provider that Polaris Alpha routes to (provider "Stealth").

**Error:**
```
Error code: 400 - {'error': {'message': 'Provider returned error', 'metadata': {'raw': 'ERROR', 'provider_name': 'Stealth'}}}
```

**Root Cause:**
Polaris Alpha is a meta-model that routes to different providers. The underlying provider ("Stealth" in this case) has payload size limits. Current filtering catches 16 tools due to broad keyword matching:

```python
# ❌ CURRENT (TOO BROAD):
"ga4" in tool_name or "analytics" in tool_name or "property" in tool_name or "account" in tool_name

# This matches:
✅ 8 GA4 tools (intended)
❌ 3 GSC tools (has "analytics")
❌ 4 GMC tools (has "account")  
❌ 1 helper
= 16 tools → 400 error from Stealth provider
```

## Solution: Prefix-Based Filtering

Use the tool naming convention which already has clear prefixes:
- `gcloud_..._**ga4**_...` → GA4 tools
- `gcloud_..._**gsc**_...` → GSC tools
- `gcloud_..._**gmc**_...` → GMC tools

**New Logic:**
```python
# ✅ NEW (PRECISE):
if "_ga4_" in tool_name:    # Only GA4 tools
if "_gsc_" in tool_name:    # Only GSC tools
if "_gmc_" in tool_name:    # Only GMC tools

# This matches:
✅ 8 GA4 tools (precise!)
✅ 1 helper
= 9 tools → Success!
```

## Implementation

**File:** `/margot-backend/app/routers/chat.py`
**Lines:** ~210-230 (the tool filtering section in `get_tools_for_query()`)

**Replace:**
```python
# Filter tools based on query intent
filtered_tools = []
for tool in all_gcloud_tools:
    tool_name = tool["function"]["name"]

    # GSC tools
    if is_gsc_query and ("gsc" in tool_name or "search" in tool_name.lower()):
        filtered_tools.append(tool)
    # GA4 tools
    elif is_ga4_query and ("ga4" in tool_name or "analytics" in tool_name or
                           "property" in tool_name or "report" in tool_name or
                           "account" in tool_name):
        filtered_tools.append(tool)
    # GMC tools
    elif is_gmc_query and ("gmc" in tool_name or "merchant" in tool_name or "product" in tool_name):
        filtered_tools.append(tool)
    # Helper tools (always include if no specific service detected)
    elif tool_name in ["gcloud_summary", "gcloud_find_ga4_property",
                       "gcloud_find_gsc_site", "gcloud_find_gmc_account"]:
        filtered_tools.append(tool)
```

**With:**
```python
# Filter tools based on query intent using precise prefix matching
filtered_tools = []
for tool in all_gcloud_tools:
    tool_name = tool["function"]["name"]

    # Use tool name prefixes for precise filtering
    # GA4 tools: contain "_ga4_" in name (e.g., gcloud_run_ga4_report)
    if is_ga4_query and "_ga4_" in tool_name:
        filtered_tools.append(tool)
    # GSC tools: contain "_gsc_" in name (e.g., gcloud_query_gsc_analytics)
    elif is_gsc_query and "_gsc_" in tool_name:
        filtered_tools.append(tool)
    # GMC tools: contain "_gmc_" in name (e.g., gcloud_gmc_products_list)
    elif is_gmc_query and "_gmc_" in tool_name:
        filtered_tools.append(tool)
    # Helper tools (always include for discovery/routing)
    elif tool_name in ["gcloud_summary", "gcloud_find_ga4_property",
                       "gcloud_find_gsc_site", "gcloud_find_gmc_account"]:
        filtered_tools.append(tool)
```

## Expected Results

**Before (16 tools):**
- Revenue query → Loads 16 tools (8 GA4 + 3 GSC + 4 GMC + 1 helper)
- Result: `400 Bad Request` from Stealth provider

**After (9 tools):**
- Revenue query → Loads 9 tools (8 GA4 + 1 helper)
- Result: ✅ Success (under provider payload limit)

## Why This Works

The tool naming convention already provides clear separation:
- `gcloud_run_ga4_report` ← has `_ga4_`
- `gcloud_query_gsc_analytics` ← has `_gsc_` (NOT caught by `_ga4_` filter!)
- `gcloud_gmc_products_list` ← has `_gmc_` (NOT caught by `_ga4_` filter!)

The underscores ensure no false positives:
- ❌ Old: `"account" in tool_name` → matches both GA4 and GMC tools
- ✅ New: `"_ga4_" in tool_name` → only matches GA4 tools

## Testing

1. **Restart backend:**
   ```bash
   # Ctrl+C to stop, then:
   python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

2. **Test revenue query:**
   ```
   "Show me Gate Depot revenue from November 1-12, 2025"
   ```

3. **Expected log output:**
   ```
   [META] Meta-router: ['GOOGLE_CLOUD'] (confidence: 0.97)
   - Loaded: 9/36 Google Cloud tools (filtered)
     → Detected GA4 query
   [REACT] Iteration 1/7
   [REACT] Streaming with tools=9, tool_choice=required
   ✅ Tool call: gcloud_run_ga4_report
   ✅ Revenue: $90,024.94
   ```

4. **Verify no 400 error** - query should complete successfully

## Success Criteria
- ✅ Revenue queries load only ~9 tools (down from 16)
- ✅ No more 400 errors from Stealth provider
- ✅ Polaris Alpha successfully calls GA4 tools
- ✅ GSC/GMC queries still work (load their respective 6-8 tools)

---

**Priority:** HIGH - Blocks all Google Cloud queries
**Dependencies:** None
**Estimated Impact:** Fixes 100% of Google Cloud tool calling failures
