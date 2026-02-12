"""Unit tests for TokenCipher encrypt/decrypt."""

from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet

from app.utils.token_cipher import TokenCipher


@pytest.fixture
def cipher():
    """Fresh TokenCipher with a test encryption key (bypass singleton)."""
    test_key = Fernet.generate_key().decode()
    with patch("app.utils.token_cipher.settings") as mock_settings:
        mock_settings.encryption_key = test_key
        tc = TokenCipher()
    return tc


class TestTokenCipher:

    def test_encrypt_decrypt_roundtrip(self, cipher):
        """Encrypted value decrypts back to original."""
        original = "abc123devicetoken456"
        encrypted = cipher.encrypt(original)
        assert encrypted != original
        decrypted = cipher.decrypt_or_passthrough(encrypted)
        assert decrypted == original

    def test_decrypt_or_passthrough_plaintext(self, cipher):
        """Plaintext (non-Fernet) value passes through unchanged."""
        plaintext = "this-is-a-raw-device-token"
        result = cipher.decrypt_or_passthrough(plaintext)
        assert result == plaintext

    def test_decrypt_or_passthrough_encrypted(self, cipher):
        """Fernet-encrypted value is properly decrypted."""
        original = "real-apns-token-hex"
        encrypted = cipher.encrypt(original)
        # Verify it starts with gAAAAA (Fernet prefix)
        assert encrypted.startswith("gAAAAA")
        result = cipher.decrypt_or_passthrough(encrypted)
        assert result == original
