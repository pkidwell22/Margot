"""
Tests for trace_to_parts.reconstruct_parts_from_trace.

Validates that the backfill reconstruction function produces the same
rendering semantics as the frontend's legacy fallback path
(buildTurnsFromLegacy in legacyAdapter.ts): all trace parts before
final text, no interleaving.
"""

import pytest
from scripts.lib.trace_to_parts import reconstruct_parts_from_trace


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_tool_call(**overrides):
    """Create a minimal persisted tool call dict."""
    base = {
        "callId": "tc_abc123",
        "toolName": "search_web",
        "displayName": "Search Web",
        "category": "search",
        "status": "success",
        "inputSummary": "query: test",
        "inputFull": {"query": "test"},
        "startedAt": "2025-01-01T00:00:00Z",
        "completedAt": "2025-01-01T00:00:01Z",
        "parallelGroup": None,
    }
    base.update(overrides)
    return base


def make_step(step_num, tool_calls=None, reasoning=None, provider_reasoning=None):
    """Create a minimal persisted trace step dict."""
    s = {
        "step": step_num,
        "toolCalls": tool_calls or [],
        "status": "complete",
        "startedAt": "2025-01-01T00:00:00Z",
        "completedAt": "2025-01-01T00:00:01Z",
    }
    if reasoning is not None:
        s["reasoning"] = reasoning
    if provider_reasoning is not None:
        s["providerReasoning"] = provider_reasoning
    return s


def make_trace(steps):
    """Create a minimal persisted ExecutionTrace dict."""
    return {
        "traceId": "trace-test",
        "steps": steps,
        "subagents": [],
        "status": "complete",
    }


# ---------------------------------------------------------------------------
# Edge cases: no trace
# ---------------------------------------------------------------------------

class TestNoTrace:
    def test_text_only_no_trace(self):
        parts = reconstruct_parts_from_trace(None, "Hello world")
        assert parts == [{"type": "text", "content": "Hello world"}]

    def test_empty_message(self):
        parts = reconstruct_parts_from_trace(None, "")
        assert parts == []

    def test_whitespace_only_content(self):
        parts = reconstruct_parts_from_trace(None, "  \n ")
        assert parts == []

    def test_trace_with_no_steps_and_content(self):
        trace = make_trace([])
        parts = reconstruct_parts_from_trace(trace, "Just text")
        assert parts == [{"type": "text", "content": "Just text"}]

    def test_trace_with_no_steps_and_no_content(self):
        trace = make_trace([])
        parts = reconstruct_parts_from_trace(trace, "")
        assert parts == []


# ---------------------------------------------------------------------------
# Basic trace decomposition
# ---------------------------------------------------------------------------

class TestBasicDecomposition:
    def test_single_step_reasoning_tool_text(self):
        tool = make_tool_call(callId="c1")
        step = make_step(1, [tool], reasoning="Let me search")
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Here are results.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "tool", "text"]
        assert parts[0]["text"] == "Let me search"
        assert parts[0]["source"] == "coordinator"
        assert parts[0]["step"] == 1
        assert parts[1]["callId"] == "c1"
        assert parts[1]["step"] == 1
        assert parts[2]["content"] == "Here are results."

    def test_multi_step_with_tools(self):
        tool1 = make_tool_call(callId="c1", toolName="search_web")
        tool2 = make_tool_call(callId="c2", toolName="read_file")
        step1 = make_step(1, [tool1], reasoning="Step 1 reasoning")
        step2 = make_step(2, [tool2], reasoning="Step 2 reasoning")
        trace = make_trace([step1, step2])

        parts = reconstruct_parts_from_trace(trace, "Final answer.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "tool", "reasoning", "tool", "text"]
        assert parts[0]["step"] == 1
        assert parts[2]["step"] == 2

    def test_parallel_tools_in_one_step(self):
        tools = [
            make_tool_call(callId="c1", toolName="search_web"),
            make_tool_call(callId="c2", toolName="firecrawl_scrape"),
            make_tool_call(callId="c3", toolName="lookup_wikipedia"),
        ]
        step = make_step(1, tools)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Done.")
        types = [p["type"] for p in parts]
        assert types == ["tool", "tool", "tool", "text"]
        assert [p["callId"] for p in parts if p["type"] == "tool"] == ["c1", "c2", "c3"]

    def test_trace_with_empty_steps_produces_text_only(self):
        """Steps exist but have no reasoning or tools."""
        step = make_step(1, [], reasoning=None)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Simple response.")
        assert parts == [{"type": "text", "content": "Simple response."}]


# ---------------------------------------------------------------------------
# Tool parts: optional fields
# ---------------------------------------------------------------------------

class TestToolOptionalFields:
    def test_tool_with_output_fields(self):
        tool = make_tool_call(
            callId="c1",
            outputSummary="Found 3 results",
            outputType="json",
            durationMs=250,
        )
        step = make_step(1, [tool])
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Done.")
        tool_part = parts[0]
        assert tool_part["outputSummary"] == "Found 3 results"
        assert tool_part["outputType"] == "json"
        assert tool_part["durationMs"] == 250

    def test_tool_error_fields(self):
        tool = make_tool_call(
            callId="c1",
            status="error",
            error="Connection refused",
            errorType="network",
        )
        step = make_step(1, [tool])
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Failed.")
        tool_part = parts[0]
        assert tool_part["status"] == "error"
        assert tool_part["error"] == "Connection refused"
        assert tool_part["errorType"] == "network"

    def test_tool_missing_optional_fields_excluded(self):
        """Optional fields that are None/missing should not appear in output."""
        tool = make_tool_call(callId="c1")
        # Remove optional fields that make_tool_call doesn't set
        step = make_step(1, [tool])
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Done.")
        tool_part = parts[0]
        assert "outputSummary" not in tool_part
        assert "outputType" not in tool_part
        assert "durationMs" not in tool_part
        assert "error" not in tool_part
        assert "errorType" not in tool_part

    def test_tool_displayname_defaults_to_toolname(self):
        tool = make_tool_call(callId="c1", toolName="custom_tool")
        del tool["displayName"]
        step = make_step(1, [tool])
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Done.")
        assert parts[0]["displayName"] == "custom_tool"


# ---------------------------------------------------------------------------
# Provider reasoning
# ---------------------------------------------------------------------------

class TestProviderReasoning:
    def test_meaningful_provider_reasoning_included(self):
        pr = {
            "text": "This is a meaningful piece of reasoning about the problem at hand.",
            "details": [],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "text"]
        assert parts[0]["source"] == "provider"
        assert "at hand" in parts[0]["text"]

    def test_short_provider_reasoning_filtered(self):
        pr = {
            "text": "OK",
            "details": [],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        types = [p["type"] for p in parts]
        assert types == ["text"]

    def test_opaque_only_reasoning(self):
        pr = {
            "text": "",
            "details": [],
            "isPartial": False,
            "hasOpaque": True,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "text"]
        assert parts[0]["text"] == ""
        assert parts[0]["hasOpaque"] is True

    def test_meaningful_text_with_opaque(self):
        pr = {
            "text": "I need to carefully consider the implications of this request for the user.",
            "details": [],
            "isPartial": False,
            "hasOpaque": True,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        reasoning_part = parts[0]
        assert reasoning_part["source"] == "provider"
        assert reasoning_part["hasOpaque"] is True
        assert "implications" in reasoning_part["text"]

    def test_short_text_with_opaque_still_emits(self):
        """Short text filtered, but hasOpaque still produces a part."""
        pr = {
            "text": "OK",
            "details": [],
            "isPartial": False,
            "hasOpaque": True,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "text"]
        assert parts[0]["text"] == ""
        assert parts[0]["hasOpaque"] is True

    def test_hasOpaque_absent_from_non_opaque_parts(self):
        """hasOpaque should not appear on reasoning parts when False."""
        pr = {
            "text": "This is a meaningful piece of reasoning about the problem at hand.",
            "details": [],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        assert "hasOpaque" not in parts[0]


# ---------------------------------------------------------------------------
# Provider reasoning: detail extraction
# ---------------------------------------------------------------------------

class TestProviderReasoningDetails:
    def test_extract_from_reasoning_text_details(self):
        pr = {
            "text": "",
            "details": [
                {"type": "reasoning.text", "text": "First thought about the problem."},
                {"type": "reasoning.text", "text": "Second thought with more depth."},
            ],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "text"]
        assert "First thought" in parts[0]["text"]
        assert "Second thought" in parts[0]["text"]

    def test_extract_from_reasoning_summary_details(self):
        pr = {
            "text": "",
            "details": [
                {"type": "reasoning.summary", "summary": "Summary of the analysis for the user."},
            ],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "text"]
        assert "Summary" in parts[0]["text"]

    def test_short_extracted_text_filtered(self):
        pr = {
            "text": "",
            "details": [
                {"type": "reasoning.text", "text": "Yes"},
            ],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        types = [p["type"] for p in parts]
        assert types == ["text"]


# ---------------------------------------------------------------------------
# Legacy formatting repair
# ---------------------------------------------------------------------------

class TestLegacyFormattingRepair:
    def test_pathological_token_per_line_collapsed(self):
        """8+ short lines with >70% ratio should be collapsed."""
        lines = [
            "I",
            "need",
            "to",
            "think",
            "about",
            "this",
            "problem",
            "carefully",
            "and",
            "consider",
        ]
        pr = {
            "text": "\n".join(lines),
            "details": [],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "text"]
        # Should be collapsed into a single line (no newlines)
        assert "\n" not in parts[0]["text"]
        assert "I need to think" in parts[0]["text"]

    def test_normal_multiline_preserved(self):
        """Multi-line text with long lines should pass through unchanged."""
        text = "This is a perfectly normal paragraph of reasoning.\nIt has multiple sentences that are quite long and meaningful.\nNo pathological formatting here."
        pr = {
            "text": text,
            "details": [],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [], provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        # Text should be preserved (not collapsed)
        assert parts[0]["text"] == text


# ---------------------------------------------------------------------------
# Combined coordinator + provider reasoning
# ---------------------------------------------------------------------------

class TestCombinedReasoning:
    def test_both_coordinator_and_provider_reasoning(self):
        pr = {
            "text": "The provider thinks deeply about this particular question and its implications.",
            "details": [],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [], reasoning="Coordinator reasoning text", provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Answer.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "reasoning", "text"]
        assert parts[0]["source"] == "coordinator"
        assert parts[1]["source"] == "provider"

    def test_coordinator_reasoning_provider_reasoning_and_tools(self):
        tool = make_tool_call(callId="c1")
        pr = {
            "text": "Let me think carefully about what tools to use for this research task.",
            "details": [],
            "isPartial": False,
            "hasOpaque": False,
        }
        step = make_step(1, [tool], reasoning="Starting search", provider_reasoning=pr)
        trace = make_trace([step])

        parts = reconstruct_parts_from_trace(trace, "Done.")
        types = [p["type"] for p in parts]
        assert types == ["reasoning", "reasoning", "tool", "text"]
        assert parts[0]["source"] == "coordinator"
        assert parts[1]["source"] == "provider"


# ---------------------------------------------------------------------------
# Content whitespace semantics
# ---------------------------------------------------------------------------

class TestContentWhitespace:
    def test_content_preserved_as_is(self):
        """Content is not stripped -- whitespace preserved."""
        parts = reconstruct_parts_from_trace(None, "  Hello  ")
        assert parts == [{"type": "text", "content": "  Hello  "}]

    def test_newlines_in_content_preserved(self):
        parts = reconstruct_parts_from_trace(None, "Line 1\n\nLine 2")
        assert parts == [{"type": "text", "content": "Line 1\n\nLine 2"}]
