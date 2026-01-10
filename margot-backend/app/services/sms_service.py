"""
SMS Service for Twilio Integration

Handles sending and receiving SMS messages via Twilio.
"""

import logging
import re
from typing import Optional
from twilio.rest import Client
from twilio.request_validator import RequestValidator
from app.config import settings

logger = logging.getLogger(__name__)


class SMSService:
    """Service for sending and receiving SMS via Twilio."""

    # SMS character limit (standard SMS is 160, but Twilio concatenates)
    MAX_SMS_LENGTH = 1600  # ~10 concatenated messages max

    def __init__(self):
        """Initialize Twilio client."""
        self.account_sid = settings.twilio_account_sid
        self.auth_token = settings.twilio_auth_token
        self.phone_number = settings.twilio_phone_number
        self.webhook_secret = settings.twilio_webhook_secret
        self.allowed_numbers = settings.allowed_sms_numbers_list

        if self.account_sid and self.auth_token:
            self.client = Client(self.account_sid, self.auth_token)
            self.validator = RequestValidator(self.auth_token)
            logger.info(f"[SMS] Twilio client initialized with number {self.phone_number}")
        else:
            self.client = None
            self.validator = None
            logger.warning("[SMS] Twilio credentials not configured")

    def is_configured(self) -> bool:
        """Check if SMS service is properly configured."""
        return self.client is not None

    def is_authorized(self, phone_number: str) -> bool:
        """Check if a phone number is authorized to use Margot via SMS."""
        if not self.allowed_numbers:
            logger.warning("[SMS] No allowed numbers configured - rejecting all")
            return False

        # Normalize phone number (remove spaces, ensure + prefix)
        normalized = self._normalize_phone_number(phone_number)
        authorized = normalized in self.allowed_numbers

        if not authorized:
            logger.warning(f"[SMS] Unauthorized number attempted access: {phone_number}")

        return authorized

    def _normalize_phone_number(self, phone: str) -> str:
        """Normalize phone number to E.164 format."""
        # Remove all non-digit characters except +
        cleaned = ''.join(c for c in phone if c.isdigit() or c == '+')

        # Ensure + prefix
        if not cleaned.startswith('+'):
            # Assume US number if no country code
            if len(cleaned) == 10:
                cleaned = '+1' + cleaned
            elif len(cleaned) == 11 and cleaned.startswith('1'):
                cleaned = '+' + cleaned

        return cleaned

    def validate_webhook(self, url: str, params: dict, signature: str) -> bool:
        """Validate that a webhook request is genuinely from Twilio."""
        if not self.validator:
            return False

        return self.validator.validate(url, params, signature)

    def send_message(self, to: str, body: str) -> dict:
        """
        Send an SMS message.

        Args:
            to: Recipient phone number (E.164 format)
            body: Message content

        Returns:
            Message details including SID
        """
        if not self.client:
            raise RuntimeError("Twilio client not configured")

        # Truncate if too long
        truncate_suffix = "\n\n[Message truncated]"
        if len(body) > self.MAX_SMS_LENGTH:
            body = body[:self.MAX_SMS_LENGTH - len(truncate_suffix)] + truncate_suffix
            logger.warning(f"[SMS] Message truncated to {self.MAX_SMS_LENGTH} chars")

        try:
            message = self.client.messages.create(
                body=body,
                from_=self.phone_number,
                to=to
            )

            logger.info(f"[SMS] Sent message {message.sid} to {to} ({len(body)} chars)")

            return {
                "success": True,
                "message_sid": message.sid,
                "to": to,
                "body_length": len(body),
                "status": message.status
            }

        except Exception as e:
            logger.error(f"[SMS] Failed to send message: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def format_for_sms(self, content: str) -> str:
        """
        Format LLM response for SMS delivery.

        Converts markdown and long-form content to SMS-friendly format.
        """
        text = content

        # Remove markdown headers, keep text
        text = re.sub(r'^#{1,3}\s*', '', text, flags=re.MULTILINE)

        # Convert bold to plain
        text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
        text = re.sub(r'\*(.+?)\*', r'\1', text)

        # Convert bullet lists to simple format
        text = re.sub(r'^\s*[-*]\s+', '• ', text, flags=re.MULTILINE)

        # Convert numbered lists
        text = re.sub(r'^\s*\d+\.\s+', '', text, flags=re.MULTILINE)

        # Simplify tables to key-value pairs
        # Match table rows like "| Metric | Value |"
        table_pattern = r'\|([^|]+)\|([^|]+)\|'
        matches = re.findall(table_pattern, text)
        if matches:
            # Extract non-header rows
            table_text = []
            for match in matches:
                col1, col2 = match[0].strip(), match[1].strip()
                # Skip separator rows and headers
                if col1 and not col1.startswith('-') and col1.lower() not in ['metric', 'month', 'date', 'day']:
                    if col2 and not col2.startswith('-'):
                        table_text.append(f"{col1}: {col2}")

            if table_text:
                # Replace table with simplified version
                text = re.sub(r'\|[^\n]+\|(\n\|[^\n]+\|)*', '\n'.join(table_text), text)

        # Remove any remaining pipe characters from malformed tables
        text = re.sub(r'\|', '', text)

        # Remove horizontal rules
        text = re.sub(r'^-{3,}', '', text, flags=re.MULTILINE)

        # Collapse multiple newlines
        text = re.sub(r'\n{3,}', '\n\n', text)

        # Trim whitespace
        text = text.strip()

        return text


# Singleton instance
_sms_service: Optional[SMSService] = None


def get_sms_service() -> SMSService:
    """Get or create SMS service singleton."""
    global _sms_service
    if _sms_service is None:
        _sms_service = SMSService()
    return _sms_service
