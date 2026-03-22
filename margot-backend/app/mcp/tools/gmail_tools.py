"""Gmail MCP tools for email operations."""

import base64
import html
import logging
import mimetypes
import os
import re
from typing import List, Optional, Dict, Any
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from email.mime.base import MIMEBase
from email.mime.application import MIMEApplication
from email import encoders
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload

from app.services.email_formatter import EmailFormatter

logger = logging.getLogger(__name__)


class GmailTools:
    """Gmail operations using Google Gmail API."""

    # Export format mappings for Google Workspace files
    DRIVE_EXPORT_FORMATS = {
        "application/vnd.google-apps.document": {
            "default": "pdf",
            "pdf": "application/pdf",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "txt": "text/plain",
            "html": "text/html",
        },
        "application/vnd.google-apps.spreadsheet": {
            "default": "xlsx",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "pdf": "application/pdf",
            "csv": "text/csv",
        },
        "application/vnd.google-apps.presentation": {
            "default": "pdf",
            "pdf": "application/pdf",
            "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        },
    }

    def __init__(self, credentials):
        """Initialize Gmail API client.

        Args:
            credentials: Google OAuth credentials (also used for Drive exports)
        """
        self.credentials = credentials
        self.service = build("gmail", "v1", credentials=credentials)
        self.user_id = "me"  # Special value for authenticated user
        self.formatter = EmailFormatter()  # For markdown to HTML conversion

    # ========================================
    # Search & Listing
    # ========================================

    def search_messages(
        self, query: str, max_results: int = 10, include_spam_trash: bool = False
    ) -> Dict[str, Any]:
        """Search messages using Gmail query syntax.

        Args:
            query: Gmail search query
            max_results: Maximum results to return
            include_spam_trash: Include spam/trash

        Returns:
            Dict with messages list and metadata
        """
        try:
            # Execute search
            results = (
                self.service.users()
                .messages()
                .list(
                    userId=self.user_id,
                    q=query,
                    maxResults=max_results,
                    includeSpamTrash=include_spam_trash,
                )
                .execute()
            )

            messages_data = results.get("messages", [])

            # Fetch full metadata for each message
            messages = []
            for msg_ref in messages_data:
                msg = self._get_message_metadata(msg_ref["id"])
                messages.append(msg)

            logger.info(f"Gmail search '{query}': {len(messages)} messages")

            return {
                "messages": messages,
                "result_count": len(messages),
                "estimated_total": results.get("resultSizeEstimate", len(messages)),
            }

        except HttpError as e:
            logger.error(f"Gmail API error in search_messages: {e}")
            raise

    def list_messages(
        self,
        label_ids: Optional[List[str]] = None,
        max_results: int = 10,
        page_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """List messages in mailbox or label.

        Args:
            label_ids: Filter by label IDs
            max_results: Maximum results
            page_token: Pagination token

        Returns:
            Dict with messages list and next page token
        """
        try:
            params = {"userId": self.user_id, "maxResults": max_results}

            if label_ids:
                params["labelIds"] = label_ids
            if page_token:
                params["pageToken"] = page_token

            results = self.service.users().messages().list(**params).execute()

            messages_data = results.get("messages", [])
            messages = [self._get_message_metadata(m["id"]) for m in messages_data]

            logger.info(f"Gmail list: {len(messages)} messages")

            return {
                "messages": messages,
                "result_count": len(messages),
                "next_page_token": results.get("nextPageToken"),
            }

        except HttpError as e:
            logger.error(f"Gmail API error in list_messages: {e}")
            raise

    def list_threads(
        self,
        query: Optional[str] = None,
        label_ids: Optional[List[str]] = None,
        max_results: int = 10,
    ) -> Dict[str, Any]:
        """List email threads.

        Args:
            query: Search query
            label_ids: Filter by labels
            max_results: Maximum threads

        Returns:
            Dict with threads list
        """
        try:
            params = {"userId": self.user_id, "maxResults": max_results}

            if query:
                params["q"] = query
            if label_ids:
                params["labelIds"] = label_ids

            results = self.service.users().threads().list(**params).execute()

            threads_data = results.get("threads", [])

            # Fetch thread details
            threads = []
            for thread_ref in threads_data:
                thread = (
                    self.service.users()
                    .threads()
                    .get(userId=self.user_id, id=thread_ref["id"])
                    .execute()
                )

                messages = thread.get("messages", [])
                if not messages:
                    continue

                # Get first message for subject
                first_msg = messages[0]
                headers = {
                    h["name"]: h["value"]
                    for h in first_msg.get("payload", {}).get("headers", [])
                }

                # Extract participants
                participants = set()
                for msg in messages:
                    msg_headers = {
                        h["name"]: h["value"]
                        for h in msg.get("payload", {}).get("headers", [])
                    }
                    if msg_headers.get("From"):
                        participants.add(msg_headers["From"])

                # Get last message date
                last_msg = messages[-1]
                last_headers = {
                    h["name"]: h["value"]
                    for h in last_msg.get("payload", {}).get("headers", [])
                }

                threads.append(
                    {
                        "id": thread["id"],
                        "snippet": thread.get("snippet", ""),
                        "message_count": len(messages),
                        "participants": list(participants),
                        "subject": headers.get("Subject", ""),
                        "last_message_date": last_headers.get("Date", ""),
                    }
                )

            logger.info(f"Gmail threads: {len(threads)} threads")

            return {"threads": threads}

        except HttpError as e:
            logger.error(f"Gmail API error in list_threads: {e}")
            raise

    # ========================================
    # Message Reading
    # ========================================

    def get_message(self, message_id: str, format: str = "full") -> Dict[str, Any]:
        """Get full message details.

        Args:
            message_id: Message ID
            format: Response format (full, metadata, minimal)

        Returns:
            Complete message data
        """
        try:
            message = (
                self.service.users()
                .messages()
                .get(userId=self.user_id, id=message_id, format=format)
                .execute()
            )

            result = self._parse_message(message)

            logger.info(f"Retrieved message {message_id}")

            return result

        except HttpError as e:
            logger.error(f"Gmail API error in get_message: {e}")
            raise

    def get_thread(self, thread_id: str, format: str = "full") -> Dict[str, Any]:
        """Get all messages in a thread.

        Args:
            thread_id: Thread ID
            format: Message format

        Returns:
            Thread with all messages
        """
        try:
            thread = (
                self.service.users()
                .threads()
                .get(userId=self.user_id, id=thread_id, format=format)
                .execute()
            )

            messages = []
            thread_links = []
            for msg in thread.get("messages", []):
                headers = {
                    h["name"]: h["value"]
                    for h in msg.get("payload", {}).get("headers", [])
                }

                body = self._extract_body(msg.get("payload", {}))
                links = self._extract_links(
                    body_text=body.get("text", ""),
                    body_html=body.get("html", ""),
                    snippet=msg.get("snippet", ""),
                )
                upwork_links = self._prioritize_upwork_links(links)
                thread_links.extend(links)

                messages.append(
                    {
                        "id": msg["id"],
                        "subject": headers.get("Subject", ""),
                        "from": headers.get("From", ""),
                        "date": headers.get("Date", ""),
                        "body": body,
                        "links": links,
                        "upwork_links": upwork_links,
                        "primary_upwork_link": upwork_links[0]
                        if upwork_links
                        else None,
                    }
                )

            unique_thread_links = self._deduplicate_links(thread_links)
            thread_upwork_links = self._prioritize_upwork_links(unique_thread_links)

            logger.info(f"Retrieved thread {thread_id} with {len(messages)} messages")

            return {
                "id": thread_id,
                "messages": messages,
                "message_count": len(messages),
                "links": unique_thread_links,
                "upwork_links": thread_upwork_links,
                "primary_upwork_link": thread_upwork_links[0]
                if thread_upwork_links
                else None,
            }

        except HttpError as e:
            logger.error(f"Gmail API error in get_thread: {e}")
            raise

    def get_attachment(self, message_id: str, attachment_id: str) -> Dict[str, Any]:
        """Download email attachment.

        Args:
            message_id: Message ID
            attachment_id: Attachment ID

        Returns:
            Attachment data with filename and content
        """
        try:
            # Get attachment
            attachment = (
                self.service.users()
                .messages()
                .attachments()
                .get(userId=self.user_id, messageId=message_id, id=attachment_id)
                .execute()
            )

            # Get message to find filename
            message = (
                self.service.users()
                .messages()
                .get(userId=self.user_id, id=message_id, format="full")
                .execute()
            )

            # Find filename and mime type
            filename = "attachment"
            mime_type = "application/octet-stream"

            def find_attachment_info(parts):
                for part in parts:
                    if part.get("body", {}).get("attachmentId") == attachment_id:
                        return part.get("filename", "attachment"), part.get(
                            "mimeType", "application/octet-stream"
                        )
                    if "parts" in part:
                        result = find_attachment_info(part["parts"])
                        if result[0]:
                            return result
                return None, None

            if "parts" in message.get("payload", {}):
                found_name, found_type = find_attachment_info(
                    message["payload"]["parts"]
                )
                if found_name:
                    filename, mime_type = found_name, found_type

            logger.info(f"Retrieved attachment {filename} from message {message_id}")

            return {
                "filename": filename,
                "mime_type": mime_type,
                "size": attachment.get("size", 0),
                "data": attachment.get("data", ""),
            }

        except HttpError as e:
            logger.error(f"Gmail API error in get_attachment: {e}")
            raise

    # ========================================
    # Message Sending
    # ========================================

    def send_message(
        self,
        to: List[str],
        subject: str,
        body: str,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        reply_to: Optional[str] = None,
        is_html: bool = False,
        auto_format: bool = True,
        attachments: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """Send a new email with optional attachments.

        Args:
            to: Recipient addresses
            subject: Email subject
            body: Email body (markdown, plain text, or HTML)
            cc: CC recipients
            bcc: BCC recipients
            reply_to: Reply-to address
            is_html: Whether body is already HTML (skip formatting)
            auto_format: If True, auto-detect and convert markdown to HTML
            attachments: List of attachment dicts with keys:
                - path: Local file path to attach
                - OR content: Base64-encoded file content
                - filename: Override filename (required if using content)
                - content_type: MIME type override (optional)

        Returns:
            Sent message details

        Example with file attachment:
            gmail_tools.send_message(
                to=['client@example.com'],
                subject='Monthly PSI Report',
                body='<h1>Report attached</h1>',
                is_html=True,
                attachments=[
                    {'path': '/tmp/report.pdf', 'filename': 'PSI Report - Dec 2025.pdf'}
                ]
            )

        Example with base64 content:
            gmail_tools.send_message(
                to=['client@example.com'],
                subject='Report',
                body='See attached',
                attachments=[
                    {
                        'content': base64_encoded_string,
                        'filename': 'Report.pdf',
                        'content_type': 'application/pdf'
                    }
                ]
            )
        """
        try:
            # Auto-format markdown to HTML if detected
            if auto_format and not is_html and self._looks_like_markdown(body):
                logger.info("[GMAIL] Detected markdown content, converting to HTML")

                # Check for Vega-Lite charts and render them
                html_body, charts = self.formatter.markdown_to_html_with_charts(body)
                plain_body = self.formatter.to_plain_text(body)

                if charts:
                    logger.info(f"[GMAIL] Found {len(charts)} chart(s) to embed")
                    message = self._create_message_with_charts(
                        to=to,
                        subject=subject,
                        plain_body=plain_body,
                        html_body=html_body,
                        charts=charts,
                        cc=cc,
                        bcc=bcc,
                        reply_to=reply_to,
                    )
                else:
                    message = self._create_multipart_message(
                        to=to,
                        subject=subject,
                        plain_body=plain_body,
                        html_body=html_body,
                        cc=cc,
                        bcc=bcc,
                        reply_to=reply_to,
                    )
            else:
                # Original behavior for plain text or pre-formatted HTML
                message = self._create_message(
                    to=to,
                    subject=subject,
                    body=body,
                    cc=cc,
                    bcc=bcc,
                    reply_to=reply_to,
                    is_html=is_html,
                )

            # Add attachments if provided
            if attachments:
                message = self._add_attachments(message, attachments)
                logger.info(f"[GMAIL] Added {len(attachments)} attachment(s)")

            # Send message
            sent = (
                self.service.users()
                .messages()
                .send(userId=self.user_id, body=message)
                .execute()
            )

            logger.info(f"Sent message {sent['id']}")

            return {
                "id": sent["id"],
                "thread_id": sent["threadId"],
                "labels": sent.get("labelIds", []),
            }

        except HttpError as e:
            logger.error(f"Gmail API error in send_message: {e}")
            raise

    def create_draft(
        self,
        to: List[str],
        subject: str,
        body: str,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        reply_to: Optional[str] = None,
        is_html: bool = False,
        auto_format: bool = True,
        attachments: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """Create a Gmail draft message without sending.

        Args:
            to: List of recipient email addresses
            subject: Email subject line
            body: Email body (plain text or HTML)
            cc: Optional list of CC recipients
            bcc: Optional list of BCC recipients
            reply_to: Optional reply-to address
            is_html: If True, body is HTML; if False, plain text
            auto_format: If True, auto-detect and convert markdown to HTML
            attachments: Optional list of attachment dicts (same format as
                send_message: path, content, or drive_file_id modes)

        Returns:
            Dict with draft_id, message info
        """
        try:
            # Reuse MIME construction from send_message
            if auto_format and not is_html and self._looks_like_markdown(body):
                logger.info(
                    "[GMAIL] Detected markdown content, converting to HTML for draft"
                )
                html_body, charts = self.formatter.markdown_to_html_with_charts(body)
                plain_body = self.formatter.to_plain_text(body)

                if charts:
                    logger.info(
                        f"[GMAIL] Found {len(charts)} chart(s) to embed in draft"
                    )
                    message = self._create_message_with_charts(
                        to=to,
                        subject=subject,
                        plain_body=plain_body,
                        html_body=html_body,
                        charts=charts,
                        cc=cc,
                        bcc=bcc,
                        reply_to=reply_to,
                    )
                else:
                    message = self._create_multipart_message(
                        to=to,
                        subject=subject,
                        plain_body=plain_body,
                        html_body=html_body,
                        cc=cc,
                        bcc=bcc,
                        reply_to=reply_to,
                    )
            else:
                # Original behavior for plain text or pre-formatted HTML
                message = self._create_message(
                    to=to,
                    subject=subject,
                    body=body,
                    cc=cc,
                    bcc=bcc,
                    reply_to=reply_to,
                    is_html=is_html,
                )

            # Add attachments if provided (same path as send_message)
            if attachments:
                message = self._add_attachments(message, attachments)
                logger.info(f"[GMAIL] Added {len(attachments)} attachment(s) to draft")

            # Create draft (not send)
            draft = (
                self.service.users()
                .drafts()
                .create(userId=self.user_id, body={"message": message})
                .execute()
            )

            logger.info(f"Created draft {draft['id']}")

            return {
                "draft_id": draft["id"],
                "message_id": draft["message"]["id"],
                "thread_id": draft["message"].get("threadId"),
                "labels": draft["message"].get("labelIds", []),
            }

        except HttpError as e:
            logger.error(f"Gmail API error in create_draft: {e}")
            raise

    def reply_to_message(
        self,
        message_id: str,
        body: str,
        reply_all: bool = False,
        is_html: bool = False,
        auto_format: bool = True,
    ) -> Dict[str, Any]:
        """Reply to an existing message.

        Args:
            message_id: Message ID to reply to
            body: Reply body (markdown, plain text, or HTML)
            reply_all: Reply to all recipients
            is_html: Whether body is already HTML
            auto_format: If True, auto-detect and convert markdown to HTML

        Returns:
            Sent reply details
        """
        try:
            # Get original message
            original = (
                self.service.users()
                .messages()
                .get(
                    userId=self.user_id,
                    id=message_id,
                    format="metadata",
                    metadataHeaders=["From", "To", "Cc", "Subject", "Message-ID"],
                )
                .execute()
            )

            headers = {
                h["name"]: h["value"]
                for h in original.get("payload", {}).get("headers", [])
            }

            # Build recipients
            to_address = headers.get("From", "")
            cc_addresses = None
            if reply_all:
                cc_list = []
                if headers.get("To"):
                    cc_list.append(headers["To"])
                if headers.get("Cc"):
                    cc_list.append(headers["Cc"])
                if cc_list:
                    cc_addresses = ", ".join(cc_list)

            # Build subject
            subject = headers.get("Subject", "")
            if not subject.lower().startswith("re:"):
                subject = f"Re: {subject}"

            # Auto-format markdown to HTML if detected
            if auto_format and not is_html and self._looks_like_markdown(body):
                logger.info("[GMAIL] Detected markdown in reply, converting to HTML")
                html_body = self.formatter.markdown_to_html(body)
                plain_body = self.formatter.to_plain_text(body)

                # Create multipart message
                message = MIMEMultipart("alternative")
                message["to"] = to_address
                message["subject"] = subject
                if cc_addresses:
                    message["cc"] = cc_addresses

                if headers.get("Message-ID"):
                    message["In-Reply-To"] = headers["Message-ID"]
                    message["References"] = headers["Message-ID"]

                # Attach plain text version (fallback)
                part_plain = MIMEText(plain_body, "plain", "utf-8")
                message.attach(part_plain)

                # Attach HTML version (preferred)
                part_html = MIMEText(html_body, "html", "utf-8")
                message.attach(part_html)
            else:
                # Original behavior
                if is_html:
                    message = MIMEMultipart("alternative")
                    plain_body = self.formatter.to_plain_text(body)
                    message.attach(MIMEText(plain_body, "plain", "utf-8"))
                    message.attach(MIMEText(body, "html", "utf-8"))
                else:
                    message = MIMEText(body, "plain", "utf-8")

                message["to"] = to_address
                message["subject"] = subject
                if cc_addresses:
                    message["cc"] = cc_addresses

                if headers.get("Message-ID"):
                    message["In-Reply-To"] = headers["Message-ID"]
                    message["References"] = headers["Message-ID"]

            # Encode message
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

            # Send reply
            sent = (
                self.service.users()
                .messages()
                .send(
                    userId=self.user_id,
                    body={"raw": raw, "threadId": original["threadId"]},
                )
                .execute()
            )

            logger.info(f"Sent reply {sent['id']} to message {message_id}")

            return {
                "id": sent["id"],
                "thread_id": sent["threadId"],
                "labels": sent.get("labelIds", []),
            }

        except HttpError as e:
            logger.error(f"Gmail API error in reply_to_message: {e}")
            raise

    # ========================================
    # Labels & Organization
    # ========================================

    def list_labels(self) -> Dict[str, Any]:
        """List all labels in mailbox.

        Returns:
            List of labels with metadata
        """
        try:
            results = self.service.users().labels().list(userId=self.user_id).execute()

            labels = results.get("labels", [])

            logger.info(f"Found {len(labels)} labels")

            return {"labels": labels}

        except HttpError as e:
            logger.error(f"Gmail API error in list_labels: {e}")
            raise

    def modify_labels(
        self,
        message_ids: List[str],
        add_labels: Optional[List[str]] = None,
        remove_labels: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Add or remove labels from messages.

        Args:
            message_ids: Message IDs to modify
            add_labels: Labels to add
            remove_labels: Labels to remove

        Returns:
            Modified message details
        """
        try:
            body = {}
            if add_labels:
                body["addLabelIds"] = add_labels
            if remove_labels:
                body["removeLabelIds"] = remove_labels

            # Batch modify
            modified = []
            for msg_id in message_ids:
                result = (
                    self.service.users()
                    .messages()
                    .modify(userId=self.user_id, id=msg_id, body=body)
                    .execute()
                )
                modified.append(
                    {"id": result["id"], "labels": result.get("labelIds", [])}
                )

            logger.info(f"Modified labels for {len(modified)} messages")

            return {"modified_count": len(modified), "messages": modified}

        except HttpError as e:
            logger.error(f"Gmail API error in modify_labels: {e}")
            raise

    def mark_as_read(self, message_ids: List[str]) -> Dict[str, Any]:
        """Mark messages as read.

        Args:
            message_ids: Message IDs

        Returns:
            Modified message details
        """
        return self.modify_labels(message_ids=message_ids, remove_labels=["UNREAD"])

    def mark_as_unread(self, message_ids: List[str]) -> Dict[str, Any]:
        """Mark messages as unread.

        Args:
            message_ids: Message IDs

        Returns:
            Modified message details
        """
        return self.modify_labels(message_ids=message_ids, add_labels=["UNREAD"])

    # ========================================
    # Batch Operations
    # ========================================

    def batch_delete(
        self, message_ids: List[str], permanent: bool = False
    ) -> Dict[str, Any]:
        """Delete multiple messages.

        Args:
            message_ids: Message IDs to delete
            permanent: Permanently delete (vs trash)

        Returns:
            Deletion status
        """
        try:
            deleted_count = 0

            if permanent:
                # Permanently delete
                for msg_id in message_ids:
                    self.service.users().messages().delete(
                        userId=self.user_id, id=msg_id
                    ).execute()
                    deleted_count += 1
            else:
                # Move to trash
                for msg_id in message_ids:
                    self.service.users().messages().trash(
                        userId=self.user_id, id=msg_id
                    ).execute()
                    deleted_count += 1

            logger.info(f"Deleted {deleted_count} messages (permanent={permanent})")

            return {"deleted_count": deleted_count}

        except HttpError as e:
            logger.error(f"Gmail API error in batch_delete: {e}")
            raise

    def batch_archive(self, message_ids: List[str]) -> Dict[str, Any]:
        """Archive multiple messages (remove INBOX label).

        Args:
            message_ids: Message IDs to archive

        Returns:
            Archive status
        """
        try:
            result = self.modify_labels(
                message_ids=message_ids, remove_labels=["INBOX"]
            )

            logger.info(f"Archived {result['modified_count']} messages")

            return {"archived_count": result["modified_count"]}

        except HttpError as e:
            logger.error(f"Gmail API error in batch_archive: {e}")
            raise

    # ========================================
    # Helper Methods
    # ========================================

    def _get_message_metadata(self, message_id: str) -> Dict[str, Any]:
        """Get message metadata only."""
        try:
            msg = (
                self.service.users()
                .messages()
                .get(
                    userId=self.user_id,
                    id=message_id,
                    format="metadata",
                    metadataHeaders=["From", "To", "Subject", "Date"],
                )
                .execute()
            )

            headers = {
                h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])
            }

            snippet = msg.get("snippet", "")
            links = self._extract_links(snippet=snippet)
            if not links and self._looks_like_upwork_job_message(headers, snippet):
                links = self._extract_links_from_full_message(message_id)
            upwork_links = self._prioritize_upwork_links(links)

            return {
                "id": msg["id"],
                "thread_id": msg["threadId"],
                "subject": headers.get("Subject", ""),
                "from": headers.get("From", ""),
                "to": headers.get("To", "").split(",") if headers.get("To") else [],
                "date": headers.get("Date", ""),
                "internal_date": msg.get("internalDate"),
                "snippet": snippet,
                "labels": msg.get("labelIds", []),
                "links": links,
                "upwork_links": upwork_links,
                "primary_upwork_link": upwork_links[0] if upwork_links else None,
            }
        except HttpError as e:
            logger.error(f"Error getting message metadata: {e}")
            return {}

    def _looks_like_upwork_job_message(
        self, headers: Dict[str, str], snippet: str
    ) -> bool:
        """Detect likely Upwork job alert emails that need link enrichment."""
        haystack = " ".join(
            [
                headers.get("From", ""),
                headers.get("Subject", ""),
                snippet or "",
            ]
        ).lower()

        return "upwork" in haystack and any(
            token in haystack
            for token in (
                "job",
                "apply",
                "proposal",
                "invitation",
                "match",
            )
        )

    def _extract_links_from_full_message(self, message_id: str) -> List[str]:
        """Best-effort full-message link extraction for metadata responses."""
        try:
            message = (
                self.service.users()
                .messages()
                .get(userId=self.user_id, id=message_id, format="full")
                .execute()
            )

            body = self._extract_body(message.get("payload", {}))
            return self._extract_links(
                body_text=body.get("text", ""),
                body_html=body.get("html", ""),
                snippet=message.get("snippet", ""),
            )
        except HttpError as e:
            logger.warning(
                "Could not enrich metadata links from full message %s: %s",
                message_id,
                e,
            )
            return []

    def _parse_message(self, message: Dict) -> Dict[str, Any]:
        """Parse full message data."""
        headers = {
            h["name"]: h["value"] for h in message.get("payload", {}).get("headers", [])
        }

        # Extract body
        body = self._extract_body(message.get("payload", {}))
        links = self._extract_links(
            body_text=body.get("text", ""),
            body_html=body.get("html", ""),
            snippet=message.get("snippet", ""),
        )
        upwork_links = self._prioritize_upwork_links(links)

        # Extract attachments
        attachments = self._extract_attachments(message.get("payload", {}))

        return {
            "id": message["id"],
            "thread_id": message["threadId"],
            "subject": headers.get("Subject", ""),
            "from": self._parse_email_address(headers.get("From", "")),
            "to": [
                self._parse_email_address(a.strip())
                for a in headers.get("To", "").split(",")
            ]
            if headers.get("To")
            else [],
            "cc": [
                self._parse_email_address(a.strip())
                for a in headers.get("Cc", "").split(",")
            ]
            if headers.get("Cc")
            else [],
            "bcc": [
                self._parse_email_address(a.strip())
                for a in headers.get("Bcc", "").split(",")
            ]
            if headers.get("Bcc")
            else [],
            "date": headers.get("Date", ""),
            "body": body,
            "links": links,
            "upwork_links": upwork_links,
            "primary_upwork_link": upwork_links[0] if upwork_links else None,
            "attachments": attachments,
            "labels": message.get("labelIds", []),
            "is_read": "UNREAD" not in message.get("labelIds", []),
        }

    def _extract_body(self, payload: Dict) -> Dict[str, str]:
        """Extract email body (text and HTML)."""
        text_parts = []
        html_parts = []

        for part in self._iter_parts(payload):
            mime_type = (part.get("mimeType") or "").lower()
            data = part.get("body", {}).get("data", "")
            if not data:
                continue

            decoded = self._decode_body(data)
            if not decoded:
                continue

            if mime_type == "text/plain":
                text_parts.append(decoded)
            elif mime_type == "text/html":
                html_parts.append(decoded)

        if not text_parts and not html_parts:
            data = payload.get("body", {}).get("data", "")
            decoded = self._decode_body(data)
            if decoded:
                if (payload.get("mimeType") or "").lower() == "text/html":
                    html_parts.append(decoded)
                else:
                    text_parts.append(decoded)

        return {
            "text": "\n\n".join(text_parts).strip(),
            "html": "\n\n".join(html_parts).strip(),
        }

    def _iter_parts(self, part: Dict):
        """Yield a message part and all nested child parts."""
        if not isinstance(part, dict):
            return

        yield part
        for child in part.get("parts", []) or []:
            yield from self._iter_parts(child)

    def _decode_body(self, data: str) -> str:
        """Decode base64url encoded body."""
        if not data:
            return ""
        try:
            padding = "=" * (-len(data) % 4)
            return base64.urlsafe_b64decode(data + padding).decode(
                "utf-8", errors="ignore"
            )
        except Exception as e:
            logger.warning(f"Failed to decode body: {e}")
            return ""

    def _extract_links(
        self, body_text: str = "", body_html: str = "", snippet: str = ""
    ) -> List[str]:
        """Extract and normalize links from text/html/snippet content."""
        candidates = []

        for source in [body_text, snippet]:
            if source:
                candidates.extend(
                    re.findall(r'https?://[^\s<>()"\']+', source, flags=re.IGNORECASE)
                )

        if body_html:
            candidates.extend(
                re.findall(
                    r'href=["\'](https?://[^"\']+)["\']',
                    body_html,
                    flags=re.IGNORECASE,
                )
            )

        normalized = [self._normalize_link(link) for link in candidates]
        normalized = [link for link in normalized if link]
        return self._deduplicate_links(normalized)

    def _normalize_link(self, link: str) -> str:
        """Normalize extracted URLs for stable downstream matching."""
        if not link:
            return ""

        cleaned = html.unescape(link).strip()
        cleaned = re.sub(r"[\s\u00a0]+", "", cleaned)
        return cleaned.rstrip(".,);!?:]\\'\"")

    def _deduplicate_links(self, links: List[str]) -> List[str]:
        """Deduplicate links while preserving first-seen order."""
        seen = set()
        deduped = []
        for link in links:
            key = link.lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(link)
        return deduped

    def _prioritize_upwork_links(self, links: List[str]) -> List[str]:
        """Return Upwork links sorted by likely job-action usefulness."""
        upwork_links = [link for link in links if "upwork.com" in link.lower()]

        def score(link: str) -> int:
            lower = link.lower()
            value = 0
            if any(
                token in lower
                for token in (
                    "/jobs/",
                    "/job/",
                    "jobpost",
                    "/ab/proposals/",
                    "proposal",
                )
            ):
                value += 3
            if any(
                token in lower for token in ("apply", "submit", "interview", "offers")
            ):
                value += 2
            if "www.upwork.com" in lower:
                value += 1
            return value

        return sorted(upwork_links, key=score, reverse=True)

    def _parse_email_address(self, address: str) -> Dict[str, str]:
        """Parse email address into name and email."""
        if not address:
            return {"name": "", "email": ""}

        # Simple parser - handles "Name <email>" format
        if "<" in address and ">" in address:
            name = address.split("<")[0].strip().strip('"')
            email = address.split("<")[1].split(">")[0]
            return {"name": name, "email": email}
        return {"name": "", "email": address.strip()}

    def _create_message(
        self,
        to: List[str],
        subject: str,
        body: str,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        reply_to: Optional[str] = None,
        is_html: bool = False,
    ) -> Dict[str, str]:
        """Create email message in Gmail format."""
        if is_html:
            message = MIMEMultipart("alternative")
            plain_body = self.formatter.to_plain_text(body)
            message.attach(MIMEText(plain_body, "plain", "utf-8"))
            message.attach(MIMEText(body, "html", "utf-8"))
        else:
            message = MIMEText(body, "plain", "utf-8")

        message["to"] = ", ".join(to)
        message["subject"] = subject

        if cc:
            message["cc"] = ", ".join(cc)
        if bcc:
            message["bcc"] = ", ".join(bcc)
        if reply_to:
            message["reply-to"] = reply_to

        # Encode message
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

        return {"raw": raw}

    def _extract_attachments(self, payload: Dict) -> List[Dict[str, Any]]:
        """Extract attachment metadata."""
        attachments = []

        if "parts" in payload:
            for part in payload["parts"]:
                if part.get("filename"):
                    attachments.append(
                        {
                            "filename": part["filename"],
                            "mime_type": part.get("mimeType", ""),
                            "size": part.get("body", {}).get("size", 0),
                            "attachment_id": part.get("body", {}).get(
                                "attachmentId", ""
                            ),
                        }
                    )

        return attachments

    def _looks_like_markdown(self, text: str) -> bool:
        """Detect if text contains markdown formatting.

        Args:
            text: Text to check

        Returns:
            True if text appears to contain markdown
        """
        if not text:
            return False

        markdown_patterns = [
            r"\*\*.+?\*\*",  # Bold: **text**
            r"^#{1,3}\s",  # Headers: ## Header
            r"^\|.+\|$",  # Tables: | col | col |
            r"^\s*[-*]\s.+$",  # Lists: - item or * item
            r"^\d+\.\s.+$",  # Numbered lists: 1. item
            r"```",  # Code blocks
        ]
        for pattern in markdown_patterns:
            if re.search(pattern, text, re.MULTILINE):
                return True
        return False

    def _create_message_with_charts(
        self,
        to: List[str],
        subject: str,
        plain_body: str,
        html_body: str,
        charts: List[Dict[str, Any]],
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        reply_to: Optional[str] = None,
    ) -> Dict[str, str]:
        """Create email with inline chart images.

        Uses multipart/related structure:
        - multipart/related
          - multipart/alternative
            - text/plain
            - text/html
          - image/png (chart 1)
          - image/png (chart 2)
          - ...

        Args:
            to: Recipient addresses
            subject: Email subject
            plain_body: Plain text version
            html_body: HTML version with cid: references
            charts: List of chart dicts with png_base64, title, cid
            cc: CC recipients
            bcc: BCC recipients
            reply_to: Reply-to address

        Returns:
            Gmail message body with raw content
        """
        # Create the root multipart/related container
        msg_related = MIMEMultipart("related")
        msg_related["to"] = ", ".join(to)
        msg_related["subject"] = subject

        if cc:
            msg_related["cc"] = ", ".join(cc)
        if bcc:
            msg_related["bcc"] = ", ".join(bcc)
        if reply_to:
            msg_related["reply-to"] = reply_to

        # Create the multipart/alternative for text and HTML
        msg_alternative = MIMEMultipart("alternative")

        # Attach plain text
        msg_alternative.attach(MIMEText(plain_body, "plain", "utf-8"))

        # Attach HTML
        msg_alternative.attach(MIMEText(html_body, "html", "utf-8"))

        # Add alternative part to related
        msg_related.attach(msg_alternative)

        # Attach each chart image
        for chart in charts:
            img_data = base64.b64decode(chart["png_base64"])
            img = MIMEImage(img_data, _subtype="png")
            img.add_header("Content-ID", f"<{chart['cid']}>")
            img.add_header(
                "Content-Disposition", "inline", filename=f"{chart['title']}.png"
            )
            msg_related.attach(img)

        # Encode
        raw = base64.urlsafe_b64encode(msg_related.as_bytes()).decode("utf-8")
        return {"raw": raw}

    def _create_multipart_message(
        self,
        to: List[str],
        subject: str,
        plain_body: str,
        html_body: str,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        reply_to: Optional[str] = None,
    ) -> Dict[str, str]:
        """Create a multipart email with both HTML and plain text versions.

        Args:
            to: Recipient addresses
            subject: Email subject
            plain_body: Plain text version
            html_body: HTML version
            cc: CC recipients
            bcc: BCC recipients
            reply_to: Reply-to address

        Returns:
            Gmail message body with raw content
        """
        message = MIMEMultipart("alternative")
        message["to"] = ", ".join(to)
        message["subject"] = subject

        if cc:
            message["cc"] = ", ".join(cc)
        if bcc:
            message["bcc"] = ", ".join(bcc)
        if reply_to:
            message["reply-to"] = reply_to

        # Attach plain text version (fallback for basic email clients)
        part_plain = MIMEText(plain_body, "plain", "utf-8")
        message.attach(part_plain)

        # Attach HTML version (preferred)
        part_html = MIMEText(html_body, "html", "utf-8")
        message.attach(part_html)

        # Encode the message
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

        return {"raw": raw}

    def _resolve_drive_attachment(self, attachment: Dict[str, str]) -> Dict[str, str]:
        """Resolve a Drive file ID into a base64 attachment dict.

        For Google Workspace files (Docs, Sheets, Slides), exports in the
        requested format (default: PDF/XLSX). For regular files, downloads
        the bytes directly.

        Args:
            attachment: Dict with keys:
                - drive_file_id: Google Drive file ID
                - export_format: Optional export format (pdf, docx, xlsx, etc.)
                - filename: Optional override filename

        Returns:
            Dict with content (base64), filename, content_type — compatible
            with the existing _add_attachments content-mode format.
        """
        import io

        drive_service = build("drive", "v3", credentials=self.credentials)
        file_id = attachment["drive_file_id"]

        # Get file metadata
        meta = drive_service.files().get(
            fileId=file_id, fields="name,mimeType"
        ).execute()
        source_mime = meta.get("mimeType", "")
        source_name = meta.get("name", "file")

        export_formats = self.DRIVE_EXPORT_FORMATS.get(source_mime)

        if export_formats:
            # Google Workspace file — needs export
            fmt = attachment.get("export_format") or export_formats["default"]
            if fmt not in export_formats:
                available = [k for k in export_formats if k != "default"]
                raise ValueError(
                    f"Unsupported export_format '{fmt}' for {source_mime}. "
                    f"Available: {available}"
                )
            export_mime = export_formats[fmt]

            # Export the file
            request = drive_service.files().export_media(
                fileId=file_id, mimeType=export_mime
            )
            buffer = io.BytesIO()
            downloader = MediaIoBaseDownload(buffer, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            file_data = buffer.getvalue()

            # Build filename
            filename = attachment.get("filename") or f"{source_name}.{fmt}"
            content_type = export_mime
        else:
            # Regular file — direct download
            request = drive_service.files().get_media(fileId=file_id)
            buffer = io.BytesIO()
            downloader = MediaIoBaseDownload(buffer, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            file_data = buffer.getvalue()

            filename = attachment.get("filename") or source_name
            content_type = source_mime or "application/octet-stream"

        # Honor explicit content_type override from caller
        content_type = attachment.get("content_type") or content_type

        return {
            "content": base64.b64encode(file_data).decode("utf-8"),
            "filename": filename,
            "content_type": content_type,
        }

    def _add_attachments(
        self, message: Dict[str, str], attachments: List[Dict[str, str]]
    ) -> Dict[str, str]:
        """Add file attachments to an existing message.

        Takes a Gmail message dict (with 'raw' key) and wraps it in a
        multipart/mixed container with attachments.

        Args:
            message: Gmail message dict with 'raw' encoded content
            attachments: List of attachment dicts with keys:
                - path: Local file path (reads from disk)
                - OR content: Base64-encoded file content
                - filename: Override filename (required if using content)
                - content_type: MIME type override (optional)

        Returns:
            New Gmail message dict with attachments included
        """
        # Decode the existing message
        original_raw = message["raw"]
        original_bytes = base64.urlsafe_b64decode(original_raw)

        # Parse the original message
        import email

        original_msg = email.message_from_bytes(original_bytes)

        # Create new multipart/mixed container
        mixed_msg = MIMEMultipart("mixed")

        # Copy headers from original
        for header in [
            "to",
            "cc",
            "bcc",
            "subject",
            "reply-to",
            "In-Reply-To",
            "References",
        ]:
            if original_msg[header]:
                mixed_msg[header] = original_msg[header]

        # Attach the original message body as the first part
        # If it's already multipart, attach it directly
        # If it's simple, wrap it
        if original_msg.is_multipart():
            # For multipart messages, we need to create a new container
            # that preserves the structure
            for part in original_msg.walk():
                if part.get_content_maintype() == "multipart":
                    continue  # Skip multipart containers themselves
                mixed_msg.attach(part)
        else:
            # Simple message - just attach the body
            content_type = original_msg.get_content_type()
            charset = original_msg.get_content_charset() or "utf-8"
            payload = original_msg.get_payload(decode=True)
            if payload:
                if isinstance(payload, bytes):
                    payload_text = payload.decode(charset, errors="ignore")
                else:
                    payload_text = str(payload)

                if content_type == "text/html":
                    body_part = MIMEText(payload_text, "html", charset)
                else:
                    body_part = MIMEText(payload_text, "plain", charset)
                mixed_msg.attach(body_part)

        # Add each attachment
        for attachment in attachments:
            # Resolve Drive file IDs to base64 content first
            if "drive_file_id" in attachment:
                attachment = self._resolve_drive_attachment(attachment)

            # Get file data - either from path or from base64 content
            if "content" in attachment:
                # Base64 content provided directly
                file_data = base64.b64decode(attachment["content"])
                filename = attachment["filename"]  # Required for content
            else:
                # Read from file path
                file_path = attachment["path"]
                with open(file_path, "rb") as f:
                    file_data = f.read()
                filename = attachment.get("filename", os.path.basename(file_path))

            # Determine content type
            content_type = attachment.get("content_type")
            if not content_type:
                content_type, _ = mimetypes.guess_type(filename)
                if content_type is None:
                    content_type = "application/octet-stream"

            main_type, sub_type = content_type.split("/", 1)

            # Create attachment MIME part
            if main_type == "application":
                attachment_part = MIMEApplication(file_data, _subtype=sub_type)
            else:
                attachment_part = MIMEBase(main_type, sub_type)
                attachment_part.set_payload(file_data)
                encoders.encode_base64(attachment_part)

            # Add Content-Disposition header
            attachment_part.add_header(
                "Content-Disposition", "attachment", filename=filename
            )
            mixed_msg.attach(attachment_part)

        # Encode the new message
        raw = base64.urlsafe_b64encode(mixed_msg.as_bytes()).decode("utf-8")

        return {"raw": raw}
