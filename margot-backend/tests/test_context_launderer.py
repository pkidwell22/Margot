"""Tests for the Context Launderer service (CLO-001 through CLO-005)."""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.context_launderer import (
    ALREADY_LAUNDERED_KEY,
    ContextLaunderer,
    LaunderedResult,
    ProcessingMode,
    mark_as_processed,
    get_context_launderer,
    should_preserve_exact_for_tool,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_llm_service():
    svc = AsyncMock()
    svc.get_completion = AsyncMock(return_value={"content": "Summary of the result"})
    return svc


@pytest.fixture
def launderer(mock_llm_service):
    cl = ContextLaunderer(llm_service=mock_llm_service)
    return cl


# ---------------------------------------------------------------------------
# CLO-001: Core service tests
# ---------------------------------------------------------------------------


class TestSmallResultPassthrough:
    """Small results below threshold should pass through as RAW."""

    @pytest.mark.asyncio
    async def test_small_dict_raw(self, launderer, mock_llm_service):
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result={"data": "small"},
            source_context="coordinator",
        )
        assert result.mode == ProcessingMode.RAW
        assert result.content == json.dumps({"data": "small"})
        mock_llm_service.get_completion.assert_not_called()

    @pytest.mark.asyncio
    async def test_small_string_raw(self, launderer, mock_llm_service):
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result="small result",
        )
        assert result.mode == ProcessingMode.RAW
        assert result.content == "small result"
        mock_llm_service.get_completion.assert_not_called()


class TestLargeResultSummary:
    """Large results above threshold should be summarized via LLM."""

    @pytest.mark.asyncio
    async def test_large_result_summary(self, launderer, mock_llm_service):
        large_data = {"data": "x" * 10000}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=large_data,
            source_context="coordinator",
        )
        assert result.mode == ProcessingMode.SUMMARY
        assert result.content.startswith("[SUMMARIZED]")
        mock_llm_service.get_completion.assert_called_once()
        # Verify prompt was sent
        call_args = mock_llm_service.get_completion.call_args
        assert "search" in call_args.kwargs["messages"][1]["content"].lower()

    @pytest.mark.asyncio
    async def test_summary_sizes_populated(self, launderer, mock_llm_service):
        large_data = {"data": "x" * 10000}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=large_data,
        )
        assert result.original_size_chars > 5000
        assert result.laundered_size_chars < result.original_size_chars

    @pytest.mark.asyncio
    async def test_large_plain_string_summary(self, launderer, mock_llm_service):
        """Large plain-string tool results (not JSON) should also be summarized."""
        large_string = "This is a very long tool output. " * 500  # ~16K chars
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=large_string,
            source_context="coordinator",
        )
        assert result.mode == ProcessingMode.SUMMARY
        assert result.content.startswith("[SUMMARIZED]")
        mock_llm_service.get_completion.assert_called_once()

    @pytest.mark.asyncio
    async def test_structured_search_results_skip_llm(
        self, launderer, mock_llm_service
    ):
        raw_result = {
            "success": True,
            "results": [
                {
                    "title": "Oil surges on conflict fears",
                    "url": "https://www.reuters.com/markets/oil-1",
                    "snippet": "Brent climbed as Middle East tensions escalated.",
                },
                {
                    "title": "OPEC weighs production response",
                    "url": "https://www.cnbc.com/opec-response",
                    "snippet": "Producers discussed offsetting supply fears.",
                },
            ],
        }
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result={"results": raw_result["results"], "padding": "x" * 6000},
            source_context="coordinator",
        )
        assert result.mode == ProcessingMode.SUMMARY
        assert result.strategy == "structured_search_extract"
        assert "Found 2 search results." in result.content
        assert (
            "Reuters" not in result.content or "reuters.com" in result.content.lower()
        )
        mock_llm_service.get_completion.assert_not_called()


class TestLLMFailureFallback:
    """LLM failure should fall back to TRUNCATED mode."""

    @pytest.mark.asyncio
    async def test_llm_failure_truncated(self, launderer, mock_llm_service):
        mock_llm_service.get_completion.side_effect = Exception("API timeout")
        large_data = {"data": "x" * 10000}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=large_data,
        )
        assert result.mode == ProcessingMode.TRUNCATED
        assert result.error == "API timeout"
        assert "truncated" in result.content.lower()


class TestPreserveExact:
    """preserve_exact=True should always return RAW."""

    @pytest.mark.asyncio
    async def test_preserve_exact_large(self, launderer, mock_llm_service):
        large_data = {"data": "x" * 10000}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=large_data,
            preserve_exact=True,
        )
        assert result.mode == ProcessingMode.RAW
        mock_llm_service.get_completion.assert_not_called()

    @pytest.mark.asyncio
    async def test_docs_tools_bypass_laundering(self, launderer, mock_llm_service):
        large_data = {"data": "x" * 10000}
        result = await launderer.process_for_llm(
            tool_name="gcloud_docs_get_document_structure",
            raw_result=large_data,
        )
        assert result.mode == ProcessingMode.RAW
        assert result.strategy == "preserve_exact"
        mock_llm_service.get_completion.assert_not_called()

    @pytest.mark.asyncio
    async def test_slides_tools_bypass_laundering(self, launderer, mock_llm_service):
        large_data = {"data": "x" * 10000}
        result = await launderer.process_for_llm(
            tool_name="gcloud_slides_get_presentation_structure",
            raw_result=large_data,
        )
        assert result.mode == ProcessingMode.RAW
        assert result.strategy == "preserve_exact"
        mock_llm_service.get_completion.assert_not_called()

    @pytest.mark.asyncio
    async def test_sheets_tools_bypass_laundering(self, launderer, mock_llm_service):
        large_data = {"data": "x" * 10000}
        result = await launderer.process_for_llm(
            tool_name="gcloud_sheets_get_values",
            raw_result=large_data,
        )
        assert result.mode == ProcessingMode.RAW
        assert result.strategy == "preserve_exact"
        mock_llm_service.get_completion.assert_not_called()


class TestWorkspacePreserveRule:
    def test_docs_tools_match(self):
        assert should_preserve_exact_for_tool("gcloud_docs_get_document_structure")
        assert should_preserve_exact_for_tool("docs_edit_block")

    def test_slides_tools_match(self):
        assert should_preserve_exact_for_tool(
            "gcloud_slides_get_presentation_structure"
        )

    def test_sheets_tools_match(self):
        assert should_preserve_exact_for_tool("gcloud_sheets_get_values")

    def test_non_workspace_tool_does_not_match(self):
        assert not should_preserve_exact_for_tool("search_web")


class TestAlreadyProcessed:
    """Dicts with ALREADY_LAUNDERED_KEY should skip processing."""

    @pytest.mark.asyncio
    async def test_already_processed_detection(self, launderer, mock_llm_service):
        data = {"data": "x" * 10000, ALREADY_LAUNDERED_KEY: True}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=data,
        )
        assert result.mode == ProcessingMode.ALREADY_PROCESSED
        mock_llm_service.get_completion.assert_not_called()

    @pytest.mark.asyncio
    async def test_dict_without_marker_not_detected(self, launderer, mock_llm_service):
        """A dict without the marker should be processed normally."""
        data = {"data": "x" * 10000}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=data,
        )
        assert result.mode != ProcessingMode.ALREADY_PROCESSED

    @pytest.mark.asyncio
    async def test_already_processed_strips_marker_from_content(
        self, launderer, mock_llm_service
    ):
        """The __cl_processed__ marker must NOT appear in serialized LLM content."""
        data = {"data": "payload", ALREADY_LAUNDERED_KEY: True}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=data,
        )
        assert ALREADY_LAUNDERED_KEY not in result.content
        # But the original dict should still have the marker (no mutation)
        assert data[ALREADY_LAUNDERED_KEY] is True

    @pytest.mark.asyncio
    async def test_already_processed_does_not_mutate_source(
        self, launderer, mock_llm_service
    ):
        """Stripping the marker should use a copy, not mutate the input dict."""
        data = {"data": "payload", ALREADY_LAUNDERED_KEY: True}
        await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=data,
        )
        assert ALREADY_LAUNDERED_KEY in data


class TestKillSwitches:
    """Flag-based bypass logic."""

    @pytest.mark.asyncio
    async def test_global_kill_switch(self, launderer, mock_llm_service):
        with patch("app.services.context_launderer.settings") as mock_settings:
            mock_settings.context_launderer_enabled = False
            mock_settings.context_launderer_coordinator_enabled = True
            mock_settings.fast_model = "gpt-4o-mini"
            large_data = {"data": "x" * 10000}
            result = await launderer.process_for_llm(
                tool_name="search_web",
                raw_result=large_data,
                source_context="coordinator",
            )
            assert result.mode == ProcessingMode.RAW
            mock_llm_service.get_completion.assert_not_called()

    @pytest.mark.asyncio
    async def test_source_context_kill_switch(self, launderer, mock_llm_service):
        with patch("app.services.context_launderer.settings") as mock_settings:
            mock_settings.context_launderer_enabled = True
            mock_settings.context_launderer_coordinator_enabled = False
            mock_settings.context_launderer_task_executor_enabled = True
            mock_settings.context_launderer_research_enabled = True
            mock_settings.fast_model = "gpt-4o-mini"
            large_data = {"data": "x" * 10000}
            result = await launderer.process_for_llm(
                tool_name="search_web",
                raw_result=large_data,
                source_context="coordinator",
            )
            assert result.mode == ProcessingMode.RAW
            mock_llm_service.get_completion.assert_not_called()

    @pytest.mark.asyncio
    async def test_other_source_still_processes(self, launderer, mock_llm_service):
        """When coordinator is disabled, task_executor should still process."""
        with patch("app.services.context_launderer.settings") as mock_settings:
            mock_settings.context_launderer_enabled = True
            mock_settings.context_launderer_coordinator_enabled = False
            mock_settings.context_launderer_task_executor_enabled = True
            mock_settings.context_launderer_research_enabled = True
            mock_settings.fast_model = "gpt-4o-mini"
            large_data = {"data": "x" * 10000}
            result = await launderer.process_for_llm(
                tool_name="search_web",
                raw_result=large_data,
                source_context="task_executor",
            )
            assert result.mode == ProcessingMode.SUMMARY
            mock_llm_service.get_completion.assert_called_once()


class TestPreTruncation:
    """Results > 20K should be pre-truncated before LLM call."""

    @pytest.mark.asyncio
    async def test_pre_truncation_20k(self, launderer, mock_llm_service):
        huge_data = "x" * 50000
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=huge_data,
        )
        assert result.mode == ProcessingMode.SUMMARY
        # The prompt sent to LLM should have been truncated
        call_args = mock_llm_service.get_completion.call_args
        prompt_content = call_args.kwargs["messages"][1]["content"]
        # The result_str inside the prompt should be <= 20K + truncation suffix
        assert len(prompt_content) < 25000


class TestMaxOutputChars:
    """max_output_chars should cap final output."""

    @pytest.mark.asyncio
    async def test_max_output_chars_caps(self, launderer, mock_llm_service):
        mock_llm_service.get_completion.return_value = {"content": "S" * 20000}
        large_data = {"data": "x" * 10000}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=large_data,
            max_output_chars=100,
        )
        assert len(result.content) <= 120  # 100 + "... [truncated]"

    @pytest.mark.asyncio
    async def test_max_output_chars_none_uses_default(
        self, launderer, mock_llm_service
    ):
        """When max_output_chars is None, per-tool threshold applies."""
        small_data = {"data": "x" * 100}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=small_data,
            max_output_chars=None,
        )
        assert result.mode == ProcessingMode.RAW

    @pytest.mark.asyncio
    async def test_raw_with_max_output_chars_becomes_truncated(
        self, launderer, mock_llm_service
    ):
        """If max_output_chars truncates a below-threshold result, mode should be TRUNCATED."""
        # Below threshold (5000 for search_web) but exceeds max_output_chars
        data = {"data": "x" * 3000}
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result=data,
            max_output_chars=50,
        )
        assert result.mode == ProcessingMode.TRUNCATED


class TestMarkAsProcessed:
    """mark_as_processed() should set the marker key."""

    def test_sets_marker(self):
        d = {"key": "value"}
        mark_as_processed(d)
        assert d[ALREADY_LAUNDERED_KEY] is True

    def test_mutates_in_place(self):
        d = {"key": "value"}
        returned = mark_as_processed(d)
        assert returned is d


class TestLaunderedResultFields:
    """LaunderedResult fields should be correctly populated."""

    @pytest.mark.asyncio
    async def test_fields(self, launderer, mock_llm_service):
        result = await launderer.process_for_llm(
            tool_name="search_web",
            raw_result={"data": "small"},
            source_context="coordinator",
        )
        assert isinstance(result, LaunderedResult)
        assert result.tool_name == "search_web"
        assert result.source_context == "coordinator"
        assert result.original_size_chars == result.laundered_size_chars
        assert result.error is None


class TestProcessingModeEnum:
    """ProcessingMode should not contain dead variants."""

    def test_no_structured_mode(self):
        """STRUCTURED was removed — it should not exist."""
        assert not hasattr(ProcessingMode, "STRUCTURED")
        mode_values = {m.value for m in ProcessingMode}
        assert "structured" not in mode_values

    def test_expected_modes(self):
        expected = {"raw", "summary", "truncated", "already_processed"}
        assert {m.value for m in ProcessingMode} == expected


# ---------------------------------------------------------------------------
# CLO-001: Backward-compat shim
# ---------------------------------------------------------------------------


class TestBackwardCompatShim:
    """ToolResultSummarizer.summarize_if_needed() should delegate to launderer."""

    @pytest.mark.asyncio
    async def test_shim_returns_string(self, mock_llm_service):
        from app.services.tool_summarizer import ToolResultSummarizer

        summarizer = ToolResultSummarizer(mock_llm_service)
        # Small result — should return JSON string
        result = await summarizer.summarize_if_needed("search_web", {"data": "small"})
        assert isinstance(result, str)

    @pytest.mark.asyncio
    async def test_shim_summarizes_large(self, mock_llm_service):
        from app.services.tool_summarizer import ToolResultSummarizer

        summarizer = ToolResultSummarizer(mock_llm_service)
        large = {"data": "x" * 10000}
        result = await summarizer.summarize_if_needed("search_web", large)
        assert isinstance(result, str)
        assert result.startswith("[SUMMARIZED]")


# ---------------------------------------------------------------------------
# CLO-005: Metrics
# ---------------------------------------------------------------------------


class TestGlobalMetrics:
    """Global metrics should increment correctly."""

    @pytest.mark.asyncio
    async def test_metrics_increment(self, launderer, mock_llm_service):
        await launderer.process_for_llm(
            tool_name="search_web",
            raw_result={"data": "small"},
        )
        metrics = launderer.get_metrics()
        assert metrics["total_processed"] == 1
        assert metrics["mode_distribution"]["raw"] == 1
        assert metrics["total_laundering_ms"] >= 0
        assert metrics["avg_laundering_ms"] >= 0

    @pytest.mark.asyncio
    async def test_metrics_multiple_calls(self, launderer, mock_llm_service):
        # Small → RAW
        await launderer.process_for_llm(
            tool_name="search_web",
            raw_result={"data": "small"},
        )
        # Large → SUMMARY
        await launderer.process_for_llm(
            tool_name="search_web",
            raw_result={"data": "x" * 10000},
        )
        metrics = launderer.get_metrics()
        assert metrics["total_processed"] == 2
        assert metrics["mode_distribution"]["raw"] == 1
        assert metrics["mode_distribution"]["summary"] == 1
        assert metrics["total_laundering_ms"] >= metrics["avg_laundering_ms"]

    @pytest.mark.asyncio
    async def test_failure_counter(self, launderer, mock_llm_service):
        mock_llm_service.get_completion.side_effect = Exception("fail")
        await launderer.process_for_llm(
            tool_name="search_web",
            raw_result={"data": "x" * 10000},
        )
        metrics = launderer.get_metrics()
        assert metrics["helper_model_failures"] == 1
        assert metrics["mode_distribution"]["truncated"] == 1

    @pytest.mark.asyncio
    async def test_metrics_no_structured_bucket(self, launderer):
        """Mode distribution should not contain a 'structured' bucket."""
        metrics = launderer.get_metrics()
        assert "structured" not in metrics["mode_distribution"]
