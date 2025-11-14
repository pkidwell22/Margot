# Backend-026a: Fix Google OAuth for Desktop Application Flow

## Status
- **Status**: Ready for Implementation
- **Priority**: **CRITICAL** - Blocks Google Cloud integration
- **Estimated Time**: 1-2 hours
- **Assignee**: Claude Code
- **Depends On**: Backend-026 (partially implemented)

## Problem

The current OAuth implementation uses a **web application flow** instead of **desktop application flow**, causing authentication to fail at the callback step:

```
User authenticates → Google authorizes ✅
  ↓
Google redirects to http://localhost:8765/oauth/callback
  ↓
❌ ERR_CONNECTION_REFUSED (nothing listening on port 8765)
  ↓
❌ Authentication fails
```

**Root Causes:**
1. Hardcoded redirect URI: `http://localhost:8765/oauth/callback`
2. No temporary HTTP server to receive callback
3. Backend callback endpoint at different path: `/api/auth/google/callback`
4. Paths don't match: `/oauth/callback` vs `/api/auth/google/callback`

## Solution

Implement proper **desktop application OAuth flow** with:
1. ✅ Temporary HTTP server on dynamic port (8080-8089)
2. ✅ Dynamic redirect URI based on available port
3. ✅ Server handles callback directly (not FastAPI endpoint)
4. ✅ Server shuts down after receiving code
5. ✅ No need to pre-register redirect URIs in Console

## Architecture Change

### Before (Web App Flow - BROKEN ❌)
```
User → FastAPI /start → Returns auth URL
  ↓
Browser opens Google consent
  ↓
Google redirects to http://localhost:8765/oauth/callback
  ↓
❌ Nothing listening on 8765
  ↓
❌ FAILS
```

### After (Desktop App Flow - CORRECT ✅)
```
User → FastAPI /start → Starts temp server on port 8082
  ↓
Returns auth URL with redirect_uri=http://localhost:8082/callback
  ↓
Browser opens Google consent
  ↓
Google redirects to http://localhost:8082/callback
  ↓
✅ Temp server receives callback
  ↓
✅ Exchanges code for tokens
  ↓
✅ Saves to Keychain
  ↓
✅ Shows success page
  ↓
✅ Shuts down temp server
```

## Technical Implementation

### 1. Update OAuth Service

**File**: `/app/services/google_oauth.py`

Replace the entire `GoogleOAuthService` class with this implementation:

```python
"""
Google OAuth 2.0 Authentication Service

Implements desktop application OAuth flow with temporary HTTP server.
"""

import json
import logging
import secrets
import webbrowser
import asyncio
from typing import Dict, Optional
from pathlib import Path
from urllib.parse import urlencode
from aiohttp import web, ClientSession
import keyring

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
            
            # Clear OAuth state
            self._oauth_code = None
            self._oauth_state = None
            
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
                text="""
                <html>
                    <head><title>Authentication Failed</title></head>
                    <body style="font-family: system-ui; padding: 50px; text-align: center;">
                        <h1>❌ Authentication Failed</h1>
                        <p>Error: {}</p>
                        <p>You can close this window.</p>
                    </body>
                </html>
                """.format(error),
                content_type='text/html'
            )
        
        # Validate state
        if state != self._oauth_state:
            logger.error("OAuth state mismatch - possible CSRF attack")
            return web.Response(
                text="""
                <html>
                    <head><title>Security Error</title></head>
                    <body style="font-family: system-ui; padding: 50px; text-align: center;">
                        <h1>🔒 Security Error</h1>
                        <p>State validation failed. Possible CSRF attack.</p>
                        <p>You can close this window.</p>
                    </body>
                </html>
                """,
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
                    <h1>✅ Authentication Successful!</h1>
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

### 2. Update Auth Router

**File**: `/app/routers/auth.py`

Update the `/google/start` endpoint to use the new flow:

```python
"""
Authentication API endpoints

Handles Google OAuth flow for Margot.
"""

import logging
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from app.services.google_oauth import get_oauth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/google/start")
async def start_google_oauth():
    """
    Start Google OAuth flow.
    
    This will:
    1. Start a temporary HTTP server on localhost
    2. Open your browser to Google consent screen  
    3. Wait for authorization
    4. Automatically receive callback
    5. Save tokens to Keychain
    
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
                    "error": "Authentication failed or timed out. Please try again."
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

### 3. Remove Old Callback Endpoint

The `/google/callback` GET endpoint is no longer needed - delete it from `auth.py` since the temporary server handles callbacks directly.

## Implementation Steps

1. **Backup Current Files** (2 minutes)
   ```bash
   cp app/services/google_oauth.py app/services/google_oauth.py.backup
   cp app/routers/auth.py app/routers/auth.py.backup
   ```

2. **Update OAuth Service** (30 minutes)
   - Replace entire `GoogleOAuthService` class
   - Add `_start_oauth_server()` method
   - Add `_stop_oauth_server()` method  
   - Add `_handle_oauth_callback()` method
   - Update `authenticate()` to use temp server

3. **Update Auth Router** (10 minutes)
   - Update `/google/start` endpoint
   - Remove `/google/callback` endpoint (not needed anymore)

4. **Test OAuth Flow** (20 minutes)
   - Clear old tokens: `keyring.delete_password("margot-google-oauth", "refresh_token")`
   - Restart backend
   - Call `/api/auth/google/start`
   - Complete OAuth in browser
   - Verify callback works
   - Verify tokens saved

## Testing

### 1. Clear Old State
```bash
# Remove old refresh token
python -c "import keyring; keyring.delete_password('margot-google-oauth', 'refresh_token')"
```

### 2. Restart Backend
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
uvicorn app.main:app --reload
```

### 3. Test OAuth Flow
```bash
curl -X POST http://localhost:8000/api/auth/google/start
```

**Expected Flow:**
1. ✅ Server starts temp HTTP server on port 8080-8089
2. ✅ Browser opens to Google consent screen
3. ✅ You authorize Margot
4. ✅ Google redirects to `http://localhost:{port}/callback`
5. ✅ Temp server receives callback
6. ✅ Browser shows "Authentication Successful!"
7. ✅ Tokens saved to Keychain
8. ✅ Temp server shuts down
9. ✅ API returns `{"success": true, ...}`

### 4. Verify Authentication
```bash
curl http://localhost:8000/api/auth/google/status
# Should return: {"authenticated": true, "scopes": [...]}
```

### 5. Test Token Refresh
Try using a Google Cloud tool (after implementing MCP client).

## Success Criteria

- [x] OAuth flow completes without `ERR_CONNECTION_REFUSED`
- [x] Temp server starts on available port (8080-8089)
- [x] Browser shows success page after authorization
- [x] Refresh token saved to macOS Keychain
- [x] Can verify authentication status via API
- [x] Subsequent requests use saved tokens
- [x] No need to configure redirect URIs in Console

## Key Differences from Web App Flow

| Aspect | Web App (Old ❌) | Desktop App (New ✅) |
|--------|-----------------|---------------------|
| Redirect URI | Hardcoded: `http://localhost:8765/oauth/callback` | Dynamic: `http://localhost:{port}/callback` |
| HTTP Server | FastAPI handles callback | Temporary aiohttp server |
| Port | Fixed 8765 | Auto-selected 8080-8089 |
| Console Setup | Must pre-register URI | No pre-registration needed |
| Callback Path | `/oauth/callback` vs `/api/auth/google/callback` mismatch | Direct handling at `/callback` |
| Server Lifecycle | Always running | Starts/stops per auth flow |

## Why This Approach is Correct

From Google's OAuth documentation for desktop apps:

> "For desktop applications, you configure your application's code to listen on a loopback address (e.g., http://localhost:8080) and use that address in your authentication request. **You do not need to add this redirect URI to your OAuth client configuration in the Google Cloud Console.**"

Benefits:
- ✅ More secure (no fixed redirect URI to hijack)
- ✅ Simpler setup (no Console configuration needed)
- ✅ Follows Google's recommended pattern
- ✅ Works on any available port
- ✅ Proper desktop application behavior

## Notes

- The temporary server is ONLY running during OAuth flow (~30-120 seconds)
- After authentication, all requests go through FastAPI normally
- Tokens are securely stored in macOS Keychain (AES-256 encrypted)
- Access tokens auto-refresh (they expire after ~1 hour)
- Browser callback page auto-closes after 3 seconds

## Risk Assessment

**Low Risk**:
- Well-documented pattern from Google
- Similar to ticket Backend-026 (just fixing implementation)
- Isolated to OAuth service (doesn't affect other features)
- Easy to test and verify

**Rollback**: If issues occur, restore from backup files created in step 1.
