# Backend-029: Google Cloud MCP Full Expansion
**From 6 Tools → 31+ Tools (Scoped to Gate Depot & Light Exports)**

## Scope - Tool Access vs Margot's Behavior
**Important Distinction:**
- **Tools:** Should have full access to ALL properties (no filtering in the MCP server)
- **Margot:** Will default to these properties via system prompt:
  - **GA4:** 
    - Gate Depot (property 341922028, http://www.gatedepot.com)
    - Light Exports (property 344682311, https://www.LightExports.com)
  - **GMC:** Gate Depot (merchant ID 5397681596, https://gatedepot.com)
  - **GSC:** Light Exports (site URL: "lightexports.com")

**Implementation Strategy:**
- The MCP tools themselves should NOT filter results
- Tools should accept any valid property ID, merchant ID, or site URL
- Margot's system prompt guides her to use Gate Depot/Light Exports by default
- Users can still query other properties by explicitly mentioning them

This approach keeps the tools flexible while providing smart defaults through Margot's behavior.

## Current State: 6 Tools ✅
1. `run_ga4_report` - Custom analytics with pre-calculated totals
2. `list_ga4_properties` - Find all properties  
3. `get_ga4_top_pages` - Top performing pages
4. `query_gsc_analytics` - Search Console data
5. `list_gsc_sites` - Verified sites
6. `get_gsc_top_queries` - Top search queries

## Target State: 31+ Tools

### GA4 Analytics Tools (19 tools)

#### Account & Property Management (3 tools)

**Tool #7: get_account_summaries**
```python
def get_account_summaries() -> Dict:
    """
    Get all GA4 account summaries accessible to the user.
    
    Returns:
        {
            "success": True,
            "accounts": [
                {
                    "account_id": "5989800",
                    "display_name": "www.gatedepot.com",
                    "properties": [
                        {
                            "property_id": "341922028",
                            "display_name": "http://www.gatedepot.com - GA4"
                        }
                    ]
                },
                ... (all other accessible accounts)
            ],
            "total_accounts": 17,
            "total_properties": 28
        }
    """
```

**Tool #8: get_property_details**
```python
def get_property_details(property_id: str) -> Dict:
    """
    Get detailed metadata for GA4 property.
    
    Args:
        property_id: GA4 property ID (default: "341922028")
    
    Returns:
        {
            "success": True,
            "property": {
                "name": "properties/341922028",
                "display_name": "http://www.gatedepot.com - GA4",
                "create_time": "2021-03-15T10:30:00Z",
                "time_zone": "America/Los_Angeles",
                "currency_code": "USD",
                "industry_category": "SHOPPING"
            }
        }
    """
```

**Tool #9: find_ga4_property**
```python
def find_ga4_property(query: str) -> Dict:
    """
    Find GA4 property by fuzzy search across all accessible properties.
    
    Args:
        query: Search term (e.g., "gatedepot", "gate depot", "341922028", "spellbinders")
    
    Returns:
        {
            "success": True,
            "match": {
                "property_id": "341922028",
                "display_name": "http://www.gatedepot.com - GA4",
                "confidence": "high"
            }
        }
    """
```

#### Data Streams (2 tools)

**Tool #10: list_data_streams**
```python
def list_data_streams(property_id: str) -> Dict:
    """
    List all data streams for a GA4 property.
    
    Args:
        property_id: GA4 property ID (e.g., "341922028")
    
    Returns:
        {
            "success": True,
            "streams": [
                {
                    "stream_id": "1234567890",
                    "display_name": "Web data stream",
                    "type": "WEB_DATA_STREAM",
                    "web_stream_data": {
                        "measurement_id": "G-XXXXXXXXXX",
                        "default_uri": "https://gatedepot.com"
                    }
                }
            ],
            "total_streams": 1
        }
    """
```

**Tool #11: get_data_stream**
```python
def get_data_stream(property_id: str, stream_id: str) -> Dict:
    """
    Get detailed info for a specific data stream.
    
    Returns full data stream configuration including measurement ID.
    """
```

#### Google Ads Integration (2 tools)

**Tool #12: list_google_ads_links**
```python
def list_google_ads_links(property_id: str) -> Dict:
    """
    List Google Ads links for Gate Depot property.
    
    Returns:
        {
            "success": True,
            "links": [
                {
                    "name": "properties/341922028/googleAdsLinks/123",
                    "customer_id": "1234567890",
                    "ads_personalization_enabled": True
                }
            ],
            "total_links": 1
        }
    """
```

**Tool #13: find_google_ads_link**
```python
def find_google_ads_link(property_id: str) -> Dict:
    """
    Find Google Ads links by property ID.
    Alias/helper for list_google_ads_links.
    """
```

#### Custom Dimensions & Metrics (5 tools)

**Tool #14: get_custom_dimensions_and_metrics**
```python
def get_custom_dimensions_and_metrics(property_id: str) -> Dict:
    """
    Get all custom dimensions and metrics for Gate Depot.
    
    Returns:
        {
            "success": True,
            "custom_dimensions": [
                {
                    "name": "customEvent:user_tier",
                    "parameter_name": "user_tier",
                    "display_name": "User Tier",
                    "scope": "EVENT"
                }
            ],
            "custom_metrics": [
                {
                    "name": "customEvent:shipping_cost",
                    "parameter_name": "shipping_cost",
                    "display_name": "Shipping Cost",
                    "measurement_unit": "CURRENCY"
                }
            ]
        }
    """
```

**Tool #15: list_custom_dimensions**
```python
def list_custom_dimensions(property_id: str) -> Dict:
    """List all custom dimensions for Gate Depot property."""
```

**Tool #16: list_custom_metrics**
```python
def list_custom_metrics(property_id: str) -> Dict:
    """List all custom metrics for Gate Depot property."""
```

**Tool #17: get_custom_dimension**
```python
def get_custom_dimension(property_id: str, dimension_name: str) -> Dict:
    """Get details for a specific custom dimension."""
```

**Tool #18: get_custom_metric**
```python
def get_custom_metric(property_id: str, metric_name: str) -> Dict:
    """Get details for a specific custom metric."""
```

#### Conversion & Key Events (4 tools)

**Tool #19: list_conversion_events**
```python
def list_conversion_events(property_id: str) -> Dict:
    """
    List all conversion events for Gate Depot.
    
    Returns:
        {
            "success": True,
            "conversion_events": [
                {
                    "event_name": "purchase",
                    "create_time": "2021-03-15T10:30:00Z",
                    "counting_method": "ONCE_PER_SESSION"
                }
            ],
            "total_events": 1
        }
    """
```

**Tool #20: get_conversion_event**
```python
def get_conversion_event(property_id: str, event_name: str) -> Dict:
    """Get details for a specific conversion event."""
```

**Tool #21: list_key_events**
```python
def list_key_events(property_id: str) -> Dict:
    """List all key events (formerly conversions) for Gate Depot."""
```

**Tool #22: get_key_event**
```python
def get_key_event(property_id: str, event_name: str) -> Dict:
    """Get details for a specific key event."""
```

#### Measurement Protocol (2 tools)

**Tool #23: list_measurement_protocol_secrets**
```python
def list_measurement_protocol_secrets(property_id: str, stream_id: str) -> Dict:
    """
    List Measurement Protocol secrets for server-side tracking.
    
    Returns:
        {
            "success": True,
            "secrets": [
                {
                    "name": "properties/341922028/dataStreams/123/measurementProtocolSecrets/456",
                    "display_name": "Server-side tracking secret",
                    "secret_value": "abc123..."
                }
            ]
        }
    """
```

**Tool #24: get_measurement_protocol_secret**
```python
def get_measurement_protocol_secret(
    property_id: str, 
    stream_id: str, 
    secret_name: str
) -> Dict:
    """Get specific Measurement Protocol secret details."""
```

#### Advanced Reporting (2 tools)

**Tool #25: run_report**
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
    
    This REPLACES the basic run_ga4_report with much more capability.
    
    Args:
        property_id: GA4 property ID (default: "341922028")
        date_ranges: [{"start_date": "2025-10-25", "end_date": "2025-11-12"}]
        dimensions: ["date", "sessionDefaultChannelGroup", "country"]
        metrics: ["totalRevenue", "sessions", "activeUsers"]
        dimension_filter: Filter to specific dimensions (e.g., organic only)
        metric_filter: Filter to metric thresholds (e.g., revenue > 1000)
        order_bys: Sort results [{"metric": {"metricName": "totalRevenue"}, "desc": True}]
        limit: Max rows to return
    
    Returns:
        {
            "success": True,
            "data": <full API response>,
            "row_count": 19,
            "metric_totals": {  # CRITICAL: Pre-calculated!
                "totalRevenue": 90024.94,
                "sessions": 5132,
                "activeUsers": 3358
            }
        }
    """
```

**Tool #26: run_realtime_report**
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
        property_id: GA4 property ID (default: "341922028")
        dimensions: ["country", "deviceCategory", "pagePath"]
        metrics: ["activeUsers", "screenPageViews"]
    
    Returns:
        {
            "success": True,
            "data": <API response>,
            "metric_totals": {
                "activeUsers": 42,
                "screenPageViews": 156
            }
        }
    """
```

---

### Google Search Console Tools (3 tools)

**Tool #27: gsc_sites_list**
```python
def gsc_sites_list() -> Dict:
    """
    List all verified Search Console sites accessible to the user.
    
    Returns:
        {
            "success": True,
            "sites": [
                {
                    "site_url": "sc-domain:lightexports.com",
                    "permission_level": "siteOwner"
                },
                {
                    "site_url": "https://gatedepot.com/",
                    "permission_level": "siteOwner"
                },
                ... (all other accessible sites)
            ],
            "total_sites": 15
        }
    """
```

**Tool #28: gsc_search_analytics_query**
```python
def gsc_search_analytics_query(
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: List[str],
    row_limit: int = 1000
) -> Dict:
    """
    Run Search Console analytics query for Light Exports.
    
    This is the advanced version of query_gsc_analytics.
    
    Args:
        site_url: GSC site URL (e.g., "sc-domain:lightexports.com")
        start_date: "2025-10-25"
        end_date: "2025-11-12"
        dimensions: ["query", "page", "country", "device"]
        row_limit: Max 25000
    
    Returns:
        {
            "success": True,
            "rows": [...],
            "row_count": 1000
        }
    """
```

**Tool #29: gsc_sitemaps_list**
```python
def gsc_sitemaps_list(site_url: str) -> Dict:
    """
    List all sitemaps for Light Exports Search Console property.
    
    Returns:
        {
            "success": True,
            "sitemaps": [
                {
                    "path": "https://lightexports.com/sitemap.xml",
                    "last_submitted": "2025-11-01T10:00:00Z",
                    "is_pending": False,
                    "is_sitemaps_index": True,
                    "contents": [
                        {
                            "type": "web",
                            "submitted": 1234,
                            "indexed": 1100
                        }
                    ]
                }
            ]
        }
    """
```

**Tool #30: find_gsc_site**
```python
def find_gsc_site(query: str) -> Dict:
    """
    Find Light Exports GSC site by fuzzy search.
    
    Args:
        query: Search term (e.g., "lightexports", "light exports")
    """
```

---

### Google Merchant Center Tools (5 tools)

**Tool #31: gmc_accounts_list**
```python
def gmc_accounts_list() -> Dict:
    """
    List all Google Merchant Center accounts accessible to the user.
    
    Returns:
        {
            "success": True,
            "accounts": [
                {
                    "merchant_id": "5397681596",
                    "name": "Gate Depot",
                    "website_url": "https://gatedepot.com"
                },
                ... (all other accessible accounts)
            ],
            "total_accounts": 5
        }
    """
```

**Tool #32: gmc_accounts_get**
```python
def gmc_accounts_get(merchant_id: str) -> Dict:
    """
    Get detailed metadata for Gate Depot GMC account.
    
    Returns:
        {
            "success": True,
            "account": {
                "id": "5397681596",
                "name": "Gate Depot",
                "website_url": "https://gatedepot.com",
                "adult_content": False,
                "business_information": {
                    "address": {...},
                    "phone_number": "...",
                    "customer_service": {...}
                }
            }
        }
    """
```

**Tool #33: gmc_accounts_issues_list**
```python
def gmc_accounts_issues_list(
    merchant_id: str,
    page_size: Optional[int] = 100
) -> Dict:
    """
    List all account-level issues for Gate Depot GMC.
    
    Returns:
        {
            "success": True,
            "issues": [
                {
                    "title": "Missing return policy",
                    "severity": "error",
                    "detail": "Return policy not found on website",
                    "affected_products_count": 234,
                    "documentation_uri": "https://support.google.com/..."
                }
            ],
            "total_issues": 3,
            "issues_by_severity": {
                "error": 1,
                "warning": 2,
                "info": 0
            }
        }
    """
```

**Tool #34: gmc_products_list**
```python
def gmc_products_list(
    merchant_id: str,
    page_size: Optional[int] = 100,
    page_token: Optional[str] = None
) -> Dict:
    """
    List products in Gate Depot Merchant Center.
    
    Returns:
        {
            "success": True,
            "products": [
                {
                    "offer_id": "GATE-OPENER-AUTO-500",
                    "title": "Automatic Gate Opener 500",
                    "description": "Heavy-duty automatic opener...",
                    "price": {"value": "299.99", "currency": "USD"},
                    "availability": "in stock",
                    "condition": "new",
                    "brand": "Gate Depot",
                    "gtin": "1234567890123",
                    "mpn": "GO-AUTO-500",
                    "link": "https://gatedepot.com/products/...",
                    "image_link": "https://gatedepot.com/images/..."
                }
            ],
            "total_count": 1247,
            "next_page_token": "..."
        }
    """
```

**Tool #35: gmc_products_get**
```python
def gmc_products_get(merchant_id: str, product_id: str) -> Dict:
    """
    Get detailed info for a specific Gate Depot product.
    
    Args:
        merchant_id: "5397681596"
        product_id: Product offer ID (e.g., "GATE-OPENER-AUTO-500")
    
    Returns full product details including status, warnings, errors.
    """
```

**Tool #36: find_gmc_account**
```python
def find_gmc_account(query: str) -> Dict:
    """
    Find Gate Depot GMC account by fuzzy search.
    
    Args:
        query: Search term (e.g., "gatedepot", "gate depot", "5397681596")
    """
```

---

### Helper/Utility Tools (1 tool)

**Tool #37: summary**
```python
def summary() -> Dict:
    """
    Get unified summary of all accessible GA4/GSC/GMC resources.
    
    Returns:
        {
            "success": True,
            "ga4": {
                "accounts": 17,
                "properties": 28,
                "properties_list": [
                    {
                        "property_id": "341922028",
                        "display_name": "http://www.gatedepot.com - GA4"
                    },
                    ... (all properties)
                ]
            },
            "gsc": {
                "sites": 15,
                "sites_list": [
                    {
                        "site_url": "sc-domain:lightexports.com",
                        "permission_level": "siteOwner"
                    },
                    ... (all sites)
                ]
            },
            "gmc": {
                "accounts": 5,
                "accounts_list": [
                    {
                        "merchant_id": "5397681596",
                        "name": "Gate Depot",
                        "website_url": "https://gatedepot.com"
                    },
                    ... (all accounts)
                ]
            }
        }
    """
```

---

## Implementation Pattern

Every tool follows this exact pattern:

```python
def tool_name(param1: str, param2: Optional[int] = None) -> Dict:
    """
    Clear, detailed description with use cases and examples.
    
    Args:
        param1: Description with examples and valid values
        param2: Optional param description
    
    Returns:
        {
            "success": True,
            "data": <raw API response>,
            "summary_field": <pre-calculated value>
        }
    """
    try:
        # 1. Load credentials
        credentials = load_credentials()
        
        # 2. Build API client
        service = build('service_name', 'version', credentials=credentials)
        
        # 3. Make API call
        response = service.resource().method(
            param=param1,
            body={...}
        ).execute()
        
        # 4. Pre-calculate aggregations (CRITICAL!)
        # Always calculate totals/summaries server-side
        # NEVER rely on LLM to do arithmetic
        totals = {}
        if 'rows' in response:
            for i, metric in enumerate(metrics):
                totals[metric] = sum(
                    float(row['metricValues'][i]['value'])
                    for row in response['rows']
                )
        
        # 5. Return structured response
        return {
            "success": True,
            "data": response,
            "row_count": len(response.get('rows', [])),
            "metric_totals": totals,  # Pre-calculated!
            "summary": {}  # Any other pre-calculated values
        }
        
    except Exception as e:
        logger.error(f"Tool {tool_name} failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__
        }


# Add to TOOLS registry
TOOLS.append({
    "name": "tool_name",
    "description": """
    Comprehensive description that helps LLM understand when to use this tool.
    
    Use this tool when the user asks about:
    - Specific query pattern 1
    - Specific query pattern 2
    - Specific query pattern 3
    
    Examples:
    - "Show me X" → Use this tool with these params
    - "What is Y" → Use this tool with these params
    """,
    "inputSchema": {
        "type": "object",
        "properties": {
            "param1": {
                "type": "string",
                "description": "Detailed description with examples and constraints"
            },
            "param2": {
                "type": "integer",
                "description": "Description with valid range"
            }
        },
        "required": ["param1"]
    }
})

# Add to TOOL_FUNCTIONS mapping
TOOL_FUNCTIONS["tool_name"] = tool_name
```

---

## Critical Implementation Details

### 1. Pre-Calculate ALL Aggregations
**This is the #1 most important pattern!**

LLMs are terrible at arithmetic. Always calculate totals, sums, averages, percentages on the server.

```python
# ✅ CORRECT - Server calculates
metric_totals = {
    "totalRevenue": sum(float(row['metricValues'][0]['value']) for row in rows),
    "sessions": sum(int(row['metricValues'][1]['value']) for row in rows),
    "activeUsers": sum(int(row['metricValues'][2]['value']) for row in rows)
}

# Result: $90,024.94 ✅

# ❌ WRONG - Relies on LLM to sum 19 rows
# Just returns raw rows without totals
# Result: $95,194.36 ❌ (5.7% error!)
```

### 2. Tool Flexibility (No Hard-Coded Filtering)
Tools should NOT filter results to specific properties. Return all accessible data:

```python
def list_ga4_properties() -> Dict:
    """List ALL accessible GA4 properties"""
    # Get ALL properties
    response = admin.accountSummaries().list().execute()
    
    # Return everything - let Margot's system prompt guide which to use
    return {
        "success": True,
        "properties": all_properties,
        "total": len(all_properties)
    }
```

**Why?** Margot's system prompt handles default property selection. This keeps tools flexible for users who want to query other properties.

### 3. Comprehensive Tool Descriptions
LLMs select tools based entirely on descriptions. Be extremely explicit:

```python
# ✅ GOOD - Detailed with examples
"description": """
Run advanced GA4 report with filtering, sorting, and multiple date ranges.

Use this tool when the user asks about:
- Revenue by channel ("show me revenue by traffic source")
- Filtered analytics ("organic search traffic only")
- Sorted results ("top 10 pages by revenue")
- Date comparisons ("this month vs last month")
- Complex queries with multiple dimensions

This tool supports:
- Multiple date ranges for comparisons
- Dimension filters (e.g., sessionDefaultChannelGroup = 'Organic Search')
- Metric filters (e.g., totalRevenue > 1000)
- Sorting by any dimension or metric
- Up to 9 dimensions and 10 metrics

Examples:
- run_report(property_id="341922028", 
             date_ranges=[{"start_date": "2025-11-01", "end_date": "2025-11-12"}],
             dimensions=["sessionDefaultChannelGroup"],
             metrics=["totalRevenue", "sessions"],
             order_bys=[{"metric": {"metricName": "totalRevenue"}, "desc": True}])
"""

# ❌ BAD - Too generic
"description": "Run a GA4 report"
```

### 4. Error Handling
Always return structured errors:

```python
except Exception as e:
    logger.error(f"Tool {tool_name} failed: {e}", exc_info=True)
    return {
        "success": False,
        "error": str(e),
        "error_type": type(e).__name__,
        "tool_name": tool_name
    }
```

### 5. Logging
Use stderr for all logs (stdout is for JSON-RPC):

```python
logger.info(f"GA4 report executed: {len(rows)} rows")  # Goes to stderr ✅
print(json.dumps(response))  # Goes to stdout for MCP ✅
```

---

## Testing Strategy

After implementing all tools:

1. **Restart backend:**
   ```bash
   python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

2. **Verify startup logs:**
   ```
   [MCP] Google Cloud initialized (37 tools)
     - run_ga4_report
     - list_ga4_properties
     - get_ga4_top_pages
     - query_gsc_analytics
     - list_gsc_sites
     - get_gsc_top_queries
     - get_account_summaries
     - get_property_details
     - find_ga4_property
     - list_data_streams
     - get_data_stream
     - list_google_ads_links
     - find_google_ads_link
     - get_custom_dimensions_and_metrics
     - list_custom_dimensions
     - list_custom_metrics
     - get_custom_dimension
     - get_custom_metric
     - list_conversion_events
     - get_conversion_event
     - list_key_events
     - get_key_event
     - list_measurement_protocol_secrets
     - get_measurement_protocol_secret
     - run_report
     - run_realtime_report
     - gsc_sites_list
     - gsc_search_analytics_query
     - gsc_sitemaps_list
     - find_gsc_site
     - gmc_accounts_list
     - gmc_accounts_get
     - gmc_accounts_issues_list
     - gmc_products_list
     - gmc_products_get
     - find_gmc_account
     - summary
   ```

3. **Test each category with Margot:**

   **GA4 Queries:**
   - "Show me all my GA4 accounts" (summary)
   - "What's the timezone for Gate Depot's property?" (get_property_details)
   - "How many users are on gatedepot.com right now?" (run_realtime_report)
   - "Show me revenue from organic search only" (run_report with filter)
   - "What custom dimensions do I have?" (list_custom_dimensions)
   - "List my conversion events" (list_conversion_events)

   **GSC Queries:**
   - "Show me my Search Console sites" (gsc_sites_list)
   - "What sitemaps does Light Exports have?" (gsc_sitemaps_list)
   - "Top queries for Light Exports last 30 days" (gsc_search_analytics_query)

   **GMC Queries:**
   - "How many products are in my Merchant Center?" (gmc_products_list)
   - "Are there any issues with my GMC account?" (gmc_accounts_issues_list)
   - "Show me product GATE-OPENER-AUTO-500 details" (gmc_products_get)

4. **Verify accuracy:**
   - Real-time data matches actual site traffic
   - Filtered queries return correct subset
   - Totals are accurate (no LLM math errors)
   - Pagination works for large result sets

---

## Success Criteria

### Completeness
✅ All 37 tools implemented and registered  
✅ All tools appear in startup logs  
✅ Each tool has comprehensive description  
✅ All tools handle errors gracefully

### Accuracy
✅ All aggregations pre-calculated server-side  
✅ No LLM arithmetic errors (revenue matches API exactly)  
✅ Filtered results match filter criteria  
✅ Sorted results in correct order

### Scoping
✅ Tools return ALL accessible data (no hard-coded filtering)  
✅ Margot's system prompt guides her to use Gate Depot/Light Exports by default  
✅ Users can query other properties by explicitly mentioning them  
✅ Helper tools (summary, find_*) work across all properties

### Functionality
✅ Real-time queries work ("how many users right now?")  
✅ Filtered queries work ("organic search only")  
✅ Sorted queries work ("top 10 by revenue descending")  
✅ Complex queries work ("this month vs last month comparison")  
✅ Pagination works for large result sets  
✅ All error cases handled gracefully

### User Experience
✅ Margot auto-discovers properties ("Gate Depot revenue" → finds 341922028)  
✅ Queries complete in <5 seconds  
✅ Error messages are informative  
✅ Margot's responses are accurate and cite real data  
✅ No hallucinations

---

## File Structure

After implementation, the MCP server file should be organized as:

```python
# google_cloud_mcp_server.py

# 1. Imports and setup (50 lines)
# 2. OAuth/credentials (50 lines)
# 3. GA4 Account Management tools (150 lines)
# 4. GA4 Data Streams tools (50 lines)
# 5. GA4 Google Ads tools (50 lines)
# 6. GA4 Custom Dimensions/Metrics tools (150 lines)
# 7. GA4 Conversion/Key Events tools (100 lines)
# 8. GA4 Measurement Protocol tools (50 lines)
# 9. GA4 Reporting tools (200 lines)
# 10. GSC tools (150 lines)
# 11. GMC tools (200 lines)
# 12. Helper tools (100 lines)
# 13. TOOLS registry (400 lines)
# 14. TOOL_FUNCTIONS mapping (50 lines)
# 15. MCP protocol handlers (150 lines)
# 16. Main loop (50 lines)

# Total: ~2000 lines
```

---

## Next Steps

Hand this ticket to Claude Code with the instruction:

**"Please implement Backend-029: Google Cloud MCP Full Expansion. Add all 31 new tools to the existing google_cloud_mcp_server.py, maintaining the Python 3.9 compatibility pattern and pre-calculating all aggregations server-side. Tools should return ALL accessible data (no filtering) - Margot's system prompt will guide which properties to use by default."**
