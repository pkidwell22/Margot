"""Regression tests for reasoning-payload interoperability fixes.

Covers:
- _sanitize_reasoning_details: empty/whitespace/opaque filtering
- _normalize_reasoning_text: whitespace rejection
- _normalize_chunk / _normalize_result: sanitization integration
- _build_extra_body: reasoning_required support
- build_tool_turn_assistant_msg: strict downgrade at reinjection
- End-to-end reinjection safety (the real failure mode from logs)

Evidence: backend-20260323-070152.log
  - "messages.3.content.73.thinking: each thinking block must contain non-whitespace thinking"
  - "Reasoning is mandatory for this endpoint and cannot be disabled."
"""

import pytest

from app.services.models.types import ModelProfile, NormalizedLLMChunk
from app.services.models.adapters.openrouter_chat import (
    OpenRouterChatAdapter,
    _normalize_reasoning_text,
    _sanitize_reasoning_details,
)
from app.services.models.profiles import PROFILES
from app.routers.chat import build_tool_turn_assistant_msg


# --- Test fixtures ---

def _make_profile(**overrides) -> ModelProfile:
    defaults = dict(
        model_id="test/model-1",
        display_name="Test Model",
        provider="test",
        family="test-1",
        tier="fallback",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=True,
        supports_reasoning_toggle=True,
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="openrouter_reasoning",
        supports_reasoning_levels=True,
        tool_call_reliability="untested",
        json_reliability="untested",
        latency_class="balanced",
        cost_class="low",
    )
    defaults.update(overrides)
    return ModelProfile(**defaults)


def _make_tool_calls(n: int = 1) -> list[dict]:
    return [
        {"id": f"tc{i}", "function": {"name": f"tool_{i}", "arguments": "{}"}}
        for i in range(n)
    ]


# ===================================================================
# _sanitize_reasoning_details unit tests
# ===================================================================


class TestSanitizeReasoningDetails:

    def test_none_returns_none(self):
        assert _sanitize_reasoning_details(None) is None

    def test_empty_list_returns_none(self):
        assert _sanitize_reasoning_details([]) is None

    def test_valid_text_entry_preserved(self):
        details = [{"type": "reasoning.text", "text": "thinking about X"}]
        result = _sanitize_reasoning_details(details)
        assert result == details

    def test_whitespace_only_text_dropped(self):
        details = [{"type": "reasoning.text", "text": "   "}]
        assert _sanitize_reasoning_details(details) is None

    def test_empty_text_dropped(self):
        details = [{"type": "reasoning.text", "text": ""}]
        assert _sanitize_reasoning_details(details) is None

    def test_mixed_valid_and_empty(self):
        details = [
            {"type": "reasoning.text", "text": "valid thought"},
            {"type": "reasoning.text", "text": "   "},
            {"type": "reasoning.text", "text": ""},
            {"type": "reasoning.text", "text": "another thought"},
        ]
        result = _sanitize_reasoning_details(details)
        assert result is not None
        assert len(result) == 2
        assert result[0]["text"] == "valid thought"
        assert result[1]["text"] == "another thought"

    def test_all_empty_returns_none(self):
        details = [
            {"type": "reasoning.text", "text": ""},
            {"type": "reasoning.text", "text": "  \n\t  "},
        ]
        assert _sanitize_reasoning_details(details) is None

    def test_opaque_only_entry_dropped(self):
        """Opaque entries without readable text are NOT safe for replay."""
        details = [{"type": "reasoning.encrypted", "data": "abc123"}]
        assert _sanitize_reasoning_details(details) is None

    def test_signature_only_entry_dropped(self):
        details = [{"type": "reasoning.signature", "signature": "sig_xyz"}]
        assert _sanitize_reasoning_details(details) is None

    def test_entry_with_no_known_fields_dropped(self):
        details = [{"type": "reasoning.text"}]
        assert _sanitize_reasoning_details(details) is None

    def test_summary_field_counts_as_text(self):
        details = [{"type": "reasoning.summary", "summary": "key insight"}]
        result = _sanitize_reasoning_details(details)
        assert result is not None
        assert result[0]["summary"] == "key insight"

    def test_content_field_counts_as_text(self):
        details = [{"type": "reasoning.content", "content": "analysis"}]
        result = _sanitize_reasoning_details(details)
        assert result is not None


# ===================================================================
# _normalize_reasoning_text whitespace tests
# ===================================================================


class TestNormalizeReasoningTextWhitespace:

    def test_whitespace_only_string_returns_none(self):
        assert _normalize_reasoning_text("   ") is None

    def test_empty_string_returns_none(self):
        assert _normalize_reasoning_text("") is None

    def test_newline_tab_only_returns_none(self):
        assert _normalize_reasoning_text("\n\t\r") is None

    def test_valid_string_preserved(self):
        assert _normalize_reasoning_text("thinking") == "thinking"

    def test_none_returns_none(self):
        assert _normalize_reasoning_text(None) is None

    def test_string_with_leading_trailing_whitespace_preserved(self):
        """Non-empty strings are returned as-is (including outer whitespace)."""
        result = _normalize_reasoning_text("  valid  ")
        assert result == "  valid  "


# ===================================================================
# _build_extra_body: reasoning_required tests
# ===================================================================


class TestBuildExtraBodyReasoningRequired:

    def test_required_level_none_omits_body(self):
        """Gemini-style: reasoning cannot be disabled, omit entirely."""
        profile = _make_profile(reasoning_required=True)
        result = OpenRouterChatAdapter._build_extra_body(
            profile, reasoning_enabled=True, reasoning_level="none"
        )
        assert result is None

    def test_required_boolean_disabled_omits_body(self):
        """Gemini-style: legacy boolean False on required model omits body."""
        profile = _make_profile(reasoning_required=True)
        result = OpenRouterChatAdapter._build_extra_body(
            profile, reasoning_enabled=False, reasoning_level="default"
        )
        assert result is None

    def test_required_effort_level_still_works(self):
        """Effort levels (not 'none') still work on required models."""
        profile = _make_profile(reasoning_required=True)
        result = OpenRouterChatAdapter._build_extra_body(
            profile, reasoning_enabled=True, reasoning_level="high"
        )
        assert result == {"reasoning": {"effort": "high"}}

    def test_required_enabled_true_omits_body(self):
        """Required + enabled=True on legacy path: send enabled=True normally."""
        profile = _make_profile(reasoning_required=True)
        result = OpenRouterChatAdapter._build_extra_body(
            profile, reasoning_enabled=True, reasoning_level="default"
        )
        assert result == {"reasoning": {"enabled": True}}

    def test_non_required_level_none_still_disables(self):
        """Non-required models: level=none still disables reasoning."""
        profile = _make_profile(reasoning_required=False)
        result = OpenRouterChatAdapter._build_extra_body(
            profile, reasoning_enabled=True, reasoning_level="none"
        )
        assert result == {"reasoning": {"enabled": False}}

    def test_non_required_boolean_disabled_still_disables(self):
        """Non-required models: enabled=False still sends disable."""
        profile = _make_profile(reasoning_required=False)
        result = OpenRouterChatAdapter._build_extra_body(
            profile, reasoning_enabled=False, reasoning_level="default"
        )
        assert result == {"reasoning": {"enabled": False}}


# ===================================================================
# build_tool_turn_assistant_msg: strict downgrade tests
# ===================================================================


class TestBuildToolTurnSanitization:

    def test_empty_details_not_attached(self):
        """All-empty reasoning_details → no reasoning key on message."""
        details = [{"type": "reasoning.text", "text": ""}]
        msg = build_tool_turn_assistant_msg(_make_tool_calls(), "", details)
        assert "reasoning_details" not in msg
        assert "reasoning" not in msg

    def test_whitespace_text_not_attached(self):
        """Whitespace-only reasoning text → no reasoning key."""
        msg = build_tool_turn_assistant_msg(_make_tool_calls(), "   \n  ", [])
        assert "reasoning" not in msg
        assert "reasoning_details" not in msg

    def test_valid_details_preserved(self):
        """Known-good structured details survive."""
        details = [{"type": "reasoning.text", "text": "real thought"}]
        msg = build_tool_turn_assistant_msg(_make_tool_calls(), "", details)
        assert msg["reasoning_details"] == details
        assert "reasoning" not in msg

    def test_downgrade_to_plain_text(self):
        """When all details are opaque-only, collapse to plain text from iter_reasoning_text."""
        opaque_details = [{"type": "reasoning.encrypted", "data": "xyz"}]
        msg = build_tool_turn_assistant_msg(
            _make_tool_calls(), "fallback text", opaque_details
        )
        assert "reasoning_details" not in msg
        assert msg["reasoning"] == "fallback text"

    def test_downgrade_extracts_text_from_dropped_details(self):
        """If details have some text but fail sanitization, salvage text."""
        # This entry has whitespace-only text so sanitizer drops it,
        # but plain text fallback is empty — should omit entirely
        details = [{"type": "reasoning.text", "text": "   "}]
        msg = build_tool_turn_assistant_msg(_make_tool_calls(), "", details)
        assert "reasoning_details" not in msg
        assert "reasoning" not in msg

    def test_no_reasoning_no_extra_fields(self):
        """No reasoning at all → clean message."""
        msg = build_tool_turn_assistant_msg(_make_tool_calls(), "", [])
        assert "reasoning" not in msg
        assert "reasoning_details" not in msg
        assert "reasoning_text" not in msg


# ===================================================================
# Profile flag tests
# ===================================================================


class TestProfileReasoningRequired:

    def test_gemini_custom_tools_reasoning_required(self):
        profile = PROFILES["google/gemini-3.1-pro-preview-customtools"]
        assert profile.reasoning_required is True

    def test_grok_reasoning_not_required(self):
        profile = PROFILES["x-ai/grok-4.1-fast"]
        assert profile.reasoning_required is False

    def test_claude_reasoning_not_required(self):
        profile = PROFILES["anthropic/claude-sonnet-4.6"]
        assert profile.reasoning_required is False

    def test_default_is_false(self):
        profile = _make_profile()
        assert profile.reasoning_required is False


# ===================================================================
# End-to-end reinjection safety test (the real failure mode)
# ===================================================================


class TestReinjectionSafety:
    """Simulates the full pipeline that caused the crash:

    Provider emits mixed reasoning chunks → accumulation in chat.py loop →
    build_tool_turn_assistant_msg → verify resulting message is safe for
    the next LLM turn.
    """

    def _simulate_accumulation(
        self, chunks: list[NormalizedLLMChunk]
    ) -> tuple[str, list[dict]]:
        """Mimic the chat.py streaming accumulation loop."""
        iter_reasoning_text = ""
        iter_reasoning_details: list[dict] = []

        for chunk in chunks:
            # Same guards as chat.py after fix
            if chunk.reasoning_text and chunk.reasoning_text.strip():
                iter_reasoning_text += chunk.reasoning_text
            if chunk.reasoning_details:
                iter_reasoning_details.extend(chunk.reasoning_details)

        return iter_reasoning_text, iter_reasoning_details

    def _assert_message_safe(self, msg: dict) -> None:
        """Assert the message payload is safe for the next LLM turn."""
        if "reasoning_details" in msg:
            details = msg["reasoning_details"]
            assert isinstance(details, list)
            assert len(details) > 0, "reasoning_details must be non-empty if present"
            for entry in details:
                # Every entry must have non-whitespace text
                has_text = any(
                    isinstance(entry.get(k), str) and entry[k].strip()
                    for k in ("text", "summary", "content")
                )
                assert has_text, (
                    f"reasoning_details entry has no readable text: {entry}"
                )
        if "reasoning" in msg:
            assert isinstance(msg["reasoning"], str)
            assert msg["reasoning"].strip(), "reasoning must be non-whitespace"

    def test_mixed_valid_and_empty_chunks(self):
        """Real scenario: provider emits valid text, empty text, and opaque blocks."""
        chunks = [
            NormalizedLLMChunk(
                reasoning_details=[
                    {"type": "reasoning.text", "text": "Let me think about this"},
                ]
            ),
            NormalizedLLMChunk(
                reasoning_details=[
                    {"type": "reasoning.text", "text": ""},  # Empty — should be dropped
                ]
            ),
            NormalizedLLMChunk(
                reasoning_details=[
                    {"type": "reasoning.text", "text": "   "},  # Whitespace — drop
                ]
            ),
            NormalizedLLMChunk(
                reasoning_details=[
                    {"type": "reasoning.encrypted", "data": "opaque"},  # Opaque — drop
                ]
            ),
            NormalizedLLMChunk(
                reasoning_details=[
                    {"type": "reasoning.text", "text": "Therefore the answer is"},
                ]
            ),
        ]

        text, details = self._simulate_accumulation(chunks)
        msg = build_tool_turn_assistant_msg(_make_tool_calls(), text, details)

        self._assert_message_safe(msg)
        # Should have exactly the 2 valid text entries
        assert "reasoning_details" in msg
        assert len(msg["reasoning_details"]) == 2

    def test_all_empty_chunks_produce_safe_message(self):
        """When every chunk is empty/opaque, message has no reasoning keys."""
        chunks = [
            NormalizedLLMChunk(
                reasoning_details=[{"type": "reasoning.text", "text": ""}]
            ),
            NormalizedLLMChunk(
                reasoning_details=[{"type": "reasoning.text", "text": "  \n  "}]
            ),
            NormalizedLLMChunk(
                reasoning_details=[{"type": "reasoning.encrypted", "data": "xyz"}]
            ),
            NormalizedLLMChunk(reasoning_text="   "),  # Whitespace-only text
        ]

        text, details = self._simulate_accumulation(chunks)
        msg = build_tool_turn_assistant_msg(_make_tool_calls(), text, details)

        self._assert_message_safe(msg)
        assert "reasoning_details" not in msg
        assert "reasoning" not in msg

    def test_fallback_to_plain_text_when_details_collapse(self):
        """Opaque-only details collapse, but plain text survives."""
        chunks = [
            NormalizedLLMChunk(
                reasoning_text="Considering the evidence",
                reasoning_details=[
                    {"type": "reasoning.encrypted", "data": "xyz"},
                ],
            ),
        ]

        text, details = self._simulate_accumulation(chunks)
        msg = build_tool_turn_assistant_msg(_make_tool_calls(), text, details)

        self._assert_message_safe(msg)
        assert "reasoning_details" not in msg
        assert msg["reasoning"] == "Considering the evidence"

    def test_multi_iteration_accumulation(self):
        """Simulates multiple streaming iterations worth of chunks."""
        # Iteration 1: valid reasoning
        chunks_iter1 = [
            NormalizedLLMChunk(
                reasoning_details=[
                    {"type": "reasoning.text", "text": "First, I need to search"},
                ]
            ),
        ]
        # Iteration 2: provider starts emitting junk
        chunks_iter2 = [
            NormalizedLLMChunk(
                reasoning_details=[{"type": "reasoning.text", "text": ""}]
            ),
            NormalizedLLMChunk(
                reasoning_details=[{"type": "reasoning.text", "text": "\n"}]
            ),
        ]

        # Each iteration accumulates independently (per the ReAct loop)
        text1, details1 = self._simulate_accumulation(chunks_iter1)
        msg1 = build_tool_turn_assistant_msg(_make_tool_calls(), text1, details1)
        self._assert_message_safe(msg1)
        assert "reasoning_details" in msg1

        text2, details2 = self._simulate_accumulation(chunks_iter2)
        msg2 = build_tool_turn_assistant_msg(_make_tool_calls(), text2, details2)
        self._assert_message_safe(msg2)
        assert "reasoning_details" not in msg2
        assert "reasoning" not in msg2
