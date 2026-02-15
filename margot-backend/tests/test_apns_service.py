"""Unit tests for ApnsService: JWT caching, response mapping, token invalidation."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.apns_service import ApnsResult, ApnsSendResult, ApnsService


@pytest.fixture
def apns_service():
    """Fresh ApnsService (bypass singleton)."""
    svc = ApnsService()
    svc._private_key = "fake-key"  # skip file read
    return svc


class TestResponseMapping:
    """Test _map_response status code → ApnsResult mapping."""

    def _make_response(self, status_code: int, body: dict = None, headers: dict = None):
        resp = MagicMock()
        resp.status_code = status_code
        resp.headers = headers or {"apns-id": "test-apns-id"}
        resp.json.return_value = body or {}
        resp.text = ""
        return resp

    def test_200_accepted(self, apns_service):
        resp = self._make_response(200)
        result = apns_service._map_response(resp, "tok-1", "abc123...")
        assert result.result == ApnsResult.ACCEPTED
        assert result.status_code == 200
        assert result.apns_id == "test-apns-id"

    @pytest.mark.asyncio
    async def test_410_permanent_failure(self, apns_service):
        resp = self._make_response(410, {"reason": "Unregistered"})
        with patch.object(apns_service, "_invalidate_token", new_callable=AsyncMock):
            result = apns_service._map_response(resp, "tok-1", "abc123...")
        assert result.result == ApnsResult.PERMANENT_FAILURE
        assert result.status_code == 410

    @pytest.mark.asyncio
    async def test_400_bad_device_token(self, apns_service):
        resp = self._make_response(400, {"reason": "BadDeviceToken"})
        with patch.object(apns_service, "_invalidate_token", new_callable=AsyncMock):
            result = apns_service._map_response(resp, "tok-1", "abc123...")
        assert result.result == ApnsResult.PERMANENT_FAILURE

    def test_403_invalid_provider_token(self, apns_service):
        resp = self._make_response(403, {"reason": "InvalidProviderToken"})
        result = apns_service._map_response(resp, "tok-1", "abc123...")
        assert result.result == ApnsResult.PERMANENT_FAILURE
        assert result.reason == "InvalidProviderToken"

    def test_429_retryable(self, apns_service):
        resp = self._make_response(429, {"reason": "TooManyRequests"})
        result = apns_service._map_response(resp, "tok-1", "abc123...")
        assert result.result == ApnsResult.RETRYABLE_FAILURE
        assert result.status_code == 429

    def test_500_retryable(self, apns_service):
        resp = self._make_response(500, {"reason": "InternalServerError"})
        result = apns_service._map_response(resp, "tok-1", "abc123...")
        assert result.result == ApnsResult.RETRYABLE_FAILURE

    def test_503_retryable(self, apns_service):
        resp = self._make_response(503, {"reason": "ServiceUnavailable"})
        result = apns_service._map_response(resp, "tok-1", "abc123...")
        assert result.result == ApnsResult.RETRYABLE_FAILURE

    def test_unknown_status_retryable(self, apns_service):
        resp = self._make_response(599, {"reason": "WeirdError"})
        result = apns_service._map_response(resp, "tok-1", "abc123...")
        assert result.result == ApnsResult.RETRYABLE_FAILURE


class TestJwtCaching:
    """Test JWT generation and caching."""

    def test_jwt_cached_within_interval(self, apns_service):
        with patch("app.services.apns_service.jwt") as mock_jwt:
            mock_jwt.encode.return_value = "fake-jwt"

            token1 = apns_service._get_jwt_token()
            token2 = apns_service._get_jwt_token()

            assert token1 == token2
            # Should only generate once (cached on second call)
            assert mock_jwt.encode.call_count == 1

    def test_jwt_refreshed_after_expiry(self, apns_service):
        import time

        with patch("app.services.apns_service.jwt") as mock_jwt:
            mock_jwt.encode.return_value = "fake-jwt"

            apns_service._get_jwt_token()

            # Simulate JWT expiry by backdating _jwt_issued_at
            apns_service._jwt_issued_at = time.time() - 3600  # 1 hour ago

            apns_service._get_jwt_token()

            # Should have generated twice
            assert mock_jwt.encode.call_count == 2


class TestSendToUser:
    """Test send_to_user routing logic."""

    @pytest.mark.asyncio
    async def test_disabled_returns_disabled(self, apns_service):
        with patch("app.services.apns_service.settings") as mock_settings:
            mock_settings.apns_enabled = False

            results = await apns_service.send_to_user(
                user_id="test",
                title="T",
                body="B",
                event_id="ev-1",
            )

        assert len(results) == 1
        assert results[0].result == ApnsResult.DISABLED

    @pytest.mark.asyncio
    async def test_no_tokens_returns_no_tokens(self, apns_service):
        with (
            patch("app.services.apns_service.settings") as mock_settings,
            patch.object(apns_service, "_get_active_tokens", new_callable=AsyncMock) as mock_tokens,
        ):
            mock_settings.apns_enabled = True
            mock_tokens.return_value = []

            results = await apns_service.send_to_user(
                user_id="test",
                title="T",
                body="B",
                event_id="ev-1",
            )

        assert len(results) == 1
        assert results[0].result == ApnsResult.NO_TOKENS


class TestTokenInvalidation:
    """Test _invalidate_token updates DB."""

    @pytest.mark.asyncio
    async def test_invalidate_updates_db(self, apns_service):
        mock_db = AsyncMock()
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch(
            "app.services.apns_service.get_db_session",
            return_value=mock_ctx,
        ):
            await apns_service._invalidate_token("tok-id-123", "Unregistered")

        mock_db.execute.assert_called_once()
        call_args = mock_db.execute.call_args
        # The first positional arg is the text() clause
        text_clause = call_args[0][0]
        sql = text_clause.text
        assert "is_active = FALSE" in sql
        params = call_args[0][1]
        assert params["id"] == "tok-id-123"
        assert params["reason"] == "Unregistered"
