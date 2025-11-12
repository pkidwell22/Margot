# 02-mcp-002: Google Cloud MCP Server

**Status**: 🔴 BLOCKED  
**Phase**: 02 - MCP Integration  
**Priority**: P1 - Key integration  
**Estimated Effort**: 16-20 hours

## Description

Build a comprehensive MCP server wrapping Google Cloud APIs for Analytics, Search Console, and Merchant Center. This enables Margot to analyze website performance, check search rankings, and manage e-commerce data - a key differentiator for your use case.

## Dependencies

- ✅ 00-backend-003: Firecrawl MCP Server (establishes MCP patterns)
- Google Cloud account with appropriate APIs enabled
- Service account credentials

## Google Cloud APIs to Integrate

### 1. Google Analytics 4 (GA4)
**Use Cases:**
- Analyze website traffic and user behavior
- Generate performance reports
- Identify trends and anomalies
- Compare time periods

**Key Methods:**
- `run_report`: Run custom analytics reports
- `get_property_details`: Get property configuration
- `list_accounts`: List accessible accounts

### 2. Google Search Console
**Use Cases:**
- Check search rankings for keywords
- Identify SEO opportunities
- Analyze click-through rates
- Find indexing issues

**Key Methods:**
- `search_analytics_query`: Get search performance data
- `inspect_url`: Check indexing status
- `list_sitemaps`: View submitted sitemaps

### 3. Google Merchant Center
**Use Cases:**
- Monitor product feed status
- Check for product errors
- Analyze shopping performance
- Manage product data

**Key Methods:**
- `list_products`: Get product catalog
- `get_product_status`: Check product approval status
- `list_account_issues`: Identify feed problems

## Project Structure
```
margot-mcp-servers/
├── google_cloud/
│   ├── __init__.py
│   ├── server.py              # Main MCP server
│   ├── clients/
│   │   ├── __init__.py
│   │   ├── analytics.py       # GA4 client
│   │   ├── search_console.py  # GSC client
│   │   └── merchant_center.py # GMC client
│   ├── auth/
│   │   ├── __init__.py
│   │   └── credentials.py     # Credential management
│   ├── config.py
│   ├── requirements.txt
│   └── README.md
```

## Implementation Tasks

### 1. Dependencies
```python
# requirements.txt
fastmcp==2.0.0
google-analytics-data==0.18.0
google-api-python-client==2.108.0
google-auth==2.25.0
google-auth-oauthlib==1.2.0
google-auth-httplib2==0.2.0
pydantic==2.5.0
python-dotenv==1.0.0
tenacity==8.2.3
```

### 2. Authentication Setup
```python
# google_cloud/auth/credentials.py
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
import os
from pathlib import Path

class GoogleCloudAuth:
    """Manage Google Cloud authentication"""
    
    def __init__(self):
        self.credentials_path = os.getenv(
            "GOOGLE_APPLICATION_CREDENTIALS",
            str(Path.home() / ".config/margot/google_credentials.json")
        )
    
    def get_analytics_credentials(self):
        """Get credentials for Analytics Data API"""
        SCOPES = ['https://www.googleapis.com/auth/analytics.readonly']
        
        credentials = service_account.Credentials.from_service_account_file(
            self.credentials_path,
            scopes=SCOPES
        )
        return credentials
    
    def get_search_console_credentials(self):
        """Get credentials for Search Console API"""
        SCOPES = ['https://www.googleapis.com/auth/webmasters.readonly']
        
        credentials = service_account.Credentials.from_service_account_file(
            self.credentials_path,
            scopes=SCOPES
        )
        return credentials
    
    def get_merchant_center_credentials(self):
        """Get credentials for Merchant Center API"""
        SCOPES = ['https://www.googleapis.com/auth/content']
        
        credentials = service_account.Credentials.from_service_account_file(
            self.credentials_path,
            scopes=SCOPES
        )
        return credentials
```

### 3. Google Analytics Client
```python
# google_cloud/clients/analytics.py
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    RunReportRequest,
    Dimension,
    Metric,
    DateRange,
)
from typing import Dict, List, Any
from tenacity import retry, stop_after_attempt, wait_exponential

class AnalyticsClient:
    """Client for Google Analytics 4 API"""
    
    def __init__(self, credentials):
        self.client = BetaAnalyticsDataClient(credentials=credentials)
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def run_report(
        self,
        property_id: str,
        start_date: str,
        end_date: str,
        dimensions: List[str],
        metrics: List[str],
        limit: int = 10,
    ) -> Dict[str, Any]:
        """
        Run a custom analytics report
        
        Args:
            property_id: GA4 property ID (e.g., "properties/123456")
            start_date: Start date (YYYY-MM-DD or 'yesterday', '7daysAgo')
            end_date: End date (YYYY-MM-DD or 'today')
            dimensions: List of dimension names (e.g., ['city', 'country'])
            metrics: List of metric names (e.g., ['activeUsers', 'sessions'])
            limit: Maximum rows to return
            
        Returns:
            Dict with success, data, and row_count
        """
        try:
            request = RunReportRequest(
                property=f"properties/{property_id}",
                dimensions=[Dimension(name=dim) for dim in dimensions],
                metrics=[Metric(name=metric) for metric in metrics],
                date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
                limit=limit,
            )
            
            response = self.client.run_report(request)
            
            # Format response for LLM
            rows = []
            for row in response.rows:
                row_data = {
                    "dimensions": {
                        dim.name: value.value
                        for dim, value in zip(response.dimension_headers, row.dimension_values)
                    },
                    "metrics": {
                        metric.name: value.value
                        for metric, value in zip(response.metric_headers, row.metric_values)
                    }
                }
                rows.append(row_data)
            
            return {
                "success": True,
                "property_id": property_id,
                "date_range": f"{start_date} to {end_date}",
                "row_count": len(rows),
                "data": rows,
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"Analytics API error: {str(e)}",
            }
```

### 4. Search Console Client
```python
# google_cloud/clients/search_console.py
from googleapiclient.discovery import build
from typing import Dict, List, Any
from tenacity import retry, stop_after_attempt, wait_exponential

class SearchConsoleClient:
    """Client for Google Search Console API"""
    
    def __init__(self, credentials):
        self.service = build('searchconsole', 'v1', credentials=credentials)
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def search_analytics(
        self,
        site_url: str,
        start_date: str,
        end_date: str,
        dimensions: List[str] = None,
        row_limit: int = 100,
    ) -> Dict[str, Any]:
        """
        Get search analytics data
        
        Args:
            site_url: Site URL (e.g., 'https://example.com/' or 'sc-domain:example.com')
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            dimensions: Dimensions to group by (query, page, country, device, etc.)
            row_limit: Maximum rows to return
            
        Returns:
            Dict with success, data, and statistics
        """
        if dimensions is None:
            dimensions = ['query']
        
        try:
            request_body = {
                'startDate': start_date,
                'endDate': end_date,
                'dimensions': dimensions,
                'rowLimit': row_limit,
            }
            
            response = self.service.searchanalytics().query(
                siteUrl=site_url,
                body=request_body
            ).execute()
            
            rows = response.get('rows', [])
            
            return {
                "success": True,
                "site_url": site_url,
                "date_range": f"{start_date} to {end_date}",
                "row_count": len(rows),
                "data": rows,
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"Search Console API error: {str(e)}",
            }
```

### 5. MCP Server Tools
```python
# google_cloud/server.py
from fastmcp import FastMCP
from clients.analytics import AnalyticsClient
from clients.search_console import SearchConsoleClient
from clients.merchant_center import MerchantCenterClient
from auth.credentials import GoogleCloudAuth
import os

mcp = FastMCP("Google Cloud Services")

# Initialize auth and clients
auth = GoogleCloudAuth()
analytics = AnalyticsClient(auth.get_analytics_credentials())
search_console = SearchConsoleClient(auth.get_search_console_credentials())
merchant_center = MerchantCenterClient(auth.get_merchant_center_credentials())

@mcp.tool()
async def analyze_website_traffic(
    property_id: str,
    start_date: str = "7daysAgo",
    end_date: str = "today",
    breakdown_by: str = "country",
) -> dict:
    """
    Analyze website traffic from Google Analytics 4.
    
    Use this when the user wants to understand website performance,
    see visitor statistics, or analyze user behavior.
    
    Args:
        property_id: GA4 property ID (numbers only, e.g., "123456789")
        start_date: Start date (YYYY-MM-DD or relative like '7daysAgo', '30daysAgo')
        end_date: End date (YYYY-MM-DD or 'today', 'yesterday')
        breakdown_by: How to break down data (country, city, page, source, device)
        
    Returns:
        Website traffic analysis with key metrics.
        
    Examples:
        - "How's my website traffic this week?"
        - "Compare traffic from last month to this month"
        - "Which pages are most popular?"
    """
    dimension_map = {
        "country": "country",
        "city": "city", 
        "page": "pagePath",
        "source": "sessionSource",
        "device": "deviceCategory",
    }
    
    dimension = dimension_map.get(breakdown_by, "country")
    
    result = await analytics.run_report(
        property_id=property_id,
        start_date=start_date,
        end_date=end_date,
        dimensions=[dimension],
        metrics=["activeUsers", "sessions", "screenPageViews"],
        limit=20,
    )
    
    return result

@mcp.tool()
async def check_search_rankings(
    site_url: str,
    start_date: str,
    end_date: str,
    top_n: int = 50,
) -> dict:
    """
    Check search rankings and SEO performance from Google Search Console.
    
    Use this when the user wants to see how their site performs in Google Search,
    which keywords drive traffic, or identify SEO opportunities.
    
    Args:
        site_url: Site URL (e.g., 'https://example.com/' or 'sc-domain:example.com')
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        top_n: Number of top queries to return (1-100)
        
    Returns:
        Search performance data with queries, clicks, impressions, CTR, and position.
        
    Examples:
        - "What are my top search queries this month?"
        - "How is my SEO performance?"
        - "Show me keywords with high impressions but low clicks"
    """
    result = await search_console.search_analytics(
        site_url=site_url,
        start_date=start_date,
        end_date=end_date,
        dimensions=['query'],
        row_limit=top_n,
    )
    
    return result

@mcp.tool()
async def analyze_product_performance(
    merchant_id: str,
    country: str = "US",
) -> dict:
    """
    Analyze product performance in Google Merchant Center.
    
    Use this when the user wants to check product feed status,
    identify errors, or see shopping performance.
    
    Args:
        merchant_id: Merchant Center account ID
        country: Target country code (US, UK, CA, etc.)
        
    Returns:
        Product performance analysis with approval status and issues.
        
    Examples:
        - "How are my products doing in Merchant Center?"
        - "Are there any product feed errors?"
        - "Show me product approval status"
    """
    result = await merchant_center.get_product_status(
        merchant_id=merchant_id,
        country=country,
    )
    
    return result

if __name__ == "__main__":
    mcp.run(transport="stdio")
```

## Setup Instructions

### 1. Enable Google Cloud APIs
```bash
# Enable required APIs in Google Cloud Console
gcloud services enable analyticsdata.googleapis.com
gcloud services enable searchconsole.googleapis.com  
gcloud services enable content.googleapis.com
```

### 2. Create Service Account
```bash
# Create service account
gcloud iam service-accounts create margot-mcp \
    --display-name="Margot MCP Server"

# Create and download key
gcloud iam service-accounts keys create ~/.config/margot/google_credentials.json \
    --iam-account=margot-mcp@PROJECT_ID.iam.gserviceaccount.com
```

### 3. Grant Permissions
- Add service account email to Google Analytics properties (Viewer role)
- Add service account to Search Console properties (Owner role)
- Add service account to Merchant Center (Admin role)

## Testing Strategy

```python
# tests/test_google_cloud_mcp.py
import pytest

@pytest.mark.asyncio
async def test_analytics_report():
    """Test GA4 report generation"""
    result = await analytics.run_report(
        property_id="123456789",
        start_date="7daysAgo",
        end_date="today",
        dimensions=["country"],
        metrics=["activeUsers"],
    )
    
    assert result["success"] == True
    assert "data" in result
    assert len(result["data"]) > 0

@pytest.mark.asyncio
async def test_search_console_query():
    """Test Search Console query"""
    result = await search_console.search_analytics(
        site_url="https://example.com/",
        start_date="2024-01-01",
        end_date="2024-01-31",
        dimensions=["query"],
    )
    
    assert result["success"] == True
```

## Success Criteria

- [ ] Google Cloud authentication working
- [ ] Analytics API returning traffic data
- [ ] Search Console API returning search data
- [ ] Merchant Center API returning product data
- [ ] MCP tools callable from main backend
- [ ] Error handling for API failures
- [ ] Retry logic with exponential backoff
- [ ] Comprehensive tool descriptions for LLM
- [ ] Documentation for setup and usage

## Performance Targets

- API response time: \u003c5 seconds (p95)
- Proper caching to avoid rate limits
- Graceful handling of quota limits

## Dependencies

- 00-backend-003: Firecrawl MCP Server (MCP pattern established)
- Google Cloud account with APIs enabled
- Service account with appropriate permissions

## Blocks

- 04-workflows-001: Analytics Workflow (depends on GA4 data)

## References

- Google Analytics Data API: https://developers.google.com/analytics/devguides/reporting/data/v1
- Search Console API: https://developers.google.com/webmaster-tools/v1/api_reference_index
- Merchant Center API: https://developers.google.com/shopping-content/reference/rest
- Architectural guide: "Model Context Protocol"

## Notes

**Service Account vs OAuth**: Using service accounts for server-to-server auth. For user-specific data access, OAuth2 flow would be needed (future enhancement).

**Rate Limits**: Each API has different rate limits. Implement caching and request batching to stay within limits.

**Data Privacy**: Be careful with PII in analytics data. Consider filtering sensitive dimensions.
