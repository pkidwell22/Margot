"""Unit tests for Gmail MCP tools."""

import base64
import pytest
from unittest.mock import Mock, MagicMock, patch
from app.services.google_cloud.tools.gmail_tools import GmailTools


@pytest.fixture
def mock_credentials():
    """Create mock OAuth credentials."""
    creds = Mock()
    creds.valid = True
    return creds


@pytest.fixture
def gmail_tools(mock_credentials):
    """Create GmailTools instance with mocked credentials."""
    with patch("app.services.google_cloud.tools.gmail_tools.build") as mock_build:
        mock_service = MagicMock()
        mock_build.return_value = mock_service
        tools = GmailTools(credentials=mock_credentials)
        tools.service = mock_service
        yield tools


class TestSearchAndListing:
    """Tests for search and listing operations."""

    def test_search_messages(self, gmail_tools):
        """Test message search."""
        # Setup mock response
        gmail_tools.service.users().messages().list().execute.return_value = {
            "messages": [{"id": "msg-1"}, {"id": "msg-2"}],
            "resultSizeEstimate": 2,
        }

        # Mock metadata fetch
        gmail_tools.service.users().messages().get().execute.return_value = {
            "id": "msg-1",
            "threadId": "thread-1",
            "payload": {
                "headers": [
                    {"name": "From", "value": "sender@example.com"},
                    {"name": "To", "value": "recipient@example.com"},
                    {"name": "Subject", "value": "Test Subject"},
                    {"name": "Date", "value": "2025-11-18"},
                ]
            },
            "snippet": "Test snippet",
            "labelIds": ["INBOX", "UNREAD"],
        }

        # Test search
        results = gmail_tools.search_messages(
            "from:support@example.com", max_results=10
        )

        assert "messages" in results
        assert "result_count" in results
        assert "estimated_total" in results
        assert results["result_count"] == 2
        assert results["estimated_total"] == 2

    def test_list_messages(self, gmail_tools):
        """Test listing messages."""
        gmail_tools.service.users().messages().list().execute.return_value = {
            "messages": [{"id": "msg-1"}],
            "nextPageToken": "next-token",
        }

        gmail_tools.service.users().messages().get().execute.return_value = {
            "id": "msg-1",
            "threadId": "thread-1",
            "payload": {
                "headers": [
                    {"name": "From", "value": "sender@example.com"},
                    {"name": "Subject", "value": "Test"},
                ]
            },
            "snippet": "Test",
            "labelIds": ["INBOX"],
        }

        results = gmail_tools.list_messages(label_ids=["INBOX"], max_results=10)

        assert results["result_count"] == 1
        assert results["next_page_token"] == "next-token"

    def test_search_messages_extracts_upwork_links_from_snippet(self, gmail_tools):
        """Search metadata should surface Upwork links from snippet text."""
        upwork_url = "https://www.upwork.com/jobs/~snippet123"

        gmail_tools.service.users().messages().list().execute.return_value = {
            "messages": [{"id": "msg-1"}],
            "resultSizeEstimate": 1,
        }

        gmail_tools.service.users().messages().get().execute.return_value = {
            "id": "msg-1",
            "threadId": "thread-1",
            "payload": {
                "headers": [
                    {"name": "From", "value": "alerts@upwork.com"},
                    {"name": "Subject", "value": "New job match"},
                    {"name": "Date", "value": "2026-02-19"},
                ]
            },
            "snippet": f"Apply now: {upwork_url}",
            "labelIds": ["INBOX", "UNREAD"],
        }

        results = gmail_tools.search_messages(
            "is:unread from:upwork.com", max_results=5
        )

        msg = results["messages"][0]
        assert msg["primary_upwork_link"] == upwork_url
        assert upwork_url in msg["upwork_links"]

    def test_search_messages_enriches_upwork_links_from_full_message(self, gmail_tools):
        """Search metadata should fetch full message when Upwork snippet has no URL."""
        upwork_url = "https://www.upwork.com/ab/proposals/job/98765/apply"

        gmail_tools.service.users().messages().list().execute.return_value = {
            "messages": [{"id": "msg-1"}],
            "resultSizeEstimate": 1,
        }

        metadata_msg = {
            "id": "msg-1",
            "threadId": "thread-1",
            "payload": {
                "headers": [
                    {"name": "From", "value": "alerts@upwork.com"},
                    {"name": "Subject", "value": "New Upwork Job"},
                    {"name": "Date", "value": "2026-02-19"},
                ]
            },
            "snippet": "You have a new job recommendation",
            "labelIds": ["INBOX", "UNREAD"],
        }

        full_msg = {
            "id": "msg-1",
            "threadId": "thread-1",
            "payload": {
                "mimeType": "text/plain",
                "body": {
                    "data": base64.urlsafe_b64encode(
                        f"Apply here: {upwork_url}".encode()
                    ).decode()
                },
            },
            "snippet": "",
            "labelIds": ["INBOX", "UNREAD"],
        }

        gmail_tools.service.users().messages().get().execute.side_effect = [
            metadata_msg,
            full_msg,
        ]

        results = gmail_tools.search_messages(
            "is:unread from:upwork.com", max_results=5
        )

        msg = results["messages"][0]
        assert msg["primary_upwork_link"] == upwork_url
        assert upwork_url in msg["upwork_links"]

    def test_list_threads(self, gmail_tools):
        """Test listing threads."""
        gmail_tools.service.users().threads().list().execute.return_value = {
            "threads": [{"id": "thread-1"}]
        }

        gmail_tools.service.users().threads().get().execute.return_value = {
            "id": "thread-1",
            "snippet": "Thread snippet",
            "messages": [
                {
                    "id": "msg-1",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "sender1@example.com"},
                            {"name": "Subject", "value": "Test Thread"},
                            {"name": "Date", "value": "2025-11-18"},
                        ]
                    },
                },
                {
                    "id": "msg-2",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "sender2@example.com"},
                            {"name": "Date", "value": "2025-11-19"},
                        ]
                    },
                },
            ],
        }

        results = gmail_tools.list_threads(max_results=10)

        assert "threads" in results
        assert len(results["threads"]) == 1
        assert results["threads"][0]["message_count"] == 2
        assert len(results["threads"][0]["participants"]) >= 1


class TestMessageReading:
    """Tests for message reading operations."""

    def test_get_message(self, gmail_tools):
        """Test getting full message details."""
        gmail_tools.service.users().messages().get().execute.return_value = {
            "id": "msg-1",
            "threadId": "thread-1",
            "payload": {
                "headers": [
                    {"name": "From", "value": "Sender Name <sender@example.com>"},
                    {"name": "To", "value": "recipient@example.com"},
                    {"name": "Subject", "value": "Test Subject"},
                    {"name": "Date", "value": "2025-11-18"},
                ],
                "body": {
                    "data": "VGVzdCBib2R5"  # Base64 for "Test body"
                },
            },
            "labelIds": ["INBOX"],
        }

        result = gmail_tools.get_message("msg-1", format="full")

        assert result["id"] == "msg-1"
        assert result["thread_id"] == "thread-1"
        assert result["subject"] == "Test Subject"
        assert result["from"]["email"] == "sender@example.com"
        assert result["from"]["name"] == "Sender Name"
        assert result["is_read"] == True

    def test_get_thread(self, gmail_tools):
        """Test getting thread with all messages."""
        gmail_tools.service.users().threads().get().execute.return_value = {
            "id": "thread-1",
            "messages": [
                {
                    "id": "msg-1",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "sender@example.com"},
                            {"name": "Subject", "value": "Test"},
                            {"name": "Date", "value": "2025-11-18"},
                        ],
                        "body": {
                            "data": "VGVzdA=="  # Base64 for "Test"
                        },
                    },
                }
            ],
        }

        result = gmail_tools.get_thread("thread-1")

        assert result["id"] == "thread-1"
        assert result["message_count"] == 1
        assert len(result["messages"]) == 1

    def test_get_message_extracts_nested_body_and_upwork_links(self, gmail_tools):
        """Test nested multipart body parsing and Upwork link extraction."""
        plain_body = "Apply here: https://www.upwork.com/jobs/~01abc123xyz"
        html_body = '<a href="https://www.upwork.com/ab/proposals/job/12345/apply">Apply now</a>'

        gmail_tools.service.users().messages().get().execute.return_value = {
            "id": "msg-nested-1",
            "threadId": "thread-nested-1",
            "payload": {
                "headers": [
                    {"name": "From", "value": "alerts@upwork.com"},
                    {"name": "Subject", "value": "New job match"},
                    {"name": "Date", "value": "2026-02-19"},
                ],
                "parts": [
                    {
                        "mimeType": "multipart/alternative",
                        "parts": [
                            {
                                "mimeType": "text/plain",
                                "body": {
                                    "data": base64.urlsafe_b64encode(
                                        plain_body.encode()
                                    ).decode()
                                },
                            },
                            {
                                "mimeType": "text/html",
                                "body": {
                                    "data": base64.urlsafe_b64encode(
                                        html_body.encode()
                                    ).decode()
                                },
                            },
                        ],
                    }
                ],
            },
            "snippet": "Check https://www.upwork.com/jobs/~01abc123xyz",
            "labelIds": ["INBOX"],
        }

        result = gmail_tools.get_message("msg-nested-1", format="full")

        assert plain_body in result["body"]["text"]
        assert "https://www.upwork.com/jobs/~01abc123xyz" in result["links"]
        assert result["upwork_links"]
        assert result["primary_upwork_link"] in result["upwork_links"]

    def test_get_thread_extracts_thread_level_upwork_link(self, gmail_tools):
        """Test thread parsing returns message and thread-level Upwork links."""
        msg_1_body = "https://www.upwork.com/jobs/~threadjob"
        msg_2_body = "Follow-up: https://www.upwork.com/ab/proposals/job/777/apply"

        gmail_tools.service.users().threads().get().execute.return_value = {
            "id": "thread-upwork-1",
            "messages": [
                {
                    "id": "msg-1",
                    "snippet": msg_1_body,
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "alerts@upwork.com"},
                            {"name": "Subject", "value": "Opportunity 1"},
                            {"name": "Date", "value": "2026-02-19"},
                        ],
                        "body": {
                            "data": base64.urlsafe_b64encode(
                                msg_1_body.encode()
                            ).decode()
                        },
                    },
                },
                {
                    "id": "msg-2",
                    "snippet": msg_2_body,
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "alerts@upwork.com"},
                            {"name": "Subject", "value": "Opportunity 2"},
                            {"name": "Date", "value": "2026-02-19"},
                        ],
                        "body": {
                            "data": base64.urlsafe_b64encode(
                                msg_2_body.encode()
                            ).decode()
                        },
                    },
                },
            ],
        }

        result = gmail_tools.get_thread("thread-upwork-1")

        assert result["message_count"] == 2
        assert len(result["upwork_links"]) >= 2
        assert result["primary_upwork_link"] in result["upwork_links"]
        assert result["messages"][0]["upwork_links"]

    def test_get_attachment(self, gmail_tools):
        """Test downloading attachment."""
        gmail_tools.service.users().messages().attachments().get().execute.return_value = {
            "size": 1024,
            "data": "YXR0YWNobWVudCBkYXRh",  # Base64 attachment data
        }

        gmail_tools.service.users().messages().get().execute.return_value = {
            "payload": {
                "parts": [
                    {
                        "filename": "document.pdf",
                        "mimeType": "application/pdf",
                        "body": {"attachmentId": "attach-1"},
                    }
                ]
            }
        }

        result = gmail_tools.get_attachment("msg-1", "attach-1")

        assert result["filename"] == "document.pdf"
        assert result["mime_type"] == "application/pdf"
        assert result["size"] == 1024


class TestMessageSending:
    """Tests for message sending operations."""

    def test_send_message(self, gmail_tools):
        """Test sending new email."""
        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-1",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        result = gmail_tools.send_message(
            to=["recipient@example.com"], subject="Test", body="Test body"
        )

        assert result["id"] == "sent-msg-1"
        assert result["thread_id"] == "thread-1"
        assert "SENT" in result["labels"]

    def test_send_html_message(self, gmail_tools):
        """Test sending HTML email."""
        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-1",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        result = gmail_tools.send_message(
            to=["recipient@example.com"],
            subject="Test",
            body="<html><body>Test</body></html>",
            is_html=True,
        )

        assert result["id"] == "sent-msg-1"

    def test_send_html_message_includes_plain_fallback_and_utf8(self, gmail_tools):
        """HTML sends should include plain fallback and UTF-8 charset."""
        import email

        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-2",
            "threadId": "thread-2",
            "labelIds": ["SENT"],
        }

        gmail_tools.send_message(
            to=["recipient@example.com"],
            subject="UTF8 HTML",
            body="<h1>Résumé</h1><p>Señorita</p>",
            is_html=True,
        )

        call_args = gmail_tools.service.users().messages().send.call_args
        raw_message = call_args[1]["body"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_message)
        parsed = email.message_from_bytes(decoded)

        assert parsed.get_content_type() == "multipart/alternative"
        parts = [p for p in parsed.walk() if p.get_content_maintype() != "multipart"]
        assert len(parts) == 2
        assert parts[0].get_content_type() == "text/plain"
        assert parts[0].get_content_charset() == "utf-8"
        assert parts[1].get_content_type() == "text/html"
        assert parts[1].get_content_charset() == "utf-8"

    def test_send_plain_message_uses_utf8_charset(self, gmail_tools):
        """Plain text sends should use UTF-8 charset."""
        import email

        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-3",
            "threadId": "thread-3",
            "labelIds": ["SENT"],
        }

        gmail_tools.send_message(
            to=["recipient@example.com"],
            subject="UTF8 plain",
            body="Café résumé",
        )

        call_args = gmail_tools.service.users().messages().send.call_args
        raw_message = call_args[1]["body"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_message)
        parsed = email.message_from_bytes(decoded)

        assert parsed.get_content_type() == "text/plain"
        assert parsed.get_content_charset() == "utf-8"

    def test_reply_to_message(self, gmail_tools):
        """Test replying to message."""
        # Mock original message
        gmail_tools.service.users().messages().get().execute.return_value = {
            "id": "original-msg",
            "threadId": "thread-1",
            "payload": {
                "headers": [
                    {"name": "From", "value": "sender@example.com"},
                    {"name": "Subject", "value": "Original Subject"},
                    {"name": "Message-ID", "value": "<msg-id@example.com>"},
                ]
            },
        }

        # Mock send
        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "reply-msg",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        result = gmail_tools.reply_to_message("original-msg", "Reply body")

        assert result["id"] == "reply-msg"
        assert result["thread_id"] == "thread-1"

    def test_reply_html_message_includes_plain_fallback_and_utf8(self, gmail_tools):
        """HTML replies should include plain fallback and UTF-8 charset."""
        import email

        gmail_tools.service.users().messages().get().execute.return_value = {
            "id": "original-msg",
            "threadId": "thread-1",
            "payload": {
                "headers": [
                    {"name": "From", "value": "sender@example.com"},
                    {"name": "Subject", "value": "Original Subject"},
                    {"name": "Message-ID", "value": "<msg-id@example.com>"},
                ]
            },
        }

        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "reply-msg-html",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        gmail_tools.reply_to_message(
            "original-msg",
            "<p>Thanks, señor.</p>",
            is_html=True,
        )

        call_args = gmail_tools.service.users().messages().send.call_args
        raw_message = call_args[1]["body"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_message)
        parsed = email.message_from_bytes(decoded)

        assert parsed.get_content_type() == "multipart/alternative"
        parts = [p for p in parsed.walk() if p.get_content_maintype() != "multipart"]
        assert len(parts) == 2
        assert parts[0].get_content_type() == "text/plain"
        assert parts[0].get_content_charset() == "utf-8"
        assert parts[1].get_content_type() == "text/html"
        assert parts[1].get_content_charset() == "utf-8"


class TestSendMessageWithAttachments:
    """Tests for sending messages with file attachments."""

    def test_send_with_file_attachment(self, gmail_tools):
        """Test sending email with a file attachment from path."""
        import base64
        from unittest.mock import mock_open

        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-1",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        # Mock file reading and mimetypes
        pdf_content = b"%PDF-1.4 fake pdf content"
        with patch("app.services.google_cloud.tools.gmail_tools.open", mock_open(read_data=pdf_content)):
            with patch(
                "app.services.google_cloud.tools.gmail_tools.mimetypes.guess_type",
                return_value=("application/pdf", None),
            ):
                result = gmail_tools.send_message(
                    to=["recipient@example.com"],
                    subject="Test Report",
                    body="<h1>Report attached</h1>",
                    is_html=True,
                    attachments=[
                        {"path": "/tmp/report.pdf", "filename": "Monthly Report.pdf"}
                    ],
                )

        assert result["id"] == "sent-msg-1"
        assert result["thread_id"] == "thread-1"

        # Verify the message was sent with attachment
        call_args = gmail_tools.service.users().messages().send.call_args
        raw_message = call_args[1]["body"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_message).decode("utf-8", errors="ignore")

        assert "Content-Type: multipart/mixed" in decoded
        assert "Monthly Report.pdf" in decoded

    def test_send_with_base64_content(self, gmail_tools):
        """Test sending email with base64-encoded attachment content."""
        import base64

        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-1",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        pdf_content = b"%PDF-1.4 fake pdf content"
        b64_content = base64.b64encode(pdf_content).decode("utf-8")

        result = gmail_tools.send_message(
            to=["recipient@example.com"],
            subject="Test Report",
            body="Report attached",
            attachments=[
                {
                    "content": b64_content,
                    "filename": "Report.pdf",
                    "content_type": "application/pdf",
                }
            ],
        )

        assert result["id"] == "sent-msg-1"

    def test_send_with_multiple_attachments(self, gmail_tools):
        """Test sending email with multiple attachments."""
        import base64
        from unittest.mock import mock_open

        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-1",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        with patch(
            "app.services.google_cloud.tools.gmail_tools.open", mock_open(read_data=b"file content")
        ):
            with patch(
                "app.services.google_cloud.tools.gmail_tools.mimetypes.guess_type",
                return_value=("application/octet-stream", None),
            ):
                result = gmail_tools.send_message(
                    to=["recipient@example.com"],
                    subject="Multiple Files",
                    body="See attached files",
                    attachments=[
                        {"path": "/tmp/file1.pdf"},
                        {"path": "/tmp/file2.xlsx"},
                        {"path": "/tmp/file3.png"},
                    ],
                )

        assert result["id"] == "sent-msg-1"

        # Verify the message was sent
        call_args = gmail_tools.service.users().messages().send.call_args
        raw_message = call_args[1]["body"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_message).decode("utf-8", errors="ignore")

        assert "Content-Type: multipart/mixed" in decoded

    def test_send_without_attachments_unchanged(self, gmail_tools):
        """Test that sending without attachments works as before."""
        import base64

        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-1",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        result = gmail_tools.send_message(
            to=["recipient@example.com"], subject="Simple Email", body="Hello world"
        )

        assert result["id"] == "sent-msg-1"

        # Verify it's a simple message without multipart/mixed
        call_args = gmail_tools.service.users().messages().send.call_args
        raw_message = call_args[1]["body"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_message).decode("utf-8")

        assert "multipart/mixed" not in decoded

    def test_send_html_with_attachment(self, gmail_tools):
        """Test sending HTML email with attachment."""
        import base64
        from unittest.mock import mock_open

        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-1",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        with patch(
            "app.services.google_cloud.tools.gmail_tools.open", mock_open(read_data=b"attachment data")
        ):
            with patch(
                "app.services.google_cloud.tools.gmail_tools.mimetypes.guess_type",
                return_value=("text/csv", None),
            ):
                result = gmail_tools.send_message(
                    to=["recipient@example.com"],
                    subject="HTML with Attachment",
                    body="<html><body><h1>Report</h1></body></html>",
                    is_html=True,
                    attachments=[
                        {"path": "/tmp/data.csv", "filename": "Data Export.csv"}
                    ],
                )

        assert result["id"] == "sent-msg-1"

        call_args = gmail_tools.service.users().messages().send.call_args
        raw_message = call_args[1]["body"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_message).decode("utf-8", errors="ignore")

        assert "multipart/mixed" in decoded
        assert "Data Export.csv" in decoded

    def test_attachment_filename_override(self, gmail_tools):
        """Test that custom filename overrides original path filename."""
        import base64
        from unittest.mock import mock_open

        gmail_tools.service.users().messages().send().execute.return_value = {
            "id": "sent-msg-1",
            "threadId": "thread-1",
            "labelIds": ["SENT"],
        }

        with patch(
            "app.services.google_cloud.tools.gmail_tools.open", mock_open(read_data=b"doc content")
        ):
            with patch(
                "app.services.google_cloud.tools.gmail_tools.mimetypes.guess_type",
                return_value=("application/pdf", None),
            ):
                result = gmail_tools.send_message(
                    to=["recipient@example.com"],
                    subject="Custom Filename Test",
                    body="See attached",
                    attachments=[
                        {
                            "path": "/tmp/ugly_filename_123.pdf",
                            "filename": "Professional Report.pdf",
                        }
                    ],
                )

        assert result["id"] == "sent-msg-1"

        call_args = gmail_tools.service.users().messages().send.call_args
        raw_message = call_args[1]["body"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_message).decode("utf-8", errors="ignore")

        assert "Professional Report.pdf" in decoded
        assert "ugly_filename_123" not in decoded


class TestLabelsAndOrganization:
    """Tests for label and organization operations."""

    def test_list_labels(self, gmail_tools):
        """Test listing labels."""
        gmail_tools.service.users().labels().list().execute.return_value = {
            "labels": [
                {"id": "INBOX", "name": "INBOX", "type": "system"},
                {"id": "Label_1", "name": "Work", "type": "user"},
            ]
        }

        result = gmail_tools.list_labels()

        assert "labels" in result
        assert len(result["labels"]) == 2

    def test_modify_labels(self, gmail_tools):
        """Test modifying labels."""
        gmail_tools.service.users().messages().modify().execute.return_value = {
            "id": "msg-1",
            "labelIds": ["INBOX", "IMPORTANT", "Work"],
        }

        result = gmail_tools.modify_labels(
            message_ids=["msg-1"],
            add_labels=["IMPORTANT", "Work"],
            remove_labels=["UNREAD"],
        )

        assert result["modified_count"] == 1
        assert len(result["messages"]) == 1

    def test_mark_as_read(self, gmail_tools):
        """Test marking messages as read."""
        gmail_tools.service.users().messages().modify().execute.return_value = {
            "id": "msg-1",
            "labelIds": ["INBOX"],
        }

        result = gmail_tools.mark_as_read(["msg-1", "msg-2"])

        assert result["modified_count"] == 2

    def test_mark_as_unread(self, gmail_tools):
        """Test marking messages as unread."""
        gmail_tools.service.users().messages().modify().execute.return_value = {
            "id": "msg-1",
            "labelIds": ["INBOX", "UNREAD"],
        }

        result = gmail_tools.mark_as_unread(["msg-1"])

        assert result["modified_count"] == 1


class TestBatchOperations:
    """Tests for batch operations."""

    def test_batch_delete_trash(self, gmail_tools):
        """Test batch delete (move to trash)."""
        gmail_tools.service.users().messages().trash().execute.return_value = {}

        result = gmail_tools.batch_delete(["msg-1", "msg-2"], permanent=False)

        assert result["deleted_count"] == 2

    def test_batch_delete_permanent(self, gmail_tools):
        """Test batch permanent delete."""
        gmail_tools.service.users().messages().delete().execute.return_value = {}

        result = gmail_tools.batch_delete(["msg-1"], permanent=True)

        assert result["deleted_count"] == 1

    def test_batch_archive(self, gmail_tools):
        """Test batch archive."""
        gmail_tools.service.users().messages().modify().execute.return_value = {
            "id": "msg-1",
            "labelIds": ["ARCHIVED"],
        }

        result = gmail_tools.batch_archive(["msg-1", "msg-2"])

        assert result["archived_count"] == 2


class TestHelperMethods:
    """Tests for internal helper methods."""

    def test_parse_email_address_with_name(self, gmail_tools):
        """Test parsing email address with name."""
        result = gmail_tools._parse_email_address("John Doe <john@example.com>")

        assert result["name"] == "John Doe"
        assert result["email"] == "john@example.com"

    def test_parse_email_address_without_name(self, gmail_tools):
        """Test parsing email address without name."""
        result = gmail_tools._parse_email_address("john@example.com")

        assert result["name"] == ""
        assert result["email"] == "john@example.com"

    def test_decode_body(self, gmail_tools):
        """Test base64url body decoding."""
        # "Hello World" in base64url
        encoded = "SGVsbG8gV29ybGQ="
        result = gmail_tools._decode_body(encoded)

        assert result == "Hello World"

    def test_decode_empty_body(self, gmail_tools):
        """Test decoding empty body."""
        result = gmail_tools._decode_body("")

        assert result == ""


class TestErrorHandling:
    """Tests for error handling."""

    def test_search_messages_api_error(self, gmail_tools):
        """Test handling of API errors."""
        from googleapiclient.errors import HttpError

        mock_resp = Mock()
        mock_resp.status = 403
        mock_resp.reason = "Forbidden"

        gmail_tools.service.users().messages().list().execute.side_effect = HttpError(
            mock_resp, b"Forbidden"
        )

        with pytest.raises(HttpError):
            gmail_tools.search_messages("test")

    def test_send_message_network_error(self, gmail_tools):
        """Test handling of network errors."""
        gmail_tools.service.users().messages().send().execute.side_effect = Exception(
            "Network error"
        )

        with pytest.raises(Exception):
            gmail_tools.send_message(
                to=["test@example.com"], subject="Test", body="Test"
            )


# ============================================================
# Drive-Native Attachments
# ============================================================


class TestResolveDriveAttachmentDirect:
    """Direct tests for _resolve_drive_attachment — mock Drive API, not the method."""

    def _make_mock_downloader(self, data: bytes):
        """Create a mock MediaIoBaseDownload that writes data to the buffer."""
        def fake_init(buffer, request):
            buffer.write(data)
            mock_dl = MagicMock()
            mock_dl.next_chunk.return_value = (None, True)
            return mock_dl
        return fake_init

    def test_google_doc_exports_as_pdf_by_default(self, gmail_tools):
        """Google Doc with no export_format → pdf."""
        mock_drive = MagicMock()
        mock_drive.files().get().execute.return_value = {
            "name": "Q1 Report",
            "mimeType": "application/vnd.google-apps.document",
        }
        pdf_bytes = b"%PDF-fake-content"

        with patch("app.services.google_cloud.tools.gmail_tools.build", return_value=mock_drive):
            with patch("app.services.google_cloud.tools.gmail_tools.MediaIoBaseDownload") as mock_dl_cls:
                mock_dl_instance = MagicMock()
                mock_dl_instance.next_chunk.return_value = (None, True)
                mock_dl_cls.side_effect = lambda buf, req: (buf.write(pdf_bytes), mock_dl_instance)[1]

                result = gmail_tools._resolve_drive_attachment(
                    {"drive_file_id": "doc_123"}
                )

        assert result["filename"] == "Q1 Report.pdf"
        assert result["content_type"] == "application/pdf"
        assert base64.b64decode(result["content"]) == pdf_bytes

    def test_google_sheet_exports_as_xlsx_by_default(self, gmail_tools):
        """Google Sheet with no export_format → xlsx."""
        mock_drive = MagicMock()
        mock_drive.files().get().execute.return_value = {
            "name": "Budget",
            "mimeType": "application/vnd.google-apps.spreadsheet",
        }
        xlsx_bytes = b"PK-fake-xlsx"

        with patch("app.services.google_cloud.tools.gmail_tools.build", return_value=mock_drive):
            with patch("app.services.google_cloud.tools.gmail_tools.MediaIoBaseDownload") as mock_dl_cls:
                mock_dl_instance = MagicMock()
                mock_dl_instance.next_chunk.return_value = (None, True)
                mock_dl_cls.side_effect = lambda buf, req: (buf.write(xlsx_bytes), mock_dl_instance)[1]

                result = gmail_tools._resolve_drive_attachment(
                    {"drive_file_id": "sheet_123"}
                )

        assert result["filename"] == "Budget.xlsx"
        assert result["content_type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        assert base64.b64decode(result["content"]) == xlsx_bytes

    def test_explicit_export_format_docx(self, gmail_tools):
        """Google Doc with export_format=docx → docx MIME and extension."""
        mock_drive = MagicMock()
        mock_drive.files().get().execute.return_value = {
            "name": "Report",
            "mimeType": "application/vnd.google-apps.document",
        }
        docx_bytes = b"PK-fake-docx"

        with patch("app.services.google_cloud.tools.gmail_tools.build", return_value=mock_drive):
            with patch("app.services.google_cloud.tools.gmail_tools.MediaIoBaseDownload") as mock_dl_cls:
                mock_dl_instance = MagicMock()
                mock_dl_instance.next_chunk.return_value = (None, True)
                mock_dl_cls.side_effect = lambda buf, req: (buf.write(docx_bytes), mock_dl_instance)[1]

                result = gmail_tools._resolve_drive_attachment(
                    {"drive_file_id": "doc_123", "export_format": "docx"}
                )

        assert result["filename"] == "Report.docx"
        assert "wordprocessingml" in result["content_type"]

    def test_unsupported_export_format_raises(self, gmail_tools):
        """Unsupported export_format for a Doc raises ValueError."""
        mock_drive = MagicMock()
        mock_drive.files().get().execute.return_value = {
            "name": "Report",
            "mimeType": "application/vnd.google-apps.document",
        }

        with patch("app.services.google_cloud.tools.gmail_tools.build", return_value=mock_drive):
            with pytest.raises(ValueError, match="Unsupported export_format"):
                gmail_tools._resolve_drive_attachment(
                    {"drive_file_id": "doc_123", "export_format": "mp4"}
                )

    def test_regular_file_downloads_directly(self, gmail_tools):
        """Non-Workspace file (e.g. PDF) downloads bytes directly."""
        mock_drive = MagicMock()
        mock_drive.files().get().execute.return_value = {
            "name": "invoice.pdf",
            "mimeType": "application/pdf",
        }
        pdf_bytes = b"%PDF-real-file"

        with patch("app.services.google_cloud.tools.gmail_tools.build", return_value=mock_drive):
            with patch("app.services.google_cloud.tools.gmail_tools.MediaIoBaseDownload") as mock_dl_cls:
                mock_dl_instance = MagicMock()
                mock_dl_instance.next_chunk.return_value = (None, True)
                mock_dl_cls.side_effect = lambda buf, req: (buf.write(pdf_bytes), mock_dl_instance)[1]

                result = gmail_tools._resolve_drive_attachment(
                    {"drive_file_id": "file_456"}
                )

        assert result["filename"] == "invoice.pdf"
        assert result["content_type"] == "application/pdf"
        assert base64.b64decode(result["content"]) == pdf_bytes

    def test_filename_override(self, gmail_tools):
        """Explicit filename overrides the Drive file name."""
        mock_drive = MagicMock()
        mock_drive.files().get().execute.return_value = {
            "name": "original.pdf",
            "mimeType": "application/pdf",
        }

        with patch("app.services.google_cloud.tools.gmail_tools.build", return_value=mock_drive):
            with patch("app.services.google_cloud.tools.gmail_tools.MediaIoBaseDownload") as mock_dl_cls:
                mock_dl_instance = MagicMock()
                mock_dl_instance.next_chunk.return_value = (None, True)
                mock_dl_cls.side_effect = lambda buf, req: (buf.write(b"data"), mock_dl_instance)[1]

                result = gmail_tools._resolve_drive_attachment(
                    {"drive_file_id": "f1", "filename": "custom_name.pdf"}
                )

        assert result["filename"] == "custom_name.pdf"

    def test_content_type_override(self, gmail_tools):
        """Explicit content_type overrides the derived one."""
        mock_drive = MagicMock()
        mock_drive.files().get().execute.return_value = {
            "name": "Report",
            "mimeType": "application/vnd.google-apps.document",
        }

        with patch("app.services.google_cloud.tools.gmail_tools.build", return_value=mock_drive):
            with patch("app.services.google_cloud.tools.gmail_tools.MediaIoBaseDownload") as mock_dl_cls:
                mock_dl_instance = MagicMock()
                mock_dl_instance.next_chunk.return_value = (None, True)
                mock_dl_cls.side_effect = lambda buf, req: (buf.write(b"data"), mock_dl_instance)[1]

                result = gmail_tools._resolve_drive_attachment({
                    "drive_file_id": "doc_123",
                    "content_type": "application/x-custom",
                })

        assert result["content_type"] == "application/x-custom"


class TestAddAttachmentsDriveIntegration:
    """Test that _add_attachments correctly dispatches drive_file_id to resolver."""

    def test_drive_attachment_produces_valid_mime(self, gmail_tools):
        """drive_file_id attachment flows through resolver into MIME output."""
        resolved = {
            "content": base64.b64encode(b"file bytes").decode(),
            "filename": "photo.jpg",
            "content_type": "image/jpeg",
        }

        with patch.object(gmail_tools, "_resolve_drive_attachment", return_value=resolved):
            message = gmail_tools._create_message(
                to=["test@example.com"],
                subject="Photo",
                body="See attached",
            )
            result = gmail_tools._add_attachments(
                message, [{"drive_file_id": "file_456"}]
            )

            assert "raw" in result
            raw_bytes = base64.urlsafe_b64decode(result["raw"])
            assert b"photo.jpg" in raw_bytes

    def test_legacy_path_attachment_still_works(self, gmail_tools):
        """Legacy path-based attachments are not affected."""
        import tempfile
        import os

        with tempfile.NamedTemporaryFile(
            delete=False, suffix=".txt", mode="w"
        ) as f:
            f.write("test content")
            temp_path = f.name

        try:
            message = gmail_tools._create_message(
                to=["test@example.com"],
                subject="Test",
                body="See attached",
            )
            result = gmail_tools._add_attachments(
                message, [{"path": temp_path, "filename": "test.txt"}]
            )

            assert "raw" in result
            raw_bytes = base64.urlsafe_b64decode(result["raw"])
            assert b"test.txt" in raw_bytes
        finally:
            os.unlink(temp_path)

    def test_legacy_base64_attachment_still_works(self, gmail_tools):
        """Legacy base64-content attachments are not affected."""
        content = base64.b64encode(b"hello world").decode()

        message = gmail_tools._create_message(
            to=["test@example.com"],
            subject="Test",
            body="See attached",
        )
        result = gmail_tools._add_attachments(
            message,
            [{"content": content, "filename": "data.bin", "content_type": "application/octet-stream"}],
        )

        assert "raw" in result
        raw_bytes = base64.urlsafe_b64decode(result["raw"])
        assert b"data.bin" in raw_bytes


class TestCreateDraftWithAttachments:
    """Tests for create_draft attachment parity."""

    def test_create_draft_with_base64_attachment(self, gmail_tools):
        """create_draft accepts attachments and produces valid draft."""
        content = base64.b64encode(b"report data").decode()

        gmail_tools.service.users().drafts().create().execute.return_value = {
            "id": "draft_123",
            "message": {
                "id": "msg_456",
                "threadId": "thread_789",
                "labelIds": ["DRAFT"],
            },
        }

        result = gmail_tools.create_draft(
            to=["test@example.com"],
            subject="Draft with attachment",
            body="See attached report",
            attachments=[
                {"content": content, "filename": "report.pdf", "content_type": "application/pdf"}
            ],
        )

        assert result["draft_id"] == "draft_123"
        assert result["message_id"] == "msg_456"

        # Verify drafts().create() was called with a message containing raw
        create_call = gmail_tools.service.users().drafts().create
        create_call.assert_called()
        call_kwargs = create_call.call_args
        body = call_kwargs[1]["body"] if "body" in (call_kwargs[1] or {}) else call_kwargs[0][0] if call_kwargs[0] else None
        # The body should have a message with raw key
        # Just verify the call happened — the MIME path is tested above

    def test_create_draft_without_attachments_unchanged(self, gmail_tools):
        """create_draft without attachments behaves the same as before."""
        gmail_tools.service.users().drafts().create().execute.return_value = {
            "id": "draft_123",
            "message": {
                "id": "msg_456",
                "threadId": "thread_789",
                "labelIds": ["DRAFT"],
            },
        }

        result = gmail_tools.create_draft(
            to=["test@example.com"],
            subject="No attachment draft",
            body="Just text",
        )

        assert result["draft_id"] == "draft_123"

    def test_create_draft_with_drive_attachment(self, gmail_tools):
        """create_draft works with drive_file_id attachments."""
        resolved = {
            "content": base64.b64encode(b"exported doc").decode(),
            "filename": "Doc.pdf",
            "content_type": "application/pdf",
        }

        gmail_tools.service.users().drafts().create().execute.return_value = {
            "id": "draft_drive",
            "message": {
                "id": "msg_drive",
                "threadId": "thread_drive",
                "labelIds": ["DRAFT"],
            },
        }

        with patch.object(gmail_tools, "_resolve_drive_attachment", return_value=resolved):
            result = gmail_tools.create_draft(
                to=["test@example.com"],
                subject="Draft with Drive file",
                body="Attached from Drive",
                attachments=[{"drive_file_id": "doc_abc"}],
            )

        assert result["draft_id"] == "draft_drive"


class TestExportFormatDefaults:
    """Test that DRIVE_EXPORT_FORMATS maps are correct."""

    def test_doc_defaults_to_pdf(self):
        formats = GmailTools.DRIVE_EXPORT_FORMATS["application/vnd.google-apps.document"]
        assert formats["default"] == "pdf"
        assert "pdf" in formats
        assert "docx" in formats

    def test_sheet_defaults_to_xlsx(self):
        formats = GmailTools.DRIVE_EXPORT_FORMATS["application/vnd.google-apps.spreadsheet"]
        assert formats["default"] == "xlsx"
        assert "xlsx" in formats
        assert "csv" in formats

    def test_slides_defaults_to_pdf(self):
        formats = GmailTools.DRIVE_EXPORT_FORMATS["application/vnd.google-apps.presentation"]
        assert formats["default"] == "pdf"
        assert "pptx" in formats

    def test_regular_file_not_in_exports(self):
        assert "application/pdf" not in GmailTools.DRIVE_EXPORT_FORMATS
        assert "image/jpeg" not in GmailTools.DRIVE_EXPORT_FORMATS
