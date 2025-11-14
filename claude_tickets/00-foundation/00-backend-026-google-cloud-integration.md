# Backend-026: Custom Google Cloud MCP Server with OAuth

## Status
- **Status**: Ready for Implementation
- **Priority**: High
- **Estimated Time**: 6-8 hours
- **Assignee**: Claude Code

## Context

Build a **custom MCP server using FastMCP** that makes direct API calls to Google Cloud services:
- **Google Analytics 4 (GA4)**: Website analytics, user behavior, conversion tracking
- **Google Search Console (GSC)**: Search performance, indexing status, sitemaps  
- **Google Merchant Center (GMC)**: Product listings, merchant account management
- **Google Drive**: File search and document retrieval

**Authentication**: OAuth 2.0 **desktop application flow** using your existing client secret file. The app will listen on a loopback address (e.g., `http://localhost:8080`) during authentication - no need to pre-register redirect URIs in Google Cloud Console.

**Why Custom MCP Server**: 
- Single OAuth flow for all Google services
- Full control over tool implementations
- Native Python integration with FastAPI backend
- Can customize data format and filtering
- No dependency on external MCP packages
- Desktop OAuth flow (no redirect URI registration needed)

## Architecture

```
User Query: "Show me my website traffic"
  ↓
Margot Backend (FastAPI)
  ↓
OAuth Service (gets user's access token)
  ↓
Custom Google Cloud MCP Server (FastMCP)
  ↓
Direct API Calls (using google-api-python-client):
  - analyticsdata_v1beta (GA4)
  - searchconsole_v1 (GSC)
  - content_v2_1 (GMC)
  - drive_v3 (Drive)
  ↓
Returns data to Margot
```

## OAuth Client Secret

Located at: `/Users/patrickkidwell/Desktop/Margot/client_secret_2_265267513550-g2hf69ehts3bafmbjtj7me504ebtaqne.apps.googleusercontent.com.json`

Required OAuth Scopes:
- `https://www.googleapis.com/auth/analytics.readonly` (GA4)
- `https://www.googleapis.com/auth/webmasters.readonly` (GSC)
- `https://www.googleapis.com/auth/content` (GMC)
- `https://www.googleapis.com/auth/drive.readonly` (Drive)

## Google API Tools to Implement

### GA4 Tools (Priority: High)
1. **run_ga4_report**: Run custom analytics reports
   - Parameters: property_id, start_date, end_date, dimensions, metrics
   - Returns: Report data with totals and breakdowns

2. **get_ga4_property_details**: Get property information
   - Parameters: property_id
   - Returns: Property name, timezone, currency, industry

3. **list_ga4_properties**: List all accessible GA4 properties
   - Returns: List of properties with IDs and names

4. **get_top_pages**: Get top-performing pages
   - Parameters: property_id, start_date, end_date, limit
   - Returns: Pages ranked by views/sessions

5. **get_traffic_sources**: Get traffic source breakdown
   - Parameters: property_id, start_date, end_date
   - Returns: Source/medium with sessions and conversions

### GSC Tools (Priority: High)
1. **query_gsc_analytics**: Search performance data
   - Parameters: site_url, start_date, end_date, dimensions
   - Returns: Search queries, pages, countries with clicks/impressions

2. **list_gsc_sites**: List verified sites
   - Returns: All sites user has access to

3. **get_top_queries**: Top search queries
   - Parameters: site_url, start_date, end_date, limit
   - Returns: Queries ranked by impressions/clicks

4. **get_top_pages**: Top pages in search
   - Parameters: site_url, start_date, end_date, limit
   - Returns: Pages ranked by clicks

5. **get_gsc_sitemaps**: List sitemaps
   - Parameters: site_url
   - Returns: Submitted sitemaps with status

### GMC Tools (Priority: Medium)
1. **list_gmc_accounts**: List merchant accounts
   - Returns: All accessible merchant accounts

2. **list_gmc_products**: List products
   - Parameters: merchant_id, page_size
   - Returns: Products with titles, IDs, status

3. **get_product_status**: Get product approval status
   - Parameters: merchant_id, product_id
   - Returns: Approval status and issues

4. **get_account_issues**: Get account-level issues
   - Parameters: merchant_id
   - Returns: Account health and warnings

### Drive Tools (Priority: Low - Can use existing)
1. **search_drive**: Semantic search
   - Parameters: query, max_results
   - Returns: Matching files with metadata

2. **get_drive_file**: Get file contents
   - Parameters: file_id
   - Returns: File content (text/docs converted)

## Technical Implementation

### 1. Setup Google API Python Client

**Add to `requirements.txt`**:
```txt
google-auth==2.29.0
google-auth-oauthlib==1.2.0
google-auth-httplib2==0.2.0
google-api-python-client==2.122.0
aiohttp==3.9.5
keyring==24.3.0
fastmcp==2.0.0
```

### 2. Create OAuth Service

**File**: `/app/services/google_oauth.py`

```python
"""Google OAuth 2.0 Authentication Service for Desktop Applications"""

import json
import logging
import secrets
import webbrowser
import asyncio
from pathlib import Path
from typing import Optional
from urllib.parse import urlencode
from aiohttp import web, ClientSession
import keyring
from google.oauth2.credentials import Credentials

logger = logging.getLogger(__name__)


class GoogleOAuthService:
    """Manages Google OAuth 2.0 authentication for desktop apps"""
    
    # OAuth endpoints
    TOKEN_URI = "https://oauth2.googleapis.com/token"
    AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
    
    # Required scopes
    SCOPES = [
        "https://www.googleapis.com/auth/analytics.readonly",
        "https://www.googleapis.com/auth/webmasters.readonly",
        "https://www.googleapis.com/auth/content",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    
    # Keychain service name
    KEYCHAIN_SERVICE = "margot-google-oauth"
    
    def __init__(self, client_secret_path: str):
        """Initialize OAuth service with client secret file"""
        self.client_secret_path = Path(client_secret_path)
        
        # Load client secret
        with open(self.client_secret_path, 'r') as f:
            client_config = json.load(f)
            self.client_id = client_config["installed"]["client_id"]
            self.client_secret = client_config["installed"]["client_secret"]
        
        # Token storage
        self.access_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        
        # OAuth flow state
        self._oauth_server: Optional[web.Application] = None
        self._oauth_runner: Optional[web.AppRunner] = None
        self._oauth_code: Optional[str] = None
        self._oauth_state: Optional[str] = None
    
    async def get_access_token(self) -> str:
        """Get valid access token, refreshing if needed"""
        # Try to load from keychain
        if not self.refresh_token:
            self.refresh_token = keyring.get_password(
                self.KEYCHAIN_SERVICE,
                "refresh_token"
            )
        
        if not self.refresh_token:
            raise RuntimeError(
                "Not authenticated. Please authenticate via the OAuth flow"
            )
        
        # Always refresh (tokens expire after ~1 hour)
        await self._refresh_access_token()
        return self.access_token
    
    def get_credentials(self) -> Credentials:
        """Get Google Credentials object for API client"""
        if not self.access_token or not self.refresh_token:
            raise RuntimeError("Not authenticated")
        
        return Credentials(
            token=self.access_token,
            refresh_token=self.refresh_token,
            token_uri=self.TOKEN_URI,
            client_id=self.client_id,
            client_secret=self.client_secret,
            scopes=self.SCOPES
        )
    
    async def authenticate(self) -> bool:
        """
        Run complete OAuth flow for desktop application.
        
        This will:
        1. Start a temporary HTTP server on localhost
        2. Open browser to Google consent screen
        3. Wait for OAuth callback
        4. Exchange code for tokens
        5. Store tokens in keychain
        
        Returns:
            True if authentication successful
        """
        try:
            # Find available port and start server
            port = await self._start_oauth_server()
            redirect_uri = f"http://localhost:{port}/callback"
            
            # Generate state for CSRF protection
            self._oauth_state = secrets.token_urlsafe(32)
            
            # Build authorization URL
            params = {
                "client_id": self.client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": " ".join(self.SCOPES),
                "state": self._oauth_state,
                "access_type": "offline",  # Get refresh token
                "prompt": "consent",  # Force consent to get refresh token
            }
            
            auth_url = f"{self.AUTH_URI}?{urlencode(params)}"
            
            logger.info(f"Opening browser for OAuth authentication...")
            logger.info(f"Listening on {redirect_uri}")
            
            # Open browser
            webbrowser.open(auth_url)
            
            # Wait for callback (timeout after 2 minutes)
            timeout = 120
            for _ in range(timeout):
                if self._oauth_code:
                    break
                await asyncio.sleep(1)
            else:
                logger.error("OAuth timeout - no callback received")
                await self._stop_oauth_server()
                return False
            
            # Stop server
            await self._stop_oauth_server()
            
            if not self._oauth_code:
                logger.error("No authorization code received")
                return False
            
            # Exchange code for tokens
            success = await self._exchange_code_for_tokens(
                self._oauth_code,
                redirect_uri
            )
            
            return success
            
        except Exception as e:
            logger.error(f"OAuth authentication failed: {e}")
            await self._stop_oauth_server()
            return False
    
    async def _start_oauth_server(self) -> int:
        """Start temporary HTTP server for OAuth callback"""
        app = web.Application()
        app.router.add_get('/callback', self._handle_oauth_callback)
        
        # Find available port starting from 8080
        port = 8080
        while port < 8090:
            try:
                runner = web.AppRunner(app)
                await runner.setup()
                site = web.TCPSite(runner, 'localhost', port)
                await site.start()
                
                self._oauth_server = app
                self._oauth_runner = runner
                
                logger.info(f"OAuth server listening on port {port}")
                return port
                
            except OSError:
                port += 1
                continue
        
        raise RuntimeError("Could not find available port for OAuth server")
    
    async def _stop_oauth_server(self):
        """Stop temporary HTTP server"""
        if self._oauth_runner:
            await self._oauth_runner.cleanup()
            self._oauth_runner = None
            self._oauth_server = None
            logger.info("OAuth server stopped")
    
    async def _handle_oauth_callback(self, request: web.Request) -> web.Response:
        """Handle OAuth callback from Google"""
        # Extract code and state from query params
        code = request.query.get('code')
        state = request.query.get('state')
        error = request.query.get('error')
        
        if error:
            logger.error(f"OAuth error: {error}")
            return web.Response(
                text="<h1>Authentication Failed</h1><p>You can close this window.</p>",
                content_type='text/html'
            )
        
        # Validate state
        if state != self._oauth_state:
            logger.error("OAuth state mismatch - possible CSRF attack")
            return web.Response(
                text="<h1>Security Error</h1><p>You can close this window.</p>",
                content_type='text/html'
            )
        
        # Store code for token exchange
        self._oauth_code = code
        
        logger.info("OAuth callback received successfully")
        
        return web.Response(
            text="""
            <html>
                <head><title>Authentication Successful</title></head>
                <body style="font-family: system-ui; padding: 50px; text-align: center;">
                    <h1>Authentication Successful!</h1>
                    <p>You can now close this window and return to Margot.</p>
                    <script>
                        setTimeout(() => window.close(), 3000);
                    </script>
                </body>
            </html>
            """,
            content_type='text/html'
        )
    
    async def _exchange_code_for_tokens(
        self,
        code: str,
        redirect_uri: str
    ) -> bool:
        """Exchange authorization code for access and refresh tokens"""
        async with ClientSession() as session:
            data = {
                "code": code,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            }
            
            async with session.post(self.TOKEN_URI, data=data) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"Token exchange failed: {error_text}")
                    return False
                
                tokens = await resp.json()
        
        # Store tokens
        self.access_token = tokens["access_token"]
        self.refresh_token = tokens.get("refresh_token")
        
        # Save refresh token to keychain
        if self.refresh_token:
            keyring.set_password(
                self.KEYCHAIN_SERVICE,
                "refresh_token",
                self.refresh_token
            )
            logger.info("Refresh token saved to keychain")
        
        logger.info("OAuth authentication successful!")
        return True
    
    async def _refresh_access_token(self):
        """Refresh access token using refresh token"""
        if not self.refresh_token:
            raise RuntimeError("No refresh token available")
        
        async with ClientSession() as session:
            data = {
                "refresh_token": self.refresh_token,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "grant_type": "refresh_token",
            }
            
            async with session.post(self.TOKEN_URI, data=data) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"Token refresh failed: {error_text}")
                    raise RuntimeError(f"Failed to refresh access token: {error_text}")
                
                tokens = await resp.json()
        
        self.access_token = tokens["access_token"]
        logger.info("Access token refreshed successfully")
    
    def is_authenticated(self) -> bool:
        """Check if user has completed OAuth flow"""
        return keyring.get_password(self.KEYCHAIN_SERVICE, "refresh_token") is not None
    
    def logout(self):
        """Clear stored tokens"""
        try:
            keyring.delete_password(self.KEYCHAIN_SERVICE, "refresh_token")
            self.access_token = None
            self.refresh_token = None
            logger.info("Logged out successfully")
        except keyring.errors.PasswordDeleteError:
            pass


# Singleton instance
_oauth_service: Optional[GoogleOAuthService] = None


def get_oauth_service() -> GoogleOAuthService:
    """Get or create OAuth service singleton"""
    global _oauth_service
    
    if _oauth_service is None:
        from app.config import settings
        _oauth_service = GoogleOAuthService(settings.google_client_secret_path)
    
    return _oauth_service
```

### 3. Create Custom FastMCP Server

**File**: `/app/mcp/google_cloud_mcp_server.py`

```python
"""
Custom Google Cloud MCP Server

Makes direct API calls to Google services using OAuth credentials.
Built with FastMCP for easy integration with Margot.
"""

import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from fastmcp import FastMCP
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from app.services.google_oauth import get_oauth_service

logger = logging.getLogger(__name__)

# Initialize FastMCP server
mcp = FastMCP("Google Cloud")


# ============================================================================
# GA4 Tools
# ============================================================================

@mcp.tool()
async def run_ga4_report(
    property_id: str,
    start_date: str,
    end_date: str,
    dimensions: List[str],
    metrics: List[str]
) -> Dict:
    """
    Run a Google Analytics 4 report.
    
    Args:
        property_id: GA4 property ID (e.g., "123456789")
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        dimensions: List of dimensions (e.g., ["date", "country"])
        metrics: List of metrics (e.g., ["activeUsers", "sessions"])
    
    Returns:
        Report data with rows and totals
    """
    try:
        oauth_service = get_oauth_service()
        credentials = oauth_service.get_credentials()
        
        # Build GA4 API client
        analytics = build('analyticsdata', 'v1beta', credentials=credentials)
        
        # Construct request
        request_body = {
            "dateRanges": [{"startDate": start_date, "endDate": end_date}],
            "dimensions": [{"name": dim} for dim in dimensions],
            "metrics": [{"name": metric} for metric in metrics],
        }
        
        # Execute request
        response = analytics.properties().runReport(
            property=f"properties/{property_id}",
            body=request_body
        ).execute()
        
        logger.info(f"GA4 report executed: {len(response.get('rows', []))} rows")
        
        return {
            "success": True,
            "data": response,
            "row_count": len(response.get('rows', []))
        }
        
    except Exception as e:
        logger.error(f"GA4 report failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@mcp.tool()
async def list_ga4_properties() -> Dict:
    """
    List all accessible GA4 properties.
    
    Returns:
        List of properties with IDs and display names
    """
    try:
        oauth_service = get_oauth_service()
        credentials = oauth_service.get_credentials()
        
        # Build GA4 Admin API client
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)
        
        # List account summaries
        response = admin.accountSummaries().list().execute()
        
        properties = []
        for account in response.get('accountSummaries', []):
            for prop in account.get('propertySummaries', []):
                properties.append({
                    "property_id": prop['property'].split('/')[-1],
                    "display_name": prop['displayName'],
                    "account": account.get('displayName', '')
                })
        
        logger.info(f"Found {len(properties)} GA4 properties")
        
        return {
            "success": True,
            "properties": properties,
            "count": len(properties)
        }
        
    except Exception as e:
        logger.error(f"List properties failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@mcp.tool()
async def get_top_pages(
    property_id: str,
    start_date: str,
    end_date: str,
    limit: int = 10
) -> Dict:
    """
    Get top-performing pages from GA4.
    
    Args:
        property_id: GA4 property ID
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        limit: Maximum number of pages to return
    
    Returns:
        Top pages with views and engagement metrics
    """
    try:
        oauth_service = get_oauth_service()
        credentials = oauth_service.get_credentials()
        
        analytics = build('analyticsdata', 'v1beta', credentials=credentials)
        
        request_body = {
            "dateRanges": [{"startDate": start_date, "endDate": end_date}],
            "dimensions": [{"name": "pagePath"}],
            "metrics": [
                {"name": "screenPageViews"},
                {"name": "averageSessionDuration"},
                {"name": "bounceRate"}
            ],
            "orderBys": [{"metric": {"metricName": "screenPageViews"}, "desc": True}],
            "limit": limit
        }
        
        response = analytics.properties().runReport(
            property=f"properties/{property_id}",
            body=request_body
        ).execute()
        
        pages = []
        for row in response.get('rows', []):
            pages.append({
                "page": row['dimensionValues'][0]['value'],
                "views": row['metricValues'][0]['value'],
                "avg_duration": row['metricValues'][1]['value'],
                "bounce_rate": row['metricValues'][2]['value']
            })
        
        return {
            "success": True,
            "pages": pages,
            "count": len(pages)
        }
        
    except Exception as e:
        logger.error(f"Get top pages failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


# ============================================================================
# GSC Tools
# ============================================================================

@mcp.tool()
async def query_gsc_analytics(
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: List[str] = ["query"]
) -> Dict:
    """
    Query Google Search Console analytics.
    
    Args:
        site_url: Site URL (e.g., "https://example.com/")
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        dimensions: Dimensions to group by (query, page, country, device)
    
    Returns:
        Search performance data with clicks, impressions, CTR, position
    """
    try:
        oauth_service = get_oauth_service()
        credentials = oauth_service.get_credentials()
        
        searchconsole = build('searchconsole', 'v1', credentials=credentials)
        
        request_body = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": dimensions,
            "rowLimit": 1000
        }
        
        response = searchconsole.searchanalytics().query(
            siteUrl=site_url,
            body=request_body
        ).execute()
        
        logger.info(f"GSC query executed: {len(response.get('rows', []))} rows")
        
        return {
            "success": True,
            "data": response.get('rows', []),
            "row_count": len(response.get('rows', []))
        }
        
    except Exception as e:
        logger.error(f"GSC query failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@mcp.tool()
async def list_gsc_sites() -> Dict:
    """
    List all verified GSC sites.
    
    Returns:
        List of sites with URLs and permission levels
    """
    try:
        oauth_service = get_oauth_service()
        credentials = oauth_service.get_credentials()
        
        searchconsole = build('searchconsole', 'v1', credentials=credentials)
        
        response = searchconsole.sites().list().execute()
        
        sites = response.get('siteEntry', [])
        
        logger.info(f"Found {len(sites)} GSC sites")
        
        return {
            "success": True,
            "sites": sites,
            "count": len(sites)
        }
        
    except Exception as e:
        logger.error(f"List GSC sites failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@mcp.tool()
async def get_top_queries(
    site_url: str,
    start_date: str,
    end_date: str,
    limit: int = 10
) -> Dict:
    """
    Get top search queries from GSC.
    
    Args:
        site_url: Site URL
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        limit: Maximum number of queries
    
    Returns:
        Top queries with clicks, impressions, CTR, position
    """
    try:
        oauth_service = get_oauth_service()
        credentials = oauth_service.get_credentials()
        
        searchconsole = build('searchconsole', 'v1', credentials=credentials)
        
        request_body = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": ["query"],
            "rowLimit": limit
        }
        
        response = searchconsole.searchanalytics().query(
            siteUrl=site_url,
            body=request_body
        ).execute()
        
        queries = []
        for row in response.get('rows', []):
            queries.append({
                "query": row['keys'][0],
                "clicks": row['clicks'],
                "impressions": row['impressions'],
                "ctr": row['ctr'],
                "position": row['position']
            })
        
        return {
            "success": True,
            "queries": queries,
            "count": len(queries)
        }
        
    except Exception as e:
        logger.error(f"Get top queries failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


# ============================================================================
# GMC Tools (TODO: Implement based on API documentation)
# ============================================================================

@mcp.tool()
async def list_gmc_accounts() -> Dict:
    """
    List Google Merchant Center accounts.
    
    Returns:
        List of merchant accounts
    """
    # TODO: Implement using Content API for Shopping
    return {
        "success": False,
        "error": "GMC integration not yet implemented"
    }


# ============================================================================
# Server Entry Point
# ============================================================================

if __name__ == "__main__":
    # Run MCP server
    mcp.run()
```

### 4. Update Config for Client Secret Path

**File**: `/app/config.py`

Add to Settings class:

```python
# Google OAuth Configuration
google_client_secret_path: str = Field(
    default="./secrets/google-client-secret.json",
    description="Path to Google OAuth client secret JSON file"
)
```

### 5. Create Authentication Endpoints

**File**: `/app/routers/auth.py`

```python
"""Authentication API endpoints for Google OAuth"""

import logging
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from app.services.google_oauth import get_oauth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/google/authenticate")
async def authenticate_google():
    """
    Start Google OAuth authentication flow.
    
    This will:
    1. Start a temporary HTTP server on localhost
    2. Open the user's browser to Google consent screen
    3. Wait for OAuth callback
    4. Exchange code for tokens
    5. Store tokens in keychain
    
    Returns:
        Success status and message
    """
    try:
        oauth_service = get_oauth_service()
        
        logger.info("Starting Google OAuth authentication...")
        success = await oauth_service.authenticate()
        
        if success:
            return {
                "success": True,
                "message": "Authentication successful! You can now use Google Cloud features."
            }
        else:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": "Authentication failed. Please try again."
                }
            )
            
    except Exception as e:
        logger.error(f"Authentication error: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": str(e)
            }
        )


@router.get("/google/status")
async def google_auth_status():
    """Check if user is authenticated with Google"""
    oauth_service = get_oauth_service()
    
    return {
        "authenticated": oauth_service.is_authenticated(),
        "scopes": oauth_service.SCOPES
    }


@router.post("/google/logout")
async def google_logout():
    """Log out and clear stored tokens"""
    oauth_service = get_oauth_service()
    oauth_service.logout()
    
    return {"success": True, "message": "Logged out successfully"}
```

### 6. Integrate MCP Server with Margot

**Create MCP Client**: `/app/mcp/google_cloud_client.py`

```python
"""Client for Custom Google Cloud MCP Server"""

import asyncio
import logging
import subprocess
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)


class GoogleCloudMCPClient:
    """Client for custom Google Cloud MCP server"""
    
    def __init__(self):
        self.process: Optional[subprocess.Popen] = None
        self.initialized = False
    
    async def connect(self):
        """Start the MCP server process"""
        try:
            logger.info("Starting Google Cloud MCP server...")
            
            # Start FastMCP server
            self.process = subprocess.Popen(
                ["python", "-m", "app.mcp.google_cloud_mcp_server"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            
            # Wait for initialization
            await asyncio.sleep(1)
            
            self.initialized = True
            logger.info("Google Cloud MCP server started")
            
        except Exception as e:
            logger.error(f"Failed to start MCP server: {e}")
            raise
    
    def get_tools_for_llm(self) -> List[Dict]:
        """Get tool definitions for LLM"""
        if not self.initialized:
            raise RuntimeError("MCP server not initialized")
        
        # Return tool definitions
        # FastMCP will handle actual execution
        return [
            {
                "type": "function",
                "function": {
                    "name": "gcloud_run_ga4_report",
                    "description": "Run a Google Analytics 4 report with custom dimensions and metrics",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "property_id": {"type": "string"},
                            "start_date": {"type": "string"},
                            "end_date": {"type": "string"},
                            "dimensions": {"type": "array", "items": {"type": "string"}},
                            "metrics": {"type": "array", "items": {"type": "string"}}
                        },
                        "required": ["property_id", "start_date", "end_date", "dimensions", "metrics"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "gcloud_list_ga4_properties",
                    "description": "List all accessible Google Analytics 4 properties",
                    "parameters": {
                        "type": "object",
                        "properties": {}
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "gcloud_get_top_pages",
                    "description": "Get top-performing pages from Google Analytics 4",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "property_id": {"type": "string"},
                            "start_date": {"type": "string"},
                            "end_date": {"type": "string"},
                            "limit": {"type": "integer", "default": 10}
                        },
                        "required": ["property_id", "start_date", "end_date"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "gcloud_query_gsc_analytics",
                    "description": "Query Google Search Console search performance data",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "site_url": {"type": "string"},
                            "start_date": {"type": "string"},
                            "end_date": {"type": "string"},
                            "dimensions": {"type": "array", "items": {"type": "string"}}
                        },
                        "required": ["site_url", "start_date", "end_date"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "gcloud_list_gsc_sites",
                    "description": "List all verified Google Search Console sites",
                    "parameters": {
                        "type": "object",
                        "properties": {}
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "gcloud_get_top_queries",
                    "description": "Get top search queries from Google Search Console",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "site_url": {"type": "string"},
                            "start_date": {"type": "string"},
                            "end_date": {"type": "string"},
                            "limit": {"type": "integer", "default": 10}
                        },
                        "required": ["site_url", "start_date", "end_date"]
                    }
                }
            }
        ]
    
    async def disconnect(self):
        """Stop the MCP server"""
        if self.process:
            self.process.terminate()
            self.process.wait()
            self.initialized = False


# Singleton
_gcloud_client: Optional[GoogleCloudMCPClient] = None


async def get_google_cloud_client() -> GoogleCloudMCPClient:
    """Get or create MCP client singleton"""
    global _gcloud_client
    
    if _gcloud_client is None:
        _gcloud_client = GoogleCloudMCPClient()
        await _gcloud_client.connect()
    
    return _gcloud_client
```

### 7. Update Meta-Router

**File**: `/app/services/meta_router.py`

Add to prompt:

```python
5. GOOGLE_CLOUD if:
   - Query mentions "Google Analytics", "GA4", "website traffic", "analytics"
   - Query mentions "Google Search Console", "GSC", "search performance"
   - Query mentions "Google Merchant Center", "GMC", "products"
   - Query asks about "conversions", "page views", "bounce rate"
   - Query mentions "top queries", "top pages", "search rankings"
   - User says "my website", "my analytics", "my traffic"
```

### 8. Update Chat Router

**File**: `/app/routers/chat.py`

Add tool loading and execution.

## Implementation Steps

1. **Setup** (30 minutes)
   - [ ] Move client secret to `./secrets/google-client-secret.json`
   - [ ] Add to `.gitignore`: `secrets/`
   - [ ] Update Google Cloud Console redirect URI
   - [ ] Install dependencies

2. **OAuth Service** (1.5 hours)
   - [ ] Create `google_oauth.py`
   - [ ] Implement OAuth flow
   - [ ] Add Keychain integration
   - [ ] Test authentication

3. **Auth Endpoints** (45 minutes)
   - [ ] Create `auth.py` router
   - [ ] Add start/callback/status endpoints
   - [ ] Test OAuth flow end-to-end

4. **FastMCP Server** (3 hours)
   - [ ] Create `google_cloud_mcp_server.py`
   - [ ] Implement GA4 tools (run_report, list_properties, top_pages)
   - [ ] Implement GSC tools (query_analytics, list_sites, top_queries)
   - [ ] Test API calls

5. **Integration** (1.5 hours)
   - [ ] Create MCP client wrapper
   - [ ] Update meta-router
   - [ ] Update chat router
   - [ ] Add tool execution

6. **Testing** (1 hour)
   - [ ] Test OAuth flow
   - [ ] Test each tool
   - [ ] Test end-to-end queries
   - [ ] Verify error handling

## Testing Commands

### 1. Authenticate
```bash
curl -X POST http://localhost:8000/api/auth/google/start
# Open auth_url in browser
# Complete OAuth flow

curl http://localhost:8000/api/auth/google/status
# Should show: {"authenticated": true}
```

### 2. Test Queries
```
"Show me my website traffic for the last 30 days"
"What are my top search queries?"
"List my Google Analytics properties"
"What are my top-performing pages?"
```

## Success Criteria

- [ ] OAuth flow completes successfully
- [ ] Tokens stored in macOS Keychain
- [ ] FastMCP server starts and runs
- [ ] GA4 API calls work (properties, reports, top pages)
- [ ] GSC API calls work (sites, queries, analytics)
- [ ] Meta-router identifies Google Cloud queries
- [ ] Chat router executes tools correctly
- [ ] Real data retrieved from user's accounts
- [ ] Error handling works for auth failures

## Google Cloud Console Setup

Before implementation, enable the required APIs in Google Cloud Console:

1. **Enable APIs**:
   - Go to: https://console.cloud.google.com/apis/library
   - Enable these APIs:
     - Google Analytics Data API
     - Google Analytics Admin API
     - Google Search Console API
     - Content API for Shopping (GMC)
     - Google Drive API

2. **Verify OAuth Client**:
   - Go to: https://console.cloud.google.com/apis/credentials
   - Confirm client ID `265267513550-g2hf69ehts3bafmbjtj7me504ebtaqne` exists
   - Application type should be "Desktop app"
   - **No redirect URIs needed** - desktop apps use loopback addresses

3. **Verify OAuth Consent Screen**:
   - Go to: https://console.cloud.google.com/apis/credentials/consent
   - Confirm required scopes are listed:
     - Google Analytics API (readonly)
     - Google Search Console API (readonly)
     - Google Content API for Shopping
     - Google Drive API (readonly)

## Dependencies

```txt
# Google API Client
google-auth==2.29.0
google-auth-oauthlib==1.2.0
google-auth-httplib2==0.2.0
google-api-python-client==2.122.0

# OAuth and Security
aiohttp==3.9.5
keyring==24.3.0

# FastMCP
fastmcp==2.0.0
```

## Future Enhancements

- [ ] Add GMC tools (Content API integration)
- [ ] Add more GA4 reports (traffic sources, demographics)
- [ ] Add GSC sitemap management
- [ ] Implement data caching for performance
- [ ] Add response formatting (charts, tables)
- [ ] Build dashboard-style responses

## Notes

- FastMCP handles MCP protocol automatically
- Google API client libraries handle authentication
- Single OAuth flow for all services
- Token refresh handled by OAuth service
- Full control over what data to expose
- Can add more tools easily

## Risk Assessment

**Medium Risk**:
- OAuth flow complexity
- Google API quotas
- Token management
- Multiple API integrations

**Mitigation**:
- Clear error messages
- Comprehensive testing
- Rate limiting
- Graceful fallbacks
