"""Unit tests for DocsTools.share_document()."""

import pytest
from unittest.mock import Mock, MagicMock, patch
from googleapiclient.errors import HttpError
from app.services.google_cloud.tools.docs_tools import DocsTools


@pytest.fixture
def mock_credentials():
    creds = Mock()
    creds.valid = True
    return creds


@pytest.fixture
def docs_tools(mock_credentials):
    with patch("app.services.google_cloud.tools.docs_tools.build") as mock_build:
        mock_service = MagicMock()
        mock_build.return_value = mock_service
        tools = DocsTools(credentials=mock_credentials)
        tools.service = mock_service
        tools.drive_service = mock_service
        yield tools


def _setup_share_mocks(docs_tools, permission_id="perm_abc123"):
    """Configure drive_service mocks for a successful share_document call."""
    docs_tools.drive_service.permissions().create().execute.return_value = {
        "id": permission_id,
        "role": "reader",
        "emailAddress": "test@example.com",
    }
    docs_tools.drive_service.files().get().execute.return_value = {
        "webViewLink": "https://docs.google.com/document/d/doc_123/edit",
    }


# ---------------------------------------------------------------------------
# Role tests
# ---------------------------------------------------------------------------


class TestShareDocumentRoles:
    def test_share_document_reader(self, docs_tools):
        _setup_share_mocks(docs_tools)
        result = docs_tools.share_document("doc_123", "alice@example.com", role="reader")

        assert result["shared"] is True
        assert result["role"] == "reader"
        assert result["document_id"] == "doc_123"
        assert result["email"] == "alice@example.com"
        assert result["permission_id"] == "perm_abc123"
        assert "webViewLink" in result.get("web_view_link", "") or result["web_view_link"]

    def test_share_document_commenter(self, docs_tools):
        _setup_share_mocks(docs_tools)
        result = docs_tools.share_document("doc_123", "bob@example.com", role="commenter")

        assert result["shared"] is True
        assert result["role"] == "commenter"
        assert result["email"] == "bob@example.com"

    def test_share_document_writer(self, docs_tools):
        _setup_share_mocks(docs_tools)
        result = docs_tools.share_document("doc_123", "carol@example.com", role="writer")

        assert result["shared"] is True
        assert result["role"] == "writer"
        assert result["email"] == "carol@example.com"


# ---------------------------------------------------------------------------
# Validation tests
# ---------------------------------------------------------------------------


class TestShareDocumentValidation:
    def test_invalid_role_raises_value_error(self, docs_tools):
        with pytest.raises(ValueError, match="Unsupported role 'owner'"):
            docs_tools.share_document("doc_123", "test@example.com", role="owner")

    def test_empty_email_raises_value_error(self, docs_tools):
        with pytest.raises(ValueError, match="Invalid email address"):
            docs_tools.share_document("doc_123", "", role="reader")

    def test_invalid_email_no_at_raises_value_error(self, docs_tools):
        with pytest.raises(ValueError, match="Invalid email address"):
            docs_tools.share_document("doc_123", "not-an-email", role="reader")


# ---------------------------------------------------------------------------
# Return payload tests
# ---------------------------------------------------------------------------


class TestShareDocumentPayload:
    def test_returns_permission_id(self, docs_tools):
        _setup_share_mocks(docs_tools, permission_id="perm_xyz789")
        result = docs_tools.share_document("doc_123", "test@example.com")

        assert result["permission_id"] == "perm_xyz789"

    def test_returns_web_view_link(self, docs_tools):
        _setup_share_mocks(docs_tools)
        result = docs_tools.share_document("doc_123", "test@example.com")

        assert result["web_view_link"] == "https://docs.google.com/document/d/doc_123/edit"

    def test_notify_false_passed_to_api(self, docs_tools):
        _setup_share_mocks(docs_tools)
        docs_tools.share_document(
            "doc_123", "test@example.com", role="reader", notify=False
        )

        docs_tools.drive_service.permissions().create.assert_called_with(
            fileId="doc_123",
            body={
                "type": "user",
                "role": "reader",
                "emailAddress": "test@example.com",
            },
            sendNotificationEmail=False,
            fields="id,role,emailAddress",
        )


# ---------------------------------------------------------------------------
# Error path tests
# ---------------------------------------------------------------------------


class TestShareDocumentErrors:
    def test_duplicate_share_propagates_http_error(self, docs_tools):
        resp = Mock()
        resp.status = 409
        resp.reason = "Conflict"
        docs_tools.drive_service.permissions().create().execute.side_effect = (
            HttpError(resp=resp, content=b"already shared")
        )

        with pytest.raises(HttpError):
            docs_tools.share_document("doc_123", "test@example.com", role="reader")
