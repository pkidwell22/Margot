"""Apple Push Notification service (APNs) HTTP/2 provider.

Sends alert notifications to iOS devices via APNs using JWT-based
authentication (token-based, not certificate-based).
"""

import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import httpx
import jwt

from app.config import settings
from app.database import get_db_session
from sqlalchemy import text

logger = logging.getLogger(__name__)

# APNs endpoints
_APNS_HOST_PRODUCTION = "https://api.push.apple.com"
_APNS_HOST_SANDBOX = "https://api.sandbox.push.apple.com"

# JWT is valid for 60 min per Apple docs; refresh at 50 min
_JWT_REFRESH_INTERVAL = 50 * 60


class ApnsResult(Enum):
    ACCEPTED = "accepted"
    PERMANENT_FAILURE = "permanent_failure"
    RETRYABLE_FAILURE = "retryable_failure"
    NO_TOKENS = "no_tokens"
    DISABLED = "disabled"


@dataclass
class ApnsSendResult:
    result: ApnsResult
    status_code: Optional[int] = None
    apns_id: Optional[str] = None
    reason: Optional[str] = None
    device_token_id: Optional[str] = None


class ApnsService:
    """Singleton APNs HTTP/2 client."""

    _instance: Optional["ApnsService"] = None

    def __init__(self):
        self._http_client: Optional[httpx.AsyncClient] = None
        self._private_key: Optional[str] = None
        self._jwt_token: Optional[str] = None
        self._jwt_issued_at: float = 0.0

    @classmethod
    def get_instance(cls) -> "ApnsService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ── Public API ──

    async def send_to_user(
        self,
        user_id: str,
        title: str,
        body: str,
        event_id: str,
        notification_id: Optional[str] = None,
        priority: str = "normal",
        conversation_id: Optional[str] = None,
        reminder_id: Optional[str] = None,
        extra_payload: Optional[Dict[str, Any]] = None,
    ) -> List[ApnsSendResult]:
        """Send push notification to all active devices for a user.

        Returns a list of results, one per device token.
        Returns [DISABLED] if apns_enabled=False, [NO_TOKENS] if none found.
        """
        if not settings.apns_enabled:
            return [ApnsSendResult(result=ApnsResult.DISABLED)]

        tokens = await self._get_active_tokens(user_id)
        if not tokens:
            logger.info(
                f"[APNS] No active device tokens for user {user_id} — skipping"
            )
            return [ApnsSendResult(result=ApnsResult.NO_TOKENS)]

        results: List[ApnsSendResult] = []
        for token_row in tokens:
            r = await self._send_single(
                token=token_row["token"],
                token_id=str(token_row["id"]),
                title=title,
                body=body,
                event_id=event_id,
                notification_id=notification_id,
                priority=priority,
                conversation_id=conversation_id,
                reminder_id=reminder_id,
                extra_payload=extra_payload,
            )
            results.append(r)

        return results

    async def close(self):
        """Close the HTTP/2 client. Called from lifespan shutdown."""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None
            logger.info("[APNS] HTTP client closed")

    # ── Internal ──

    async def _send_single(
        self,
        token: str,
        token_id: str,
        title: str,
        body: str,
        event_id: str,
        notification_id: Optional[str] = None,
        priority: str = "normal",
        conversation_id: Optional[str] = None,
        reminder_id: Optional[str] = None,
        extra_payload: Optional[Dict[str, Any]] = None,
    ) -> ApnsSendResult:
        """Send a single push to one device token."""
        masked = token[:8] + "..." if len(token) > 8 else token
        try:
            client = await self._get_http_client()
            jwt_token = self._get_jwt_token()

            host = (
                _APNS_HOST_SANDBOX
                if settings.apns_environment == "sandbox"
                else _APNS_HOST_PRODUCTION
            )
            url = f"{host}/3/device/{token}"

            payload: Dict[str, Any] = {
                "aps": {
                    "alert": {"title": title, "body": body},
                    "sound": "default",
                },
                "event_id": event_id,
                "priority": priority,
            }
            if notification_id:
                payload["notification_id"] = notification_id
            if conversation_id:
                payload["conversation_id"] = conversation_id
            if reminder_id:
                payload["reminder_id"] = reminder_id

            # LOBSTER-13: Merge extra payload (seed_message, watch metadata, etc.)
            if extra_payload:
                for key, value in extra_payload.items():
                    if key == "aps":
                        continue  # Never overwrite the aps key
                    # Truncate seed_message if payload would exceed 4KB APNs limit
                    if key == "seed_message" and isinstance(value, str):
                        import json as _json
                        base_size = len(_json.dumps(payload).encode("utf-8"))
                        max_seed = 4096 - base_size - 100  # 100 byte safety margin
                        if len(value.encode("utf-8")) > max_seed:
                            value = value[:max(0, max_seed)] + "..."
                    payload[key] = value

            headers = {
                "authorization": f"bearer {jwt_token}",
                "apns-topic": settings.apns_bundle_id,
                "apns-push-type": "alert",
                "apns-priority": "10",
            }

            response = await client.post(url, json=payload, headers=headers)
            return self._map_response(response, token_id, masked)

        except Exception as exc:
            logger.error(f"[APNS] Transport error sending to {masked}: {exc}")
            return ApnsSendResult(
                result=ApnsResult.RETRYABLE_FAILURE,
                reason=f"transport_error: {exc}",
                device_token_id=token_id,
            )

    def _map_response(
        self, response: httpx.Response, token_id: str, masked_token: str
    ) -> ApnsSendResult:
        """Map APNs HTTP response to ApnsSendResult."""
        status = response.status_code
        apns_id = response.headers.get("apns-id")

        if status == 200:
            logger.info(f"[APNS] Accepted for token {masked_token} (apns-id={apns_id})")
            return ApnsSendResult(
                result=ApnsResult.ACCEPTED,
                status_code=200,
                apns_id=apns_id,
                device_token_id=token_id,
            )

        # Parse error reason from body
        reason = None
        try:
            data = response.json()
            reason = data.get("reason", "")
        except Exception:
            reason = response.text[:200] if response.text else "unknown"

        # Permanent failures — invalidate token
        if status == 410 or (
            status == 400
            and reason in ("BadDeviceToken", "DeviceTokenNotForTopic")
        ):
            logger.warning(
                f"[APNS] Permanent failure for token {masked_token}: {status} {reason}"
            )
            # Fire-and-forget invalidation with error handling (don't block return)
            import asyncio

            async def _safe_invalidate(tid: str, r: str):
                try:
                    await self._invalidate_token(tid, r)
                except Exception as e:
                    logger.error(f"[APNS] Token invalidation failed token_id={tid}: {e}")

            asyncio.create_task(_safe_invalidate(token_id, reason))
            return ApnsSendResult(
                result=ApnsResult.PERMANENT_FAILURE,
                status_code=status,
                reason=reason,
                apns_id=apns_id,
                device_token_id=token_id,
            )

        if status == 403 and reason == "InvalidProviderToken":
            logger.error(
                f"[APNS] InvalidProviderToken — check APNs key/team config. Token {masked_token}"
            )
            return ApnsSendResult(
                result=ApnsResult.PERMANENT_FAILURE,
                status_code=status,
                reason=reason,
                apns_id=apns_id,
                device_token_id=token_id,
            )

        # Retryable
        if status in (429, 500, 503):
            logger.warning(
                f"[APNS] Retryable failure for token {masked_token}: {status} {reason}"
            )
            return ApnsSendResult(
                result=ApnsResult.RETRYABLE_FAILURE,
                status_code=status,
                reason=reason,
                apns_id=apns_id,
                device_token_id=token_id,
            )

        # Catch-all for unexpected status codes
        logger.warning(
            f"[APNS] Unexpected status {status} for token {masked_token}: {reason}"
        )
        return ApnsSendResult(
            result=ApnsResult.RETRYABLE_FAILURE,
            status_code=status,
            reason=reason,
            apns_id=apns_id,
            device_token_id=token_id,
        )

    def _get_jwt_token(self) -> str:
        """Generate or return cached ES256 JWT for APNs.

        Cached for 50 minutes (APNs limit is 60).
        """
        now = time.time()
        if self._jwt_token and (now - self._jwt_issued_at) < _JWT_REFRESH_INTERVAL:
            return self._jwt_token

        if self._private_key is None:
            key_path = settings.apns_private_key_path
            if not key_path:
                raise RuntimeError("apns_private_key_path is not configured")
            with open(key_path, "r") as f:
                self._private_key = f.read()
            logger.info("[APNS] Loaded .p8 signing key")

        payload = {
            "iss": settings.apns_team_id,
            "iat": int(now),
        }
        self._jwt_token = jwt.encode(
            payload,
            self._private_key,
            algorithm="ES256",
            headers={"kid": settings.apns_key_id},
        )
        self._jwt_issued_at = now
        logger.info("[APNS] Generated new JWT token")
        return self._jwt_token

    async def _get_active_tokens(self, user_id: str) -> List[Dict[str, Any]]:
        """Query active device push tokens for user, filtered by environment and bundle.

        Decrypts tokens via TokenCipher. Handles both encrypted and legacy
        plaintext values during migration window (decrypt_or_passthrough).
        """
        from app.utils.token_cipher import TokenCipher
        cipher = TokenCipher.get_instance()

        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT id, token_encrypted AS token_value
                    FROM device_push_tokens
                    WHERE user_id = :user_id
                      AND is_active = TRUE
                      AND apns_environment = :env
                      AND bundle_id = :bundle_id
                """),
                {
                    "user_id": user_id,
                    "env": settings.apns_environment,
                    "bundle_id": settings.apns_bundle_id,
                },
            )
            return [
                {"id": row[0], "token": cipher.decrypt_or_passthrough(row[1])}
                for row in result.fetchall()
            ]

    async def _invalidate_token(self, token_id: str, reason: str):
        """Mark a device token as inactive after APNs rejection."""
        try:
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE device_push_tokens
                        SET is_active = FALSE,
                            invalidated_at = NOW(),
                            invalid_reason = :reason
                        WHERE id = CAST(:id AS uuid)
                    """),
                    {"id": token_id, "reason": reason},
                )
            logger.info(f"[APNS] Invalidated token id={token_id} reason={reason}")
        except Exception as exc:
            logger.error(f"[APNS] Failed to invalidate token {token_id}: {exc}")

    async def _get_http_client(self) -> httpx.AsyncClient:
        """Lazy-create HTTP/2 client."""
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                http2=True,
                timeout=30.0,
            )
            logger.info("[APNS] HTTP/2 client created")
        return self._http_client
