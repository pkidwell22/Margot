"""Tests for PartsAccumulator — ordered rendering timeline for metadata.parts.

Covers:
- Fixture-driven parity tests (shared with future web parity tests)
- Edge cases: empty responses, whitespace handling, unflushed buffers
- Provider reasoning filtering and detail extraction
- Interrupted stream handling
- is_meaningful_reasoning threshold

Ticket: CONV-001
"""

import json
import os
from pathlib import Path

import pytest

from app.services.parts_accumulator import PartsAccumulator, is_meaningful_reasoning


FIXTURES_DIR = Path(__file__).parent / "fixtures" / "parts_parity"


def load_fixture(name: str) -> dict:
    """Load a parity fixture by name (without .json extension)."""
    path = FIXTURES_DIR / f"{name}.json"
    with open(path) as f:
        return json.load(f)


def all_fixture_names() -> list[str]:
    """Return names of all fixture files in the parity directory."""
    names = []
    for p in sorted(FIXTURES_DIR.glob("*.json")):
        names.append(p.stem)
    return names


def run_fixture(fixture: dict) -> list[dict]:
    """Feed a fixture's events through PartsAccumulator and return finalized parts."""
    acc = PartsAccumulator()
    for event in fixture["events"]:
        if event["type"] == "trace":
            acc.ingest_trace_event(event["event"], event["data"])
        elif event["type"] == "content":
            acc.ingest_text(event["content"])
    return acc.finalize()


def normalize_part(part: dict) -> dict:
    """Normalize a part for comparison: strip text whitespace, remove absent optional keys."""
    out = {}
    for k, v in part.items():
        if isinstance(v, str) and k in ("text", "content"):
            out[k] = v.strip()
        else:
            out[k] = v
    return out


def assert_parts_equal(actual: list[dict], expected: list[dict], fixture_name: str = ""):
    """Assert two parts arrays are structurally equivalent for rendering.

    Comparison rules:
    - Ignores keys not present in expected (forward-compatible)
    - Strips whitespace from text/content fields
    - Requires matching type, ordering, and key fields
    """
    prefix = f"[{fixture_name}] " if fixture_name else ""
    assert len(actual) == len(expected), (
        f"{prefix}Part count mismatch: got {len(actual)}, expected {len(expected)}.\n"
        f"Actual types: {[p.get('type') for p in actual]}\n"
        f"Expected types: {[p.get('type') for p in expected]}"
    )
    for i, (a, e) in enumerate(zip(actual, expected)):
        na = normalize_part(a)
        ne = normalize_part(e)
        # Check all keys from expected are present and match in actual
        for key, expected_value in ne.items():
            actual_value = na.get(key)
            assert actual_value == expected_value, (
                f"{prefix}Part [{i}] key '{key}' mismatch:\n"
                f"  expected: {expected_value!r}\n"
                f"  actual:   {actual_value!r}\n"
                f"  full expected part: {e}\n"
                f"  full actual part:   {a}"
            )


# ------------------------------------------------------------------
# Fixture-driven parity tests
# ------------------------------------------------------------------


@pytest.mark.parametrize("fixture_name", all_fixture_names())
def test_parity_fixture(fixture_name: str):
    """Every parity fixture should produce the expected parts."""
    fixture = load_fixture(fixture_name)
    actual = run_fixture(fixture)
    assert_parts_equal(actual, fixture["expected_parts"], fixture_name)


# ------------------------------------------------------------------
# Unit tests for specific behaviors
# ------------------------------------------------------------------


class TestTextAccumulation:
    def test_consecutive_text_chunks_merge(self):
        acc = PartsAccumulator()
        acc.ingest_text("Hello ")
        acc.ingest_text("world")
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0] == {"type": "text", "content": "Hello world"}

    def test_whitespace_preserved_in_text(self):
        """Leading/trailing whitespace is preserved — no .strip() normalization."""
        acc = PartsAccumulator()
        acc.ingest_text("\n\nHere is the answer.\n")
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["content"] == "\n\nHere is the answer.\n"

    def test_whitespace_only_text_excluded(self):
        acc = PartsAccumulator()
        acc.ingest_text("   ")
        acc.ingest_text("  \n  ")
        parts = acc.finalize()
        assert len(parts) == 0

    def test_text_after_reasoning_creates_separate_parts(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "Thinking..."})
        acc.ingest_text("Result text")
        parts = acc.finalize()
        assert len(parts) == 2
        assert parts[0]["type"] == "reasoning"
        assert parts[1]["type"] == "text"


class TestToolLifecycle:
    def test_tool_start_creates_running_part(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event(
            "tool_start",
            {
                "step": 1,
                "call_id": "tc1",
                "tool_name": "search_web",
                "display_name": "Web Search",
                "category": "search",
                "input_summary": "test query",
            },
        )
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["status"] == "error"  # finalize marks running tools as error

    def test_tool_complete_updates_in_place(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event(
            "tool_start",
            {"step": 1, "call_id": "tc1", "tool_name": "search_web", "display_name": "Web Search", "category": "search", "input_summary": "query"},
        )
        acc.ingest_trace_event(
            "tool_complete",
            {"call_id": "tc1", "status": "success", "duration_ms": 500, "output_summary": "Found results", "output_type": "json"},
        )
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["status"] == "success"
        assert parts[0]["durationMs"] == 500
        assert parts[0]["outputSummary"] == "Found results"
        assert parts[0]["outputType"] == "json"

    def test_tool_error_records_error_fields(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event(
            "tool_start",
            {"step": 1, "call_id": "tc1", "tool_name": "read_file", "display_name": "Read File", "category": "file", "input_summary": "/tmp/x"},
        )
        acc.ingest_trace_event(
            "tool_error",
            {"call_id": "tc1", "error": "File not found", "error_type": "not_found", "duration_ms": 10},
        )
        parts = acc.finalize()
        assert parts[0]["status"] == "error"
        assert parts[0]["error"] == "File not found"
        assert parts[0]["errorType"] == "not_found"
        assert parts[0]["durationMs"] == 10

    def test_tool_progress_updates_output_summary(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event(
            "tool_start",
            {"step": 1, "call_id": "tc1", "tool_name": "search_web", "display_name": "Web Search", "category": "search", "input_summary": "q"},
        )
        acc.ingest_trace_event("tool_progress", {"call_id": "tc1", "progress_text": "Loading..."})
        acc.ingest_trace_event(
            "tool_complete",
            {"call_id": "tc1", "status": "success", "duration_ms": 100, "output_summary": "Done", "output_type": "text"},
        )
        parts = acc.finalize()
        # tool_complete overrides the progress text
        assert parts[0]["outputSummary"] == "Done"

    def test_unknown_call_id_ignored(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        # Complete a tool that was never started
        acc.ingest_trace_event("tool_complete", {"call_id": "tc_unknown", "status": "success"})
        parts = acc.finalize()
        assert len(parts) == 0


class TestCoordinatorReasoning:
    def test_consecutive_reasoning_combines(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "Part one."})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "Part two."})
        acc.ingest_trace_event("step_complete", {"step": 1, "has_more": False})
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["text"] == "Part one.\nPart two."
        assert parts[0]["source"] == "coordinator"

    def test_reasoning_separated_by_tool(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "Before tool."})
        acc.ingest_trace_event(
            "tool_start",
            {"step": 1, "call_id": "tc1", "tool_name": "t", "display_name": "T", "category": "tool", "input_summary": "x"},
        )
        acc.ingest_trace_event("tool_complete", {"call_id": "tc1", "status": "success"})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "After tool."})
        acc.ingest_trace_event("step_complete", {"step": 1, "has_more": False})
        parts = acc.finalize()
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "tool", "reasoning"]
        assert parts[0]["text"] == "Before tool."
        assert parts[2]["text"] == "After tool."

    def test_empty_reasoning_text_skipped(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": ""})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "   "})
        parts = acc.finalize()
        assert len(parts) == 0


class TestProviderReasoning:
    def test_meaningful_provider_reasoning_included(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event(
            "provider_reasoning",
            {"step": 1, "text": "The user wants a detailed explanation of how photosynthesis works in plants.", "is_partial": True},
        )
        acc.ingest_trace_event("provider_reasoning", {"step": 1, "is_partial": False})
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["type"] == "reasoning"
        assert parts[0]["source"] == "provider"
        assert "photosynthesis" in parts[0]["text"]

    def test_short_provider_reasoning_filtered(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("provider_reasoning", {"step": 1, "text": "OK", "is_partial": True})
        acc.ingest_trace_event("provider_reasoning", {"step": 1, "is_partial": False})
        parts = acc.finalize()
        assert len(parts) == 0

    def test_opaque_only_produces_empty_text_part(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("provider_reasoning", {"step": 1, "has_opaque": True, "is_partial": True})
        acc.ingest_trace_event("provider_reasoning", {"step": 1, "is_partial": False})
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["text"] == ""
        assert parts[0]["hasOpaque"] is True

    def test_opaque_with_meaningful_text(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event(
            "provider_reasoning",
            {"step": 1, "text": "Let me think about this carefully and consider multiple approaches.", "has_opaque": True, "is_partial": True},
        )
        acc.ingest_trace_event("provider_reasoning", {"step": 1, "is_partial": False})
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["hasOpaque"] is True
        assert "multiple approaches" in parts[0]["text"]

    def test_provider_details_extraction(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event(
            "provider_reasoning",
            {
                "step": 1,
                "details": [
                    {"type": "reasoning.text", "text": "First thought about the problem. "},
                    {"type": "reasoning.text", "text": "Second thought about approach."},
                    {"type": "reasoning.encrypted", "data": "enc-xyz"},
                ],
                "has_opaque": True,
                "is_partial": True,
            },
        )
        acc.ingest_trace_event("provider_reasoning", {"step": 1, "is_partial": False})
        parts = acc.finalize()
        assert len(parts) == 1
        assert "First thought" in parts[0]["text"]
        assert "Second thought" in parts[0]["text"]
        assert parts[0]["hasOpaque"] is True

    def test_provider_reasoning_flushed_on_step_start(self):
        """Provider reasoning from step 1 is flushed when step 2 starts."""
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event(
            "provider_reasoning",
            {"step": 1, "text": "Meaningful reasoning with enough words to pass the threshold easily.", "is_partial": True},
        )
        # No finalization event — step_start for next step flushes
        acc.ingest_trace_event("step_start", {"step": 2})
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["source"] == "provider"
        assert parts[0]["step"] == 1


class TestStepBoundaries:
    def test_step_start_flushes_previous_step(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "Step 1 reasoning."})
        acc.ingest_trace_event("step_start", {"step": 2})
        acc.ingest_trace_event("reasoning", {"step": 2, "text": "Step 2 reasoning."})
        parts = acc.finalize()
        assert len(parts) == 2
        assert parts[0]["step"] == 1
        assert parts[1]["step"] == 2

    def test_step_complete_flushes_pending(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "Pending reasoning."})
        acc.ingest_trace_event("step_complete", {"step": 1, "has_more": False})
        acc.ingest_text("Some text after step.")
        parts = acc.finalize()
        assert len(parts) == 2
        assert parts[0]["type"] == "reasoning"
        assert parts[1]["type"] == "text"


class TestInterleaving:
    def test_text_reasoning_text_interleaving(self):
        """Text → reasoning → text produces three separate parts."""
        acc = PartsAccumulator()
        acc.ingest_text("First text. ")
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "Middle reasoning."})
        acc.ingest_text("Second text.")
        parts = acc.finalize()
        assert len(parts) == 3
        assert parts[0]["type"] == "text"
        assert parts[1]["type"] == "reasoning"
        assert parts[2]["type"] == "text"


class TestFinalization:
    def test_empty_accumulator(self):
        acc = PartsAccumulator()
        parts = acc.finalize()
        assert parts == []

    def test_finalize_marks_running_tools_as_error(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event(
            "tool_start",
            {"step": 1, "call_id": "tc1", "tool_name": "t", "display_name": "T", "category": "tool", "input_summary": "x"},
        )
        parts = acc.finalize()
        assert parts[0]["status"] == "error"

    def test_finalize_flushes_pending_text(self):
        acc = PartsAccumulator()
        acc.ingest_text("unflushed text")
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["content"] == "unflushed text"

    def test_finalize_flushes_pending_reasoning(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "Unflushed reasoning."})
        parts = acc.finalize()
        assert len(parts) == 1
        assert parts[0]["text"] == "Unflushed reasoning."


class TestFallbackAndUnknownEvents:
    def test_fallback_event_ignored(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("fallback", {"original_model": "a", "fallback_model": "b"})
        parts = acc.finalize()
        assert parts == []

    def test_unknown_event_ignored(self):
        acc = PartsAccumulator()
        acc.ingest_trace_event("some_future_event", {"data": "value"})
        parts = acc.finalize()
        assert parts == []


class TestIsMeaningfulReasoning:
    @pytest.mark.parametrize(
        "text,expected",
        [
            ("", False),
            ("   ", False),
            ("OK", False),
            ("Yes", False),
            ("I see", False),  # 2 words, 5 chars
            ("Let me", False),  # 2 words, 6 chars
            ("This is a simple test.", True),  # 5 words
            ("A" * 30, True),  # 30 chars, 1 word
            ("word " * 5, True),  # 5 words
            ("ab cd ef gh", False),  # 4 words, 11 chars < 30
            ("The user is asking about quantum computing basics.", True),
        ],
    )
    def test_threshold(self, text: str, expected: bool):
        assert is_meaningful_reasoning(text) is expected
