"""Fernet-based encryption for device push tokens (at-rest).

Reuses the same ENCRYPTION_KEY as Google Cloud connection_manager.py.
"""

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


class TokenCipher:
    """Encrypt/decrypt device tokens using Fernet symmetric encryption."""

    _instance = None

    def __init__(self):
        if not settings.encryption_key:
            raise RuntimeError(
                "ENCRYPTION_KEY is not set — required for token encryption"
            )
        self._cipher = Fernet(settings.encryption_key.encode())

    @classmethod
    def get_instance(cls) -> "TokenCipher":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a plaintext string and return the Fernet token as a string."""
        return self._cipher.encrypt(plaintext.encode()).decode()

    def decrypt_or_passthrough(self, value: str) -> str:
        """Decrypt if Fernet token, else return as-is (plaintext migration window).

        This allows reading both encrypted and legacy plaintext values during
        the migration period. Remove the passthrough once all rows are encrypted.
        """
        try:
            return self._cipher.decrypt(value.encode()).decode()
        except (InvalidToken, Exception):
            return value
