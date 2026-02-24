"""Tests for LOBSTER3-004: Automatic Failure Diagnosis.

Covers:
- Trace formatting for diagnosis prompt
- LLM-based root cause classification
- Validation/coercion of root_cause_category and fix_strategy
- Confidence clamping
- Fallback diagnosis on LLM/parse failure
- user_id and user_message_id derivation from traces
- DB persistence contracts
"""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.learning.diagnosis import (
    diagnose_failure,
    format_traces_for_diagnosis,
    ROOT_CAUSE_CATEGORIES,
    FIX_STRATEGIES,
)
from app.models.failure_diagnosis import FailureDiagnosis

_LLM_SERVICE_PATH = "app.services.llm_service.get_llm_service"


# ============================================================
# Helpers
# ============================================================


def _trace(
    tool_name: str = "gmail_search",
    outcome: str = "error",
    duration_ms: int | None = 100,
    iteration: int | None = 1,
    tool_arguments: dict | None = None,
    result_summary: str | None = "ok",
    error_message: str | None = None,
    user_id: str = "user-123",
    user_message_id=None,
) -> SimpleNamespace:
    """Lightweight stand-in for TaskTrace."""
    return SimpleNamespace(
        tool_name=tool_name,
        outcome=outcome,
        duration_ms=duration_ms,
        iteration=iteration,
        tool_arguments=tool_arguments or {},
        result_summary=result_summary,
        error_message=error_message,
        user_id=user_id,
        user_message_id=user_message_id,
    )


def _good_llm_json() -> str:
    return (
        '{"root_cause_category": "wrong_tool", '
        '"failing_tool": "gmail_search", '
        '"failing_step": 2, '
        '"diagnosis": "Used gmail_search instead of web_search", '
        '"suggested_fix": "Route web queries to web_search", '
        '"fix_strategy": "update_procedure", '
        '"confidence": 0.85}'
    )


def _mock_db(flush_side_effect=None) -> SimpleNamespace:
    """Return a lightweight async-session mock shape.

    SQLAlchemy AsyncSession.add(...) is synchronous, while flush() is async.
    Using AsyncMock for the whole session causes un-awaited coroutine warnings
    when code correctly calls db.add(...) without await.
    """
    db = SimpleNamespace(add=MagicMock(), flush=AsyncMock())
    if flush_side_effect is not None:
        db.flush = AsyncMock(side_effect=flush_side_effect)
    return db


# ============================================================
# format_traces_for_diagnosis
# ============================================================


class TestFormatTracesForDiagnosis:
    def test_basic_formatting_includes_tool_outcome_iteration(self):
        traces = [_trace("gmail_search", "error", iteration=3)]
        text = format_traces_for_diagnosis(traces)
        assert "[step 3]" in text
        assert "gmail_search" in text
        assert "error" in text

    def test_caps_at_20_traces(self):
        traces = [_trace(f"tool_{i}", iteration=i) for i in range(25)]
        text = format_traces_for_diagnosis(traces)
        assert "tool_19" in text
        assert "tool_20" not in text
        assert "5 more traces" in text

    def test_missing_duration_handled(self):
        traces = [_trace("web_search", "error", duration_ms=None)]
        text = format_traces_for_diagnosis(traces)
        assert "web_search" in text
        assert "ms)" not in text

    def test_missing_error_and_summary(self):
        traces = [_trace(result_summary=None, error_message=None)]
        text = format_traces_for_diagnosis(traces)
        assert "gmail_search" in text

    def test_duration_included_when_present(self):
        traces = [_trace(duration_ms=250)]
        text = format_traces_for_diagnosis(traces)
        assert "(250ms)" in text

    def test_error_message_preferred_over_summary(self):
        traces = [_trace(error_message="Auth failed", result_summary="ok")]
        text = format_traces_for_diagnosis(traces)
        assert "Auth failed" in text


# ============================================================
# diagnose_failure
# ============================================================


class TestDiagnoseFailure:
    @pytest.mark.asyncio
    async def test_clear_failure_produces_correct_row_shape(self):
        mock_db = _mock_db()
        traces = [_trace(outcome="error", error_message="Not found")]
        conv_id = uuid.uuid4()

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": _good_llm_json()}
            )
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(
                conv_id, traces, "search emails", "Sorry, failed.", mock_db
            )

        assert isinstance(result, FailureDiagnosis)
        assert result.conversation_id == conv_id
        assert result.root_cause_category == "wrong_tool"
        assert result.failing_tool == "gmail_search"
        assert result.failing_step == 2
        assert result.diagnosis_text == "Used gmail_search instead of web_search"
        assert result.suggested_fix == "Route web queries to web_search"
        assert result.fix_strategy == "update_procedure"
        assert result.confidence == 0.85
        assert result.user_id == "user-123"

    @pytest.mark.asyncio
    async def test_valid_json_parsed_correctly(self):
        mock_db = _mock_db()
        traces = [_trace()]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": _good_llm_json()}
            )
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.root_cause_category in ROOT_CAUSE_CATEGORIES
        assert result.fix_strategy in FIX_STRATEGIES
        assert 0.0 <= result.confidence <= 1.0

    @pytest.mark.asyncio
    async def test_invalid_root_cause_coerced_to_api_error(self):
        mock_db = _mock_db()
        traces = [_trace()]
        bad_json = (
            '{"root_cause_category": "cosmic_rays", '
            '"diagnosis": "test", "fix_strategy": "no_action", "confidence": 0.5}'
        )

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(return_value={"content": bad_json})
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.root_cause_category == "api_error"

    @pytest.mark.asyncio
    async def test_invalid_fix_strategy_coerced_to_needs_human(self):
        mock_db = _mock_db()
        traces = [_trace()]
        bad_json = (
            '{"root_cause_category": "wrong_tool", '
            '"diagnosis": "test", "fix_strategy": "call_mom", "confidence": 0.5}'
        )

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(return_value={"content": bad_json})
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.fix_strategy == "needs_human"

    @pytest.mark.asyncio
    async def test_confidence_clamped_to_range(self):
        mock_db = _mock_db()
        traces = [_trace()]

        # Test > 1.0
        high_json = (
            '{"root_cause_category": "wrong_tool", '
            '"diagnosis": "test", "fix_strategy": "no_action", "confidence": 5.0}'
        )
        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(return_value={"content": high_json})
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.confidence == 1.0

        # Test < 0.0
        low_json = (
            '{"root_cause_category": "wrong_tool", '
            '"diagnosis": "test", "fix_strategy": "no_action", "confidence": -0.5}'
        )
        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(return_value={"content": low_json})
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.confidence == 0.0

    @pytest.mark.asyncio
    async def test_malformed_json_creates_fallback(self):
        mock_db = _mock_db()
        traces = [_trace()]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": "This is not JSON at all"}
            )
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.confidence == 0.1
        assert result.root_cause_category == "api_error"
        assert result.fix_strategy == "needs_human"
        assert "could not parse" in result.diagnosis_text.lower()

    @pytest.mark.asyncio
    async def test_missing_required_keys_creates_fallback(self):
        """JSON is valid but missing required keys like 'diagnosis'."""
        mock_db = _mock_db()
        traces = [_trace()]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": '{"some_key": "some_value"}'}
            )
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        # Should still produce a row (with defaults/coercions), not crash
        assert isinstance(result, FailureDiagnosis)
        assert result.root_cause_category == "api_error"  # coerced from missing
        assert result.fix_strategy == "needs_human"  # coerced from missing

    @pytest.mark.asyncio
    async def test_llm_exception_creates_fallback(self):
        mock_db = _mock_db()
        traces = [_trace()]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(side_effect=RuntimeError("LLM down"))
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.confidence == 0.1
        assert result.root_cause_category == "api_error"
        assert result.fix_strategy == "needs_human"

    @pytest.mark.asyncio
    async def test_db_add_and_flush_called(self):
        mock_db = _mock_db()
        traces = [_trace()]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": _good_llm_json()}
            )
            mock_get_llm.return_value = mock_llm

            await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        mock_db.add.assert_called_once()
        mock_db.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_db_flush_exception_reraised(self):
        mock_db = _mock_db(flush_side_effect=RuntimeError("DB down"))
        traces = [_trace()]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": _good_llm_json()}
            )
            mock_get_llm.return_value = mock_llm

            with pytest.raises(RuntimeError, match="DB down"):
                await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)


# ============================================================
# User derivation
# ============================================================


class TestDiagnoseFailureUserDerivation:
    @pytest.mark.asyncio
    async def test_all_system_user_ids_fallback_to_system(self):
        mock_db = _mock_db()
        traces = [
            _trace(user_id="system"),
            _trace(user_id="system"),
        ]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": _good_llm_json()}
            )
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.user_id == "system"

    @pytest.mark.asyncio
    async def test_mixed_user_ids_picks_first_non_system(self):
        mock_db = _mock_db()
        traces = [
            _trace(user_id="system"),
            _trace(user_id="alice"),
            _trace(user_id="bob"),
        ]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": _good_llm_json()}
            )
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.user_id == "alice"

    @pytest.mark.asyncio
    async def test_user_message_id_none_on_all_traces(self):
        mock_db = _mock_db()
        traces = [
            _trace(user_message_id=None),
            _trace(user_message_id=None),
        ]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": _good_llm_json()}
            )
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.user_message_id is None

    @pytest.mark.asyncio
    async def test_user_message_id_picks_first_non_none(self):
        mock_db = _mock_db()
        msg_id = uuid.uuid4()
        traces = [
            _trace(user_message_id=None),
            _trace(user_message_id=msg_id),
        ]

        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(
                return_value={"content": _good_llm_json()}
            )
            mock_get_llm.return_value = mock_llm

            result = await diagnose_failure(uuid.uuid4(), traces, "q", "r", mock_db)

        assert result.user_message_id == msg_id
