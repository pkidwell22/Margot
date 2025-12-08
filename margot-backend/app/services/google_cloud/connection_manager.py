"""
Google Cloud Connection Manager for managing multiple OAuth connections per user.
"""

import logging
from typing import List, Optional
from datetime import datetime
import uuid

from cryptography.fernet import Fernet
from sqlalchemy import select, update, delete, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings

logger = logging.getLogger(__name__)


class GoogleCloudConnectionManager:
    """Manages multiple Google Cloud OAuth connections per user."""

    def __init__(self):
        """Initialize the connection manager with encryption."""
        # Encryption key for tokens (from environment)
        self._cipher = Fernet(settings.encryption_key.encode())

    async def create_connection(
        self,
        db: AsyncSession,
        user_id: str,
        name: str,
        refresh_token: str,
        google_email: str,
        scopes: List[str],
        connection_type: str = "custom",
        description: Optional[str] = None,
        google_user_id: Optional[str] = None,
        set_as_default: bool = False
    ) -> dict:
        """
        Create a new Google Cloud connection.

        Args:
            db: Database session
            user_id: User identifier
            name: User-defined connection name
            refresh_token: OAuth refresh token (will be encrypted)
            google_email: Google account email
            scopes: List of OAuth scopes
            connection_type: Type of connection (marketing, productivity, custom)
            description: Optional description
            google_user_id: Google's user ID
            set_as_default: Whether to set as default connection

        Returns:
            Connection record as dict
        """
        # Encrypt refresh token
        encrypted_token = self._encrypt_token(refresh_token)

        # If setting as default, unset other defaults
        if set_as_default:
            await self._unset_other_defaults(db, user_id)

        # Create connection record
        connection_id = uuid.uuid4()
        now = datetime.utcnow()

        query = text("""
            INSERT INTO google_cloud_connections
            (id, user_id, name, description, connection_type, refresh_token,
             google_email, google_user_id, scopes, is_active, is_default, created_at, updated_at)
            VALUES (:id, :user_id, :name, :description, :connection_type, :refresh_token,
                    :google_email, :google_user_id, :scopes, :is_active, :is_default, :created_at, :updated_at)
            RETURNING id, user_id, name, description, connection_type, google_email,
                      google_user_id, scopes, is_active, is_default, last_used_at, created_at, updated_at
        """)

        result = await db.execute(
            query,
            {
                "id": connection_id,
                "user_id": user_id,
                "name": name,
                "description": description,
                "connection_type": connection_type,
                "refresh_token": encrypted_token,
                "google_email": google_email,
                "google_user_id": google_user_id,
                "scopes": scopes,
                "is_active": True,
                "is_default": set_as_default,
                "created_at": now,
                "updated_at": now
            }
        )

        await db.commit()
        row = result.fetchone()

        logger.info(f"Created Google Cloud connection '{name}' for user {user_id}")

        return self._row_to_dict(row)

    async def get_connection(
        self,
        db: AsyncSession,
        connection_id: uuid.UUID,
        user_id: str
    ) -> Optional[dict]:
        """
        Get a specific connection.

        Args:
            db: Database session
            connection_id: Connection UUID
            user_id: User identifier

        Returns:
            Connection record as dict or None
        """
        query = text("""
            SELECT id, user_id, name, description, connection_type, google_email,
                   google_user_id, scopes, is_active, is_default, last_used_at,
                   created_at, updated_at
            FROM google_cloud_connections
            WHERE id = :id AND user_id = :user_id AND is_active = TRUE
        """)

        result = await db.execute(query, {"id": connection_id, "user_id": user_id})
        row = result.fetchone()

        if not row:
            return None

        return self._row_to_dict(row)

    async def get_default_connection(
        self,
        db: AsyncSession,
        user_id: str
    ) -> Optional[dict]:
        """
        Get user's default connection.

        Args:
            db: Database session
            user_id: User identifier

        Returns:
            Default connection record as dict or None
        """
        query = text("""
            SELECT id, user_id, name, description, connection_type, google_email,
                   google_user_id, scopes, is_active, is_default, last_used_at,
                   created_at, updated_at
            FROM google_cloud_connections
            WHERE user_id = :user_id AND is_default = TRUE AND is_active = TRUE
        """)

        result = await db.execute(query, {"user_id": user_id})
        row = result.fetchone()

        if not row:
            return None

        return self._row_to_dict(row)

    async def list_connections(
        self,
        db: AsyncSession,
        user_id: str,
        active_only: bool = True
    ) -> List[dict]:
        """
        List all connections for a user.

        Args:
            db: Database session
            user_id: User identifier
            active_only: Only return active connections

        Returns:
            List of connection records as dicts
        """
        query = """
            SELECT id, user_id, name, description, connection_type, google_email,
                   google_user_id, scopes, is_active, is_default, last_used_at,
                   created_at, updated_at
            FROM google_cloud_connections
            WHERE user_id = :user_id
        """
        if active_only:
            query += " AND is_active = TRUE"
        query += " ORDER BY is_default DESC, last_used_at DESC NULLS LAST, created_at DESC"

        result = await db.execute(text(query), {"user_id": user_id})
        rows = result.fetchall()

        return [self._row_to_dict(row) for row in rows]

    async def update_connection(
        self,
        db: AsyncSession,
        connection_id: uuid.UUID,
        user_id: str,
        **updates
    ) -> Optional[dict]:
        """
        Update connection metadata.

        Args:
            db: Database session
            connection_id: Connection UUID
            user_id: User identifier
            **updates: Fields to update

        Returns:
            Updated connection record as dict or None
        """
        allowed_fields = ['name', 'description', 'is_default', 'is_active']
        update_fields = {k: v for k, v in updates.items() if k in allowed_fields}

        if not update_fields:
            return await self.get_connection(db, connection_id, user_id)

        if 'is_default' in updates and updates['is_default']:
            await self._unset_other_defaults(db, user_id)

        update_fields['updated_at'] = datetime.utcnow()

        set_clause = ', '.join([f"{k} = :{k}" for k in update_fields.keys()])
        query = text(f"""
            UPDATE google_cloud_connections
            SET {set_clause}
            WHERE id = :id AND user_id = :user_id
        """)

        params = {**update_fields, 'id': connection_id, 'user_id': user_id}
        await db.execute(query, params)
        await db.commit()

        logger.info(f"Updated connection {connection_id} for user {user_id}")

        return await self.get_connection(db, connection_id, user_id)

    async def delete_connection(
        self,
        db: AsyncSession,
        connection_id: uuid.UUID,
        user_id: str
    ) -> bool:
        """
        Soft delete a connection.

        Args:
            db: Database session
            connection_id: Connection UUID
            user_id: User identifier

        Returns:
            True if deleted, False otherwise
        """
        query = text("""
            UPDATE google_cloud_connections
            SET is_active = FALSE, updated_at = NOW()
            WHERE id = :id AND user_id = :user_id
            RETURNING id
        """)

        result = await db.execute(query, {"id": connection_id, "user_id": user_id})
        await db.commit()

        row = result.fetchone()
        success = row is not None

        if success:
            logger.info(f"Deleted connection {connection_id} for user {user_id}")

        return success

    async def get_credentials(
        self,
        db: AsyncSession,
        connection_id: uuid.UUID,
        user_id: str
    ) -> Optional[dict]:
        """
        Get decrypted credentials for a connection.

        Args:
            db: Database session
            connection_id: Connection UUID
            user_id: User identifier

        Returns:
            Dict with refresh_token, access_token, token_expiry, scopes, client_id, client_secret, google_email or None
        """
        query = text("""
            SELECT refresh_token, access_token, token_expiry, scopes, connection_type, google_email
            FROM google_cloud_connections
            WHERE id = :id AND user_id = :user_id AND is_active = TRUE
        """)

        result = await db.execute(query, {"id": connection_id, "user_id": user_id})
        row = result.fetchone()

        if not row:
            return None

        # Decrypt refresh token
        refresh_token = self._decrypt_token(row.refresh_token)

        # Load client credentials based on connection type
        connection_type = row.connection_type
        client_id, client_secret = self._get_client_credentials(connection_type)

        # Update last_used_at
        update_query = text("""
            UPDATE google_cloud_connections
            SET last_used_at = NOW()
            WHERE id = :id
        """)
        await db.execute(update_query, {"id": connection_id})
        await db.commit()

        return {
            "refresh_token": refresh_token,
            "access_token": row.access_token,
            "token_expiry": row.token_expiry,
            "scopes": row.scopes,
            "client_id": client_id,
            "client_secret": client_secret,
            "google_email": row.google_email
        }

    async def update_tokens(
        self,
        db: AsyncSession,
        connection_id: uuid.UUID,
        access_token: str,
        expiry: datetime
    ):
        """
        Update cached access token.

        Args:
            db: Database session
            connection_id: Connection UUID
            access_token: New access token
            expiry: Token expiry datetime
        """
        query = text("""
            UPDATE google_cloud_connections
            SET access_token = :access_token, token_expiry = :expiry, updated_at = NOW()
            WHERE id = :id
        """)

        await db.execute(query, {
            "access_token": access_token,
            "expiry": expiry,
            "id": connection_id
        })
        await db.commit()

    def _encrypt_token(self, token: str) -> str:
        """Encrypt a token for storage."""
        return self._cipher.encrypt(token.encode()).decode()

    def _decrypt_token(self, encrypted_token: str) -> str:
        """Decrypt a stored token."""
        try:
            return self._cipher.decrypt(encrypted_token.encode()).decode()
        except Exception as e:
            logger.error(f"Token decryption failed: {type(e).__name__}: {e}")
            raise ValueError(
                f"Failed to decrypt OAuth token. This usually means the ENCRYPTION_KEY in .env "
                f"doesn't match the key used when the connection was created. "
                f"Either restore the original ENCRYPTION_KEY or re-authenticate the Google account. "
                f"Original error: {type(e).__name__}: {e}"
            )
    
    def _get_client_credentials(self, connection_type: str) -> tuple[str, str]:
        """
        Get client ID and secret for a connection type.

        Args:
            connection_type: Connection type (marketing, productivity, custom)

        Returns:
            Tuple of (client_id, client_secret)
        """
        import json
        from pathlib import Path

        # Secrets are stored in /Users/user/Desktop/Margot/secrets/secrets/productivity/
        secrets_base = Path("/Users/user/Desktop/Margot/secrets/secrets/productivity")

        # Determine which client secret file to use
        if connection_type == "productivity":
            # Mountain Meadow Systems - Gmail/Drive/Sheets
            client_secret_path = secrets_base / "productivity.json"
        else:
            # Marketing - GA4/GSC/GMC (Gate Depot/Light Exports)
            client_secret_path = secrets_base / "marketing" / "marketing.json"

        try:
            with open(client_secret_path, 'r') as f:
                client_config = json.load(f)

            # Desktop app credentials use 'installed' key
            client_id = client_config['installed']['client_id']
            client_secret = client_config['installed']['client_secret']

            logger.debug(f"Loaded client credentials for {connection_type} from {client_secret_path}")

            return (client_id, client_secret)

        except FileNotFoundError:
            logger.error(f"Client secret file not found: {client_secret_path}")
            raise ValueError(f"Client credentials file not found for connection type: {connection_type}. Expected path: {client_secret_path}")
        except (KeyError, json.JSONDecodeError) as e:
            logger.error(f"Error parsing client secret file: {e}")
            raise ValueError(f"Invalid client credentials file format for {connection_type}: {e}")

    async def _unset_other_defaults(self, db: AsyncSession, user_id: str):
        """Unset all other default connections for user."""
        query = text("""
            UPDATE google_cloud_connections
            SET is_default = FALSE
            WHERE user_id = :user_id AND is_default = TRUE
        """)
        await db.execute(query, {"user_id": user_id})
        await db.commit()

    def _row_to_dict(self, row) -> dict:
        """Convert database row to connection dict."""
        return {
            "id": row.id,
            "user_id": row.user_id,
            "name": row.name,
            "description": row.description,
            "connection_type": row.connection_type,
            "google_email": row.google_email,
            "google_user_id": row.google_user_id,
            "scopes": row.scopes,
            "is_active": row.is_active,
            "is_default": row.is_default,
            "last_used_at": row.last_used_at,
            "created_at": row.created_at,
            "updated_at": row.updated_at
        }


# Global singleton instance
_connection_manager: Optional[GoogleCloudConnectionManager] = None


def get_connection_manager() -> GoogleCloudConnectionManager:
    """Get or create ConnectionManager singleton."""
    global _connection_manager
    if _connection_manager is None:
        _connection_manager = GoogleCloudConnectionManager()
    return _connection_manager
