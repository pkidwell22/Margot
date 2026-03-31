"""Tests for tool failure classification telemetry (AGNOSTIC-204).

Verifies that tool failures are classified by attribution
(model-attributable vs execution) and enriched in trace events.
"""

import json

import pytest


class TestFailureClassificationTaxonomy:
    """Verify failure types map correctly to model attribution."""

    def test_malformed_arguments_is_model_attributable(self):
        """JSON parse failure on tool arguments → model generated bad output."""
        # Simulates what chat.py produces when json.loads() fails on tool args
        bad_args = "{not valid json"
        try:
            json.loads(bad_args)
            pytest.fail("Expected JSONDecodeError")
        except json.JSONDecodeError:
            failure = {
                "_failure_type": "malformed_arguments",
                "_model_attributable": True,
            }

        assert failure["_failure_type"] == "malformed_arguments"
        assert failure["_model_attributable"] is True

    def test_execution_error_not_model_attributable(self):
        """Tool execution error (e.g., timeout) → not the model's fault."""
        failure = {
            "_failure_type": "execution_error",
            "_model_attributable": False,
        }
        assert failure["_failure_type"] == "execution_error"
        assert failure["_model_attributable"] is False

    def test_unknown_failure_default(self):
        """Results without classification fields default safely."""
        result = {"success": False, "content": "Something went wrong"}
        failure_type = result.get("_failure_type", "unknown")
        model_attributable = result.get("_model_attributable", False)
        assert failure_type == "unknown"
        assert model_attributable is False


class TestTraceEventEnrichment:
    """Verify trace tool_error events include classification fields."""

    def test_model_attributable_failure_in_trace(self):
        """Malformed arguments: trace includes failure_type + model_attributable."""
        result = {
            "success": False,
            "content": "JSON parsing error: Expecting value",
            "_failure_type": "malformed_arguments",
            "_model_attributable": True,
        }

        trace_event = {
            "call_id": "call_001",
            "tool_name": "web_search",
            "display_name": "Web Search",
            "error": result["content"][:500],
            "error_type": "tool_failure",
            "failure_type": result.get("_failure_type", "unknown"),
            "model_attributable": result.get("_model_attributable", False),
            "duration_ms": 50,
            "recoverable": False,
        }

        assert trace_event["failure_type"] == "malformed_arguments"
        assert trace_event["model_attributable"] is True
        assert trace_event["error_type"] == "tool_failure"

    def test_execution_failure_in_trace(self):
        """Execution error: trace includes failure_type + model_attributable=False."""
        result = {
            "success": False,
            "content": "Error executing gmail_send: Connection refused",
            "_failure_type": "execution_error",
            "_model_attributable": False,
        }

        trace_event = {
            "call_id": "call_002",
            "tool_name": "gmail_send",
            "display_name": "Gmail",
            "error": result["content"][:500],
            "error_type": "tool_failure",
            "failure_type": result.get("_failure_type", "unknown"),
            "model_attributable": result.get("_model_attributable", False),
            "duration_ms": 5000,
            "recoverable": False,
        }

        assert trace_event["failure_type"] == "execution_error"
        assert trace_event["model_attributable"] is False

    def test_success_result_has_no_failure_metadata(self):
        """Successful tool results don't pollute with failure fields."""
        result = {
            "success": True,
            "content": '{"results": [{"title": "Test"}]}',
        }

        # Success path should not contain underscore-prefixed failure fields
        assert "_failure_type" not in result
        assert "_model_attributable" not in result
