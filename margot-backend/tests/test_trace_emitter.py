"""Tests for the universal trace emitter (LOBSTER3-001).

Covers: outcome classification, buffer/flush mechanics, correlation map,
concurrency safety, and user_id normalization.
"""

import asyncio
import time
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.learning.trace_emitter import (
    classify_outcome,
    emit_trace,
    flush_traces,
    persist_trace,
    register_trace_id,
    get_trace_id,
    clear_correlation,
    update_trace_summarizer_fields,
    _trace_buffer,
    _trace_correlation,
    _conversation_tool_calls,
    _TRACE_BUFFER_MAX,
)
from app.models.task_trace import TaskTrace


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_module_state():
    """Reset module-level state between tests."""
    import app.services.learning.trace_emitter as mod

    mod._trace_buffer.clear()
    mod._trace_correlation.clear()
    mod._conversation_tool_calls.clear()
    yield
    mod._trace_buffer.clear()
    mod._trace_correlation.clear()
    mod._conversation_tool_calls.clear()


# ---------------------------------------------------------------------------
# classify_outcome
# ---------------------------------------------------------------------------


class TestClassifyOutcome:
    def test_success(self):
        result = {
            "success": True,
            "content": "Here are 10 search results with lots of content to exceed the 50 char threshold for data tools",
        }
        assert classify_outcome("search_web", result) == "success"

    def test_error_from_success_false(self):
        result = {"success": False, "content": "Something went wrong"}
        assert classify_outcome("search_web", result) == "error"

    def test_error_from_nested_success_false_content(self):
        result = {
            "success": True,
            "content": '{"success": false, "error": "Requested entity was not found"}',
        }
        assert classify_outcome("gcloud_sheets_get_values", result) == "error"

    def test_error_from_markdown_wrapped_nested_success_false(self):
        result = {
            "success": True,
            "content": '### Result\n```json\n{"success": false, "error": "Invalid range"}\n```',
        }
        assert classify_outcome("gcloud_sheets_update_values", result) == "error"

    def test_error_from_rate_limit(self):
        result = {"success": True, "content": "Rate limit exceeded, try again later"}
        assert classify_outcome("gcloud_run_report", result) == "error"

    def test_error_from_403(self):
        result = {"success": True, "content": "Error 403: Access denied"}
        assert classify_outcome("github_get_file", result) == "error"

    def test_error_from_permission_denied(self):
        result = {"success": True, "content": "Permission denied for this resource"}
        assert classify_outcome("gcloud_run_report", result) == "error"

    def test_empty_none(self):
        assert classify_outcome("search_web", None) == "empty"

    def test_empty_results_array(self):
        result = {"success": True, "content": '{"results": []}'}
        assert classify_outcome("search_web", result) == "empty"

    def test_empty_blank_content(self):
        result = {"success": True, "content": ""}
        assert classify_outcome("search_web", result) == "empty"

    def test_empty_null_string(self):
        result = {"success": True, "content": "null"}
        assert classify_outcome("search_web", result) == "empty"

    def test_partial_small_gcloud(self):
        result = {"success": True, "content": "OK"}
        assert classify_outcome("gcloud_run_report", result) == "partial"

    def test_success_small_non_data_tool(self):
        """Small results for non-data tools should still be 'success'."""
        result = {"success": True, "content": "File created successfully"}
        assert classify_outcome("write_file", result) == "success"

    def test_empty_json_object(self):
        result = {"success": True, "content": "{}"}
        assert classify_outcome("search_web", result) == "empty"

    def test_empty_json_array(self):
        result = {"success": True, "content": "[]"}
        assert classify_outcome("search_web", result) == "empty"

    def test_success_no_success_key(self):
        """Results without a 'success' key default to success=True."""
        result = {"content": "Here's some data"}
        assert classify_outcome("read_file", result) == "success"


# ---------------------------------------------------------------------------
# emit_trace
# ---------------------------------------------------------------------------


class TestEmitTrace:
    @pytest.mark.asyncio
    async def test_buffers_without_flushing(self):
        """emit_trace should add to buffer, not flush immediately."""
        import app.services.learning.trace_emitter as mod

        with patch.object(mod, "persist_trace", new_callable=AsyncMock) as mock_persist:
            # Make persist_trace just append to buffer (normal behavior)
            async def fake_persist(trace):
                mod._trace_buffer.append(trace)

            mock_persist.side_effect = fake_persist

            await emit_trace(
                tool_name="read_file",
                tool_arguments={"path": "/tmp/test"},
                result={"success": True, "content": "file data"},
                duration_ms=100,
                user_id="test-user",
            )

            mock_persist.assert_called_once()
            assert len(mod._trace_buffer) == 1
            trace = mod._trace_buffer[0]
            assert trace.tool_name == "read_file"
            assert trace.outcome == "success"
            assert trace.duration_ms == 100

    @pytest.mark.asyncio
    async def test_defaults_user_id_to_system(self):
        """user_id=None should be normalized to 'system'."""
        import app.services.learning.trace_emitter as mod

        with patch.object(mod, "persist_trace", new_callable=AsyncMock) as mock_persist:

            async def fake_persist(trace):
                mod._trace_buffer.append(trace)

            mock_persist.side_effect = fake_persist

            await emit_trace(
                tool_name="read_file",
                tool_arguments={"path": "/tmp/test"},
                result={"success": True, "content": "file contents"},
                duration_ms=50,
                user_id=None,
            )

            trace = mod._trace_buffer[0]
            assert trace.user_id == "system"

    @pytest.mark.asyncio
    async def test_heartbeat_source(self):
        """source='heartbeat' with no conversation_id should work."""
        import app.services.learning.trace_emitter as mod

        with patch.object(mod, "persist_trace", new_callable=AsyncMock) as mock_persist:

            async def fake_persist(trace):
                mod._trace_buffer.append(trace)

            mock_persist.side_effect = fake_persist

            await emit_trace(
                tool_name="search_web",
                tool_arguments={"query": "weather"},
                result={"success": True, "content": "sunny"},
                duration_ms=200,
                source="heartbeat",
                conversation_id=None,
                iteration=None,
                user_id="heartbeat-user",
            )

            trace = mod._trace_buffer[0]
            assert trace.source == "heartbeat"
            assert trace.conversation_id is None
            assert trace.iteration is None

    @pytest.mark.asyncio
    async def test_never_raises(self):
        """emit_trace must never propagate exceptions."""
        import app.services.learning.trace_emitter as mod

        with patch.object(mod, "persist_trace", side_effect=RuntimeError("DB down")):
            # Should not raise
            await emit_trace(
                tool_name="search_web",
                tool_arguments={"query": "test"},
                result={"success": True, "content": "ok"},
                duration_ms=10,
            )

    @pytest.mark.asyncio
    async def test_registers_correlation(self):
        """emit_trace with tool_call_id should register correlation."""
        import app.services.learning.trace_emitter as mod

        with patch.object(mod, "persist_trace", new_callable=AsyncMock) as mock_persist:

            async def fake_persist(trace):
                mod._trace_buffer.append(trace)

            mock_persist.side_effect = fake_persist

            conv_id = uuid.uuid4()
            await emit_trace(
                tool_name="search_web",
                tool_arguments={"query": "test"},
                result={"success": True, "content": "ok"},
                duration_ms=10,
                tool_call_id="call_abc123",
                conversation_id=conv_id,
            )

            trace_id = get_trace_id("call_abc123")
            assert trace_id is not None
            assert trace_id == mod._trace_buffer[0].id


# ---------------------------------------------------------------------------
# flush_traces
# ---------------------------------------------------------------------------


class TestFlushTraces:
    @pytest.mark.asyncio
    async def test_batch_insert(self):
        """flush_traces should insert all buffered traces."""
        import app.services.learning.trace_emitter as mod

        conv_id = uuid.uuid4()
        for i in range(3):
            trace = TaskTrace(
                id=uuid.uuid4(),
                tool_name=f"tool_{i}",
                tool_arguments={},
                outcome="success",
                user_id="test",
                source="coordinator",
                conversation_id=conv_id,
                created_at=__import__("datetime").datetime.utcnow(),
            )
            mod._trace_buffer.append(trace)

        mock_session = AsyncMock()
        mock_session.add_all = MagicMock()

        with patch("app.services.learning.trace_emitter.get_db_session") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_session)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await flush_traces()

        assert conv_id in result
        mock_session.add_all.assert_called_once()
        assert len(mock_session.add_all.call_args[0][0]) == 3
        assert len(mod._trace_buffer) == 0

    @pytest.mark.asyncio
    async def test_empty_buffer_returns_empty_set(self):
        """Flushing an empty buffer should return empty set and not call DB."""
        import app.services.learning.trace_emitter as mod

        with patch("app.services.learning.trace_emitter.get_db_session") as mock_get_db:
            result = await flush_traces()

        assert result == set()
        mock_get_db.assert_not_called()

    @pytest.mark.asyncio
    async def test_returns_conversation_ids(self):
        """flush_traces should return the set of unique conversation_ids."""
        import app.services.learning.trace_emitter as mod

        conv1 = uuid.uuid4()
        conv2 = uuid.uuid4()
        for conv_id in [conv1, conv2, conv1, None]:
            trace = TaskTrace(
                id=uuid.uuid4(),
                tool_name="tool",
                tool_arguments={},
                outcome="success",
                user_id="test",
                source="coordinator",
                conversation_id=conv_id,
                created_at=__import__("datetime").datetime.utcnow(),
            )
            mod._trace_buffer.append(trace)

        mock_session = AsyncMock()
        mock_session.add_all = MagicMock()

        with patch("app.services.learning.trace_emitter.get_db_session") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_session)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await flush_traces()

        assert result == {conv1, conv2, None}

    @pytest.mark.asyncio
    async def test_db_failure_restores_buffer(self):
        """If DB insert fails, traces should be put back in buffer."""
        import app.services.learning.trace_emitter as mod

        trace = TaskTrace(
            id=uuid.uuid4(),
            tool_name="tool",
            tool_arguments={},
            outcome="success",
            user_id="test",
            source="coordinator",
            created_at=__import__("datetime").datetime.utcnow(),
        )
        mod._trace_buffer.append(trace)

        with patch("app.services.learning.trace_emitter.get_db_session") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(
                side_effect=RuntimeError("DB connection failed")
            )
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await flush_traces()

        assert result == set()
        assert len(mod._trace_buffer) == 1  # trace restored


# ---------------------------------------------------------------------------
# Correlation map
# ---------------------------------------------------------------------------


class TestCorrelation:
    def test_register_and_get(self):
        trace_id = uuid.uuid4()
        register_trace_id("call_1", trace_id)
        assert get_trace_id("call_1") == trace_id

    def test_get_missing_returns_none(self):
        assert get_trace_id("nonexistent") is None

    def test_clear_only_target_conversation(self):
        conv1 = uuid.uuid4()
        conv2 = uuid.uuid4()
        id1, id2, id3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

        register_trace_id("call_a", id1, conv1)
        register_trace_id("call_b", id2, conv1)
        register_trace_id("call_c", id3, conv2)

        clear_correlation(conv1)

        assert get_trace_id("call_a") is None
        assert get_trace_id("call_b") is None
        assert get_trace_id("call_c") == id3  # conv2 untouched

    def test_parallel_tool_calls_no_collision(self):
        """Multiple tool_call_ids in same conversation shouldn't collide."""
        conv = uuid.uuid4()
        ids = [uuid.uuid4() for _ in range(5)]

        for i, tid in enumerate(ids):
            register_trace_id(f"call_{i}", tid, conv)

        for i, tid in enumerate(ids):
            assert get_trace_id(f"call_{i}") == tid

    def test_clear_nonexistent_conversation_is_safe(self):
        """Clearing a conversation that was never registered should not error."""
        clear_correlation(uuid.uuid4())  # should not raise


# ---------------------------------------------------------------------------
# Summarizer update behavior
# ---------------------------------------------------------------------------


class TestSummarizerUpdate:
    @pytest.mark.asyncio
    async def test_updates_buffered_trace_without_db_call(self):
        """If trace is still buffered, update in-memory and skip DB."""
        import app.services.learning.trace_emitter as mod

        trace_id = uuid.uuid4()
        trace = TaskTrace(
            id=trace_id,
            tool_name="search_web",
            tool_arguments={"query": "test"},
            outcome="success",
            user_id="test",
            source="coordinator",
            was_summarized=False,
            created_at=__import__("datetime").datetime.utcnow(),
        )
        mod._trace_buffer.append(trace)

        with patch("app.services.learning.trace_emitter.get_db_session") as mock_get_db:
            await update_trace_summarizer_fields(
                trace_id,
                was_summarized=True,
                preserved_fields={"kept": ["summary", "key_metrics"]},
            )

        assert getattr(trace, "was_summarized") is True
        assert getattr(trace, "summarizer_preserved_fields") == {
            "kept": ["summary", "key_metrics"]
        }
        mock_get_db.assert_not_called()

    @pytest.mark.asyncio
    async def test_updates_db_when_trace_not_buffered(self):
        """If trace is not in buffer, fallback to DB update."""
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock()

        with patch("app.services.learning.trace_emitter.get_db_session") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_session)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=False)

            await update_trace_summarizer_fields(
                uuid.uuid4(),
                was_summarized=True,
                preserved_fields={"kept": ["summary"]},
            )

        mock_session.execute.assert_called_once()


# ---------------------------------------------------------------------------
# Concurrency
# ---------------------------------------------------------------------------


class TestConcurrency:
    @pytest.mark.asyncio
    async def test_parallel_emit_no_corruption(self):
        """10 concurrent emit_trace calls should not corrupt the buffer."""
        import app.services.learning.trace_emitter as mod

        with patch("app.services.learning.trace_emitter.get_db_session"):
            tasks = []
            for i in range(10):
                tasks.append(
                    emit_trace(
                        tool_name=f"tool_{i}",
                        tool_arguments={"i": i},
                        result={"success": True, "content": f"result_{i}"},
                        duration_ms=i * 10,
                        user_id="test",
                    )
                )
            await asyncio.gather(*tasks)

        assert len(mod._trace_buffer) == 10
        tool_names = {t.tool_name for t in mod._trace_buffer}
        assert len(tool_names) == 10  # all unique


# ---------------------------------------------------------------------------
# Performance
# ---------------------------------------------------------------------------


class TestPerformance:
    @pytest.mark.asyncio
    async def test_emit_trace_under_5ms(self):
        """emit_trace should be fast (buffer append, no I/O)."""
        import app.services.learning.trace_emitter as mod

        with patch.object(mod, "persist_trace", new_callable=AsyncMock):
            start = time.monotonic()
            await emit_trace(
                tool_name="search_web",
                tool_arguments={"query": "test"},
                result={"success": True, "content": "ok"},
                duration_ms=10,
            )
            elapsed_ms = (time.monotonic() - start) * 1000

        assert elapsed_ms < 5, f"emit_trace took {elapsed_ms:.2f}ms, expected <5ms"
