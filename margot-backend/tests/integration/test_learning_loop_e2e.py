"""
LOBSTER3-007 Integration Tests: Learning Loop E2E.

Tests the full loop closure: trace → worker → classify → diagnose → adapt.
All external dependencies (DB, LLM) are mocked.
"""

import asyncio
import uuid
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.learning.worker import DiagnosisWorker
from app.services.learning.outcome import ConversationOutcome
from app.services.learning.adaptation import AdaptationResult
from app.services.learning.digest import gather_digest_stats, format_digest_email


# ── Helpers ──────────────────────────────────────────────────────────────


def _trace(
    outcome="success",
    diagnosed=False,
    user_id="user-123",
    tool_name="web_search",
    conversation_id=None,
):
    return SimpleNamespace(
        id=uuid.uuid4(),
        conversation_id=conversation_id or uuid.uuid4(),
        user_message_id=uuid.uuid4(),
        user_id=user_id,
        outcome=outcome,
        diagnosed=diagnosed,
        tool_name=tool_name,
        created_at=datetime.utcnow(),
        metadata={},
    )


def _mock_db_session():
    """Create a mock async context manager for get_db_session."""
    mock_db = AsyncMock()
    mock_db.commit = AsyncMock()

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)

    return mock_ctx, mock_db


# ── E2E: Failure → Diagnosis → Adaptation ───────────────────────────────


class TestFailurePipeline:
    @pytest.mark.asyncio
    async def test_failure_triggers_full_pipeline(self):
        """Failure conversation → classify → diagnose → adapt → mark diagnosed."""
        worker = DiagnosisWorker()
        conv_id = uuid.uuid4()

        error_traces = [
            _trace(outcome="error", diagnosed=False, conversation_id=conv_id)
            for _ in range(3)
        ]

        mock_diagnosis = SimpleNamespace(
            id=uuid.uuid4(),
            confidence=0.8,
            fix_strategy="new_procedure",
        )

        mock_adapt_result = AdaptationResult(
            action="created_procedure",
            procedure_id=str(uuid.uuid4()),
            confidence=0.8,
            reason="Created new workflow for tool routing",
        )

        mock_ctx, mock_db = _mock_db_session()

        with patch("app.services.learning.worker.get_db_session", return_value=mock_ctx):
            with patch(
                "app.services.learning.worker.get_traces_for_conversation",
                new_callable=AsyncMock,
                return_value=error_traces,
            ), patch(
                "app.services.learning.worker.get_conversation_bookends",
                new_callable=AsyncMock,
                return_value=("How do I search the web?", "Here is what I found..."),
            ), patch(
                "app.services.learning.worker.classify_conversation_outcome",
                new_callable=AsyncMock,
                return_value=ConversationOutcome.FAILURE,
            ), patch(
                "app.services.learning.worker.update_procedural_feedback",
                new_callable=AsyncMock,
            ), patch(
                "app.services.learning.worker.get_consulted_procedures_for_traces",
                new_callable=AsyncMock,
                return_value=[],
            ), patch(
                "app.services.learning.worker.diagnose_failure",
                new_callable=AsyncMock,
                return_value=mock_diagnosis,
            ) as mock_diag, patch(
                "app.services.learning.worker.adaptation_router",
                new_callable=AsyncMock,
                return_value=mock_adapt_result,
            ) as mock_adapt:
                await worker._process_conversation(conv_id)

                # Full pipeline executed
                mock_diag.assert_called_once()
                mock_adapt.assert_called_once()

                # Traces marked diagnosed
                assert all(t.diagnosed is True for t in error_traces)

                # DB committed
                mock_db.commit.assert_called_once()


# ── E2E: Success → Procedural Memory ────────────────────────────────────


class TestSuccessPipeline:
    @pytest.mark.asyncio
    async def test_success_creates_workflow(self):
        """3+ tool success → maybe_create_procedural_memory called."""
        worker = DiagnosisWorker()
        conv_id = uuid.uuid4()

        success_traces = [
            _trace(outcome="success", diagnosed=False, conversation_id=conv_id)
            for _ in range(5)
        ]

        mock_ctx, mock_db = _mock_db_session()

        with patch("app.services.learning.worker.get_db_session", return_value=mock_ctx):
            with patch(
                "app.services.learning.worker.get_traces_for_conversation",
                new_callable=AsyncMock,
                return_value=success_traces,
            ), patch(
                "app.services.learning.worker.get_conversation_bookends",
                new_callable=AsyncMock,
                return_value=("Query", "Response"),
            ), patch(
                "app.services.learning.worker.classify_conversation_outcome",
                new_callable=AsyncMock,
                return_value=ConversationOutcome.SUCCESS,
            ), patch(
                "app.services.learning.worker.update_procedural_feedback",
                new_callable=AsyncMock,
            ), patch(
                "app.services.learning.worker.get_consulted_procedures_for_traces",
                new_callable=AsyncMock,
                return_value=[],
            ), patch(
                "app.services.learning.worker.maybe_create_procedural_memory",
                new_callable=AsyncMock,
            ) as mock_create:
                await worker._process_conversation(conv_id)

                mock_create.assert_called_once()
                assert all(t.diagnosed is True for t in success_traces)


# ── E2E: Quality Gates Block Garbage ─────────────────────────────────────


class TestQualityGates:
    @pytest.mark.asyncio
    async def test_informational_no_diagnosis(self):
        """INFORMATIONAL outcome → no diagnosis, no procedural creation."""
        worker = DiagnosisWorker()
        conv_id = uuid.uuid4()

        traces = [_trace(diagnosed=False, conversation_id=conv_id)]

        mock_ctx, mock_db = _mock_db_session()

        with patch("app.services.learning.worker.get_db_session", return_value=mock_ctx):
            with patch(
                "app.services.learning.worker.get_traces_for_conversation",
                new_callable=AsyncMock,
                return_value=traces,
            ), patch(
                "app.services.learning.worker.get_conversation_bookends",
                new_callable=AsyncMock,
                return_value=("Hello", "Hi there!"),
            ), patch(
                "app.services.learning.worker.classify_conversation_outcome",
                new_callable=AsyncMock,
                return_value=ConversationOutcome.INFORMATIONAL,
            ), patch(
                "app.services.learning.worker.update_procedural_feedback",
                new_callable=AsyncMock,
            ), patch(
                "app.services.learning.worker.get_consulted_procedures_for_traces",
                new_callable=AsyncMock,
                return_value=[],
            ), patch(
                "app.services.learning.worker.diagnose_failure",
                new_callable=AsyncMock,
            ) as mock_diag, patch(
                "app.services.learning.worker.maybe_create_procedural_memory",
                new_callable=AsyncMock,
            ) as mock_create:
                await worker._process_conversation(conv_id)

                # Neither diagnosis nor procedural creation
                mock_diag.assert_not_called()
                mock_create.assert_not_called()

                # But traces are still marked as diagnosed
                assert all(t.diagnosed is True for t in traces)


# ── E2E: Digest Content ─────────────────────────────────────────────────


class TestDigestContent:
    @pytest.mark.asyncio
    async def test_digest_includes_correct_stats(self):
        """Digest stats reflect actual DB content."""
        db = AsyncMock()

        # Mock various query results
        trace_result = MagicMock()
        trace_result.fetchone.return_value = SimpleNamespace(
            total=25, failures=5, successes=18
        )

        category_result = MagicMock()
        category_result.fetchone.return_value = SimpleNamespace(
            root_cause_category="wrong_tool", cnt=3
        )

        count_result = MagicMock()
        count_result.scalar.return_value = 4

        empty_result = MagicMock()
        empty_result.fetchall.return_value = []
        empty_result.scalar.return_value = 0

        # Return different results for successive execute() calls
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

        stats = await gather_digest_stats(datetime.utcnow(), db)

        assert stats["total_traces"] == 25
        assert stats["failure_traces"] == 5
        assert stats["success_traces"] == 18
        assert stats["top_error_category"] == "wrong_tool"
        assert stats["diagnoses_run"] == 4

        # Format and verify
        with patch("app.services.learning.digest.get_today", return_value={}):
            body = format_digest_email(stats, "2026-02-21")
        assert "25" in body
        assert "wrong_tool" in body
