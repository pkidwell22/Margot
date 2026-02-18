"""Tests for LOBSTER-08 watch evaluator types: uptime_check, content_change, github_pr_stale."""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.watch_evaluators import (
    ContentChangeEvaluator,
    EvalResult,
    GitHubPRStaleEvaluator,
    UptimeCheckEvaluator,
    VALID_WATCH_TYPES,
    EVALUATOR_REGISTRY,
    _find_stale_prs,
)


# ─────────────────────────────────────────────────────────────────────────────
# Registry sanity checks
# ─────────────────────────────────────────────────────────────────────────────


def test_new_types_in_valid_watch_types():
    for t in ("uptime_check", "content_change", "github_pr_stale"):
        assert t in VALID_WATCH_TYPES


def test_new_types_in_evaluator_registry():
    for t in ("uptime_check", "content_change", "github_pr_stale"):
        assert t in EVALUATOR_REGISTRY


# ─────────────────────────────────────────────────────────────────────────────
# UptimeCheckEvaluator
# ─────────────────────────────────────────────────────────────────────────────


class TestUptimeCheck:
    @pytest.fixture
    def evaluator(self):
        return UptimeCheckEvaluator()

    @pytest.fixture
    def execute_tool(self):
        return AsyncMock()

    @pytest.mark.asyncio
    async def test_missing_url_returns_error(self, evaluator, execute_tool):
        result = await evaluator.evaluate(
            watch_id="w1", target={}, threshold_numeric=None,
            threshold_text=None, execute_tool=execute_tool, user_id="u1",
        )
        assert result.status == "error"
        assert "url" in result.reason

    @pytest.mark.asyncio
    async def test_200_ok_returns_ok(self, evaluator, execute_tool):
        mock_response = MagicMock()
        mock_response.status_code = 200

        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1", target={"url": "https://example.com"},
                threshold_numeric=None, threshold_text=None,
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "ok"
        assert result.observed_numeric == Decimal(200)

    @pytest.mark.asyncio
    async def test_500_returns_triggered(self, evaluator, execute_tool):
        mock_response = MagicMock()
        mock_response.status_code = 500

        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1", target={"url": "https://example.com"},
                threshold_numeric=None, threshold_text=None,
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "triggered"
        assert result.observed_numeric == Decimal(500)
        assert "500" in result.reason

    @pytest.mark.asyncio
    async def test_custom_expected_status(self, evaluator, execute_tool):
        mock_response = MagicMock()
        mock_response.status_code = 301

        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1",
                target={"url": "https://example.com", "expected_status": 301},
                threshold_numeric=None, threshold_text=None,
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "ok"

    @pytest.mark.asyncio
    async def test_connection_error_returns_triggered(self, evaluator, execute_tool):
        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.side_effect = ConnectionError("Connection refused")
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1", target={"url": "https://example.com"},
                threshold_numeric=None, threshold_text=None,
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "triggered"
        assert "unreachable" in result.reason

    @pytest.mark.asyncio
    async def test_timeout_returns_triggered(self, evaluator, execute_tool):
        import httpx

        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.side_effect = httpx.TimeoutException("Timed out")
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1",
                target={"url": "https://example.com", "timeout_seconds": 5},
                threshold_numeric=None, threshold_text=None,
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "triggered"


# ─────────────────────────────────────────────────────────────────────────────
# ContentChangeEvaluator
# ─────────────────────────────────────────────────────────────────────────────


class TestContentChange:
    @pytest.fixture
    def evaluator(self):
        return ContentChangeEvaluator()

    @pytest.fixture
    def execute_tool(self):
        return AsyncMock()

    @pytest.mark.asyncio
    async def test_missing_url_returns_error(self, evaluator, execute_tool):
        result = await evaluator.evaluate(
            watch_id="w1", target={}, threshold_numeric=None,
            threshold_text=None, execute_tool=execute_tool, user_id="u1",
        )
        assert result.status == "error"
        assert "url" in result.reason

    @pytest.mark.asyncio
    async def test_first_run_establishes_baseline(self, evaluator, execute_tool):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "<html><body>Hello World</body></html>"
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1", target={"url": "https://example.com"},
                threshold_numeric=None, threshold_text=None,  # No prior hash
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "ok"
        assert "Baseline" in result.reason
        assert result.observed_text is not None  # Hash stored

    @pytest.mark.asyncio
    async def test_no_change_returns_ok(self, evaluator, execute_tool):
        content = "<html><body>Hello World</body></html>"
        normalized = " ".join(content.split()).strip()
        prior_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = content
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1", target={"url": "https://example.com"},
                threshold_numeric=None, threshold_text=prior_hash,
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "ok"
        assert "No content change" in result.reason

    @pytest.mark.asyncio
    async def test_content_change_returns_triggered(self, evaluator, execute_tool):
        prior_hash = "abc123"  # Old hash — won't match new content

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "<html><body>New content!</body></html>"
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1", target={"url": "https://example.com"},
                threshold_numeric=None, threshold_text=prior_hash,
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "triggered"
        assert "changed" in result.reason

    @pytest.mark.asyncio
    async def test_fetch_error_returns_error(self, evaluator, execute_tool):
        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.side_effect = ConnectionError("DNS failure")
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1", target={"url": "https://example.com"},
                threshold_numeric=None, threshold_text=None,
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "error"
        assert result.error_transient is True

    @pytest.mark.asyncio
    async def test_whitespace_normalization(self, evaluator, execute_tool):
        """Whitespace differences should not trigger a change."""
        content_v1 = "<html>  <body>  Hello   World  </body>  </html>"
        content_v2 = "<html> <body> Hello World </body> </html>"

        # Both should normalize to the same thing
        normalized = " ".join(content_v1.split()).strip()
        prior_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = content_v2
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await evaluator.evaluate(
                watch_id="w1", target={"url": "https://example.com"},
                threshold_numeric=None, threshold_text=prior_hash,
                execute_tool=execute_tool, user_id="u1",
            )

        assert result.status == "ok"


# ─────────────────────────────────────────────────────────────────────────────
# GitHubPRStaleEvaluator
# ─────────────────────────────────────────────────────────────────────────────


class TestGitHubPRStale:
    @pytest.fixture
    def evaluator(self):
        return GitHubPRStaleEvaluator()

    @pytest.fixture
    def execute_tool(self):
        return AsyncMock()

    @pytest.mark.asyncio
    async def test_missing_owner_repo_returns_error(self, evaluator, execute_tool):
        result = await evaluator.evaluate(
            watch_id="w1", target={"owner": "foo"},
            threshold_numeric=None, threshold_text=None,
            execute_tool=execute_tool, user_id="u1",
        )
        assert result.status == "error"
        assert "repo" in result.reason

    @pytest.mark.asyncio
    async def test_no_stale_prs_returns_ok(self, evaluator, execute_tool):
        now = datetime.now(timezone.utc).isoformat()
        prs = [
            {"title": "Fresh PR", "number": 1, "created_at": now},
        ]
        execute_tool.return_value = {"content": json.dumps(prs)}

        result = await evaluator.evaluate(
            watch_id="w1",
            target={"owner": "acme", "repo": "app", "stale_days": 3},
            threshold_numeric=None, threshold_text=None,
            execute_tool=execute_tool, user_id="u1",
        )

        assert result.status == "ok"
        assert result.observed_numeric == Decimal(0)

    @pytest.mark.asyncio
    async def test_stale_prs_returns_triggered(self, evaluator, execute_tool):
        old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
        prs = [
            {"title": "Old PR", "number": 1, "created_at": old},
            {"title": "Ancient PR", "number": 2, "created_at": old},
        ]
        execute_tool.return_value = {"content": json.dumps(prs)}

        result = await evaluator.evaluate(
            watch_id="w1",
            target={"owner": "acme", "repo": "app", "stale_days": 3},
            threshold_numeric=None, threshold_text=None,
            execute_tool=execute_tool, user_id="u1",
        )

        assert result.status == "triggered"
        assert result.observed_numeric == Decimal(2)
        assert "Old PR" in result.observed_text

    @pytest.mark.asyncio
    async def test_mixed_prs_counts_only_stale(self, evaluator, execute_tool):
        old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
        fresh = datetime.now(timezone.utc).isoformat()
        prs = [
            {"title": "Old PR", "number": 1, "created_at": old},
            {"title": "New PR", "number": 2, "created_at": fresh},
        ]
        execute_tool.return_value = {"content": json.dumps(prs)}

        result = await evaluator.evaluate(
            watch_id="w1",
            target={"owner": "acme", "repo": "app", "stale_days": 3},
            threshold_numeric=None, threshold_text=None,
            execute_tool=execute_tool, user_id="u1",
        )

        assert result.status == "triggered"
        assert result.observed_numeric == Decimal(1)

    @pytest.mark.asyncio
    async def test_tool_failure_returns_error(self, evaluator, execute_tool):
        execute_tool.side_effect = Exception("API rate limit")

        result = await evaluator.evaluate(
            watch_id="w1",
            target={"owner": "acme", "repo": "app"},
            threshold_numeric=None, threshold_text=None,
            execute_tool=execute_tool, user_id="u1",
        )

        assert result.status == "error"
        assert result.error_transient is True

    @pytest.mark.asyncio
    async def test_custom_stale_days(self, evaluator, execute_tool):
        """PR is 2 days old with stale_days=1, should trigger."""
        two_days_ago = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        prs = [{"title": "PR", "number": 1, "created_at": two_days_ago}]
        execute_tool.return_value = {"content": json.dumps(prs)}

        result = await evaluator.evaluate(
            watch_id="w1",
            target={"owner": "acme", "repo": "app", "stale_days": 1},
            threshold_numeric=None, threshold_text=None,
            execute_tool=execute_tool, user_id="u1",
        )

        assert result.status == "triggered"

    @pytest.mark.asyncio
    async def test_default_stale_days_is_3(self, evaluator, execute_tool):
        """PR is 2 days old with default stale_days=3, should NOT trigger."""
        two_days_ago = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        prs = [{"title": "PR", "number": 1, "created_at": two_days_ago}]
        execute_tool.return_value = {"content": json.dumps(prs)}

        result = await evaluator.evaluate(
            watch_id="w1",
            target={"owner": "acme", "repo": "app"},
            threshold_numeric=None, threshold_text=None,
            execute_tool=execute_tool, user_id="u1",
        )

        assert result.status == "ok"


# ─────────────────────────────────────────────────────────────────────────────
# _find_stale_prs helper
# ─────────────────────────────────────────────────────────────────────────────


class TestFindStalePrs:
    def test_empty_input(self):
        assert _find_stale_prs(None, 3) == []
        assert _find_stale_prs("", 3) == []

    def test_invalid_json(self):
        assert _find_stale_prs("not json", 3) == []

    def test_json_list_format(self):
        old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
        data = json.dumps([
            {"title": "Stale", "number": 1, "created_at": old},
        ])
        assert len(_find_stale_prs(data, 3)) == 1

    def test_json_dict_with_pull_requests_key(self):
        old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
        data = json.dumps({
            "pull_requests": [
                {"title": "Stale", "number": 1, "created_at": old},
            ]
        })
        assert len(_find_stale_prs(data, 3)) == 1

    def test_z_suffix_datetime(self):
        old = (datetime.now(timezone.utc) - timedelta(days=10)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        data = json.dumps([{"title": "Stale", "created_at": old}])
        assert len(_find_stale_prs(data, 3)) == 1

    def test_nested_content_key(self):
        old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
        data = json.dumps({
            "content": json.dumps([
                {"title": "Stale", "created_at": old},
            ])
        })
        assert len(_find_stale_prs(data, 3)) == 1
