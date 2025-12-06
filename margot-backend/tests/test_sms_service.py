"""Unit tests for SMS service."""

import pytest
from unittest.mock import Mock, patch, MagicMock


class TestSMSServicePhoneNormalization:
    """Tests for phone number normalization."""

    def test_normalize_phone_number_with_plus(self):
        """Test phone normalization with + prefix."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = ["+14155551234"]

            from app.services.sms_service import SMSService
            service = SMSService()
            service.allowed_numbers = ["+14155551234"]

            assert service._normalize_phone_number("+14155551234") == "+14155551234"

    def test_normalize_phone_number_without_plus(self):
        """Test phone normalization without + prefix."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            from app.services.sms_service import SMSService
            service = SMSService()

            assert service._normalize_phone_number("14155551234") == "+14155551234"
            assert service._normalize_phone_number("4155551234") == "+14155551234"

    def test_normalize_phone_number_with_formatting(self):
        """Test phone normalization with dashes/spaces."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            from app.services.sms_service import SMSService
            service = SMSService()

            assert service._normalize_phone_number("+1 (415) 555-1234") == "+14155551234"
            assert service._normalize_phone_number("415-555-1234") == "+14155551234"


class TestSMSServiceAuthorization:
    """Tests for phone number authorization."""

    def test_is_authorized_with_valid_number(self):
        """Test authorization with valid number."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = ["+14155551234"]

            from app.services.sms_service import SMSService
            service = SMSService()
            service.allowed_numbers = ["+14155551234"]

            assert service.is_authorized("+14155551234") is True
            assert service.is_authorized("4155551234") is True  # Normalized

    def test_is_authorized_with_invalid_number(self):
        """Test authorization with invalid number."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = ["+14155551234"]

            from app.services.sms_service import SMSService
            service = SMSService()
            service.allowed_numbers = ["+14155551234"]

            assert service.is_authorized("+19875551234") is False

    def test_is_authorized_no_allowed_numbers(self):
        """Test authorization when no numbers are configured."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            from app.services.sms_service import SMSService
            service = SMSService()
            service.allowed_numbers = []

            assert service.is_authorized("+14155551234") is False


class TestSMSServiceFormatting:
    """Tests for SMS message formatting."""

    def test_format_for_sms_removes_markdown_headers(self):
        """Test SMS formatting removes headers."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            from app.services.sms_service import SMSService
            service = SMSService()

            text = "## Header\n\nContent here"
            formatted = service.format_for_sms(text)

            assert "##" not in formatted
            assert "Header" in formatted
            assert "Content" in formatted

    def test_format_for_sms_removes_bold(self):
        """Test SMS formatting removes bold markers."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            from app.services.sms_service import SMSService
            service = SMSService()

            text = "This is **bold** text"
            formatted = service.format_for_sms(text)

            assert "**" not in formatted
            assert "bold" in formatted

    def test_format_for_sms_converts_bullets(self):
        """Test SMS formatting converts bullets."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            from app.services.sms_service import SMSService
            service = SMSService()

            text = "- Item 1\n- Item 2"
            formatted = service.format_for_sms(text)

            assert "•" in formatted

    def test_format_for_sms_simplifies_tables(self):
        """Test SMS formatting simplifies tables."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            from app.services.sms_service import SMSService
            service = SMSService()

            text = """| Metric | Value |
|--------|-------|
| Revenue | $100 |
| Orders | 50 |"""
            formatted = service.format_for_sms(text)

            assert "|" not in formatted
            # Should contain key-value pairs
            assert "Revenue" in formatted
            assert "$100" in formatted


class TestSMSServiceConfiguration:
    """Tests for service configuration."""

    def test_is_configured_without_credentials(self):
        """Test is_configured returns False without credentials."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = ""
            mock_settings.twilio_auth_token = ""
            mock_settings.twilio_phone_number = ""
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            from app.services.sms_service import SMSService
            service = SMSService()

            assert service.is_configured() is False

    def test_is_configured_with_credentials(self):
        """Test is_configured returns True with credentials."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = "ACtest123"
            mock_settings.twilio_auth_token = "testtoken123"
            mock_settings.twilio_phone_number = "+15551234567"
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            # Mock the Twilio Client
            with patch('app.services.sms_service.Client'):
                with patch('app.services.sms_service.RequestValidator'):
                    from app.services.sms_service import SMSService
                    service = SMSService()

                    assert service.is_configured() is True


class TestSMSServiceTruncation:
    """Tests for message truncation."""

    def test_long_message_truncated(self):
        """Test that long messages are truncated."""
        with patch('app.services.sms_service.settings') as mock_settings:
            mock_settings.twilio_account_sid = "ACtest123"
            mock_settings.twilio_auth_token = "testtoken123"
            mock_settings.twilio_phone_number = "+15551234567"
            mock_settings.twilio_webhook_secret = ""
            mock_settings.allowed_sms_numbers_list = []

            # Mock the Twilio Client
            mock_client = MagicMock()
            mock_message = MagicMock()
            mock_message.sid = "SM123"
            mock_message.status = "queued"
            mock_client.messages.create.return_value = mock_message

            with patch('app.services.sms_service.Client', return_value=mock_client):
                with patch('app.services.sms_service.RequestValidator'):
                    from app.services.sms_service import SMSService
                    service = SMSService()

                    # Create message longer than MAX_SMS_LENGTH
                    long_message = "x" * 2000
                    result = service.send_message("+14155551234", long_message)

                    # Verify message was truncated
                    call_args = mock_client.messages.create.call_args
                    sent_body = call_args.kwargs["body"]
                    assert len(sent_body) <= service.MAX_SMS_LENGTH
                    assert "[Message truncated]" in sent_body
