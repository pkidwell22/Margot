# Backend-029: Google Cloud MCP Expansion - Scoped Implementation

## Scope
Focus on specific properties only:
- **GA4:** Gate Depot (property 341922028, http://www.gatedepot.com)
- **GMC:** Gate Depot (merchant ID 5397681596)
- **GSC:** Light Exports (need site URL from user)

## Current State: 6 Tools ✅
1. `run_ga4_report` - Custom analytics with pre-calculated totals
2. `list_ga4_properties` - Find all properties  
3. `get_ga4_top_pages` - Top performing pages
4. `query_gsc_analytics` - Search Console data
5. `list_gsc_sites` - Verified sites
6. `get_gsc_top_queries` - Top search queries

## Target: Add 7 High-Value Tools

### Priority 1: Enhanced Reporting (2 tools)

#### Tool #7: run_report
Advanced GA4 reporting with filtering, sorting, and date range comparisons.

**Function Signature:**
```python
def run_report(
    property_id: str,
    date_ranges: List[Dict],
    dimensions: List[str],
    metrics: List[str],
    dimension_filter: Optional[Dict] = None,
    metric_filter: Optional[Dict] = None,
    order_bys: Optional[List[Dict]] = None,
    limit: Optional[int] = None
) -> Dict:
    """
    Run advanced GA4 report with filtering and sorting.
    
    Args:
        property_id: GA4 property ID (e.g., "341922028")
        date_ranges: List of date ranges [{"start_date": "2025-10-25", "end_date": "2025-11-12"}]
        dimensions: List of dimensions ["date", "sessionDefaultChannelGroup", "country"]
        metrics: List of metrics ["totalRevenue", "sessions", "activeUsers"]
        dimension_filter: Optional filter (e.g., filter to organic traffic only)
        metric_filter: Optional filter (e.g., revenue > 1000)
        order_bys: Optional sorting [{"metric": {"metricName": "totalRevenue"}, "desc": True}]
        limit: Max rows to return
    
    Returns:
        {
            "success": True,
            "data": <raw API response>,
            "row_count": 19,
            "metric_totals": {  # Pre-calculated to avoid LLM math errors!
                "totalRevenue": 90024.94,
                "sessions": 5132,
                "activeUsers": 3358
            }
        }
    """
```

**Examples of Queries This Unlocks:**
- "Show me revenue by channel, sorted by revenue descending"
- "What's my revenue from organic search only?"
- "Top 10 pages by revenue for Gate Depot"
- "Revenue comparison: this month vs last month"

**Implementation Notes:**
- Use `analyticsdata.properties().runReport()`
- Pre-calculate metric totals (sum all rows for each metric)
- Handle multiple date ranges (for comparisons)
- Format filters according to GA4 API spec

---

#### Tool #8: run_realtime_report
Real-time analytics for Gate Depot (last 30 minutes of activity).

**Function Signature:**
```python
def run_realtime_report(
    property_id: str,
    dimensions: List[str],
    metrics: List[str],
    limit: Optional[int] = None
) -> Dict:
    """
    Get real-time GA4 data (last 30 minutes).
    
    Args:
        property_id: GA4 property ID (e.g., "341922028")
        dimensions: Realtime dimensions ["country", "deviceCategory", "pagePath"]
        metrics: Realtime metrics ["activeUsers", "screenPageViews"]
        limit: Max rows
    
    Returns:
        {
            "success": True,
            "data": <raw API response>,
            "row_count": 15,
            "metric_totals": {
                "activeUsers": 42,
                "screenPageViews": 156
            }
        }
    """
```

**Examples of Queries This Unlocks:**
- "How many users are on Gate Depot right now?"
- "What pages are people viewing in real-time?"
- "Show me current visitor locations"

**Implementation Notes:**
- Use `analyticsdata.properties().runRealtimeReport()`
- Only specific dimensions/metrics work with realtime (see GA4 docs)
- Pre-calculate totals

---

### Priority 2: Discovery Helpers (3 tools)

#### Tool #9: find_ga4_property
Fuzzy search to auto-discover property by name or URL.

**Function Signature:**
```python
def find_ga4_property(query: str) -> Dict:
    """
    Find GA4 property by fuzzy matching name or URL.
    
    Args:
        query: Search term (e.g., "gatedepot", "gate depot", "gatedepot.com")
    
    Returns:
        {
            "success": True,
            "match": {
                "property_id": "341922028",
                "display_name": "http://www.gatedepot.com - GA4",
                "account_name": "www.gatedepot.com"
            },
            "confidence": "high"  # high/medium/low
        }
    """
```

**Examples of Queries This Unlocks:**
- "Show me revenue for gatedepot" (auto-finds property 341922028)
- "Gate Depot traffic this month" (auto-finds property)

**Implementation Notes:**
- Call `get_account_summaries()` to get all properties
- Filter to Gate Depot properties only (341922028, 346108691)
- Use fuzzy string matching (case-insensitive contains)
- Return best match with confidence score

---

#### Tool #10: summary
One-call overview of all accessible Gate Depot + Light Exports resources.

**Function Signature:**
```python
def summary() -> Dict:
    """
    Get unified summary of accessible GA4/GSC/GMC resources.
    
    Returns:
        {
            "success": True,
            "ga4": {
                "properties": [
                    {
                        "property_id": "341922028",
                        "display_name": "http://www.gatedepot.com - GA4",
                        "account_name": "www.gatedepot.com"
                    }
                ],
                "total_properties": 1
            },
            "gsc": {
                "sites": [
                    {
                        "site_url": "sc-domain:lightexports.com",
                        "permission_level": "siteOwner"
                    }
                ],
                "total_sites": 1
            },
            "gmc": {
                "accounts": [
                    {
                        "merchant_id": "5397681596",
                        "name": "Gate Depot",
                        "website_url": "https://gatedepot.com"
                    }
                ],
                "total_accounts": 1
            }
        }
    """
```

**Examples of Queries This Unlocks:**
- "Show me all my accounts"
- "What properties do I have access to?"
- "List my Search Console sites"

**Implementation Notes:**
- Call GA4 `get_account_summaries()` and filter to Gate Depot only
- Call GSC `sites.list()` and filter to Light Exports only
- Call GMC `accounts.list()` and filter to Gate Depot only
- Return unified response

---

#### Tool #11: get_property_details
Get full metadata for Gate Depot GA4 property.

**Function Signature:**
```python
def get_property_details(property_id: str) -> Dict:
    """
    Get detailed metadata for a GA4 property.
    
    Args:
        property_id: GA4 property ID (e.g., "341922028")
    
    Returns:
        {
            "success": True,
            "property": {
                "name": "properties/341922028",
                "display_name": "http://www.gatedepot.com - GA4",
                "create_time": "2021-03-15T10:30:00Z",
                "update_time": "2025-11-12T08:00:00Z",
                "time_zone": "America/Los_Angeles",
                "currency_code": "USD",
                "industry_category": "SHOPPING",
                "data_retention_settings": {
                    "event_data_retention": "FOURTEEN_MONTHS"
                }
            }
        }
    """
```

**Examples of Queries This Unlocks:**
- "What timezone is Gate Depot's GA4 property in?"
- "What currency is the property using?"
- "When was the property created?"

**Implementation Notes:**
- Use `analyticsadmin.properties().get()`
- Return key metadata fields

---

### Priority 3: Merchant Center (2 tools)

#### Tool #12: gmc_products_list
List all products in Gate Depot's Merchant Center.

**Function Signature:**
```python
def gmc_products_list(
    merchant_id: str,
    page_size: Optional[int] = 100,
    page_token: Optional[str] = None
) -> Dict:
    """
    List products in Google Merchant Center.
    
    Args:
        merchant_id: GMC merchant ID (e.g., "5397681596")
        page_size: Max products per page (default 100)
        page_token: Pagination token from previous response
    
    Returns:
        {
            "success": True,
            "products": [
                {
                    "offer_id": "PROD123",
                    "title": "Automatic Gate Opener",
                    "price": {"value": "299.99", "currency": "USD"},
                    "availability": "in stock",
                    "link": "https://gatedepot.com/products/..."
                },
                ...
            ],
            "total_count": 1247,
            "next_page_token": "..."
        }
    """
```

**Examples of Queries This Unlocks:**
- "How many products are in my Merchant Center?"
- "Show me my GMC products"
- "List Gate Depot products"

**Implementation Notes:**
- Use Merchant Center Content API `products.list()`
- Filter to merchant ID 5397681596
- Support pagination
- Return product count

---

#### Tool #13: gmc_accounts_issues_list
List all issues/errors in Gate Depot's Merchant Center.

**Function Signature:**
```python
def gmc_accounts_issues_list(
    merchant_id: str,
    page_size: Optional[int] = 100
) -> Dict:
    """
    List account-level issues in Google Merchant Center.
    
    Args:
        merchant_id: GMC merchant ID (e.g., "5397681596")
        page_size: Max issues per page
    
    Returns:
        {
            "success": True,
            "issues": [
                {
                    "title": "Missing return policy",
                    "severity": "error",
                    "detail": "Return policy not found on website",
                    "affected_products_count": 234
                },
                ...
            ],
            "total_issues": 3
        }
    """
```

**Examples of Queries This Unlocks:**
- "Are there any issues with my Merchant Center?"
- "Why are my products disapproved?"
- "Show me GMC errors"

**Implementation Notes:**
- Use Merchant Center `accounts.issues.list()`
- Return issue count and severity breakdown
- Filter to merchant 5397681596

---

## Implementation Pattern

Every new tool follows this pattern:

```python
def new_tool_name(param1: str, param2: int) -> Dict:
    """Clear docstring with examples"""
    try:
        # 1. Load credentials
        credentials = load_credentials()
        
        # 2. Build API client
        service = build('analyticsdata', 'v1beta', credentials=credentials)
        
        # 3. Make API call
        response = service.properties().someMethod(
            property=f"properties/{param1}",
            body={...}
        ).execute()
        
        # 4. Pre-calculate aggregations (CRITICAL!)
        totals = {}
        for i, metric in enumerate(metrics):
            totals[metric] = sum(
                float(row['metricValues'][i]['value']) 
                for row in response.get('rows', [])
            )
        
        # 5. Return structured response
        return {
            "success": True,
            "data": response,
            "row_count": len(response.get('rows', [])),
            "metric_totals": totals  # Avoid LLM arithmetic!
        }
        
    except Exception as e:
        logger.error(f"Tool failed: {e}")
        return {"success": False, "error": str(e)}


# Add to TOOLS registry with detailed description
TOOLS.append({
    "name": "new_tool_name",
    "description": """
    Detailed description that helps LLM understand when to use this tool.
    Include example queries and use cases.
    """,
    "inputSchema": {
        "type": "object",
        "properties": {
            "param1": {
                "type": "string",
                "description": "Detailed param description with examples"
            }
        },
        "required": ["param1"]
    }
})

# Add to TOOL_FUNCTIONS
TOOL_FUNCTIONS["new_tool_name"] = new_tool_name
```

---

## Testing Strategy

After adding each tool:

1. **Restart backend:**
   ```bash
   python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

2. **Verify tool loaded:**
   Look for in startup logs:
   ```
   [MCP] Google Cloud initialized (13 tools)  # Updated count
     - run_ga4_report
     - list_ga4_properties
     - get_ga4_top_pages
     - query_gsc_analytics
     - list_gsc_sites
     - get_gsc_top_queries
     - run_report              # NEW
     - run_realtime_report     # NEW
     - find_ga4_property       # NEW
     - summary                 # NEW
     - get_property_details    # NEW
     - gmc_products_list       # NEW
     - gmc_accounts_issues_list # NEW
   ```

3. **Test with Margot:**
   - "How many users are on gatedepot.com right now?" (tests run_realtime_report)
   - "Show me revenue from organic search only" (tests run_report with filters)
   - "List my Merchant Center products" (tests gmc_products_list)
   - "Show all my accounts" (tests summary)

4. **Verify in logs:**
   ```
   [META-ROUTER] Selected tools: GOOGLE_CLOUD
   [CHAT] Calling tool: run_realtime_report
   [MCP-Server] Realtime report executed: 15 rows
   [CHAT] Tool execution successful
   ```

---

## Key Implementation Details

### 1. Pre-Calculate ALL Aggregations
**Critical for accuracy!** LLMs are terrible at arithmetic.

```python
# ✅ GOOD - Server calculates totals
metric_totals = {
    "totalRevenue": 90024.94,
    "sessions": 5132
}

# ❌ BAD - Relies on LLM to sum 19 rows
# (Results in $95,194.36 instead of $90,024.94)
```

### 2. Comprehensive Tool Descriptions
The LLM selects tools based on descriptions. Be very explicit:

```python
# ✅ GOOD
"description": """
Run real-time GA4 report showing activity in the last 30 minutes.
Use this when the user asks about:
- Current visitors ("how many users are on the site right now?")
- Live activity ("what pages are people viewing now?")
- Real-time traffic ("show me current visitor locations")

Returns activeUsers, screenPageViews, and other realtime metrics.
"""

# ❌ BAD
"description": "Get realtime data"
```

### 3. Error Handling
Always return structured errors:

```python
except Exception as e:
    logger.error(f"Tool failed: {e}")
    return {
        "success": False,
        "error": str(e),
        "error_type": type(e).__name__
    }
```

### 4. Scoped to Specific Properties
Filter all list operations to only return Gate Depot or Light Exports:

```python
def list_ga4_properties():
    # Get all properties
    response = admin.accountSummaries().list().execute()
    
    # Filter to Gate Depot only (341922028, 346108691)
    gate_depot_properties = [
        prop for prop in properties
        if prop['property_id'] in ['341922028', '346108691']
    ]
    
    return {"success": True, "properties": gate_depot_properties}
```

---

## Deliverables

After implementation:
- ✅ 13 total tools (was 6)
- ✅ Real-time analytics for Gate Depot
- ✅ Advanced filtering/sorting for reports
- ✅ Auto-discovery of Gate Depot properties
- ✅ Merchant Center product listing
- ✅ GMC issue detection
- ✅ Unified account summary

## Success Criteria

1. **Real-time queries work:**
   ```
   User: "How many people are on gatedepot.com right now?"
   Margot: "42 active users on Gate Depot right now"
   ```

2. **Filtered queries work:**
   ```
   User: "Show me revenue from organic search only for Gate Depot"
   Margot: "$34,521.18 from organic search (Oct 25 - Nov 12)"
   ```

3. **Auto-discovery works:**
   ```
   User: "Gate Depot revenue this month"
   Margot: [auto-finds property 341922028, returns real data]
   ```

4. **GMC queries work:**
   ```
   User: "How many products are in my Merchant Center?"
   Margot: "1,247 products in Gate Depot Merchant Center"
   ```

5. **No arithmetic errors:**
   ```
   User: "Gate Depot revenue Oct 25 - Nov 12"
   Margot: "$90,024.94" ✅ (not $95,194.36 ❌)
   ```
