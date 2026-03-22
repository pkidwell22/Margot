"""
Google OAuth 2.0 Authentication Service with Multi-Connection Support

Implements desktop application OAuth flow with database-backed multi-connection management.
"""

import json
import logging
import secrets
import time
import webbrowser
import asyncio
from dataclasses import dataclass, field
from typing import Dict, Optional, List
from pathlib import Path
from urllib.parse import urlencode
from aiohttp import web, ClientSession
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.google_cloud.connection_manager import get_connection_manager

logger = logging.getLogger(__name__)

# Staleness threshold for auto-clearing abandoned OAuth flows (seconds)
_FLOW_STALENESS_SECONDS = 180  # 3 minutes


@dataclass
class OAuthFlowState:
    """Consolidated mutable state for a single in-progress OAuth flow."""

    state_token: str
    metadata: Dict
    code: Optional[str] = None
    cancelled: bool = False
    created_at: float = field(default_factory=time.time)


class GoogleOAuthService:
    """Manages Google OAuth 2.0 authentication with multi-connection support"""

    # OAuth endpoints
    TOKEN_URI = "https://oauth2.googleapis.com/token"
    AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
    USERINFO_URI = "https://www.googleapis.com/oauth2/v3/userinfo"

    # Default scope sets by connection type
    SCOPE_SETS = {
        "marketing": [
            "https://www.googleapis.com/auth/analytics.readonly",
            "https://www.googleapis.com/auth/webmasters.readonly",
            "https://www.googleapis.com/auth/content",
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile",
        ],
        "productivity": [
            # Gmail scopes
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/gmail.labels",
            # Drive scopes
            "https://www.googleapis.com/auth/drive.readonly",
            "https://www.googleapis.com/auth/drive.file",
            "https://www.googleapis.com/auth/drive.metadata.readonly",
            # Sheets scopes
            "https://www.googleapis.com/auth/spreadsheets",
            # Docs scopes
            "https://www.googleapis.com/auth/documents",
            # Slides scopes
            "https://www.googleapis.com/auth/presentations",
            # Calendar scopes
            "https://www.googleapis.com/auth/calendar",
            # Other scopes
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile",
        ],
        "custom": [
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile",
        ],
        # Minimal Calendar-only for testing
        "calendar_test": [
            "https://www.googleapis.com/auth/calendar",
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile",
        ],
    }

    # Class-level per-client-secret locks to prevent overlapping OAuth flows
    _flow_locks: Dict[str, asyncio.Lock] = {}

    @classmethod
    def get_flow_lock(cls, client_secret_path: str) -> asyncio.Lock:
        """Get per-client-secret lock to prevent overlapping OAuth flows."""
        lock = cls._flow_locks.get(client_secret_path)
        if lock is None:
            lock = asyncio.Lock()
            cls._flow_locks[client_secret_path] = lock
        return lock

    def __init__(self, client_secret_path: str):
        """Initialize OAuth service with client secret file"""
        self.client_secret_path = Path(client_secret_path)

        # Load client secret
        with open(self.client_secret_path, "r") as f:
            client_config = json.load(f)
            self.client_id = client_config["installed"]["client_id"]
            self.client_secret = client_config["installed"]["client_secret"]

        # OAuth flow state (consolidated)
        self._oauth_server: Optional[web.Application] = None
        self._oauth_runner: Optional[web.AppRunner] = None
        self._active_flow: Optional[OAuthFlowState] = None

    async def initiate_oauth_flow(
        self,
        db: AsyncSession,
        user_id: str,
        connection_name: str,
        connection_type: str = "custom",
        scopes: Optional[List[str]] = None,
        description: Optional[str] = None,
        replace_existing_email: bool = False,
    ) -> Dict[str, str]:
        """
        Start OAuth flow for a new connection.

        Args:
            db: Database session
            user_id: User identifier
            connection_name: User-defined connection name
            connection_type: Type of connection (marketing, productivity, custom)
            scopes: Optional custom scopes (uses defaults if None)
            description: Optional connection description
            replace_existing_email: Whether to purge existing records for the
                same Google email before creating a new connection

        Returns:
            Dict with authorization_url and state_token
        """
        try:
            # Auto-clear stale flows older than 3 minutes
            if self._active_flow and (
                time.time() - self._active_flow.created_at > _FLOW_STALENESS_SECONDS
            ):
                logger.info("Auto-clearing stale OAuth flow (>3 min old)")
                await self._clear_oauth_state(stop_server=True)

            # Clear any remaining OAuth state from previous attempts
            await self._clear_oauth_state(stop_server=True)

            # Find available port and start server
            port = await self._start_oauth_server()
            redirect_uri = f"http://localhost:{port}/callback"

            # Generate state with embedded metadata
            state_token = secrets.token_urlsafe(32)
            self._active_flow = OAuthFlowState(
                state_token=state_token,
                metadata={
                    "user_id": user_id,
                    "connection_name": connection_name,
                    "connection_type": connection_type,
                    "description": description,
                    "replace_existing_email": replace_existing_email,
                    "db": db,  # Store for callback handler
                    "port": port,  # Store actual port for token exchange
                },
            )

            # Use default scopes if not provided
            if scopes is None:
                scopes = self.SCOPE_SETS.get(connection_type, self.SCOPE_SETS["custom"])

            # Build authorization URL
            params = {
                "client_id": self.client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": " ".join(scopes),
                "state": self._active_flow.state_token,
                "access_type": "offline",  # Get refresh token
                "prompt": "consent",  # Force consent to get refresh token
            }

            authorization_url = f"{self.AUTH_URI}?{urlencode(params)}"

            logger.info(
                f"OAuth flow initiated for user {user_id}, connection '{connection_name}'"
            )
            logger.info(f"Listening on {redirect_uri}")

            return {"authorization_url": authorization_url, "state_token": self._active_flow.state_token}

        except Exception as e:
            logger.error(f"Failed to initiate OAuth flow: {e}")
            await self._stop_oauth_server()
            raise

    async def wait_for_callback(self, timeout: int = 120) -> Optional[Dict]:
        """
        Wait for OAuth callback and create connection.

        Args:
            timeout: Seconds to wait for callback

        Returns:
            Connection dict or None if timeout/failure
        """
        try:
            # Wait for callback
            for _ in range(timeout):
                if self._active_flow and self._active_flow.cancelled:
                    logger.info("OAuth flow cancelled before callback completion")
                    await self._clear_oauth_state(stop_server=True)
                    return None

                if self._active_flow and self._active_flow.code:
                    break
                await asyncio.sleep(1)
            else:
                logger.error("OAuth timeout - no callback received")
                await self._clear_oauth_state(stop_server=True)
                return None

            # Stop server
            await self._stop_oauth_server()

            if (
                not self._active_flow
                or self._active_flow.cancelled
                or not self._active_flow.code
            ):
                logger.error("Invalid OAuth state")
                await self._clear_oauth_state(stop_server=False)
                return None

            # Exchange code for tokens
            port = self._active_flow.metadata.get("port", 8080)
            redirect_uri = f"http://localhost:{port}/callback"
            tokens = await self._exchange_code_for_tokens(
                self._active_flow.code, redirect_uri
            )

            if not tokens:
                return None

            # Get user info from Google
            user_info = await self._get_user_info(tokens["access_token"])

            # Create connection via ConnectionManager
            connection_manager = get_connection_manager()
            db = self._active_flow.metadata["db"]

            if self._active_flow.metadata.get("replace_existing_email"):
                user_email = user_info.get("email")
                if user_email:
                    existing_any_status = await connection_manager.list_connections(
                        db, self._active_flow.metadata["user_id"], active_only=False
                    )
                    email_conflicts = [
                        conn
                        for conn in existing_any_status
                        if conn.get("google_email") == user_email
                    ]
                    for conflict in email_conflicts:
                        await connection_manager.purge_connection(
                            db,
                            conflict["id"],
                            self._active_flow.metadata["user_id"],
                        )

            # Get scopes from token response or use defaults
            granted_scopes = tokens.get("scope", "").split()
            if not granted_scopes:
                granted_scopes = self.SCOPE_SETS.get(
                    self._active_flow.metadata["connection_type"], self.SCOPE_SETS["custom"]
                )

            # Check if this is the first connection for this user
            existing_connections = await connection_manager.list_connections(
                db, self._active_flow.metadata["user_id"]
            )
            is_first_connection = len(existing_connections) == 0

            connection = await connection_manager.create_connection(
                db=db,
                user_id=self._active_flow.metadata["user_id"],
                name=self._active_flow.metadata["connection_name"],
                refresh_token=tokens["refresh_token"],
                google_email=user_info["email"],
                scopes=granted_scopes,
                connection_type=self._active_flow.metadata["connection_type"],
                description=self._active_flow.metadata.get("description"),
                google_user_id=user_info.get("sub"),
                set_as_default=is_first_connection,
            )

            # Clear OAuth state
            await self._clear_oauth_state(stop_server=False)

            logger.info(f"Connection created successfully: {connection['id']}")
            return connection

        except Exception as e:
            logger.error(f"OAuth callback handling failed: {e}")
            await self._clear_oauth_state(stop_server=True)
            return None

    async def cancel_active_flow(self) -> bool:
        """Cancel any in-progress OAuth flow and clear internal state."""
        had_active_flow = bool(self._oauth_runner or self._active_flow)
        if self._active_flow:
            self._active_flow.cancelled = True
        await self._clear_oauth_state(stop_server=True)
        if had_active_flow:
            logger.info("Cancelled active OAuth flow")
        return had_active_flow

    async def _clear_oauth_state(self, stop_server: bool) -> None:
        """Clear internal OAuth state, optionally stopping callback server."""
        if stop_server:
            await self._stop_oauth_server()

        self._active_flow = None

    async def _start_oauth_server(self) -> int:
        """Start temporary HTTP server for OAuth callback"""
        app = web.Application()
        app.router.add_get("/callback", self._handle_oauth_callback)

        # Find available port starting from 8080
        port = 8080
        while port < 8090:
            try:
                runner = web.AppRunner(app)
                await runner.setup()
                site = web.TCPSite(runner, "localhost", port)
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
        code = request.query.get("code")
        state = request.query.get("state")
        error = request.query.get("error")

        if error:
            logger.error(f"OAuth error: {error}")
            if self._active_flow:
                self._active_flow.cancelled = True
            return web.Response(
                text=f"""
                <html>
                    <head><title>Authentication Failed</title></head>
                    <body style="font-family: system-ui; padding: 50px; text-align: center;">
                        <h1>Authentication Failed</h1>
                        <p>Error: {error}</p>
                        <p>You can close this window.</p>
                    </body>
                </html>
                """,
                content_type="text/html",
            )

        # Validate state
        if not self._active_flow or state != self._active_flow.state_token:
            logger.error("OAuth state mismatch - possible CSRF attack")
            return web.Response(
                text="""
                <html>
                    <head><title>Security Error</title></head>
                    <body style="font-family: system-ui; padding: 50px; text-align: center;">
                        <h1>Security Error</h1>
                        <p>State validation failed. Possible CSRF attack.</p>
                        <p>You can close this window.</p>
                    </body>
                </html>
                """,
                content_type="text/html",
            )

        # Store code for token exchange
        self._active_flow.code = code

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
            content_type="text/html",
        )

    async def _exchange_code_for_tokens(
        self, code: str, redirect_uri: str
    ) -> Optional[Dict]:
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
                    return None

                tokens = await resp.json()

        logger.info("Token exchange successful")
        return tokens

    async def _get_user_info(self, access_token: str) -> Dict:
        """Get user info from Google"""
        async with ClientSession() as session:
            headers = {"Authorization": f"Bearer {access_token}"}
            async with session.get(self.USERINFO_URI, headers=headers) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"Failed to get user info: {error_text}")
                    return {}

                user_info = await resp.json()

        logger.info(f"Got user info for {user_info.get('email')}")
        return user_info

    @staticmethod
    async def refresh_access_token(
        client_id: str, client_secret: str, refresh_token: str
    ) -> Optional[str]:
        """
        Refresh access token using refresh token.

        This is a static method to allow refreshing tokens without instantiating the service.
        """
        async with ClientSession() as session:
            data = {
                "refresh_token": refresh_token,
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "refresh_token",
            }

            async with session.post(GoogleOAuthService.TOKEN_URI, data=data) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"Token refresh failed: {error_text}")
                    return None

                tokens = await resp.json()

        logger.info("Access token refreshed successfully")
        return tokens.get("access_token")


# Global OAuth service instances by client secret path
_oauth_services: Dict[str, GoogleOAuthService] = {}


def get_oauth_service(client_secret_path: Optional[str] = None) -> GoogleOAuthService:
    """
    Get or create OAuth service for a specific client secret.

    Args:
        client_secret_path: Path to client secret file (uses default if None)

    Returns:
        GoogleOAuthService instance
    """
    global _oauth_services

    if client_secret_path is None:
        from app.config import settings

        client_secret_path = settings.google_client_secret_path

    if client_secret_path not in _oauth_services:
        _oauth_services[client_secret_path] = GoogleOAuthService(client_secret_path)

    return _oauth_services[client_secret_path]
