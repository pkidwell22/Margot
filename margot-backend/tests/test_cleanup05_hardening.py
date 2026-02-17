"""CLEANUP-05: Regression tests for P0 bug fixes.

Test 1: admin.py context-stats endpoint no longer crashes (was ImportError).
Test 2: asyncio.gather handles CancelledError (BaseException) without propagating.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Test 1: context-stats endpoint returns 200 with mocked DB
# ─────────────────────────────────────────────────────────────────────────────


class TestContextStatsEndpoint:
    """Verify GET /api/admin/context-stats no longer crashes with ImportError."""

    @pytest.mark.asyncio
    async def test_context_stats_endpoint_returns_200(self):
        from contextlib import asynccontextmanager

        # Build a fake async session whose execute() returns a row of zeroes
        fake_row = (0, 0, 0, 0.0, 0)
        fake_result = MagicMock()
        fake_result.fetchone.return_value = fake_row

        fake_session = AsyncMock()
        fake_session.execute = AsyncMock(return_value=fake_result)

        @asynccontextmanager
        async def fake_get_db_session():
            yield fake_session

        with patch("app.routers.admin.get_db_session", fake_get_db_session):
            from fastapi.testclient import TestClient
            from app.main import app

            client = TestClient(app)
            response = client.get("/api/admin/context-stats")

        assert response.status_code == 200
        data = response.json()

        expected_keys = {
            "total_conversations",
            "total_tokens_saved",
            "total_context_prunes",
            "avg_tokens_saved_per_conversation",
            "conversations_with_pruning",
            "pruning_percentage",
        }
        assert expected_keys == set(data.keys())


# ─────────────────────────────────────────────────────────────────────────────
# Test 2: CancelledError in parallel tool execution is caught
# ─────────────────────────────────────────────────────────────────────────────


class TestParallelToolCancelledError:
    """Verify CancelledError (BaseException) is handled, not propagated."""

    @pytest.mark.asyncio
    async def test_parallel_tool_cancelled_error_handled(self):
        from app.routers.chat import execute_tools_parallel

        tool_calls = [
            {
                "function": {"name": "test_tool", "arguments": "{}"},
                "id": "call_1",
            }
        ]

        with patch(
            "app.routers.chat.execute_tool_call",
            new_callable=AsyncMock,
            side_effect=asyncio.CancelledError(),
        ):
            # Must NOT propagate CancelledError
            results = await execute_tools_parallel(
                tool_calls=tool_calls,
                user_query="test",
                user_id=None,
                connection_id=None,
            )

        assert isinstance(results, list)
        assert len(results) == 1
        assert results[0]["success"] is False
        assert "error" in results[0]["content"].lower()
