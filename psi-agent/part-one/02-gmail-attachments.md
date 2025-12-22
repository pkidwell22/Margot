# Ticket 02: Gmail Attachments Support

## Summary

Extend `GmailTools.send_message()` to support file attachments, enabling Scout to send PDF reports as email attachments.

## Problem

Current `send_message()` creates a simple `MIMEText` message. Scout needs to:
- Export Google Doc report as PDF
- Attach the PDF to the summary email
- Send multipart email with both HTML body and attachment

## Solution

Modify `send_message()` to accept an optional `attachments` parameter and build a multipart MIME message when attachments are provided.

## Implementation

### File: `app/mcp/tools/gmail_tools.py`

```python
import os
import mimetypes
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email.mime.application import MIMEApplication
from email import encoders
from typing import List, Dict, Optional
import base64

class GmailTools:
    # ... existing methods ...
    
    def send_message(
        self,
        to: str,
        subject: str,
        body: str,
        cc: Optional[str] = None,
        bcc: Optional[str] = None,
        is_html: bool = False,
        attachments: Optional[List[Dict[str, str]]] = None
    ) -> Dict:
        """
        Send an email message with optional attachments.
        
        Args:
            to: Recipient email address
            subject: Email subject line
            body: Email body (plain text or HTML)
            cc: CC recipients (comma-separated)
            bcc: BCC recipients (comma-separated)
            is_html: Whether body is HTML content
            attachments: List of attachment dicts with keys:
                - path: Local file path to attach
                - filename: (optional) Override filename in email
                - content_type: (optional) MIME type override
                
        Returns:
            Dict with message id and thread id
            
        Example:
            gmail_tools.send_message(
                to="client@example.com",
                subject="Monthly PSI Report",
                body="<html>...</html>",
                is_html=True,
                attachments=[
                    {"path": "/tmp/report.pdf", "filename": "PSI Report - Dec 2025.pdf"}
                ]
            )
        """
        service = build('gmail', 'v1', credentials=self.credentials)
        
        if attachments:
            # Multipart message with attachments
            message = MIMEMultipart('mixed')
            message['to'] = to
            message['subject'] = subject
            if cc:
                message['cc'] = cc
            if bcc:
                message['bcc'] = bcc
            
            # Add body as first part
            body_type = 'html' if is_html else 'plain'
            body_part = MIMEText(body, body_type, 'utf-8')
            message.attach(body_part)
            
            # Add attachments
            for attachment in attachments:
                file_path = attachment['path']
                filename = attachment.get('filename', os.path.basename(file_path))
                content_type = attachment.get('content_type')
                
                if not content_type:
                    content_type, _ = mimetypes.guess_type(file_path)
                    if content_type is None:
                        content_type = 'application/octet-stream'
                
                main_type, sub_type = content_type.split('/', 1)
                
                with open(file_path, 'rb') as f:
                    file_data = f.read()
                
                if main_type == 'application':
                    attachment_part = MIMEApplication(file_data, _subtype=sub_type)
                else:
                    attachment_part = MIMEBase(main_type, sub_type)
                    attachment_part.set_payload(file_data)
                    encoders.encode_base64(attachment_part)
                
                attachment_part.add_header(
                    'Content-Disposition',
                    'attachment',
                    filename=filename
                )
                message.attach(attachment_part)
        else:
            # Simple message without attachments (existing behavior)
            body_type = 'html' if is_html else 'plain'
            message = MIMEText(body, body_type, 'utf-8')
            message['to'] = to
            message['subject'] = subject
            if cc:
                message['cc'] = cc
            if bcc:
                message['bcc'] = bcc
        
        # Encode and send
        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode('utf-8')
        
        result = service.users().messages().send(
            userId='me',
            body={'raw': raw_message}
        ).execute()
        
        return {
            'id': result.get('id'),
            'threadId': result.get('threadId'),
            'labelIds': result.get('labelIds', [])
        }
```

### File: `app/mcp/google_cloud_mcp_server.py`

Update tool definition to include attachments parameter:

```python
# In TOOL_DEFINITIONS, update gmail_send_message
{
    "name": "gmail_send_message",
    "description": "Send an email message with optional attachments. Supports HTML body and file attachments.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "to": {
                "type": "string",
                "description": "Recipient email address"
            },
            "subject": {
                "type": "string",
                "description": "Email subject line"
            },
            "body": {
                "type": "string",
                "description": "Email body (plain text or HTML)"
            },
            "cc": {
                "type": "string",
                "description": "CC recipients (comma-separated)"
            },
            "bcc": {
                "type": "string",
                "description": "BCC recipients (comma-separated)"
            },
            "is_html": {
                "type": "boolean",
                "description": "Whether body is HTML content",
                "default": False
            },
            "attachments": {
                "type": "array",
                "description": "List of file attachments",
                "items": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Local file path to attach"
                        },
                        "filename": {
                            "type": "string",
                            "description": "Override filename in email (optional)"
                        },
                        "content_type": {
                            "type": "string",
                            "description": "MIME type override (optional)"
                        }
                    },
                    "required": ["path"]
                }
            }
        },
        "required": ["to", "subject", "body"]
    }
}

# Update wrapper function
"gmail_send_message": lambda args: get_gmail_tools().send_message(
    to=args["to"],
    subject=args["subject"],
    body=args["body"],
    cc=args.get("cc"),
    bcc=args.get("bcc"),
    is_html=args.get("is_html", False),
    attachments=args.get("attachments")
)
```

## Alternative: Base64 Content Instead of File Path

For cases where the file content is already in memory (e.g., from `export_google_doc`), support base64 content directly:

```python
attachments: Optional[List[Dict[str, str]]] = None
    # Each attachment can have:
    # - path: Local file path (reads from disk)
    # - OR content: Base64-encoded file content (uses directly)
    # - filename: Required if using content, optional for path
    # - content_type: MIME type (auto-detected for path)

# In the attachment loop:
for attachment in attachments:
    if 'content' in attachment:
        # Base64 content provided directly
        file_data = base64.b64decode(attachment['content'])
        filename = attachment['filename']  # Required for content
    else:
        # Read from file path
        with open(attachment['path'], 'rb') as f:
            file_data = f.read()
        filename = attachment.get('filename', os.path.basename(attachment['path']))
```

## Testing

### Unit Tests: `tests/test_gmail_tools.py`

```python
import pytest
from unittest.mock import Mock, patch, mock_open
from app.mcp.tools.gmail_tools import GmailTools
import base64

class TestSendMessageWithAttachments:
    
    @patch('app.mcp.tools.gmail_tools.build')
    def test_send_with_pdf_attachment(self, mock_build):
        """Test sending email with PDF attachment."""
        mock_service = Mock()
        mock_build.return_value = mock_service
        mock_service.users().messages().send().execute.return_value = {
            'id': 'msg123',
            'threadId': 'thread456'
        }
        
        # Mock file reading
        pdf_content = b'%PDF-1.4 fake pdf content'
        with patch('builtins.open', mock_open(read_data=pdf_content)):
            tools = GmailTools(credentials=Mock())
            result = tools.send_message(
                to='test@example.com',
                subject='Test Report',
                body='<h1>Report attached</h1>',
                is_html=True,
                attachments=[{
                    'path': '/tmp/report.pdf',
                    'filename': 'Monthly Report.pdf'
                }]
            )
        
        assert result['id'] == 'msg123'
        
        # Verify the message was constructed with attachment
        call_args = mock_service.users().messages().send.call_args
        raw_message = call_args[1]['body']['raw']
        decoded = base64.urlsafe_b64decode(raw_message).decode('utf-8', errors='ignore')
        
        assert 'Content-Type: multipart/mixed' in decoded
        assert 'Monthly Report.pdf' in decoded
    
    @patch('app.mcp.tools.gmail_tools.build')
    def test_send_with_base64_content(self, mock_build):
        """Test sending email with base64-encoded attachment content."""
        mock_service = Mock()
        mock_build.return_value = mock_service
        mock_service.users().messages().send().execute.return_value = {
            'id': 'msg123',
            'threadId': 'thread456'
        }
        
        pdf_content = b'%PDF-1.4 fake pdf content'
        b64_content = base64.b64encode(pdf_content).decode('utf-8')
        
        tools = GmailTools(credentials=Mock())
        result = tools.send_message(
            to='test@example.com',
            subject='Test Report',
            body='Report attached',
            attachments=[{
                'content': b64_content,
                'filename': 'Report.pdf',
                'content_type': 'application/pdf'
            }]
        )
        
        assert result['id'] == 'msg123'
    
    @patch('app.mcp.tools.gmail_tools.build')
    def test_send_multiple_attachments(self, mock_build):
        """Test sending email with multiple attachments."""
        mock_service = Mock()
        mock_build.return_value = mock_service
        mock_service.users().messages().send().execute.return_value = {
            'id': 'msg123',
            'threadId': 'thread456'
        }
        
        with patch('builtins.open', mock_open(read_data=b'file content')):
            tools = GmailTools(credentials=Mock())
            result = tools.send_message(
                to='test@example.com',
                subject='Multiple Files',
                body='See attached',
                attachments=[
                    {'path': '/tmp/file1.pdf'},
                    {'path': '/tmp/file2.xlsx'},
                    {'path': '/tmp/file3.png'}
                ]
            )
        
        assert result['id'] == 'msg123'
    
    @patch('app.mcp.tools.gmail_tools.build')
    def test_send_without_attachments_unchanged(self, mock_build):
        """Test that sending without attachments works as before."""
        mock_service = Mock()
        mock_build.return_value = mock_service
        mock_service.users().messages().send().execute.return_value = {
            'id': 'msg123',
            'threadId': 'thread456'
        }
        
        tools = GmailTools(credentials=Mock())
        result = tools.send_message(
            to='test@example.com',
            subject='Simple Email',
            body='Hello world'
        )
        
        assert result['id'] == 'msg123'
        
        # Verify it's a simple message, not multipart
        call_args = mock_service.users().messages().send.call_args
        raw_message = call_args[1]['body']['raw']
        decoded = base64.urlsafe_b64decode(raw_message).decode('utf-8')
        
        assert 'multipart/mixed' not in decoded
```

### Integration Test

```python
@pytest.mark.integration
def test_send_email_with_pdf_attachment():
    """Integration test: Send real email with PDF attachment."""
    import tempfile
    
    # Create a test PDF
    with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
        f.write(b'%PDF-1.4 test content')
        temp_path = f.name
    
    try:
        tools = get_gmail_tools()
        result = tools.send_message(
            to='[REDACTED_EMAIL]',
            subject='[TEST] Gmail Attachment Test',
            body='<h1>Test Email</h1><p>This email has a PDF attachment.</p>',
            is_html=True,
            attachments=[{
                'path': temp_path,
                'filename': 'Test Document.pdf'
            }]
        )
        
        assert result['id'] is not None
        print(f"Sent test email with ID: {result['id']}")
    finally:
        os.unlink(temp_path)
```

## Acceptance Criteria

- [ ] `send_message()` accepts optional `attachments` parameter
- [ ] Attachments can be specified by file path
- [ ] Attachments can be specified by base64 content
- [ ] Multiple attachments supported in single email
- [ ] MIME type auto-detected from file extension
- [ ] Custom filename can override actual filename
- [ ] Existing behavior unchanged when no attachments provided
- [ ] Unit tests pass with >80% coverage
- [ ] Integration test: Send email with PDF attachment to real inbox

## Notes

- Gmail API attachment size limit: 25 MB per email
- For larger files, use Drive and share link instead
- OAuth scope `gmail.send` already includes attachment permissions
- No new scopes needed

## Dependencies

None — this is a foundational enhancement.

## Estimated Effort

2 hours
