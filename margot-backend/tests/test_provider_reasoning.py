"""Tests for native OpenRouter provider reasoning extraction and trace persistence.

Covers:
- Adapter streaming: reasoning_text vs reasoning_details priority
- Adapter streaming: neither field present (no-op)
- Adapter non-streaming: dict-style and object-style details
- Trace handler: accumulation, finalization, append dedup
"""

import pytest

from app.services.models.adapters.openrouter_chat import OpenRouterChatAdapter
from app.services.trace import (
    create_execution_trace,
    generate_trace_id,
    record_trace_event,
)
from app.routers.chat import build_tool_turn_assistant_msg


# ---------------------------------------------------------------------------
# Helpers: mock SDK objects
# ---------------------------------------------------------------------------


def _make_chunk(
    *,
    content=None,
    reasoning=None,
    reasoning_details=None,
    finish_reason=None,
    reasoning_opaque=None,
    reasoning_text_field=None,
    reasoning_content=None,
    usage=None,
):
    """Build a mock OpenAI-SDK-style streaming chunk."""

    class _Delta:
        pass

    delta = _Delta()
    delta.content = content
    delta.tool_calls = None
    if reasoning is not None:
        delta.reasoning = reasoning
    if reasoning_details is not None:
        delta.reasoning_details = reasoning_details
    if reasoning_opaque is not None:
        delta.reasoning_opaque = reasoning_opaque
    if reasoning_text_field is not None:
        delta.reasoning_text = reasoning_text_field
    if reasoning_content is not None:
        delta.reasoning_content = reasoning_content

    class _Choice:
        pass

    choice = _Choice()
    choice.delta = delta
    choice.finish_reason = finish_reason

    class _Chunk:
        choices = [choice]

    chunk = _Chunk()
    if usage is not None:
        chunk.usage = usage
    return chunk


def _make_detail_obj(**kwargs):
    """Build a mock SDK reasoning-detail object (attribute access)."""

    class _Detail:
        pass

    obj = _Detail()
    for attr in (
        "type",
        "text",
        "summary",
        "data",
        "signature",
        "encrypted",
        "id",
        "index",
        "format",
    ):
        setattr(obj, attr, kwargs.get(attr))
    return obj


# ===================================================================
# Adapter — streaming (_normalize_chunk)
# ===================================================================


class TestNormalizeChunkReasoning:
    def test_reasoning_text_only(self):
        chunk = _make_chunk(reasoning="thinking...")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_text == "thinking..."
        assert norm.reasoning_details is None

    def test_reasoning_details_only(self):
        detail = _make_detail_obj(type="reasoning.text", text="detailed thought")
        chunk = _make_chunk(reasoning_details=[detail])
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_text is None
        assert len(norm.reasoning_details) == 1
        assert norm.reasoning_details[0]["type"] == "reasoning.text"
        assert norm.reasoning_details[0]["text"] == "detailed thought"

    def test_both_present_details_take_priority(self):
        detail = _make_detail_obj(type="reasoning.text", text="from details")
        chunk = _make_chunk(reasoning="from plain", reasoning_details=[detail])
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_text is None, "plain reasoning should be suppressed"
        assert norm.reasoning_details is not None

    def test_neither_present_noop(self):
        chunk = _make_chunk(content="hello")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_text is None
        assert norm.reasoning_details is None
        assert norm.content_delta == "hello"

    def test_empty_reasoning_string_ignored(self):
        chunk = _make_chunk(reasoning="")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_text is None

    def test_empty_details_list_ignored(self):
        chunk = _make_chunk(reasoning_details=[])
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_details is None
        # Falls back to plain reasoning if present
        chunk2 = _make_chunk(reasoning="fallback", reasoning_details=[])
        norm2 = OpenRouterChatAdapter._normalize_chunk(chunk2)
        assert norm2.reasoning_text == "fallback"

    def test_encrypted_only_detail_dropped_for_replay_safety(self):
        """Opaque-only details (no readable text) are dropped by sanitization."""
        detail = _make_detail_obj(type="reasoning.encrypted", encrypted="abc123")
        chunk = _make_chunk(reasoning_details=[detail])
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_details is None

    def test_multiple_details(self):
        d1 = _make_detail_obj(type="reasoning.text", text="step 1")
        d2 = _make_detail_obj(type="reasoning.summary", summary="overview")
        chunk = _make_chunk(reasoning_details=[d1, d2])
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert len(norm.reasoning_details) == 2


# ===================================================================
# Adapter — non-streaming (_normalize_result)
# ===================================================================


class TestNormalizeResultReasoning:
    def test_dict_style_details(self):
        result = {
            "content": "answer",
            "finish_reason": "stop",
            "usage": {},
            "model": "test",
            "reasoning_details": [{"type": "reasoning.text", "text": "thought"}],
        }
        norm = OpenRouterChatAdapter._normalize_result(result)
        assert norm.reasoning_text is None
        assert len(norm.reasoning_details) == 1
        assert norm.reasoning_details[0]["text"] == "thought"

    def test_sdk_object_style_details(self):
        detail = _make_detail_obj(type="reasoning.text", text="sdk thought")
        result = {
            "content": "answer",
            "finish_reason": "stop",
            "usage": {},
            "model": "test",
            "reasoning_details": [detail],
        }
        norm = OpenRouterChatAdapter._normalize_result(result)
        assert norm.reasoning_details[0]["text"] == "sdk thought"

    def test_plain_reasoning_only(self):
        result = {
            "content": "answer",
            "finish_reason": "stop",
            "usage": {},
            "model": "test",
            "reasoning": "plain thought",
        }
        norm = OpenRouterChatAdapter._normalize_result(result)
        assert norm.reasoning_text == "plain thought"
        assert norm.reasoning_details is None

    def test_details_suppress_plain(self):
        result = {
            "content": "answer",
            "finish_reason": "stop",
            "usage": {},
            "model": "test",
            "reasoning": "should be ignored",
            "reasoning_details": [{"type": "reasoning.text", "text": "wins"}],
        }
        norm = OpenRouterChatAdapter._normalize_result(result)
        assert norm.reasoning_text is None
        assert norm.reasoning_details[0]["text"] == "wins"

    def test_neither_present(self):
        result = {
            "content": "answer",
            "finish_reason": "stop",
            "usage": {},
            "model": "test",
        }
        norm = OpenRouterChatAdapter._normalize_result(result)
        assert norm.reasoning_text is None
        assert norm.reasoning_details is None


# ===================================================================
# Trace handler — record_trace_event("provider_reasoning", ...)
# ===================================================================


class TestTraceProviderReasoning:
    def _new_trace(self):
        trace = create_execution_trace(generate_trace_id())
        record_trace_event(trace, "step_start", {"step": 1})
        return trace

    def test_text_accumulation(self):
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "first", "is_partial": True},
        )
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "second", "is_partial": True},
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr["text"] == "first second"
        assert pr["isPartial"] is True

    def test_finalization(self):
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "thinking", "is_partial": True},
        )
        record_trace_event(
            trace, "provider_reasoning", {"step": 1, "is_partial": False}
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr["isPartial"] is False
        assert pr["text"] == "thinking"

    def test_details_accumulation(self):
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [{"type": "reasoning.text", "text": "a"}],
                "is_partial": True,
            },
        )
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [{"type": "reasoning.encrypted", "encrypted": "xyz"}],
                "is_partial": False,
            },
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert len(pr["details"]) == 2
        assert pr["details"][0]["type"] == "reasoning.text"
        assert pr["details"][1]["type"] == "reasoning.encrypted"

    def test_dedup_via_append_reasoning(self):
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "same text", "is_partial": True},
        )
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "same text", "is_partial": True},
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr["text"] == "same text", "duplicate text should not be appended"

    def test_no_step_is_noop(self):
        trace = create_execution_trace(generate_trace_id())
        # No steps exist — should not crash
        result = record_trace_event(
            trace, "provider_reasoning", {"step": 1, "text": "orphan"}
        )
        assert result is not None
        assert len(trace["steps"]) == 0

    def test_multi_step_isolation(self):
        trace = create_execution_trace(generate_trace_id())
        record_trace_event(trace, "step_start", {"step": 1})
        record_trace_event(trace, "step_start", {"step": 2})
        record_trace_event(
            trace, "provider_reasoning", {"step": 1, "text": "step1 thought"}
        )
        record_trace_event(
            trace, "provider_reasoning", {"step": 2, "text": "step2 thought"}
        )
        assert trace["steps"][0]["providerReasoning"]["text"] == "step1 thought"
        assert trace["steps"][1]["providerReasoning"]["text"] == "step2 thought"


# ===================================================================
# Compat fields — streaming (_normalize_chunk)
# ===================================================================


class TestCompatFields:
    def test_reasoning_text_compat_field(self):
        """delta.reasoning_text extracted when no delta.reasoning/delta.reasoning_details."""
        chunk = _make_chunk(reasoning_text_field="compat thinking")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_text == "compat thinking"
        assert norm.reasoning_details is None

    def test_reasoning_opaque_extracted(self):
        """delta.reasoning_opaque populates reasoning_opaque."""
        chunk = _make_chunk(reasoning_opaque="opaque-token-abc")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_opaque == "opaque-token-abc"

    def test_reasoning_text_and_opaque_same_chunk(self):
        """Both reasoning_text and reasoning_opaque present on one chunk."""
        chunk = _make_chunk(reasoning="thinking text", reasoning_opaque="opaque-xyz")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_text == "thinking text"
        assert norm.reasoning_opaque == "opaque-xyz"

    def test_reasoning_content_string(self):
        """delta.reasoning_content string fallback."""
        chunk = _make_chunk(reasoning_content="content thinking")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_text == "content thinking"

    def test_details_still_win_over_compat(self):
        """reasoning_details takes priority over compat fields."""
        detail = _make_detail_obj(type="reasoning.text", text="from details")
        chunk = _make_chunk(reasoning_details=[detail], reasoning_text_field="compat")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_details is not None
        assert norm.reasoning_text is None

    def test_reasoning_over_reasoning_text(self):
        """delta.reasoning takes priority over delta.reasoning_text."""
        chunk = _make_chunk(reasoning="primary", reasoning_text_field="compat")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_text == "primary"

    def test_opaque_coexists_with_details(self):
        """Opaque captured alongside reasoning_details."""
        detail = _make_detail_obj(type="reasoning.text", text="thought")
        chunk = _make_chunk(reasoning_details=[detail], reasoning_opaque="opaque-123")
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_details is not None
        assert norm.reasoning_opaque == "opaque-123"


# ===================================================================
# Detail attribute extraction
# ===================================================================


class TestDetailAttributes:
    def test_data_only_detail_dropped_for_replay_safety(self):
        """Opaque detail with only 'data' field is dropped (no readable text)."""
        detail = _make_detail_obj(type="reasoning.encrypted", data="encrypted-payload")
        chunk = _make_chunk(reasoning_details=[detail])
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_details is None

    def test_signature_attribute_extracted(self):
        """Detail with 'signature' field preserved."""
        detail = _make_detail_obj(
            type="reasoning.text", text="hello", signature="sig-abc"
        )
        chunk = _make_chunk(reasoning_details=[detail])
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_details[0]["signature"] == "sig-abc"

    def test_encrypted_only_detail_dropped_for_replay_safety(self):
        """Detail with only 'encrypted' field is dropped (no readable text)."""
        detail = _make_detail_obj(type="reasoning.encrypted", encrypted="legacy-enc")
        chunk = _make_chunk(reasoning_details=[detail])
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_details is None

    def test_dict_detail_passthrough(self):
        """Dict details are preserved as-is without filtering."""
        raw_dict = {
            "type": "reasoning.text",
            "text": "hello",
            "custom_field": "preserved",
        }
        chunk = _make_chunk(reasoning_details=[raw_dict])
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.reasoning_details[0] == raw_dict
        assert norm.reasoning_details[0]["custom_field"] == "preserved"


# ===================================================================
# Usage reasoning_tokens extraction
# ===================================================================


class TestUsageReasoningTokens:
    def test_reasoning_tokens_top_level(self):
        """usage.reasoning_tokens = 134 -> present in normalized usage."""

        class _Usage:
            prompt_tokens = 100
            completion_tokens = 50
            total_tokens = 150
            reasoning_tokens = 134

        chunk = _make_chunk(content="hi", usage=_Usage())
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.usage["reasoning_tokens"] == 134

    def test_reasoning_tokens_from_completion_details(self):
        """completion_tokens_details.reasoning_tokens extracted."""

        class _CTD:
            reasoning_tokens = 88

        class _Usage:
            prompt_tokens = 100
            completion_tokens = 50
            total_tokens = 150
            reasoning_tokens = None
            completion_tokens_details = _CTD()

        chunk = _make_chunk(content="hi", usage=_Usage())
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert norm.usage["reasoning_tokens"] == 88

    def test_no_reasoning_tokens(self):
        """Absent fields -> not in usage dict."""

        class _Usage:
            prompt_tokens = 100
            completion_tokens = 50
            total_tokens = 150

        chunk = _make_chunk(content="hi", usage=_Usage())
        norm = OpenRouterChatAdapter._normalize_chunk(chunk)
        assert "reasoning_tokens" not in norm.usage


# ===================================================================
# Non-streaming compat fields (_normalize_result)
# ===================================================================


class TestNonStreamingCompat:
    def _base_result(self, **extra):
        r = {"content": "answer", "finish_reason": "stop", "usage": {}, "model": "test"}
        r.update(extra)
        return r

    def test_result_reasoning_text_compat(self):
        """Dict with reasoning_text key."""
        norm = OpenRouterChatAdapter._normalize_result(
            self._base_result(reasoning_text="compat")
        )
        assert norm.reasoning_text == "compat"

    def test_result_reasoning_opaque(self):
        """Dict with reasoning_opaque key."""
        norm = OpenRouterChatAdapter._normalize_result(
            self._base_result(reasoning_opaque="opq")
        )
        assert norm.reasoning_opaque == "opq"

    def test_result_reasoning_content(self):
        """Dict with reasoning_content key."""
        norm = OpenRouterChatAdapter._normalize_result(
            self._base_result(reasoning_content="content-thought")
        )
        assert norm.reasoning_text == "content-thought"

    def test_result_reasoning_over_compat(self):
        """Primary reasoning field takes priority over compat."""
        norm = OpenRouterChatAdapter._normalize_result(
            self._base_result(reasoning="primary", reasoning_text="compat")
        )
        assert norm.reasoning_text == "primary"


# ===================================================================
# Trace opaque flag
# ===================================================================


class TestTraceOpaqueFlag:
    def _new_trace(self):
        trace = create_execution_trace(generate_trace_id())
        record_trace_event(trace, "step_start", {"step": 1})
        return trace

    def test_has_opaque_flag_set(self):
        """provider_reasoning event with has_opaque: True sets flag."""
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "has_opaque": True, "is_partial": True},
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr["hasOpaque"] is True

    def test_has_opaque_with_text(self):
        """Opaque flag + displayable text coexist."""
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "visible", "is_partial": True},
        )
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "has_opaque": True, "is_partial": False},
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr["text"] == "visible"
        assert pr["hasOpaque"] is True
        assert pr["isPartial"] is False

    def test_no_opaque_flag_default(self):
        """Default: hasOpaque is False when not set."""
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "thought", "is_partial": True},
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr.get("hasOpaque") is False


# ===================================================================
# Tool-turn reasoning preservation (assistant message assembly)
# ===================================================================


class TestToolTurnPreservation:
    """Tests for reasoning preservation in assembled assistant messages.

    Exercises the actual build_tool_turn_assistant_msg helper from chat.py,
    not a mirror — so this is router-level verified.
    """

    def test_reasoning_details_preserved_in_assistant_msg(self):
        """Assembled assistant message includes reasoning_details and all tool_calls."""
        tool_calls = [
            {
                "id": "tc1",
                "function": {"name": "search_web", "arguments": '{"q":"test"}'},
            },
            {
                "id": "tc2",
                "function": {"name": "read_file", "arguments": '{"path":"/tmp"}'},
            },
        ]
        details = [{"type": "reasoning.text", "text": "step 1"}]
        msg = build_tool_turn_assistant_msg(tool_calls, "", details)
        assert "reasoning_details" in msg
        assert msg["reasoning_details"] == details
        assert "reasoning" not in msg
        assert len(msg["tool_calls"]) == 2

    def test_reasoning_text_preserved_as_reasoning_field(self):
        """Reasoning text uses 'reasoning' field (not 'reasoning_text')."""
        tool_calls = [
            {"id": "tc1", "function": {"name": "search_web", "arguments": "{}"}}
        ]
        msg = build_tool_turn_assistant_msg(tool_calls, "thinking about this", [])
        assert msg["reasoning"] == "thinking about this"
        assert "reasoning_text" not in msg
        assert "reasoning_details" not in msg

    def test_no_reasoning_no_extra_fields(self):
        """No reasoning -> assistant message has no reasoning fields."""
        tool_calls = [
            {"id": "tc1", "function": {"name": "search_web", "arguments": "{}"}}
        ]
        msg = build_tool_turn_assistant_msg(tool_calls, "", [])
        assert "reasoning" not in msg
        assert "reasoning_details" not in msg
        assert "reasoning_text" not in msg

    def test_details_preferred_over_text(self):
        """When both present, reasoning_details wins."""
        tool_calls = [
            {"id": "tc1", "function": {"name": "search_web", "arguments": "{}"}}
        ]
        details = [{"type": "reasoning.text", "text": "detail"}]
        msg = build_tool_turn_assistant_msg(tool_calls, "plain text", details)
        assert "reasoning_details" in msg
        assert "reasoning" not in msg


# ===================================================================
# Trace persistence: text extraction from reasoning detail objects
# ===================================================================


class TestTraceDetailTextExtraction:
    """Verifies that record_trace_event extracts readable text from
    reasoning.text and reasoning.summary detail objects — the fix for
    the persistence gap where live streaming showed readable reasoning
    but restored traces degraded to 'redacted' notices.
    """

    def _new_trace(self):
        trace = create_execution_trace(generate_trace_id())
        record_trace_event(trace, "step_start", {"step": 1})
        return trace

    def test_text_extracted_from_reasoning_text_detail(self):
        """reasoning.text detail → providerReasoning.text populated."""
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [{"type": "reasoning.text", "text": "model is thinking"}],
                "is_partial": True,
            },
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr["text"] == "model is thinking"
        assert len(pr["details"]) == 1

    def test_text_extracted_from_reasoning_summary_detail(self):
        """reasoning.summary detail → providerReasoning.text populated."""
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [{"type": "reasoning.summary", "summary": "high-level overview"}],
                "is_partial": True,
            },
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr["text"] == "high-level overview"

    def test_mixed_details_text_and_encrypted(self):
        """reasoning.text + reasoning.encrypted → text extracted, encrypted preserved."""
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [
                    {"type": "reasoning.text", "text": "readable part"},
                    {"type": "reasoning.encrypted", "data": "opaque-payload"},
                ],
                "is_partial": False,
            },
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr["text"] == "readable part"
        assert len(pr["details"]) == 2
        assert pr["isPartial"] is False

    def test_encrypted_only_no_text_extracted(self):
        """Only reasoning.encrypted details → text stays empty."""
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [{"type": "reasoning.encrypted", "data": "secret"}],
                "is_partial": True,
            },
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert pr["text"] == ""
        assert len(pr["details"]) == 1

    def test_multiple_text_details_concatenated(self):
        """Multiple reasoning.text details across events → concatenated."""
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [{"type": "reasoning.text", "text": "first thought"}],
                "is_partial": True,
            },
        )
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [{"type": "reasoning.text", "text": "second thought"}],
                "is_partial": True,
            },
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert "first thought" in pr["text"]
        assert "second thought" in pr["text"]
        assert len(pr["details"]) == 2

    def test_text_from_details_coexists_with_direct_text(self):
        """Direct text events + detail text events → both contribute to text."""
        trace = self._new_trace()
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "direct text", "is_partial": True},
        )
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [{"type": "reasoning.text", "text": "detail text"}],
                "is_partial": True,
            },
        )
        pr = trace["steps"][0]["providerReasoning"]
        assert "direct text" in pr["text"]
        assert "detail text" in pr["text"]


# ===================================================================
# End-to-end persistence lifecycle
# ===================================================================


class TestTracePersistenceLifecycle:
    """Tests the full trace lifecycle: create → accumulate → finalize → verify.

    Exercises the highest realistic persistence boundary: the persisted trace
    dict that gets stored in message.metadata["trace"]. The actual PostgreSQL
    write is a simple JSONB insert — what matters is the shape of the dict.
    """

    def test_full_lifecycle_with_provider_reasoning_details(self):
        """Simulate a single-step ReAct iteration with reasoning.text details.

        Verifies the trace dict that would be stored has readable text.
        """
        trace = create_execution_trace(generate_trace_id())

        # Step 1 starts
        record_trace_event(trace, "step_start", {"step": 1})

        # Provider sends reasoning details (text + encrypted)
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [
                    {"type": "reasoning.text", "text": "Let me analyze this query"},
                    {"type": "reasoning.encrypted", "data": "enc-payload-xyz"},
                ],
                "is_partial": True,
            },
        )

        # More reasoning text arrives
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [
                    {"type": "reasoning.text", "text": "and search for relevant data"},
                ],
                "is_partial": True,
            },
        )

        # Finalize reasoning
        record_trace_event(
            trace, "provider_reasoning", {"step": 1, "is_partial": False}
        )

        # Tool call and completion
        record_trace_event(
            trace,
            "tool_start",
            {
                "step": 1,
                "call_id": "tc_test1",
                "tool_name": "search_web",
                "display_name": "Web Search",
                "category": "search",
                "input_summary": 'Searching: "test"',
            },
        )
        record_trace_event(
            trace,
            "tool_complete",
            {
                "call_id": "tc_test1",
                "output_summary": "Found 5 results",
                "output_type": "text",
                "duration_ms": 1200,
            },
        )
        record_trace_event(
            trace, "step_complete", {"step": 1, "has_more": False}
        )

        # Verify the trace shape that would be persisted
        assert trace["status"] == "complete"
        step = trace["steps"][0]
        assert step["status"] == "complete"

        pr = step["providerReasoning"]
        assert "Let me analyze this query" in pr["text"]
        assert "and search for relevant data" in pr["text"]
        assert pr["isPartial"] is False
        assert len(pr["details"]) == 3  # 2 text + 1 encrypted
        assert any(d["type"] == "reasoning.encrypted" for d in pr["details"])

        # Tool call data preserved
        assert len(step["toolCalls"]) == 1
        assert step["toolCalls"][0]["status"] == "success"

    def test_full_lifecycle_plain_reasoning_text(self):
        """Provider sends plain reasoning (delta.reasoning) — simpler path."""
        trace = create_execution_trace(generate_trace_id())
        record_trace_event(trace, "step_start", {"step": 1})

        # Direct text (from chunk.reasoning_text)
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "Analyzing the request.", "is_partial": True},
        )
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "text": "I need to search.", "is_partial": True},
        )
        record_trace_event(
            trace, "provider_reasoning", {"step": 1, "is_partial": False}
        )
        record_trace_event(
            trace, "step_complete", {"step": 1, "has_more": False}
        )

        pr = trace["steps"][0]["providerReasoning"]
        assert "Analyzing the request." in pr["text"]
        assert "I need to search." in pr["text"]
        assert pr["isPartial"] is False
        assert len(pr["details"]) == 0

    def test_opaque_only_no_readable_text(self):
        """Provider sends only opaque reasoning — text stays empty."""
        trace = create_execution_trace(generate_trace_id())
        record_trace_event(trace, "step_start", {"step": 1})

        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 1, "has_opaque": True, "is_partial": True},
        )
        record_trace_event(
            trace, "provider_reasoning", {"step": 1, "is_partial": False}
        )
        record_trace_event(
            trace, "step_complete", {"step": 1, "has_more": False}
        )

        pr = trace["steps"][0]["providerReasoning"]
        assert pr["text"] == ""
        assert pr["hasOpaque"] is True
        assert pr["isPartial"] is False

    def test_multi_step_reasoning_preserved(self):
        """Two ReAct iterations — each step has independent reasoning."""
        trace = create_execution_trace(generate_trace_id())

        # Step 1
        record_trace_event(trace, "step_start", {"step": 1})
        record_trace_event(
            trace,
            "provider_reasoning",
            {
                "step": 1,
                "details": [{"type": "reasoning.text", "text": "step 1 thinking"}],
                "is_partial": True,
            },
        )
        record_trace_event(
            trace, "provider_reasoning", {"step": 1, "is_partial": False}
        )
        record_trace_event(
            trace, "step_complete", {"step": 1, "has_more": True}
        )

        # Step 2
        record_trace_event(trace, "step_start", {"step": 2})
        record_trace_event(
            trace,
            "provider_reasoning",
            {"step": 2, "text": "step 2 direct text", "is_partial": True},
        )
        record_trace_event(
            trace, "provider_reasoning", {"step": 2, "is_partial": False}
        )
        record_trace_event(
            trace, "step_complete", {"step": 2, "has_more": False}
        )

        assert trace["steps"][0]["providerReasoning"]["text"] == "step 1 thinking"
        assert trace["steps"][1]["providerReasoning"]["text"] == "step 2 direct text"
        assert trace["status"] == "complete"
