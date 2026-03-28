"""Direct-mode implementations for productivity Google tools (DCR-006).

Gmail (14 tools), Drive (10 tools), Sheets (9 tools), Calendar (13 tools),
PageSpeed (2 tools) = 48 tools.

Each function follows the pattern:
1. Get credentials via GoogleCredentialProvider
2. Build the appropriate tool class with credentials inside a _sync() closure
3. Execute the tool class method via _run_sync (thread-pool executor)
4. Return {"success": bool, "content": "<JSON string>"}

The content JSON string matches the exact format returned by the subprocess
MCP server so chat_tools.py and task_executor.py see identical responses.
"""

import asyncio
import functools
import json
import logging
from typing import Dict, List, Optional

from google.oauth2.credentials import Credentials

from app.services.google_cloud.connection_manager import GoogleAuthError
from app.services.google_cloud.credential_provider import get_credential_provider

from app.services.google_cloud.tools.gmail_tools import GmailTools
from app.services.google_cloud.tools.drive_tools import DriveTools
from app.services.google_cloud.tools.sheets_tools import SheetsTools
from app.services.google_cloud.tools.calendar_tools import CalendarTools
from app.services.google_cloud.tools.pagespeed_tools import PageSpeedTools
from app.services.google_cloud.tools.docs_tools import DocsTools
from app.services.google_cloud.tools.slides_tools import SlidesTools

logger = logging.getLogger(__name__)


def _ok(result: dict) -> dict:
    """Wrap a successful result in the standard response shape."""
    return {"success": True, "content": json.dumps(result, indent=2)}


def _err(error: Exception, tool_name: str) -> dict:
    """Wrap a failure in the standard response shape."""
    if isinstance(error, GoogleAuthError):
        return {"success": False, "content": json.dumps(error.to_dict(), indent=2)}
    logger.error(f"{tool_name} failed: {error}")
    return {
        "success": False,
        "content": json.dumps({"success": False, "error": str(error)}, indent=2),
    }


async def _get_creds(
    user_id: str, tool_name: str, connection_id: Optional[str]
) -> Credentials:
    """Get credentials via the credential provider."""
    provider = get_credential_provider()
    return await provider.get_credentials(user_id, tool_name, connection_id)


async def _run_sync(func, *args, **kwargs):
    """Run a synchronous function in the default executor (thread pool).

    Prevents blocking the event loop with synchronous Google API calls.
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, functools.partial(func, *args, **kwargs))


# =============================================================================
# Gmail - Search & Listing (3 tools)
# =============================================================================


async def gmail_search_messages(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_search_messages", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.search_messages(
                arguments.get("query", ""),
                arguments.get("max_results", 10),
                arguments.get("include_spam_trash", False),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_search_messages")


async def gmail_list_messages(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_list_messages", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.list_messages(
                arguments.get("label_ids"),
                arguments.get("max_results", 10),
                arguments.get("page_token"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_list_messages")


async def gmail_list_threads(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_list_threads", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.list_threads(
                arguments.get("query"),
                arguments.get("label_ids"),
                arguments.get("max_results", 10),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_list_threads")


# =============================================================================
# Gmail - Message Reading (3 tools)
# =============================================================================


async def gmail_get_message(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_get_message", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.get_message(
                arguments.get("message_id", ""),
                arguments.get("format", "full"),
            )
            return {"success": True, "message": result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_get_message")


async def gmail_get_thread(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_get_thread", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.get_thread(
                arguments.get("thread_id", ""),
                arguments.get("format", "full"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_get_thread")


async def gmail_get_attachment(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_get_attachment", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.get_attachment(
                arguments.get("message_id", ""),
                arguments.get("attachment_id", ""),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_get_attachment")


# =============================================================================
# Gmail - Message Sending (3 tools)
# =============================================================================


async def gmail_send_message(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_send_message", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.send_message(
                to=arguments.get("to", []),
                subject=arguments.get("subject", ""),
                body=arguments.get("body", ""),
                cc=arguments.get("cc"),
                bcc=arguments.get("bcc"),
                reply_to=arguments.get("reply_to"),
                is_html=arguments.get("is_html", False),
                attachments=arguments.get("attachments"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_send_message")


async def gmail_create_draft(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_create_draft", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.create_draft(
                to=arguments.get("to", []),
                subject=arguments.get("subject", ""),
                body=arguments.get("body", ""),
                cc=arguments.get("cc"),
                bcc=arguments.get("bcc"),
                reply_to=arguments.get("reply_to"),
                is_html=arguments.get("is_html", False),
                attachments=arguments.get("attachments"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_create_draft")


async def gmail_reply_to_message(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_reply_to_message", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.reply_to_message(
                arguments.get("message_id", ""),
                arguments.get("body", ""),
                arguments.get("reply_all", False),
                arguments.get("is_html", False),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_reply_to_message")


# =============================================================================
# Gmail - Labels & Organization (4 tools)
# =============================================================================


async def gmail_list_labels(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_list_labels", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.list_labels()
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_list_labels")


async def gmail_modify_labels(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_modify_labels", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.modify_labels(
                arguments.get("message_ids", []),
                arguments.get("add_labels"),
                arguments.get("remove_labels"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_modify_labels")


async def gmail_mark_as_read(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_mark_as_read", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.mark_as_read(arguments.get("message_ids", []))
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_mark_as_read")


async def gmail_mark_as_unread(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_mark_as_unread", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.mark_as_unread(arguments.get("message_ids", []))
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_mark_as_unread")


# =============================================================================
# Gmail - Batch Operations (2 tools)
# =============================================================================


async def gmail_batch_delete(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_batch_delete", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.batch_delete(
                arguments.get("message_ids", []),
                arguments.get("permanent", False),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_batch_delete")


async def gmail_batch_archive(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmail_batch_archive", connection_id)

        def _sync():
            gmail = GmailTools(credentials=creds)
            result = gmail.batch_archive(arguments.get("message_ids", []))
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmail_batch_archive")


# =============================================================================
# Drive - File Search & Listing (3 tools)
# =============================================================================


async def drive_search_files(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_search_files", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.search_files(
                arguments.get("query", ""),
                arguments.get("max_results", 20),
                arguments.get("order_by", "modifiedTime desc"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_search_files")


async def drive_list_files_in_folder(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_list_files_in_folder", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.list_files_in_folder(
                arguments.get("folder_id", ""),
                arguments.get("max_results", 20),
                arguments.get("order_by", "name"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_list_files_in_folder")


async def drive_list_recent_files(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_list_recent_files", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.list_recent_files(
                arguments.get("max_results", 20),
                arguments.get("days", 7),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_list_recent_files")


# =============================================================================
# Drive - File Reading & Metadata (3 tools)
# =============================================================================


async def drive_get_file_metadata(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_get_file_metadata", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.get_file_metadata(
                arguments.get("file_id", ""),
                arguments.get("include_permissions", False),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_get_file_metadata")


async def drive_read_file_content(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_read_file_content", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.read_file_content(
                arguments.get("file_id", ""),
                arguments.get("mime_type"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_read_file_content")


async def drive_export_google_doc(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_export_google_doc", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.export_google_doc(
                arguments.get("file_id", ""),
                arguments.get("format", "text"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_export_google_doc")


# =============================================================================
# Drive - File Operations (2 tools)
# =============================================================================


async def drive_download_file(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_download_file", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.download_file(
                arguments.get("file_id", ""),
                arguments.get("destination_path", ""),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_download_file")


async def drive_upload_file(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_upload_file", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.upload_file(
                arguments.get("file_path", ""),
                arguments.get("name"),
                arguments.get("parent_folder_id"),
                arguments.get("mime_type"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_upload_file")


# =============================================================================
# Drive - Folder Operations (2 tools)
# =============================================================================


async def drive_list_folders(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_list_folders", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.list_folders(
                arguments.get("parent_folder_id"),
                arguments.get("max_results", 20),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_list_folders")


async def drive_create_folder(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "drive_create_folder", connection_id)

        def _sync():
            drive = DriveTools(credentials=creds)
            result = drive.create_folder(
                arguments.get("name", ""),
                arguments.get("parent_folder_id"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "drive_create_folder")


# =============================================================================
# Sheets - Spreadsheet Reading (3 tools)
# =============================================================================


async def sheets_get_values(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_get_values", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.get_sheet_values(
                arguments.get("spreadsheet_id", ""),
                arguments.get("range", ""),
                arguments.get("value_render_option", "FORMATTED_VALUE"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_get_values")


async def sheets_get_multiple_ranges(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_get_multiple_ranges", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.get_multiple_ranges(
                arguments.get("spreadsheet_id", ""),
                arguments.get("ranges", []),
                arguments.get("value_render_option", "FORMATTED_VALUE"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_get_multiple_ranges")


async def sheets_get_metadata(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_get_metadata", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.get_sheet_metadata(arguments.get("spreadsheet_id", ""))
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_get_metadata")


# =============================================================================
# Sheets - Data Writing (3 tools)
# =============================================================================


async def sheets_update_values(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_update_values", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.update_values(
                arguments.get("spreadsheet_id", ""),
                arguments.get("range", ""),
                arguments.get("values", []),
                arguments.get("value_input_option", "RAW"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_update_values")


async def sheets_append_values(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_append_values", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.append_values(
                arguments.get("spreadsheet_id", ""),
                arguments.get("range", ""),
                arguments.get("values", []),
                arguments.get("value_input_option", "RAW"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_append_values")


async def sheets_batch_update(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_batch_update", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.batch_update_values(
                arguments.get("spreadsheet_id", ""),
                arguments.get("updates", []),
                arguments.get("value_input_option", "RAW"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_batch_update")


# =============================================================================
# Sheets - Range Operations (3 tools)
# =============================================================================


async def sheets_clear_range(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_clear_range", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.clear_range(
                arguments.get("spreadsheet_id", ""),
                arguments.get("range", ""),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_clear_range")


async def sheets_copy_paste(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_copy_paste", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.copy_paste_range(
                arguments.get("spreadsheet_id", ""),
                arguments.get("source_range", ""),
                arguments.get("destination_range", ""),
                arguments.get("paste_type", "NORMAL"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_copy_paste")


async def sheets_spreadsheet_batch_update(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(
            user_id, "sheets_spreadsheet_batch_update", connection_id
        )

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.spreadsheet_batch_update(
                arguments.get("spreadsheet_id", ""),
                arguments.get("requests", []),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_spreadsheet_batch_update")


# =============================================================================
# Calendar - Basic (9 tools)
# =============================================================================


async def gcal_list_calendars(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_list_calendars", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.list_calendars(
                arguments.get("show_deleted", False),
                arguments.get("show_hidden", False),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_list_calendars")


async def gcal_get_primary_calendar(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_get_primary_calendar", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.get_primary_calendar()
            return {"success": True, "calendar": result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_get_primary_calendar")


async def gcal_list_events(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_list_events", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.list_events(
                calendar_id=arguments.get("calendar_id", "primary"),
                time_min=arguments.get("time_min"),
                time_max=arguments.get("time_max"),
                max_results=arguments.get("max_results", 10),
                order_by=arguments.get("order_by", "startTime"),
                single_events=arguments.get("single_events", True),
                q=arguments.get("q"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_list_events")


async def gcal_get_event(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_get_event", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.get_event(
                arguments.get("event_id", ""),
                arguments.get("calendar_id", "primary"),
            )
            return {"success": True, "event": result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_get_event")


async def gcal_search_events(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_search_events", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.search_events(
                query=arguments.get("query", ""),
                calendar_id=arguments.get("calendar_id", "primary"),
                time_min=arguments.get("time_min"),
                time_max=arguments.get("time_max"),
                max_results=arguments.get("max_results", 25),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_search_events")


async def gcal_create_event(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_create_event", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.create_event(
                summary=arguments.get("summary", ""),
                start=arguments.get("start", ""),
                end=arguments.get("end", ""),
                calendar_id=arguments.get("calendar_id", "primary"),
                description=arguments.get("description"),
                location=arguments.get("location"),
                attendees=arguments.get("attendees"),
                all_day=arguments.get("all_day", False),
                timezone=arguments.get("timezone"),
            )
            return {"success": True, "event": result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_create_event")


async def gcal_quick_add(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_quick_add", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.quick_add_event(
                arguments.get("text", ""),
                arguments.get("calendar_id", "primary"),
            )
            return {"success": True, "event": result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_quick_add")


async def gcal_update_event(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_update_event", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.update_event(
                event_id=arguments.get("event_id", ""),
                calendar_id=arguments.get("calendar_id", "primary"),
                summary=arguments.get("summary"),
                start=arguments.get("start"),
                end=arguments.get("end"),
                description=arguments.get("description"),
                location=arguments.get("location"),
                attendees=arguments.get("attendees"),
                all_day=arguments.get("all_day"),
            )
            return {"success": True, "event": result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_update_event")


async def gcal_delete_event(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_delete_event", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.delete_event(
                arguments.get("event_id", ""),
                arguments.get("calendar_id", "primary"),
                arguments.get("send_notifications", True),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_delete_event")


# =============================================================================
# Calendar - Advanced Features (4 tools)
# =============================================================================


async def gcal_create_recurring_event(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_create_recurring_event", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.create_recurring_event(
                summary=arguments.get("summary", ""),
                start=arguments.get("start", ""),
                end=arguments.get("end", ""),
                recurrence_rule=arguments.get("recurrence_rule", ""),
                calendar_id=arguments.get("calendar_id", "primary"),
                description=arguments.get("description"),
                location=arguments.get("location"),
                attendees=arguments.get("attendees"),
                count=arguments.get("count"),
                until=arguments.get("until"),
                timezone=arguments.get("timezone"),
            )
            return {"success": True, "event": result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_create_recurring_event")


async def gcal_list_recurring_instances(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(
            user_id, "gcal_list_recurring_instances", connection_id
        )

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.list_recurring_instances(
                event_id=arguments.get("event_id", ""),
                calendar_id=arguments.get("calendar_id", "primary"),
                time_min=arguments.get("time_min"),
                time_max=arguments.get("time_max"),
                max_results=arguments.get("max_results", 10),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_list_recurring_instances")


async def gcal_check_freebusy(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_check_freebusy", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.check_freebusy(
                time_min=arguments.get("time_min", ""),
                time_max=arguments.get("time_max", ""),
                calendar_ids=arguments.get("calendar_ids"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_check_freebusy")


async def gcal_find_available_slots(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gcal_find_available_slots", connection_id)

        def _sync():
            calendar = CalendarTools(credentials=creds)
            result = calendar.find_available_slots(
                time_min=arguments.get("time_min", ""),
                time_max=arguments.get("time_max", ""),
                duration_minutes=arguments.get("duration_minutes", 60),
                calendar_id=arguments.get("calendar_id", "primary"),
                working_hours_start=arguments.get("working_hours_start", 9),
                working_hours_end=arguments.get("working_hours_end", 17),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gcal_find_available_slots")


# =============================================================================
# PageSpeed Insights (2 tools) - with timeout wrapper for slow API
# =============================================================================


async def pagespeed_run_analysis(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "pagespeed_run_analysis", connection_id)

        def _sync():
            ps = PageSpeedTools(creds)
            result = ps.run_analysis(
                arguments.get("url", ""),
                arguments.get("strategy", "mobile"),
                arguments.get("categories"),
                arguments.get("locale", "en"),
            )
            return {"success": True, **result}

        result = await asyncio.wait_for(_run_sync(_sync), timeout=90.0)
        return _ok(result)
    except asyncio.TimeoutError:
        return _err(
            TimeoutError("PageSpeed analysis timed out after 90s"),
            "pagespeed_run_analysis",
        )
    except Exception as e:
        return _err(e, "pagespeed_run_analysis")


async def pagespeed_compare_mobile_desktop(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(
            user_id, "pagespeed_compare_mobile_desktop", connection_id
        )

        def _sync():
            ps = PageSpeedTools(creds)
            result = ps.compare_mobile_desktop(
                arguments.get("url", ""),
                arguments.get("categories"),
            )
            return {"success": True, **result}

        result = await asyncio.wait_for(_run_sync(_sync), timeout=90.0)
        return _ok(result)
    except asyncio.TimeoutError:
        return _err(
            TimeoutError("PageSpeed comparison timed out after 90s"),
            "pagespeed_compare_mobile_desktop",
        )
    except Exception as e:
        return _err(e, "pagespeed_compare_mobile_desktop")


# =============================================================================
# Sheets Semantic (3 tools)
# =============================================================================


async def sheets_find_rows(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_find_rows", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.find_rows(
                arguments.get("spreadsheet_id", ""),
                arguments.get("sheet_name", ""),
                arguments.get("header_row", 1),
                arguments.get("filters"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_find_rows")


async def sheets_update_cell_by_lookup(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_update_cell_by_lookup", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.update_cell_by_lookup(
                arguments.get("spreadsheet_id", ""),
                arguments.get("sheet_name", ""),
                arguments.get("header_row", 1),
                arguments.get("row_match"),
                arguments.get("column_name", ""),
                arguments.get("new_value", ""),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_update_cell_by_lookup")


async def sheets_update_row_by_lookup(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "sheets_update_row_by_lookup", connection_id)

        def _sync():
            sheets = SheetsTools(credentials=creds)
            result = sheets.update_row_by_lookup(
                arguments.get("spreadsheet_id", ""),
                arguments.get("sheet_name", ""),
                arguments.get("header_row", 1),
                arguments.get("row_match"),
                arguments.get("updates"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "sheets_update_row_by_lookup")


# =============================================================================
# Docs (4 tools)
# =============================================================================


async def docs_create_document(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_create_document", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.create_document(
                arguments.get("title", ""),
                arguments.get("content", ""),
                arguments.get("parent_folder_id"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_create_document")


async def docs_get_document_structure(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_get_document_structure", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.get_document_structure(
                arguments.get("document_id", ""),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_get_document_structure")


async def docs_replace_text(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_replace_text", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.replace_text(
                arguments.get("document_id", ""),
                arguments.get("old_text", ""),
                arguments.get("new_text", ""),
                arguments.get("match_case", True),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_replace_text")


async def docs_edit_block(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_edit_block", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.edit_block(
                arguments.get("document_id", ""),
                arguments.get("anchor", {}),
                arguments.get("expected_text", ""),
                arguments.get("new_text", ""),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_edit_block")


async def docs_insert_section_after_heading(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(
            user_id, "docs_insert_section_after_heading", connection_id
        )

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.insert_section_after_heading(
                arguments.get("document_id", ""),
                arguments.get("after_heading", ""),
                arguments.get("section_heading", ""),
                arguments.get("content", ""),
                heading_level=arguments.get("heading_level", 2),
                format_markdown=arguments.get("format_markdown", True),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_insert_section_after_heading")


async def docs_replace_section_by_heading(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(
            user_id, "docs_replace_section_by_heading", connection_id
        )

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.replace_section_by_heading(
                arguments.get("document_id", ""),
                arguments.get("section_heading", ""),
                arguments.get("content", ""),
                new_heading=arguments.get("new_heading"),
                heading_level=arguments.get("heading_level"),
                format_markdown=arguments.get("format_markdown", True),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_replace_section_by_heading")


# =============================================================================
# Docs Formatting (3 tools)
# =============================================================================


async def docs_format_text(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_format_text", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.format_text(
                arguments.get("document_id", ""),
                arguments.get("target", {}),
                bold=arguments.get("bold"),
                italic=arguments.get("italic"),
                underline=arguments.get("underline"),
                strikethrough=arguments.get("strikethrough"),
                font_size=arguments.get("font_size"),
                foreground_color=arguments.get("foreground_color"),
                link_url=arguments.get("link_url"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_format_text")


async def docs_format_paragraph(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_format_paragraph", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.format_paragraph(
                arguments.get("document_id", ""),
                arguments.get("target", {}),
                named_style=arguments.get("named_style"),
                alignment=arguments.get("alignment"),
                line_spacing=arguments.get("line_spacing"),
                space_above=arguments.get("space_above"),
                space_below=arguments.get("space_below"),
                indent_start=arguments.get("indent_start"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_format_paragraph")


async def docs_apply_list(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_apply_list", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.apply_list(
                arguments.get("document_id", ""),
                arguments.get("target", {}),
                list_type=arguments.get("list_type", "BULLET"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_apply_list")


# =============================================================================
# Docs Images (1 tool)
# =============================================================================


async def docs_insert_image(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_insert_image", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.insert_image(
                arguments.get("document_id", ""),
                arguments.get("insert_at", {}),
                arguments.get("image_url", ""),
                width=arguments.get("width"),
                height=arguments.get("height"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_insert_image")


# =============================================================================
# Docs Report Composition (1 tool)
# =============================================================================


async def docs_compose_report(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_compose_report", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.compose_report(
                arguments.get("title", ""),
                arguments.get("sections", []),
                subtitle=arguments.get("subtitle"),
                parent_folder_id=arguments.get("parent_folder_id"),
                include_provenance=arguments.get("include_provenance", True),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_compose_report")


# =============================================================================
# Docs Section Updates (1 tool)
# =============================================================================


async def docs_append_to_section(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_append_to_section", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.append_to_section(
                arguments.get("document_id", ""),
                arguments.get("section_heading", ""),
                arguments.get("content", ""),
                format_markdown=arguments.get("format_markdown", True),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_append_to_section")


# =============================================================================
# Docs QA Verification (1 tool)
# =============================================================================


async def docs_qa_check(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_qa_check", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.qa_check(
                arguments.get("document_id", ""),
                expected_sections=arguments.get("expected_sections"),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_qa_check")


# =============================================================================
# Docs Tables (2 tools)
# =============================================================================


async def docs_insert_table(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_insert_table", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.insert_table(
                arguments.get("document_id", ""),
                arguments.get("insert_at", {}),
                arguments.get("rows", 1),
                arguments.get("columns", 1),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_insert_table")


async def docs_update_table_cells(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_update_table_cells", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.update_table_cells(
                arguments.get("document_id", ""),
                arguments.get("table_index", 0),
                arguments.get("cells", []),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_update_table_cells")


# =============================================================================
# Docs Markdown Cleanup (1 tool)
# =============================================================================


async def docs_format_markdown(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_format_markdown", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.format_markdown(
                arguments.get("document_id", ""),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_format_markdown")


async def docs_share_document(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "docs_share_document", connection_id)

        def _sync():
            docs = DocsTools(credentials=creds)
            result = docs.share_document(
                arguments.get("document_id", ""),
                arguments.get("email", ""),
                role=arguments.get("role", "reader"),
                notify=arguments.get("notify", True),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "docs_share_document")


# =============================================================================
# Slides (3 tools)
# =============================================================================


async def slides_get_presentation_structure(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(
            user_id, "slides_get_presentation_structure", connection_id
        )

        def _sync():
            slides = SlidesTools(credentials=creds)
            result = slides.get_presentation_structure(
                arguments.get("presentation_id", ""),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "slides_get_presentation_structure")


async def slides_replace_text(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "slides_replace_text", connection_id)

        def _sync():
            slides = SlidesTools(credentials=creds)
            result = slides.replace_text(
                arguments.get("presentation_id", ""),
                arguments.get("old_text", ""),
                arguments.get("new_text", ""),
                arguments.get("match_case", True),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "slides_replace_text")


async def slides_edit_shape_text(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "slides_edit_shape_text", connection_id)

        def _sync():
            slides = SlidesTools(credentials=creds)
            result = slides.edit_shape_text(
                arguments.get("presentation_id", ""),
                arguments.get("anchor", {}),
                arguments.get("expected_text", ""),
                arguments.get("new_text", ""),
            )
            return {"success": True, **result}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "slides_edit_shape_text")


# =============================================================================
# Registration
# =============================================================================


def register_productivity_tools(runtime) -> None:
    """Register all productivity tool handlers with a DirectGoogleRuntime."""
    # Gmail - Search & Listing (3)
    runtime.register_handler("gmail_search_messages", gmail_search_messages)
    runtime.register_handler("gmail_list_messages", gmail_list_messages)
    runtime.register_handler("gmail_list_threads", gmail_list_threads)
    # Gmail - Message Reading (3)
    runtime.register_handler("gmail_get_message", gmail_get_message)
    runtime.register_handler("gmail_get_thread", gmail_get_thread)
    runtime.register_handler("gmail_get_attachment", gmail_get_attachment)
    # Gmail - Message Sending (3)
    runtime.register_handler("gmail_send_message", gmail_send_message)
    runtime.register_handler("gmail_create_draft", gmail_create_draft)
    runtime.register_handler("gmail_reply_to_message", gmail_reply_to_message)
    # Gmail - Labels & Organization (4)
    runtime.register_handler("gmail_list_labels", gmail_list_labels)
    runtime.register_handler("gmail_modify_labels", gmail_modify_labels)
    runtime.register_handler("gmail_mark_as_read", gmail_mark_as_read)
    runtime.register_handler("gmail_mark_as_unread", gmail_mark_as_unread)
    # Gmail - Batch Operations (2)
    runtime.register_handler("gmail_batch_delete", gmail_batch_delete)
    runtime.register_handler("gmail_batch_archive", gmail_batch_archive)
    # Drive - File Search & Listing (3)
    runtime.register_handler("drive_search_files", drive_search_files)
    runtime.register_handler("drive_list_files_in_folder", drive_list_files_in_folder)
    runtime.register_handler("drive_list_recent_files", drive_list_recent_files)
    # Drive - File Reading & Metadata (3)
    runtime.register_handler("drive_get_file_metadata", drive_get_file_metadata)
    runtime.register_handler("drive_read_file_content", drive_read_file_content)
    runtime.register_handler("drive_export_google_doc", drive_export_google_doc)
    # Drive - File Operations (2)
    runtime.register_handler("drive_download_file", drive_download_file)
    runtime.register_handler("drive_upload_file", drive_upload_file)
    # Drive - Folder Operations (2)
    runtime.register_handler("drive_list_folders", drive_list_folders)
    runtime.register_handler("drive_create_folder", drive_create_folder)
    # Sheets - Spreadsheet Reading (3)
    runtime.register_handler("sheets_get_values", sheets_get_values)
    runtime.register_handler("sheets_get_multiple_ranges", sheets_get_multiple_ranges)
    runtime.register_handler("sheets_get_metadata", sheets_get_metadata)
    # Sheets - Data Writing (3)
    runtime.register_handler("sheets_update_values", sheets_update_values)
    runtime.register_handler("sheets_append_values", sheets_append_values)
    runtime.register_handler("sheets_batch_update", sheets_batch_update)
    # Sheets - Range Operations (3)
    runtime.register_handler("sheets_clear_range", sheets_clear_range)
    runtime.register_handler("sheets_copy_paste", sheets_copy_paste)
    runtime.register_handler(
        "sheets_spreadsheet_batch_update", sheets_spreadsheet_batch_update
    )
    # Calendar - Basic (9)
    runtime.register_handler("gcal_list_calendars", gcal_list_calendars)
    runtime.register_handler("gcal_get_primary_calendar", gcal_get_primary_calendar)
    runtime.register_handler("gcal_list_events", gcal_list_events)
    runtime.register_handler("gcal_get_event", gcal_get_event)
    runtime.register_handler("gcal_search_events", gcal_search_events)
    runtime.register_handler("gcal_create_event", gcal_create_event)
    runtime.register_handler("gcal_quick_add", gcal_quick_add)
    runtime.register_handler("gcal_update_event", gcal_update_event)
    runtime.register_handler("gcal_delete_event", gcal_delete_event)
    # Calendar - Advanced Features (4)
    runtime.register_handler("gcal_create_recurring_event", gcal_create_recurring_event)
    runtime.register_handler(
        "gcal_list_recurring_instances", gcal_list_recurring_instances
    )
    runtime.register_handler("gcal_check_freebusy", gcal_check_freebusy)
    runtime.register_handler("gcal_find_available_slots", gcal_find_available_slots)
    # PageSpeed Insights (2)
    runtime.register_handler("pagespeed_run_analysis", pagespeed_run_analysis)
    runtime.register_handler(
        "pagespeed_compare_mobile_desktop", pagespeed_compare_mobile_desktop
    )
    # Sheets Semantic (3)
    runtime.register_handler("sheets_find_rows", sheets_find_rows)
    runtime.register_handler(
        "sheets_update_cell_by_lookup", sheets_update_cell_by_lookup
    )
    runtime.register_handler("sheets_update_row_by_lookup", sheets_update_row_by_lookup)
    # Docs (6)
    runtime.register_handler("docs_create_document", docs_create_document)
    runtime.register_handler("docs_get_document_structure", docs_get_document_structure)
    runtime.register_handler("docs_replace_text", docs_replace_text)
    runtime.register_handler("docs_edit_block", docs_edit_block)
    runtime.register_handler(
        "docs_insert_section_after_heading", docs_insert_section_after_heading
    )
    runtime.register_handler(
        "docs_replace_section_by_heading", docs_replace_section_by_heading
    )
    # Docs formatting (3)
    runtime.register_handler("docs_format_text", docs_format_text)
    runtime.register_handler("docs_format_paragraph", docs_format_paragraph)
    runtime.register_handler("docs_apply_list", docs_apply_list)
    # Docs images (1)
    runtime.register_handler("docs_insert_image", docs_insert_image)
    # Docs report composition (1)
    runtime.register_handler("docs_compose_report", docs_compose_report)
    # Docs section updates (1)
    runtime.register_handler("docs_append_to_section", docs_append_to_section)
    # Docs QA verification (1)
    runtime.register_handler("docs_qa_check", docs_qa_check)
    # Docs tables (2)
    runtime.register_handler("docs_insert_table", docs_insert_table)
    runtime.register_handler("docs_update_table_cells", docs_update_table_cells)
    # Docs markdown cleanup (1)
    runtime.register_handler("docs_format_markdown", docs_format_markdown)
    # Docs sharing (1)
    runtime.register_handler("docs_share_document", docs_share_document)
    # Slides (3)
    runtime.register_handler(
        "slides_get_presentation_structure", slides_get_presentation_structure
    )
    runtime.register_handler("slides_replace_text", slides_replace_text)
    runtime.register_handler("slides_edit_shape_text", slides_edit_shape_text)
