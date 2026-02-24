"""Tests for LOBSTER3-003: Outcome Feedback Loop.

Covers:
- Outcome classification (heuristic + LLM fallback)
- Procedural feedback (record_usage updates)
- Novel workflow creation (gates + LLM extraction)
- Legacy procedural path guard in memory_manager
- Downstream contracts for non-actionable outcomes
"""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.learning.outcome import (
    ConversationOutcome,
    classify_conversation_outcome,
    format_traces_for_classification,
)
from app.services.learning.feedback import (
    update_procedural_feedback,
    maybe_create_procedural_memory,
)

# Patch targets: lazy imports resolve at call-time, so patch the source modules.
_LLM_SERVICE_PATH = "app.services.llm_service.get_llm_service"
_PROCEDURAL_PATH = "app.services.memory.procedural.ProceduralMemory"


# ============================================================
# Helpers
# ============================================================


def _trace(
    tool_name: str = "gmail_search",
    outcome: str = "success",
    duration_ms: int = 100,
    tool_arguments: dict | None = None,
    result_summary: str | None = "ok",
) -> SimpleNamespace:
    """Lightweight stand-in for TaskTrace (avoids DB/SQLAlchemy imports)."""
    return SimpleNamespace(
        tool_name=tool_name,
        outcome=outcome,
        duration_ms=duration_ms,
        tool_arguments=tool_arguments or {},
        result_summary=result_summary,
    )


# ============================================================
# Outcome Classification
# ============================================================


class TestOutcomeClassification:
    @pytest.mark.asyncio
    async def test_no_traces_returns_informational(self):
        result = await classify_conversation_outcome([], "Done.", "hello")
        assert result == ConversationOutcome.INFORMATIONAL

    @pytest.mark.asyncio
    async def test_all_success_returns_success(self):
        traces = [_trace(outcome="success") for _ in range(5)]
        result = await classify_conversation_outcome(traces, "Here you go.", "search")
        assert result == ConversationOutcome.SUCCESS

    @pytest.mark.asyncio
    async def test_majority_errors_returns_failure(self):
        traces = [
            _trace(outcome="error"),
            _trace(outcome="error"),
            _trace(outcome="error"),
            _trace(outcome="success"),
            _trace(outcome="success"),
        ]
        result = await classify_conversation_outcome(traces, "Failed.", "search")
        assert result == ConversationOutcome.FAILURE

    @pytest.mark.asyncio
    async def test_high_success_no_errors_returns_success(self):
        """4/5 success + 1 empty -> SUCCESS (0 errors, 80% success >= 70%)."""
        traces = [
            _trace(outcome="success"),
            _trace(outcome="success"),
            _trace(outcome="success"),
            _trace(outcome="success"),
            _trace(outcome="empty"),
        ]
        result = await classify_conversation_outcome(traces, "Done.", "query")
        assert result == ConversationOutcome.SUCCESS

    @pytest.mark.asyncio
    async def test_ambiguous_triggers_llm(self):
        """2 success + 1 error + 1 empty -> ambiguous -> LLM called."""
        traces = [
            _trace(outcome="success"),
            _trace(outcome="success"),
            _trace(outcome="error"),
            _trace(outcome="empty"),
        ]
        mock_result = {"content": "PARTIAL"}
        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(return_value=mock_result)
            mock_get_llm.return_value = mock_llm

            result = await classify_conversation_outcome(
                traces, "Mostly done.", "search"
            )

        assert result == ConversationOutcome.PARTIAL
        mock_llm.get_completion.assert_called_once()

    @pytest.mark.asyncio
    async def test_llm_fallback_parse_error_returns_partial(self):
        """LLM returns garbage -> PARTIAL."""
        traces = [
            _trace(outcome="success"),
            _trace(outcome="error"),
            _trace(outcome="partial"),
        ]
        mock_result = {"content": "I think it was maybe okay?"}
        with patch(_LLM_SERVICE_PATH) as mock_get_llm:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(return_value=mock_result)
            mock_get_llm.return_value = mock_llm

            result = await classify_conversation_outcome(
                traces, "Hmm.", "search"
            )

        assert result == ConversationOutcome.PARTIAL


class TestFormatTraces:
    def test_basic_formatting(self):
        traces = [_trace("gmail_search", "success", 150)]
        text = format_traces_for_classification(traces)
        assert "gmail_search -> success (150ms)" in text

    def test_no_duration(self):
        traces = [_trace("web_search", "error", duration_ms=None)]
        text = format_traces_for_classification(traces)
        assert "web_search -> error" in text
        assert "ms)" not in text

    def test_cap_at_20(self):
        traces = [_trace(f"tool_{i}") for i in range(25)]
        text = format_traces_for_classification(traces)
        assert "tool_19" in text
        assert "tool_20" not in text
        assert "5 more traces" in text


# ============================================================
# Procedural Feedback
# ============================================================


class TestProceduralFeedback:
    @pytest.mark.asyncio
    async def test_success_updates_record_usage_true(self):
        mock_db = AsyncMock()
        proc_id = uuid.uuid4()

        with patch(_PROCEDURAL_PATH) as MockProc:
            mock_proc = MagicMock()
            mock_proc.record_usage = AsyncMock(return_value=True)
            MockProc.return_value = mock_proc

            await update_procedural_feedback(
                conversation_id=uuid.uuid4(),
                outcome=ConversationOutcome.SUCCESS,
                consulted_procedures=[proc_id],
                db=mock_db,
            )

        mock_proc.record_usage.assert_called_once_with(
            memory_id=str(proc_id), db=mock_db, success=True
        )

    @pytest.mark.asyncio
    async def test_failure_updates_record_usage_false(self):
        mock_db = AsyncMock()
        proc_id = uuid.uuid4()

        with patch(_PROCEDURAL_PATH) as MockProc:
            mock_proc = MagicMock()
            mock_proc.record_usage = AsyncMock(return_value=True)
            MockProc.return_value = mock_proc

            await update_procedural_feedback(
                conversation_id=uuid.uuid4(),
                outcome=ConversationOutcome.FAILURE,
                consulted_procedures=[proc_id],
                db=mock_db,
            )

        mock_proc.record_usage.assert_called_once_with(
            memory_id=str(proc_id), db=mock_db, success=False
        )

    @pytest.mark.asyncio
    async def test_partial_updates_record_usage_true(self):
        mock_db = AsyncMock()
        proc_id = uuid.uuid4()

        with patch(_PROCEDURAL_PATH) as MockProc:
            mock_proc = MagicMock()
            mock_proc.record_usage = AsyncMock(return_value=True)
            MockProc.return_value = mock_proc

            await update_procedural_feedback(
                conversation_id=uuid.uuid4(),
                outcome=ConversationOutcome.PARTIAL,
                consulted_procedures=[proc_id],
                db=mock_db,
            )

        mock_proc.record_usage.assert_called_once_with(
            memory_id=str(proc_id), db=mock_db, success=True
        )

    @pytest.mark.asyncio
    async def test_informational_no_op(self):
        mock_db = AsyncMock()

        with patch(_PROCEDURAL_PATH) as MockProc:
            await update_procedural_feedback(
                conversation_id=uuid.uuid4(),
                outcome=ConversationOutcome.INFORMATIONAL,
                consulted_procedures=[uuid.uuid4()],
                db=mock_db,
            )

        MockProc.assert_not_called()

    @pytest.mark.asyncio
    async def test_abandoned_no_op(self):
        mock_db = AsyncMock()

        with patch(_PROCEDURAL_PATH) as MockProc:
            await update_procedural_feedback(
                conversation_id=uuid.uuid4(),
                outcome=ConversationOutcome.ABANDONED,
                consulted_procedures=[uuid.uuid4()],
                db=mock_db,
            )

        MockProc.assert_not_called()

    @pytest.mark.asyncio
    async def test_multiple_procedures_all_updated(self):
        mock_db = AsyncMock()
        ids = [uuid.uuid4() for _ in range(3)]

        with patch(_PROCEDURAL_PATH) as MockProc:
            mock_proc = MagicMock()
            mock_proc.record_usage = AsyncMock(return_value=True)
            MockProc.return_value = mock_proc

            await update_procedural_feedback(
                conversation_id=uuid.uuid4(),
                outcome=ConversationOutcome.SUCCESS,
                consulted_procedures=ids,
                db=mock_db,
            )

        assert mock_proc.record_usage.call_count == 3
        called_ids = {
            call.kwargs["memory_id"]
            for call in mock_proc.record_usage.call_args_list
        }
        assert called_ids == {str(i) for i in ids}


# ============================================================
# Downstream Contracts: non-actionable outcomes
# ============================================================


class TestNonActionableOutcomeContracts:
    """Lock behavior: INFORMATIONAL and ABANDONED skip ALL side-effects.

    004/007 can safely skip diagnosis for these without missing
    any 003 feedback or workflow creation.
    """

    @pytest.mark.asyncio
    async def test_informational_skips_all_feedback_and_creation(self):
        mock_db = AsyncMock()
        traces = [_trace(outcome="success") for _ in range(4)]

        with patch(_PROCEDURAL_PATH) as MockProc:
            # Feedback: no-op
            await update_procedural_feedback(
                conversation_id=uuid.uuid4(),
                outcome=ConversationOutcome.INFORMATIONAL,
                consulted_procedures=[uuid.uuid4()],
                db=mock_db,
            )
            MockProc.assert_not_called()

            # Creation: returns None
            result = await maybe_create_procedural_memory(
                traces=traces,
                outcome=ConversationOutcome.INFORMATIONAL,
                user_query="what time is it",
                consulted_procedures=[],
                db=mock_db,
                user_id="real-user",
            )
            assert result is None

    @pytest.mark.asyncio
    async def test_abandoned_skips_all_feedback_and_creation(self):
        mock_db = AsyncMock()
        traces = [_trace(outcome="success") for _ in range(4)]

        with patch(_PROCEDURAL_PATH) as MockProc:
            await update_procedural_feedback(
                conversation_id=uuid.uuid4(),
                outcome=ConversationOutcome.ABANDONED,
                consulted_procedures=[uuid.uuid4()],
                db=mock_db,
            )
            MockProc.assert_not_called()

            result = await maybe_create_procedural_memory(
                traces=traces,
                outcome=ConversationOutcome.ABANDONED,
                user_query="never mind",
                consulted_procedures=[],
                db=mock_db,
                user_id="real-user",
            )
            assert result is None


# ============================================================
# Novel Workflow Creation
# ============================================================


class TestNovelWorkflowCreation:
    @pytest.mark.asyncio
    async def test_success_3plus_tools_no_consulted_creates(self):
        """SUCCESS + 4 success traces + no consulted -> LLM called, workflow created."""
        mock_db = AsyncMock()
        traces = [_trace(outcome="success") for _ in range(4)]
        workflow_id = str(uuid.uuid4())

        llm_response = {
            "content": '{"name":"Gmail Search Flow","description":"Search and read emails",'
            '"template":["search inbox","read message","extract data"],'
            '"tags":["gmail","email"],"confidence":0.85}'
        }

        with patch(_LLM_SERVICE_PATH) as mock_get_llm, patch(
            _PROCEDURAL_PATH
        ) as MockProc:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(return_value=llm_response)
            mock_get_llm.return_value = mock_llm

            mock_proc = MagicMock()
            mock_proc.create_workflow = AsyncMock(return_value=workflow_id)
            MockProc.return_value = mock_proc

            result = await maybe_create_procedural_memory(
                traces=traces,
                outcome=ConversationOutcome.SUCCESS,
                user_query="search my emails",
                consulted_procedures=[],
                db=mock_db,
                user_id="user-123",
            )

        assert result == workflow_id
        mock_proc.create_workflow.assert_called_once()
        call_kwargs = mock_proc.create_workflow.call_args.kwargs
        assert call_kwargs["name"] == "Gmail Search Flow"
        assert "auto-generated" in call_kwargs["tags"]
        assert "trace-based" in call_kwargs["tags"]

    @pytest.mark.asyncio
    async def test_failure_does_not_create(self):
        mock_db = AsyncMock()
        traces = [_trace(outcome="success") for _ in range(4)]

        result = await maybe_create_procedural_memory(
            traces=traces,
            outcome=ConversationOutcome.FAILURE,
            user_query="search",
            consulted_procedures=[],
            db=mock_db,
            user_id="user-123",
        )

        assert result is None

    @pytest.mark.asyncio
    async def test_fewer_than_3_tools_does_not_create(self):
        mock_db = AsyncMock()
        traces = [_trace(outcome="success"), _trace(outcome="success")]

        result = await maybe_create_procedural_memory(
            traces=traces,
            outcome=ConversationOutcome.SUCCESS,
            user_query="search",
            consulted_procedures=[],
            db=mock_db,
            user_id="user-123",
        )

        assert result is None

    @pytest.mark.asyncio
    async def test_consulted_procedures_exist_does_not_create(self):
        mock_db = AsyncMock()
        traces = [_trace(outcome="success") for _ in range(4)]

        result = await maybe_create_procedural_memory(
            traces=traces,
            outcome=ConversationOutcome.SUCCESS,
            user_query="search",
            consulted_procedures=[uuid.uuid4()],
            db=mock_db,
            user_id="user-123",
        )

        assert result is None

    @pytest.mark.asyncio
    async def test_low_confidence_does_not_create(self):
        mock_db = AsyncMock()
        traces = [_trace(outcome="success") for _ in range(4)]

        llm_response = {
            "content": '{"name":"Maybe Flow","confidence":0.3}'
        }

        with patch(_LLM_SERVICE_PATH) as mock_get_llm, patch(
            _PROCEDURAL_PATH
        ) as MockProc:
            mock_llm = MagicMock()
            mock_llm.get_completion = AsyncMock(return_value=llm_response)
            mock_get_llm.return_value = mock_llm

            result = await maybe_create_procedural_memory(
                traces=traces,
                outcome=ConversationOutcome.SUCCESS,
                user_query="search",
                consulted_procedures=[],
                db=mock_db,
                user_id="user-123",
            )

        assert result is None
        MockProc.return_value.create_workflow.assert_not_called()

    @pytest.mark.asyncio
    async def test_system_user_id_returns_none(self):
        """user_id='system' -> returns None, logs warning, no exception."""
        mock_db = AsyncMock()
        traces = [_trace(outcome="success") for _ in range(4)]

        result = await maybe_create_procedural_memory(
            traces=traces,
            outcome=ConversationOutcome.SUCCESS,
            user_query="search",
            consulted_procedures=[],
            db=mock_db,
            user_id="system",
        )

        assert result is None

    @pytest.mark.asyncio
    async def test_empty_user_id_returns_none(self):
        """user_id='' -> returns None, logs warning, no exception."""
        mock_db = AsyncMock()
        traces = [_trace(outcome="success") for _ in range(4)]

        result = await maybe_create_procedural_memory(
            traces=traces,
            outcome=ConversationOutcome.SUCCESS,
            user_query="search",
            consulted_procedures=[],
            db=mock_db,
            user_id="",
        )

        assert result is None


# ============================================================
# Legacy Path Guard
# ============================================================


class TestLegacyPathGuard:
    @pytest.mark.asyncio
    async def test_extract_and_store_skips_procedural(self):
        """extract_and_store_memories() does NOT call identify_workflow_patterns().

        Semantic and episodic extraction must still work.
        """
        from app.services.memory.memory_manager import MemoryManager

        manager = MemoryManager(user_id="test_user")
        mock_db = AsyncMock()

        messages = [
            {"role": "user", "content": "Search my emails"},
            {"role": "assistant", "content": "Found 3 emails"},
            {"role": "user", "content": "Read the first one"},
            {"role": "assistant", "content": "Here is the email content"},
            {"role": "user", "content": "Thanks"},
        ]

        # Mock extractor
        manager.extractor.extract_semantic_memories = AsyncMock(
            return_value=[
                {"content": "User prefers email search", "category": "preference", "confidence": 0.9}
            ]
        )
        manager.extractor.create_episodic_summary = AsyncMock(
            return_value={
                "summary": "User searched and read emails",
                "key_topics": ["email"],
                "importance": 0.6,
            }
        )
        manager.extractor.identify_workflow_patterns = AsyncMock(
            return_value={"name": "Should not be called"}
        )

        # Mock storage
        manager.semantic.upsert = AsyncMock()
        manager.episodic.create_summary = AsyncMock()
        manager.procedural.create_workflow = AsyncMock()

        stats = await manager.extract_and_store_memories(mock_db, "conv-1", messages)

        # Semantic and episodic should still work
        manager.extractor.extract_semantic_memories.assert_called_once()
        manager.extractor.create_episodic_summary.assert_called_once()
        assert stats["semantic_memories"] == 1
        assert stats["episodic_created"] == 1

        # Procedural path should be SKIPPED
        manager.extractor.identify_workflow_patterns.assert_not_called()
        manager.procedural.create_workflow.assert_not_called()
        assert stats["procedural_created"] == 0
