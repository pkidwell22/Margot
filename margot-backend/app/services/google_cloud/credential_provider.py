"""Async-safe credential provider for direct Google API execution (DCR-003).

Replaces the thread-local _context + synchronous load_credentials() pattern
from google_cloud_mcp_server.py with explicit async credential loading,
per-connection caching, and refresh locking to prevent token stampedes.
"""

import asyncio
import logging
import time
from typing import Dict, Optional, Tuple

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from app.database import get_db_session
from app.services.google_cloud.connection_manager import (
    GoogleAuthError,
    get_connection_manager,
)

logger = logging.getLogger(__name__)

TOKEN_URI = "https://oauth2.googleapis.com/token"

# -------------------------------------------------------------------------
# Google Tool Connection Routing Contract
# -------------------------------------------------------------------------
#
# Every tool defined in tool_schemas.py must have an entry below.
# Parity is enforced by test_gdu2_connection_resolution.py.
#
# Routing rules:
#   marketing  — GA4, GSC, GMC, PageSpeed, summary helper
#   productivity — Gmail, Drive, Sheets, Docs, Slides, Calendar
#
# Prefix conventions (enforced by tests):
#   gmail_*, drive_*, sheets_*, docs_*, slides_*, gcal_* → productivity
#   gsc_*, gmc_*, pagespeed_* → marketing
#   GA4 tools use varied prefixes (get_*, list_*, run_*, find_*) → marketing
#
# If you add a new tool:
#   1. Add its schema to tool_schemas.py
#   2. Add its routing entry below
#   3. Register its handler in marketing_tools.py or productivity_tools.py
# -------------------------------------------------------------------------
TOOL_CONNECTION_TYPE: Dict[str, str] = {
    # GA4 Account & Property (3)
    "get_account_summaries": "marketing",
    "get_property_details": "marketing",
    "find_ga4_property": "marketing",
    # GA4 Data Streams (2)
    "list_data_streams": "marketing",
    "get_data_stream": "marketing",
    # GA4 Google Ads (2)
    "list_google_ads_links": "marketing",
    "find_google_ads_link": "marketing",
    # GA4 Custom Dimensions & Metrics (5)
    "get_custom_dimensions_and_metrics": "marketing",
    "list_custom_dimensions": "marketing",
    "list_custom_metrics": "marketing",
    "get_custom_dimension": "marketing",
    "get_custom_metric": "marketing",
    # GA4 Conversions & Key Events (4)
    "list_conversion_events": "marketing",
    "get_conversion_event": "marketing",
    "list_key_events": "marketing",
    "get_key_event": "marketing",
    # GA4 Measurement Protocol (2)
    "list_measurement_protocol_secrets": "marketing",
    "get_measurement_protocol_secret": "marketing",
    # GA4 Reporting (5)
    "run_ga4_report": "marketing",
    "run_report": "marketing",
    "run_realtime_report": "marketing",
    "list_ga4_properties": "marketing",
    "get_ga4_top_pages": "marketing",
    # GSC (6)
    "query_gsc_analytics": "marketing",
    "list_gsc_sites": "marketing",
    "get_gsc_top_queries": "marketing",
    "gsc_search_analytics_query": "marketing",
    "gsc_sitemaps_list": "marketing",
    "find_gsc_site": "marketing",
    # GMC (6)
    "gmc_accounts_list": "marketing",
    "gmc_accounts_get": "marketing",
    "gmc_accounts_issues_list": "marketing",
    "gmc_products_list": "marketing",
    "gmc_products_get": "marketing",
    "find_gmc_account": "marketing",
    # Helper (1)
    "summary": "marketing",
    # Gmail (15)
    "gmail_search_messages": "productivity",
    "gmail_list_messages": "productivity",
    "gmail_list_threads": "productivity",
    "gmail_get_message": "productivity",
    "gmail_get_thread": "productivity",
    "gmail_get_attachment": "productivity",
    "gmail_send_message": "productivity",
    "gmail_create_draft": "productivity",
    "gmail_reply_to_message": "productivity",
    "gmail_list_labels": "productivity",
    "gmail_modify_labels": "productivity",
    "gmail_mark_as_read": "productivity",
    "gmail_mark_as_unread": "productivity",
    "gmail_batch_delete": "productivity",
    "gmail_batch_archive": "productivity",
    # Drive (10)
    "drive_search_files": "productivity",
    "drive_list_files_in_folder": "productivity",
    "drive_list_recent_files": "productivity",
    "drive_get_file_metadata": "productivity",
    "drive_read_file_content": "productivity",
    "drive_export_google_doc": "productivity",
    "drive_download_file": "productivity",
    "drive_upload_file": "productivity",
    "drive_list_folders": "productivity",
    "drive_create_folder": "productivity",
    # Sheets (9)
    "sheets_get_values": "productivity",
    "sheets_get_multiple_ranges": "productivity",
    "sheets_get_metadata": "productivity",
    "sheets_update_values": "productivity",
    "sheets_append_values": "productivity",
    "sheets_batch_update": "productivity",
    "sheets_clear_range": "productivity",
    "sheets_copy_paste": "productivity",
    "sheets_spreadsheet_batch_update": "productivity",
    # Docs (6)
    "docs_create_document": "productivity",
    "docs_get_document_structure": "productivity",
    "docs_replace_text": "productivity",
    "docs_edit_block": "productivity",
    "docs_insert_section_after_heading": "productivity",
    "docs_replace_section_by_heading": "productivity",
    # Docs formatting (3)
    "docs_format_text": "productivity",
    "docs_format_paragraph": "productivity",
    "docs_apply_list": "productivity",
    "docs_format_markdown": "productivity",
    # Docs images (1)
    "docs_insert_image": "productivity",
    # Docs report composition (1)
    "docs_compose_report": "productivity",
    # Docs section updates (1)
    "docs_append_to_section": "productivity",
    # Docs QA verification (1)
    "docs_qa_check": "productivity",
    # Docs tables (2)
    "docs_insert_table": "productivity",
    "docs_update_table_cells": "productivity",
    # Docs sharing (1)
    "docs_share_document": "productivity",
    # Slides (3)
    "slides_get_presentation_structure": "productivity",
    "slides_replace_text": "productivity",
    "slides_edit_shape_text": "productivity",
    # Sheets Semantic (3)
    "sheets_find_rows": "productivity",
    "sheets_update_cell_by_lookup": "productivity",
    "sheets_update_row_by_lookup": "productivity",
    # Calendar (13)
    "gcal_list_calendars": "productivity",
    "gcal_get_primary_calendar": "productivity",
    "gcal_list_events": "productivity",
    "gcal_get_event": "productivity",
    "gcal_search_events": "productivity",
    "gcal_create_event": "productivity",
    "gcal_quick_add": "productivity",
    "gcal_update_event": "productivity",
    "gcal_delete_event": "productivity",
    "gcal_create_recurring_event": "productivity",
    "gcal_list_recurring_instances": "productivity",
    "gcal_check_freebusy": "productivity",
    "gcal_find_available_slots": "productivity",
    # PageSpeed (2) — marketing/analytics (site-audit tool, not workspace)
    "pagespeed_run_analysis": "marketing",
    "pagespeed_compare_mobile_desktop": "marketing",
}


class GoogleCredentialProvider:
    """Provides Google OAuth credentials for direct API execution.

    Features:
    - Async-safe (no thread-local, no nested event loops)
    - Per-connection credential caching with 55-min TTL
    - Refresh lock per connection to prevent stampedes
    - Structured error reporting compatible with GoogleAuthError
    """

    def __init__(self):
        self._cache: Dict[str, Tuple[Credentials, float]] = {}
        self._refresh_locks: Dict[str, asyncio.Lock] = {}
        self._cache_ttl = 3300  # 55 minutes (tokens last 60min)

    async def get_credentials(
        self,
        user_id: str,
        tool_name: str,
        connection_id: Optional[str] = None,
    ) -> Credentials:
        """Get valid Google credentials for a tool call.

        Connection selection order:
        1. Explicit connection_id if provided
        2. TOOL_CONNECTION_TYPE mapping for the tool name
        3. Default connection for the user

        If user_id is empty/None, falls back to settings.default_user_id.

        Returns:
            google.oauth2.credentials.Credentials with a valid access token

        Raises:
            GoogleAuthError: If credentials cannot be obtained or refreshed
        """
        if not user_id:
            from app.config import settings as app_settings

            user_id = app_settings.default_user_id
            logger.debug("[CRED] Empty user_id, falling back to default: %s", user_id)

        resolved_connection_id = await self._resolve_connection(
            user_id, tool_name, connection_id
        )

        cache_key = str(resolved_connection_id)

        # Check cache (fast path, no lock)
        if cache_key in self._cache:
            creds, expiry = self._cache[cache_key]
            if time.time() < expiry and creds.valid:
                return creds

        # Acquire per-connection refresh lock
        if cache_key not in self._refresh_locks:
            self._refresh_locks[cache_key] = asyncio.Lock()

        async with self._refresh_locks[cache_key]:
            # Double-check after lock (another coroutine may have refreshed)
            if cache_key in self._cache:
                creds, expiry = self._cache[cache_key]
                if time.time() < expiry and creds.valid:
                    return creds

            # Load from database and refresh
            creds = await self._load_and_refresh(user_id, resolved_connection_id)
            self._cache[cache_key] = (creds, time.time() + self._cache_ttl)
            return creds

    async def invalidate(self, connection_id: str):
        """Invalidate cached credentials (e.g., after 401/403)."""
        cache_key = str(connection_id)
        self._cache.pop(cache_key, None)

    async def _resolve_connection(
        self, user_id: str, tool_name: str, connection_id: Optional[str]
    ) -> str:
        """Resolve which connection_id to use."""
        if connection_id:
            return connection_id

        # Strip gcloud_ prefix for lookup
        bare_name = tool_name[7:] if tool_name.startswith("gcloud_") else tool_name
        required_type = TOOL_CONNECTION_TYPE.get(bare_name)

        cm = get_connection_manager()

        async with get_db_session() as db:
            if required_type:
                conn = await cm.get_connection_for_type(db, user_id, required_type)
                if conn:
                    return str(conn["id"])
                raise GoogleAuthError(
                    f"No active {required_type} connection found for user {user_id}. "
                    f"Please connect a {required_type} Google account.",
                    connection_type=required_type,
                    error_type="no_connection",
                )
            else:
                # TRANSITIONAL: unmapped tools should not occur — parity
                # tests in test_gdu2_connection_resolution.py enforce
                # schema↔routing completeness. This warning is a defensive
                # guardrail, not an acceptable normal path.
                logger.warning(
                    "[CRED] Tool %s not in TOOL_CONNECTION_TYPE — "
                    "falling back to default connection for user %s. "
                    "Add the tool to TOOL_CONNECTION_TYPE to fix this.",
                    tool_name,
                    user_id,
                )
                connection = await cm.get_default_connection(db, user_id)
                if not connection:
                    raise GoogleAuthError(
                        f"No default connection for user {user_id}",
                        error_type="no_connection",
                    )
                return str(connection["id"])

    async def _load_and_refresh(self, user_id: str, connection_id: str) -> Credentials:
        """Load credentials from DB, refresh access token, return Credentials."""
        cm = get_connection_manager()

        async with get_db_session() as db:
            creds_data = await cm.get_credentials(db, connection_id, user_id)

            if not creds_data:
                raise GoogleAuthError(
                    f"Connection {connection_id} not found",
                    connection_id=connection_id,
                    error_type="not_found",
                )

            creds = Credentials(
                token=None,
                refresh_token=creds_data["refresh_token"],
                token_uri=TOKEN_URI,
                client_id=creds_data["client_id"],
                client_secret=creds_data["client_secret"],
                scopes=creds_data.get("scopes"),
            )

            # Refresh in thread pool (google-auth uses synchronous HTTP)
            loop = asyncio.get_running_loop()
            try:
                await loop.run_in_executor(None, creds.refresh, Request())
            except RefreshError as e:
                raise GoogleAuthError(
                    f"Token refresh failed: {e}",
                    connection_id=creds_data.get("connection_id"),
                    connection_name=creds_data.get("connection_name"),
                    google_email=creds_data.get("google_email"),
                    connection_type=creds_data.get("connection_type"),
                    error_type="refresh_failed",
                )

            return creds


# Singleton
_provider: Optional[GoogleCredentialProvider] = None


def get_credential_provider() -> GoogleCredentialProvider:
    """Get the singleton credential provider."""
    global _provider
    if _provider is None:
        _provider = GoogleCredentialProvider()
    return _provider
