"""Tests for LOBSTER3-007: Maintenance cleanup functions.

Covers:
- Diagnosed success trace cleanup
- Undiagnosed failure trace preservation
- Non-coordinator trace cleanup
- Safety net for unprocessed success traces
- Diagnosis and audit log cleanup
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.learning.maintenance import (
    cleanup_old_traces,
    cleanup_old_diagnoses,
    cleanup_old_audit_logs,
    run_all_cleanup,
)


# ── Helpers ──────────────────────────────────────────────────────────────


def _mock_db(rowcounts: list[int]):
    """Create mock DB where successive execute calls return given rowcounts."""
    db = AsyncMock()
    results = []
    for rc in rowcounts:
        mock_result = MagicMock()
        mock_result.rowcount = rc
        results.append(mock_result)

    db.execute = AsyncMock(side_effect=results)
    return db


# ── cleanup_old_traces ───────────────────────────────────────────────────


class TestCleanupOldTraces:
    @pytest.mark.asyncio
    async def test_returns_total_deleted(self):
        # 4 DELETE queries: diagnosed success, undiagnosed success (safety),
        # diagnosed errors, non-coordinator
        db = _mock_db([10, 2, 5, 3])
        total = await cleanup_old_traces(db)
        assert total == 20
        assert db.execute.call_count == 4

    @pytest.mark.asyncio
    async def test_zero_deletions(self):
        db = _mock_db([0, 0, 0, 0])
        total = await cleanup_old_traces(db)
        assert total == 0

    @pytest.mark.asyncio
    async def test_sql_contains_correct_conditions(self):
        db = _mock_db([0, 0, 0, 0])
        await cleanup_old_traces(db)

        calls = db.execute.call_args_list
        # First call: diagnosed success
        sql0 = str(calls[0][0][0].text)
        assert "success" in sql0
        assert "diagnosed = TRUE" in sql0

        # Second call: undiagnosed success (safety net)
        sql1 = str(calls[1][0][0].text)
        assert "success" in sql1
        assert "diagnosed = FALSE" in sql1

        # Third call: diagnosed errors
        sql2 = str(calls[2][0][0].text)
        assert "error" in sql2
        assert "diagnosed = TRUE" in sql2

        # Fourth call: non-coordinator
        sql3 = str(calls[3][0][0].text)
        assert "coordinator" in sql3


# ── cleanup_old_diagnoses ────────────────────────────────────────────────


class TestCleanupOldDiagnoses:
    @pytest.mark.asyncio
    async def test_only_deletes_processed(self):
        db = _mock_db([7])
        count = await cleanup_old_diagnoses(db)
        assert count == 7

        sql = str(db.execute.call_args_list[0][0][0].text)
        assert "processed = TRUE" in sql


# ── cleanup_old_audit_logs ───────────────────────────────────────────────


class TestCleanupOldAuditLogs:
    @pytest.mark.asyncio
    async def test_deletes_old_logs(self):
        db = _mock_db([15])
        count = await cleanup_old_audit_logs(db)
        assert count == 15


# ── run_all_cleanup ──────────────────────────────────────────────────────


class TestRunAllCleanup:
    @pytest.mark.asyncio
    async def test_runs_all_and_returns_dict(self):
        with patch("app.services.learning.maintenance.get_db_session") as mock_ctx:
            mock_db = _mock_db([1, 0, 0, 0, 2, 3])  # 4 trace queries + 1 diag + 1 audit
            mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_db)
            mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            results = await run_all_cleanup()

            assert "traces" in results
            assert "diagnoses" in results
            assert "audit_logs" in results
