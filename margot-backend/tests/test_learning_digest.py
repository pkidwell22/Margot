"""Tests for LOBSTER3-007: Digest stats gathering and formatting.

Covers:
- gather_digest_stats with empty/populated data
- format_digest_email section rendering
- Skip logic for empty digests
"""

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.learning.digest import (
    gather_digest_stats,
    format_digest_email,
)


# ── Helpers ──────────────────────────────────────────────────────────────


def _mock_db_with_results(query_results: dict):
    """Create a mock DB that returns different results for different queries.

    query_results maps a keyword in the SQL to the mock result.
    """
    db = AsyncMock()

    async def _execute(query, params=None):
        sql = str(query.text if hasattr(query, "text") else query)
        for keyword, result_data in query_results.items():
            if keyword in sql:
                mock_result = MagicMock()
                if isinstance(result_data, list):
                    mock_result.fetchall.return_value = result_data
                    mock_result.fetchone.return_value = (
                        result_data[0] if result_data else None
                    )
                    mock_result.scalar.return_value = (
                        len(result_data) if result_data else 0
                    )
                elif isinstance(result_data, int):
                    mock_result.scalar.return_value = result_data
                    mock_result.fetchone.return_value = SimpleNamespace(
                        total=result_data,
                        failures=0,
                        successes=result_data,
                        cnt=result_data,
                    )
                else:
                    mock_result.fetchone.return_value = result_data
                    mock_result.fetchall.return_value = (
                        [result_data] if result_data else []
                    )
                    mock_result.scalar.return_value = getattr(
                        result_data, "cnt", 0
                    )
                return mock_result
        # Default: empty result
        mock_result = MagicMock()
        mock_result.fetchone.return_value = None
        mock_result.fetchall.return_value = []
        mock_result.scalar.return_value = 0
        return mock_result

    db.execute = _execute
    return db


# ── gather_digest_stats ──────────────────────────────────────────────────


class TestGatherStats:
    @pytest.mark.asyncio
    async def test_empty_day(self):
        """No activity returns all-zero stats."""
        db = AsyncMock()

        # trace summary
        trace_result = MagicMock()
        trace_result.fetchone.return_value = SimpleNamespace(
            total=0, failures=0, successes=0
        )

        # top error category - no rows
        category_result = MagicMock()
        category_result.fetchone.return_value = None

        # count results
        count_result = MagicMock()
        count_result.scalar.return_value = 0

        # empty list results
        empty_result = MagicMock()
        empty_result.fetchall.return_value = []
        empty_result.scalar.return_value = 0

        db.execute = AsyncMock(
            side_effect=[
                trace_result,      # traces summary
                category_result,   # top error category
                count_result,      # diagnoses run
                empty_result,      # new workflows
                empty_result,      # updated workflows
                empty_result,      # new skills
                empty_result,      # gates blocked
                empty_result,      # recurring patterns
                empty_result,      # total adaptations
            ]
        )

        since = datetime.utcnow() - timedelta(hours=24)
        stats = await gather_digest_stats(since, db)

        assert stats["total_traces"] == 0
        assert stats["failure_traces"] == 0
        assert stats["success_traces"] == 0
        assert stats["top_error_category"] is None
        assert stats["diagnoses_run"] == 0
        assert stats["new_workflows"] == []
        assert stats["updated_workflows"] == []
        assert stats["new_skills"] == []
        assert stats["gates_blocked"] == {}
        assert stats["recurring_patterns"] == []
        assert stats["total_adaptations"] == 0


# ── format_digest_email ──────────────────────────────────────────────────


class TestFormatEmail:
    def test_includes_sections(self):
        stats = {
            "total_traces": 50,
            "failure_traces": 10,
            "success_traces": 35,
            "top_error_category": "wrong_tool",
            "diagnoses_run": 5,
            "new_workflows": [{"name": "test_wf", "description": "A test"}],
            "updated_workflows": [],
            "new_skills": [{"name": "test_skill", "description": "A skill"}],
            "gates_blocked": {"confidence": 3, "rate_limit": 1},
            "recurring_patterns": [
                {
                    "error_category": "wrong_tool",
                    "tool": "gmail_search",
                    "count": 5,
                }
            ],
            "total_adaptations": 2,
        }

        with patch(
            "app.services.learning.digest.get_today",
            return_value={"conversations_processed": 10},
        ):
            body = format_digest_email(stats, "2026-02-21")

        assert "Trace Summary" in body
        assert "50" in body  # total traces
        assert "wrong_tool" in body  # top error category
        assert "New Workflows" in body
        assert "test_wf" in body
        assert "New Skills" in body
        assert "test_skill" in body
        assert "Gates That Blocked" in body
        assert "confidence" in body
        assert "Recurring Failure Patterns" in body
        assert "gmail_search" in body
        assert "Worker Counters" in body

    def test_empty_stats_minimal_output(self):
        stats = {
            "total_traces": 0,
            "failure_traces": 0,
            "success_traces": 0,
            "top_error_category": None,
            "diagnoses_run": 0,
            "new_workflows": [],
            "updated_workflows": [],
            "new_skills": [],
            "gates_blocked": {},
            "recurring_patterns": [],
            "total_adaptations": 0,
        }

        with patch("app.services.learning.digest.get_today", return_value={}):
            body = format_digest_email(stats, "2026-02-21")

        assert "Trace Summary" in body
        # Should NOT contain optional sections
        assert "New Workflows" not in body
        assert "New Skills" not in body
        assert "Recurring" not in body
