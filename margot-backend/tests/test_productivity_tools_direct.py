"""Tests for DCR-006: Direct-mode productivity tool handlers."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.google_cloud.runtime import DirectGoogleRuntime


# --- Registration ---


class TestRegistration:
    def test_registers_49_productivity_tools(self):
        from app.services.google_cloud.productivity_tools import (
            register_productivity_tools,
        )

        rt = DirectGoogleRuntime()
        register_productivity_tools(rt)
        assert len(rt.registered_tools) == 72

    def test_registered_tool_names_by_family(self):
        from app.services.google_cloud.productivity_tools import (
            register_productivity_tools,
        )

        rt = DirectGoogleRuntime()
        register_productivity_tools(rt)
        tools = rt.registered_tools

        # Gmail: 15
        gmail_tools = {t for t in tools if t.startswith("gmail_")}
        assert len(gmail_tools) == 15

        # Drive: 10
        drive_tools = {t for t in tools if t.startswith("drive_")}
        assert len(drive_tools) == 10

        # Sheets: 12 (9 raw A1 + 3 semantic)
        sheets_tools = {t for t in tools if t.startswith("sheets_")}
        assert len(sheets_tools) == 12

        # Calendar: 13
        cal_tools = {t for t in tools if t.startswith("gcal_")}
        assert len(cal_tools) == 13

        # PageSpeed: 2
        ps_tools = {t for t in tools if t.startswith("pagespeed_")}
        assert len(ps_tools) == 2

        # Docs: 17 (6 content/update + 3 formatting + 1 markdown cleanup + 2 tables + 1 image + 1 compose + 1 append + 1 qa + 1 sharing)
        docs_tools = {t for t in tools if t.startswith("docs_")}
        assert len(docs_tools) == 17

        # Slides: 3
        slides_tools = {t for t in tools if t.startswith("slides_")}
        assert len(slides_tools) == 3


# --- Response Shape ---


class TestResponseShape:
    @patch("app.services.google_cloud.productivity_tools.get_credential_provider")
    def test_gmail_search_messages(self, mock_provider):
        mock_creds = MagicMock()
        mock_provider.return_value.get_credentials = AsyncMock(return_value=mock_creds)

        mock_gmail = MagicMock()
        mock_gmail.search_messages.return_value = {
            "messages": [{"id": "1", "snippet": "hello"}],
            "total": 1,
        }

        with patch(
            "app.services.google_cloud.productivity_tools.GmailTools",
            return_value=mock_gmail,
        ):
            from app.services.google_cloud.productivity_tools import (
                gmail_search_messages,
            )

            result = asyncio.get_event_loop().run_until_complete(
                gmail_search_messages({"query": "test", "max_results": 5}, "user1")
            )

        assert result["success"] is True
        content = json.loads(result["content"])
        assert content["success"] is True
        assert "messages" in content

    @patch("app.services.google_cloud.productivity_tools.get_credential_provider")
    def test_drive_search_files(self, mock_provider):
        mock_creds = MagicMock()
        mock_provider.return_value.get_credentials = AsyncMock(return_value=mock_creds)

        mock_drive = MagicMock()
        mock_drive.search_files.return_value = {
            "files": [{"id": "abc", "name": "test.txt"}],
            "total": 1,
        }

        with patch(
            "app.services.google_cloud.productivity_tools.DriveTools",
            return_value=mock_drive,
        ):
            from app.services.google_cloud.productivity_tools import (
                drive_search_files,
            )

            result = asyncio.get_event_loop().run_until_complete(
                drive_search_files({"query": "test"}, "user1")
            )

        assert result["success"] is True
        content = json.loads(result["content"])
        assert content["success"] is True
        assert "files" in content

    @patch("app.services.google_cloud.productivity_tools.get_credential_provider")
    def test_sheets_get_values(self, mock_provider):
        mock_creds = MagicMock()
        mock_provider.return_value.get_credentials = AsyncMock(return_value=mock_creds)

        mock_sheets = MagicMock()
        mock_sheets.get_sheet_values.return_value = {
            "values": [["A1", "B1"], ["A2", "B2"]],
            "range": "Sheet1!A1:B2",
        }

        with patch(
            "app.services.google_cloud.productivity_tools.SheetsTools",
            return_value=mock_sheets,
        ):
            from app.services.google_cloud.productivity_tools import (
                sheets_get_values,
            )

            result = asyncio.get_event_loop().run_until_complete(
                sheets_get_values(
                    {"spreadsheet_id": "abc", "range": "Sheet1!A1:B2"},
                    "user1",
                )
            )

        assert result["success"] is True
        content = json.loads(result["content"])
        assert content["success"] is True
        assert "values" in content

    @patch("app.services.google_cloud.productivity_tools.get_credential_provider")
    def test_docs_create_document(self, mock_provider):
        mock_creds = MagicMock()
        mock_provider.return_value.get_credentials = AsyncMock(return_value=mock_creds)

        mock_docs = MagicMock()
        mock_docs.create_document.return_value = {
            "document_id": "doc_123",
            "title": "Gate Depot Report",
            "web_view_link": "https://docs.google.com/document/d/doc_123/edit",
        }

        with patch(
            "app.services.google_cloud.productivity_tools.DocsTools",
            return_value=mock_docs,
        ):
            from app.services.google_cloud.productivity_tools import (
                docs_create_document,
            )

            result = asyncio.get_event_loop().run_until_complete(
                docs_create_document(
                    {
                        "title": "Gate Depot Report",
                        "content": "Monthly results",
                    },
                    "user1",
                )
            )

        assert result["success"] is True
        content = json.loads(result["content"])
        assert content["success"] is True
        assert content["document_id"] == "doc_123"

    @patch("app.services.google_cloud.productivity_tools.get_credential_provider")
    def test_gcal_list_events(self, mock_provider):
        mock_creds = MagicMock()
        mock_provider.return_value.get_credentials = AsyncMock(return_value=mock_creds)

        mock_cal = MagicMock()
        mock_cal.list_events.return_value = {
            "events": [{"id": "evt1", "summary": "Meeting"}],
            "total": 1,
        }

        with patch(
            "app.services.google_cloud.productivity_tools.CalendarTools",
            return_value=mock_cal,
        ):
            from app.services.google_cloud.productivity_tools import (
                gcal_list_events,
            )

            result = asyncio.get_event_loop().run_until_complete(
                gcal_list_events({"calendar_id": "primary", "max_results": 10}, "user1")
            )

        assert result["success"] is True
        content = json.loads(result["content"])
        assert content["success"] is True
        assert "events" in content

    @patch("app.services.google_cloud.productivity_tools.get_credential_provider")
    def test_pagespeed_run_analysis(self, mock_provider):
        mock_creds = MagicMock()
        mock_provider.return_value.get_credentials = AsyncMock(return_value=mock_creds)

        mock_ps = MagicMock()
        mock_ps.run_analysis.return_value = {
            "url": "https://example.com",
            "performance_score": 85,
        }

        with patch(
            "app.services.google_cloud.productivity_tools.PageSpeedTools",
            return_value=mock_ps,
        ):
            from app.services.google_cloud.productivity_tools import (
                pagespeed_run_analysis,
            )

            result = asyncio.get_event_loop().run_until_complete(
                pagespeed_run_analysis({"url": "https://example.com"}, "user1")
            )

        assert result["success"] is True
        content = json.loads(result["content"])
        assert content["success"] is True
        assert "performance_score" in content


# --- Error Handling ---


class TestErrorHandling:
    @patch("app.services.google_cloud.productivity_tools.get_credential_provider")
    def test_credential_failure_returns_error(self, mock_provider):
        from app.services.google_cloud.connection_manager import GoogleAuthError

        mock_provider.return_value.get_credentials = AsyncMock(
            side_effect=GoogleAuthError(
                "Token expired",
                error_type="refresh_failed",
                connection_type="productivity",
            )
        )

        from app.services.google_cloud.productivity_tools import (
            gmail_search_messages,
        )

        result = asyncio.get_event_loop().run_until_complete(
            gmail_search_messages({"query": "test"}, "user1")
        )

        assert result["success"] is False
        content = json.loads(result["content"])
        assert "refresh_failed" in content.get("error_type", "")

    @patch("app.services.google_cloud.productivity_tools.get_credential_provider")
    def test_api_error_returns_error(self, mock_provider):
        mock_creds = MagicMock()
        mock_provider.return_value.get_credentials = AsyncMock(return_value=mock_creds)

        mock_gmail = MagicMock()
        mock_gmail.search_messages.side_effect = Exception("Gmail API 503")

        with patch(
            "app.services.google_cloud.productivity_tools.GmailTools",
            return_value=mock_gmail,
        ):
            from app.services.google_cloud.productivity_tools import (
                gmail_search_messages,
            )

            result = asyncio.get_event_loop().run_until_complete(
                gmail_search_messages({"query": "test"}, "user1")
            )

        assert result["success"] is False
        content = json.loads(result["content"])
        assert "Gmail API 503" in content.get("error", "")
