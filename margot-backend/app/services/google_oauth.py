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
                        <h1>[ERROR] Authentication Failed</h1>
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
                    <h1>[SUCCESS] Authentication Successful!</h1>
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
