"""Unit tests for get_user_id dependency in devices router."""

import pytest
from fastapi import HTTPException

from app.routers.devices import get_user_id


class TestGetUserId:

    @pytest.mark.asyncio
    async def test_register_token_with_header(self):
        """X-User-Id header accepted as primary identity."""
        result = await get_user_id(x_user_id="user-abc-123", user_id=None)
        assert result == "user-abc-123"

    @pytest.mark.asyncio
    async def test_register_token_with_query_param_fallback(self):
        """Query param works when header absent."""
        result = await get_user_id(x_user_id=None, user_id="user-query-456")
        assert result == "user-query-456"

    @pytest.mark.asyncio
    async def test_missing_user_id_returns_401(self):
        """No header + no query -> 401."""
        with pytest.raises(HTTPException) as exc_info:
            await get_user_id(x_user_id=None, user_id=None)
        assert exc_info.value.status_code == 401
        assert "Missing" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_header_query_mismatch_returns_401(self):
        """Both present but different -> 401."""
        with pytest.raises(HTTPException) as exc_info:
            await get_user_id(x_user_id="user-aaa", user_id="user-bbb")
        assert exc_info.value.status_code == 401
        assert "mismatch" in exc_info.value.detail
