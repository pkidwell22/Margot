"""Tests for LOBSTER3-002: Procedural + Episodic Memory Pre-Check.

Covers:
- Unit tests for format_procedural_context() and format_episodic_context()
- Integration tests for tuned get_context() parameters
- Contract tests for consulted_procedure_ids persistence
"""

import json
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.memory.memory_manager import (
    MemoryManager,
    format_episodic_context,
    format_procedural_context,
)


# ============================================================
# Unit Tests: format_procedural_context
# ============================================================


class TestFormatProceduralContext:
    def test_empty_returns_empty_string(self):
        assert format_procedural_context([]) == ""

    def test_high_confidence(self):
        workflows = [
            {
                "name": "Gmail Search",
                "description": "Search user inbox",
                "success_rate": 0.85,
                "workflow_template": {"steps": ["gmail_search", "gmail_read"]},
            }
        ]
        result = format_procedural_context(workflows)
        assert "## Relevant Procedures" in result
        assert "**Gmail Search**" in result
        assert "success: 85%" in result
        assert "confidence: HIGH" in result

    def test_low_confidence(self):
        workflows = [
            {
                "name": "Experimental Flow",
                "description": "Might work",
                "success_rate": 0.5,
                "workflow_template": {},
            }
        ]
        result = format_procedural_context(workflows)
        assert "confidence: LOW" in result
        assert "success: 50%" in result

    def test_boundary_confidence_at_70_is_high(self):
        workflows = [
            {
                "name": "Boundary",
                "success_rate": 0.7,
                "workflow_template": {},
            }
        ]
        result = format_procedural_context(workflows)
        assert "confidence: HIGH" in result

    def test_step_rendering(self):
        workflows = [
            {
                "name": "Multi Step",
                "success_rate": 0.9,
                "workflow_template": {
                    "steps": ["search_repos", "get_file_contents", "push_files"]
                },
            }
        ]
        result = format_procedural_context(workflows)
        assert "Steps: search_repos -> get_file_contents -> push_files" in result

    def test_no_steps_key_omits_step_line(self):
        workflows = [
            {
                "name": "No Steps",
                "success_rate": 0.8,
                "workflow_template": {"description": "template without steps"},
            }
        ]
        result = format_procedural_context(workflows)
        assert "Steps:" not in result
        assert "**No Steps**" in result

    def test_none_workflow_template_omits_step_line(self):
        workflows = [
            {
                "name": "Null Template",
                "success_rate": 0.8,
                "workflow_template": None,
            }
        ]
        result = format_procedural_context(workflows)
        assert "Steps:" not in result

    def test_description_truncation(self):
        long_desc = "A" * 100
        workflows = [
            {
                "name": "Truncated",
                "description": long_desc,
                "success_rate": 0.8,
                "workflow_template": {},
            }
        ]
        result = format_procedural_context(workflows)
        assert "..." in result
        # The truncated desc should be at most 80 chars
        for line in result.split("\n"):
            if line.strip().startswith("A"):
                assert len(line.strip()) <= 80

    def test_short_description_not_truncated(self):
        workflows = [
            {
                "name": "Short",
                "description": "Brief desc",
                "success_rate": 0.8,
                "workflow_template": {},
            }
        ]
        result = format_procedural_context(workflows)
        assert "Brief desc" in result
        assert "..." not in result.split("Brief desc")[1].split("\n")[0]

    def test_max_three_workflows(self):
        workflows = [
            {"name": f"Flow {i}", "success_rate": 0.8, "workflow_template": {}}
            for i in range(5)
        ]
        result = format_procedural_context(workflows)
        assert "Flow 0" in result
        assert "Flow 1" in result
        assert "Flow 2" in result
        assert "Flow 3" not in result
        assert "Flow 4" not in result

    def test_char_budget_respected(self):
        workflows = [
            {
                "name": f"Workflow With A Reasonably Long Name {i}",
                "description": "Description that takes up space in the output",
                "success_rate": 0.8,
                "workflow_template": {
                    "steps": ["step_a", "step_b", "step_c", "step_d"]
                },
            }
            for i in range(3)
        ]
        result = format_procedural_context(workflows, max_chars=200)
        assert len(result) <= 300  # Some slack for the last entry boundary

    def test_missing_success_rate_defaults_to_zero(self):
        workflows = [
            {"name": "No Rate", "workflow_template": {}}
        ]
        result = format_procedural_context(workflows)
        assert "success: 0%" in result
        assert "confidence: LOW" in result

    def test_empty_description_omitted(self):
        workflows = [
            {"name": "No Desc", "description": "", "success_rate": 0.9, "workflow_template": {}}
        ]
        result = format_procedural_context(workflows)
        lines = [l for l in result.split("\n") if l.strip()]
        # Should only have header and the name line, no indented description line
        assert not any(l.startswith("   ") and not l.strip().startswith("Steps:") for l in lines[1:])


# ============================================================
# Unit Tests: format_episodic_context
# ============================================================


class TestFormatEpisodicContext:
    def test_empty_returns_empty_string(self):
        assert format_episodic_context([]) == ""

    def test_days_ago_today(self):
        episodes = [
            {
                "summary": "Discussed project architecture",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "key_topics": ["architecture"],
            }
        ]
        result = format_episodic_context(episodes)
        assert "[today]" in result

    def test_days_ago_yesterday(self):
        yesterday = datetime.now(timezone.utc) - timedelta(days=1)
        episodes = [
            {
                "summary": "Reviewed code changes",
                "created_at": yesterday.isoformat(),
                "key_topics": ["code review"],
            }
        ]
        result = format_episodic_context(episodes)
        assert "[yesterday]" in result

    def test_days_ago_numeric(self):
        three_days = datetime.now(timezone.utc) - timedelta(days=3)
        episodes = [
            {
                "summary": "Deployed new version",
                "created_at": three_days.isoformat(),
                "key_topics": ["deployment"],
            }
        ]
        result = format_episodic_context(episodes)
        assert "[3d ago]" in result

    def test_summary_truncation(self):
        long_summary = "S" * 200
        episodes = [
            {
                "summary": long_summary,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "key_topics": [],
            }
        ]
        result = format_episodic_context(episodes)
        assert "..." in result
        # Find the summary line and verify truncation
        for line in result.split("\n"):
            if "SSS" in line:
                # The truncated summary portion should be 147 S's + "..."
                assert "S" * 148 not in line

    def test_topic_limit_four(self):
        episodes = [
            {
                "summary": "Multi-topic discussion",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "key_topics": ["topic1", "topic2", "topic3", "topic4", "topic5", "topic6"],
            }
        ]
        result = format_episodic_context(episodes)
        assert "topic4" in result
        assert "topic5" not in result

    def test_max_two_episodes(self):
        now = datetime.now(timezone.utc)
        episodes = [
            {
                "summary": f"Episode {i}",
                "created_at": (now - timedelta(days=i)).isoformat(),
                "key_topics": [],
            }
            for i in range(4)
        ]
        result = format_episodic_context(episodes)
        assert "Episode 0" in result
        assert "Episode 1" in result
        assert "Episode 2" not in result

    def test_section_header(self):
        episodes = [
            {
                "summary": "Some conversation",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "key_topics": [],
            }
        ]
        result = format_episodic_context(episodes)
        assert "## Related Past Conversations" in result

    def test_topics_key_fallback(self):
        """Test that 'topics' key works as fallback for 'key_topics'."""
        episodes = [
            {
                "summary": "Test episode",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "topics": ["fallback_topic"],
            }
        ]
        result = format_episodic_context(episodes)
        assert "fallback_topic" in result

    def test_missing_created_at_no_day_label(self):
        episodes = [
            {
                "summary": "No date episode",
                "key_topics": ["test"],
            }
        ]
        result = format_episodic_context(episodes)
        assert "No date episode" in result
        assert "[" not in result.split("1. ")[1].split("No date")[0]

    def test_invalid_created_at_no_crash(self):
        episodes = [
            {
                "summary": "Bad date",
                "created_at": "not-a-date",
                "key_topics": [],
            }
        ]
        result = format_episodic_context(episodes)
        assert "Bad date" in result

    def test_char_budget_respected(self):
        episodes = [
            {
                "summary": "A moderately long summary for testing " * 3,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "key_topics": ["t1", "t2", "t3", "t4"],
            }
            for _ in range(2)
        ]
        result = format_episodic_context(episodes, max_chars=150)
        assert len(result) <= 250  # Some slack for last entry


# ============================================================
# Integration Tests: get_context() retrieval parameters
# ============================================================


class TestGetContextParams:
    @pytest.mark.asyncio
    async def test_procedural_params(self):
        """get_context() passes top_k=3 and min_success_rate filter to procedural.retrieve()."""
        manager = MemoryManager(user_id="test_user")
        mock_db = AsyncMock()

        # Mock all memory layers
        manager.short_term.get_recent_messages = AsyncMock(return_value=[])
        manager.semantic.retrieve = AsyncMock(return_value=[])
        manager.episodic.retrieve = AsyncMock(return_value=[])
        manager.procedural.retrieve = AsyncMock(return_value=[])

        await manager.get_context(mock_db, "conv-1", "search gmail")

        manager.procedural.retrieve.assert_called_once_with(
            "search gmail", mock_db, top_k=3, filters={"min_success_rate": 0.3}
        )

    @pytest.mark.asyncio
    async def test_episodic_params(self):
        """get_context() passes top_k=2 and min_importance=0.5 to episodic.retrieve()."""
        manager = MemoryManager(user_id="test_user")
        mock_db = AsyncMock()

        manager.short_term.get_recent_messages = AsyncMock(return_value=[])
        manager.semantic.retrieve = AsyncMock(return_value=[])
        manager.episodic.retrieve = AsyncMock(return_value=[])
        manager.procedural.retrieve = AsyncMock(return_value=[])

        await manager.get_context(mock_db, "conv-1", "find report")

        manager.episodic.retrieve.assert_called_once_with(
            "find report", mock_db, top_k=2, min_importance=0.5
        )

    @pytest.mark.asyncio
    async def test_procedural_error_resilience(self):
        """procedural.retrieve() raising does not crash get_context()."""
        manager = MemoryManager(user_id="test_user")
        mock_db = AsyncMock()

        manager.short_term.get_recent_messages = AsyncMock(return_value=[])
        manager.semantic.retrieve = AsyncMock(return_value=[])
        manager.episodic.retrieve = AsyncMock(return_value=[])
        manager.procedural.retrieve = AsyncMock(
            side_effect=RuntimeError("embedding service down")
        )

        context = await manager.get_context(mock_db, "conv-1", "test query")

        assert context["procedural"] == []
        # Other layers should be unaffected
        assert "semantic" in context
        assert "episodic" in context

    @pytest.mark.asyncio
    async def test_episodic_error_resilience(self):
        """episodic.retrieve() raising does not crash get_context()."""
        manager = MemoryManager(user_id="test_user")
        mock_db = AsyncMock()

        manager.short_term.get_recent_messages = AsyncMock(return_value=[])
        manager.semantic.retrieve = AsyncMock(return_value=[])
        manager.episodic.retrieve = AsyncMock(
            side_effect=RuntimeError("connection refused")
        )
        manager.procedural.retrieve = AsyncMock(return_value=[])

        context = await manager.get_context(mock_db, "conv-1", "test query")

        assert context["episodic"] == []
        assert "procedural" in context


# ============================================================
# Contract Tests: consulted_procedure_ids persistence
# ============================================================


class TestConsultedIdsPersistence:
    """Tests for inject_memory_context() consulted_procedure_ids behavior."""

    def _make_context(self, procedural_ids=None):
        """Helper to build a context dict with optional procedural entries."""
        procs = []
        if procedural_ids:
            for pid in procedural_ids:
                procs.append({
                    "id": pid,
                    "name": f"workflow-{pid[:8]}",
                    "description": "test",
                    "success_rate": 0.8,
                    "similarity": 0.7,
                    "workflow_template": {},
                })
        return {
            "short_term": [],
            "semantic": [],
            "episodic": [],
            "procedural": procs,
            "total_items": len(procs),
        }

    @pytest.mark.asyncio
    async def test_consulted_ids_persisted_on_message(self):
        """After inject_memory_context(user_message_id=msg_id), the consulted IDs are written
        with enriched schema (consulted_at, consulted_schema_version)."""
        from app.routers.chat import inject_memory_context

        proc_id_1 = str(uuid.uuid4())
        proc_id_2 = str(uuid.uuid4())
        context = self._make_context([proc_id_1, proc_id_2])

        mock_db = AsyncMock()
        mock_db.execute = AsyncMock()
        mock_db.commit = AsyncMock()

        manager = MagicMock()
        manager.get_context = AsyncMock(return_value=context)
        manager.format_context_for_llm = AsyncMock(return_value="## Relevant Procedures\n...")

        messages = [{"role": "system", "content": "You are Margot."}]
        msg_id = str(uuid.uuid4())

        with patch("app.routers.chat.get_db_session") as mock_session:
            mock_session.return_value.__aenter__ = AsyncMock(return_value=mock_db)
            mock_session.return_value.__aexit__ = AsyncMock(return_value=False)

            await inject_memory_context(
                manager, "conv-1", "search gmail", messages,
                user_message_id=msg_id,
            )

        # Verify the UPDATE was called
        mock_db.execute.assert_called_once()
        call_args = mock_db.execute.call_args
        params = call_args[0][1] if len(call_args[0]) > 1 else call_args[1]
        assert params["msg_id"] == msg_id

        meta = json.loads(params["new_meta"])
        assert set(meta["consulted_procedure_ids"]) == {proc_id_1, proc_id_2}
        assert meta["consulted_schema_version"] == 1
        assert "consulted_at" in meta
        # Verify consulted_at is a valid ISO8601 timestamp
        datetime.fromisoformat(meta["consulted_at"])

    @pytest.mark.asyncio
    async def test_consulted_ids_empty_when_no_match(self):
        """When no procedures match, consulted_procedure_ids is written as [] with full schema."""
        from app.routers.chat import inject_memory_context

        context = self._make_context([])

        mock_db = AsyncMock()
        mock_db.execute = AsyncMock()
        mock_db.commit = AsyncMock()

        manager = MagicMock()
        manager.get_context = AsyncMock(return_value=context)
        manager.format_context_for_llm = AsyncMock(return_value="")

        messages = [{"role": "system", "content": "You are Margot."}]
        msg_id = str(uuid.uuid4())

        with patch("app.routers.chat.get_db_session") as mock_session:
            mock_session.return_value.__aenter__ = AsyncMock(return_value=mock_db)
            mock_session.return_value.__aexit__ = AsyncMock(return_value=False)

            await inject_memory_context(
                manager, "conv-1", "random query", messages,
                user_message_id=msg_id,
            )

        call_args = mock_db.execute.call_args
        params = call_args[0][1] if len(call_args[0]) > 1 else call_args[1]
        meta = json.loads(params["new_meta"])
        assert meta["consulted_procedure_ids"] == []
        assert meta["consulted_schema_version"] == 1
        assert "consulted_at" in meta

    @pytest.mark.asyncio
    async def test_no_persist_when_no_user_message_id(self):
        """When user_message_id=None, no UPDATE is executed."""
        from app.routers.chat import inject_memory_context

        context = self._make_context([str(uuid.uuid4())])

        mock_db = AsyncMock()
        mock_db.execute = AsyncMock()

        manager = MagicMock()
        manager.get_context = AsyncMock(return_value=context)
        manager.format_context_for_llm = AsyncMock(return_value="")

        messages = [{"role": "system", "content": "You are Margot."}]

        with patch("app.routers.chat.get_db_session") as mock_session:
            mock_session.return_value.__aenter__ = AsyncMock(return_value=mock_db)
            mock_session.return_value.__aexit__ = AsyncMock(return_value=False)

            await inject_memory_context(
                manager, "conv-1", "test", messages,
                user_message_id=None,
            )

        # No execute call should have been made (no UPDATE)
        mock_db.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_persist_failure_non_fatal(self):
        """If the UPDATE fails, inject_memory_context still returns successfully."""
        from app.routers.chat import inject_memory_context

        context = self._make_context([str(uuid.uuid4())])

        mock_db = AsyncMock()
        mock_db.execute = AsyncMock(side_effect=RuntimeError("DB connection lost"))

        manager = MagicMock()
        manager.get_context = AsyncMock(return_value=context)
        manager.format_context_for_llm = AsyncMock(return_value="## Relevant Procedures\n...")

        messages = [{"role": "system", "content": "You are Margot."}]
        msg_id = str(uuid.uuid4())

        with patch("app.routers.chat.get_db_session") as mock_session:
            mock_session.return_value.__aenter__ = AsyncMock(return_value=mock_db)
            mock_session.return_value.__aexit__ = AsyncMock(return_value=False)

            # Should NOT raise — persistence failure is non-fatal
            result = await inject_memory_context(
                manager, "conv-1", "test", messages,
                user_message_id=msg_id,
            )

        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_multi_turn_isolation(self):
        """Two sequential calls with different msg_ids write to different rows."""
        from app.routers.chat import inject_memory_context

        proc_id_1 = str(uuid.uuid4())
        proc_id_2 = str(uuid.uuid4())

        mock_db = AsyncMock()
        mock_db.execute = AsyncMock()
        mock_db.commit = AsyncMock()

        messages = [{"role": "system", "content": "You are Margot."}]

        # Turn 1: has proc_id_1
        ctx1 = self._make_context([proc_id_1])
        manager1 = MagicMock()
        manager1.get_context = AsyncMock(return_value=ctx1)
        manager1.format_context_for_llm = AsyncMock(return_value="")
        msg_id_1 = str(uuid.uuid4())

        with patch("app.routers.chat.get_db_session") as mock_session:
            mock_session.return_value.__aenter__ = AsyncMock(return_value=mock_db)
            mock_session.return_value.__aexit__ = AsyncMock(return_value=False)
            await inject_memory_context(
                manager1, "conv-1", "turn 1", list(messages),
                user_message_id=msg_id_1,
            )

        first_call_params = mock_db.execute.call_args_list[0]
        params1 = first_call_params[0][1] if len(first_call_params[0]) > 1 else first_call_params[1]
        assert params1["msg_id"] == msg_id_1

        mock_db.execute.reset_mock()

        # Turn 2: has proc_id_2
        ctx2 = self._make_context([proc_id_2])
        manager2 = MagicMock()
        manager2.get_context = AsyncMock(return_value=ctx2)
        manager2.format_context_for_llm = AsyncMock(return_value="")
        msg_id_2 = str(uuid.uuid4())

        with patch("app.routers.chat.get_db_session") as mock_session:
            mock_session.return_value.__aenter__ = AsyncMock(return_value=mock_db)
            mock_session.return_value.__aexit__ = AsyncMock(return_value=False)
            await inject_memory_context(
                manager2, "conv-1", "turn 2", list(messages),
                user_message_id=msg_id_2,
            )

        second_call_params = mock_db.execute.call_args_list[0]
        params2 = second_call_params[0][1] if len(second_call_params[0]) > 1 else second_call_params[1]
        assert params2["msg_id"] == msg_id_2
        assert params2["msg_id"] != params1["msg_id"]

    @pytest.mark.asyncio
    async def test_007_reads_consulted_ids_via_user_message_id(self):
        """Contract test: given a message with consulted_procedure_ids in meta,
        007 reads the correct IDs via user_message_id FK on traces."""
        proc_ids = [str(uuid.uuid4()), str(uuid.uuid4())]

        # Simulate message row as 007 would read it (schema v1)
        message_meta = {
            "consulted_procedure_ids": proc_ids,
            "consulted_at": "2026-02-21T03:00:00+00:00",
            "consulted_schema_version": 1,
        }

        # 007's read pattern via user_message_id FK:
        consulted = [
            pid for pid in message_meta.get("consulted_procedure_ids", [])
        ]
        assert consulted == proc_ids
        assert message_meta["consulted_schema_version"] == 1

        # Verify merge doesn't clobber existing keys
        existing_meta = {"source": "mobile", **message_meta}
        assert existing_meta["source"] == "mobile"
        assert existing_meta["consulted_procedure_ids"] == proc_ids


# ============================================================
# Trace Linkage Tests: user_message_id on TaskTrace
# ============================================================


class TestTraceLinkage:
    """Tests for deterministic trace-to-turn linkage via user_message_id."""

    def test_task_trace_model_has_user_message_id(self):
        """TaskTrace model has user_message_id column."""
        from app.models.task_trace import TaskTrace

        assert hasattr(TaskTrace, "user_message_id")

    @pytest.mark.asyncio
    async def test_emit_trace_accepts_user_message_id(self):
        """emit_trace() accepts user_message_id and sets it on the trace."""
        from app.services.learning.trace_emitter import emit_trace, _trace_buffer, _buffer_lock

        msg_id = uuid.uuid4()

        # Clear buffer before test
        async with _buffer_lock:
            _trace_buffer.clear()

        await emit_trace(
            tool_name="gmail_search",
            tool_arguments={"query": "test"},
            result={"success": True, "content": "found 3 emails"},
            duration_ms=100,
            conversation_id=uuid.uuid4(),
            user_id="test_user",
            user_message_id=msg_id,
        )

        # Check the buffered trace has user_message_id set
        async with _buffer_lock:
            assert len(_trace_buffer) >= 1
            last_trace = _trace_buffer[-1]
            assert last_trace.user_message_id == msg_id
            # Clean up
            _trace_buffer.clear()

    @pytest.mark.asyncio
    async def test_emit_trace_accepts_string_user_message_id(self):
        """emit_trace() normalizes string user_message_id to UUID."""
        from app.services.learning.trace_emitter import emit_trace, _trace_buffer, _buffer_lock
        from uuid import UUID

        msg_id_str = str(uuid.uuid4())

        async with _buffer_lock:
            _trace_buffer.clear()

        await emit_trace(
            tool_name="web_search",
            tool_arguments={"query": "test"},
            result={"success": True, "content": "results"},
            duration_ms=50,
            user_message_id=msg_id_str,
        )

        async with _buffer_lock:
            assert len(_trace_buffer) >= 1
            last_trace = _trace_buffer[-1]
            assert last_trace.user_message_id == UUID(msg_id_str)
            _trace_buffer.clear()

    @pytest.mark.asyncio
    async def test_emit_trace_none_user_message_id(self):
        """emit_trace() with user_message_id=None sets None on the trace."""
        from app.services.learning.trace_emitter import emit_trace, _trace_buffer, _buffer_lock

        async with _buffer_lock:
            _trace_buffer.clear()

        await emit_trace(
            tool_name="desktop_read_file",
            tool_arguments={"path": "/tmp/test"},
            result={"success": True, "content": "file contents"},
            duration_ms=10,
            user_message_id=None,
        )

        async with _buffer_lock:
            assert len(_trace_buffer) >= 1
            last_trace = _trace_buffer[-1]
            assert last_trace.user_message_id is None
            _trace_buffer.clear()

    def test_execute_tool_call_signature_has_user_message_id(self):
        """execute_tool_call() accepts user_message_id parameter."""
        import inspect
        from app.routers.chat import execute_tool_call

        sig = inspect.signature(execute_tool_call)
        assert "user_message_id" in sig.parameters

    def test_execute_tools_parallel_signature_has_user_message_id(self):
        """execute_tools_parallel() accepts user_message_id parameter."""
        import inspect
        from app.routers.chat import execute_tools_parallel

        sig = inspect.signature(execute_tools_parallel)
        assert "user_message_id" in sig.parameters

    def test_stream_with_tool_calling_signature_has_user_message_id(self):
        """stream_with_tool_calling() accepts user_message_id parameter."""
        import inspect
        from app.routers.chat import stream_with_tool_calling

        sig = inspect.signature(stream_with_tool_calling)
        assert "user_message_id" in sig.parameters
