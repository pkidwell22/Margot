"""Tests for memory extraction model decoupling (AGNOSTIC-203).

Verifies that MemoryExtractor uses the configured extraction model,
and that MemoryManager resolves it through the model catalog.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.memory.extractor import MemoryExtractor


# --- MemoryExtractor model passthrough ---


class TestExtractorModelPassthrough:
    """Verify extraction_model is passed to every get_completion() call."""

    @pytest.mark.asyncio
    async def test_semantic_extraction_passes_model(self):
        llm = MagicMock()
        llm.get_completion = AsyncMock(
            return_value={"content": '{"semantic_memories": []}'}
        )
        extractor = MemoryExtractor(
            llm_service=llm, extraction_model="custom/extraction-model"
        )

        await extractor.extract_semantic_memories(
            [{"role": "user", "content": "hello"}, {"role": "assistant", "content": "hi"}]
        )

        llm.get_completion.assert_called_once()
        call_kwargs = llm.get_completion.call_args
        assert call_kwargs.kwargs.get("model") == "custom/extraction-model"

    @pytest.mark.asyncio
    async def test_episodic_summary_passes_model(self):
        llm = MagicMock()
        llm.get_completion = AsyncMock(
            return_value={
                "content": '{"summary": "test", "key_topics": ["a"], "importance": 0.5}'
            }
        )
        extractor = MemoryExtractor(
            llm_service=llm, extraction_model="custom/extraction-model"
        )

        messages = [{"role": "user", "content": f"msg {i}"} for i in range(6)]
        await extractor.create_episodic_summary(messages, conversation_id="conv-1")

        llm.get_completion.assert_called_once()
        call_kwargs = llm.get_completion.call_args
        assert call_kwargs.kwargs.get("model") == "custom/extraction-model"

    @pytest.mark.asyncio
    async def test_workflow_detection_passes_model(self):
        llm = MagicMock()
        llm.get_completion = AsyncMock(
            return_value={"content": '{"workflow": null}'}
        )
        extractor = MemoryExtractor(
            llm_service=llm, extraction_model="custom/extraction-model"
        )

        messages = [
            {"role": "user", "content": "do a thing", "tool_calls": ["web_search"]},
            {"role": "assistant", "content": "done", "tool_results": "result"},
        ] * 3
        await extractor.identify_workflow_patterns(messages)

        llm.get_completion.assert_called_once()
        call_kwargs = llm.get_completion.call_args
        assert call_kwargs.kwargs.get("model") == "custom/extraction-model"


class TestExtractorNoneModelPreservesDefault:
    """When extraction_model is None, get_completion() uses its own default."""

    @pytest.mark.asyncio
    async def test_none_model_passes_none(self):
        llm = MagicMock()
        llm.get_completion = AsyncMock(
            return_value={"content": '{"semantic_memories": []}'}
        )
        extractor = MemoryExtractor(llm_service=llm, extraction_model=None)

        await extractor.extract_semantic_memories(
            [{"role": "user", "content": "hello"}, {"role": "assistant", "content": "hi"}]
        )

        call_kwargs = llm.get_completion.call_args
        assert call_kwargs.kwargs.get("model") is None


# --- MemoryManager catalog resolution ---


class TestMemoryManagerCatalogResolution:
    """Verify MemoryManager resolves extraction model through the catalog."""

    @patch("app.services.memory.memory_manager.MemoryExtractor")
    @patch("app.services.models.catalog.settings")
    def test_uses_catalog_default_when_no_dedicated_model(
        self, mock_catalog_settings, mock_extractor_cls
    ):
        from app.services.models.catalog import ModelCatalog
        from app.services.models.types import ModelProfile

        # Set up catalog settings
        mock_catalog_settings.coordinator_default_model = ""
        mock_catalog_settings.coordinator_model = "x-ai/grok-4.1-fast"
        mock_catalog_settings.memory_extraction_model = ""

        # Create a profile for the default model
        profile = ModelProfile(
            model_id="x-ai/grok-4.1-fast",
            display_name="Grok",
            provider="xai",
            family="grok",
            tier="certified",
            supports_streaming=True,
            supports_tool_calls=True,
            supports_parallel_tool_calls=True,
            supports_structured_output=True,
            supports_reasoning_toggle=True,
            supports_stream_usage=True,
            supports_prompt_caching=True,
            reasoning_mode="openrouter_reasoning",
            tool_call_reliability="high",
            json_reliability="high",
            latency_class="fast",
            cost_class="low",
        )

        catalog = ModelCatalog({"x-ai/grok-4.1-fast": profile})
        with patch(
            "app.services.models.get_model_catalog",
            return_value=catalog,
        ):
            with patch("app.config.settings") as mgr_settings:
                mgr_settings.memory_extraction_model = ""
                # Also set coordinator settings for catalog resolution
                mgr_settings.coordinator_default_model = ""
                mgr_settings.coordinator_model = "x-ai/grok-4.1-fast"
                from app.services.memory.memory_manager import MemoryManager

                _ = MemoryManager(user_id="test-user")

        mock_extractor_cls.assert_called_once_with(
            extraction_model="x-ai/grok-4.1-fast"
        )

    @patch("app.services.memory.memory_manager.MemoryExtractor")
    @patch("app.services.models.catalog.settings")
    def test_uses_dedicated_model_when_configured(
        self, mock_catalog_settings, mock_extractor_cls
    ):
        from app.services.models.catalog import ModelCatalog
        from app.services.models.types import ModelProfile

        mock_catalog_settings.coordinator_default_model = ""
        mock_catalog_settings.coordinator_model = "x-ai/grok-4.1-fast"
        mock_catalog_settings.memory_extraction_model = ""

        profile = ModelProfile(
            model_id="x-ai/grok-4.1-fast",
            display_name="Grok",
            provider="xai",
            family="grok",
            tier="certified",
            supports_streaming=True,
            supports_tool_calls=True,
            supports_parallel_tool_calls=True,
            supports_structured_output=True,
            supports_reasoning_toggle=True,
            supports_stream_usage=True,
            supports_prompt_caching=True,
            reasoning_mode="openrouter_reasoning",
            tool_call_reliability="high",
            json_reliability="high",
            latency_class="fast",
            cost_class="low",
        )

        catalog = ModelCatalog({"x-ai/grok-4.1-fast": profile})
        with patch(
            "app.services.models.get_model_catalog",
            return_value=catalog,
        ):
            with patch("app.config.settings") as mgr_settings:
                mgr_settings.memory_extraction_model = "openai/gpt-4o-mini"
                mgr_settings.coordinator_default_model = ""
                mgr_settings.coordinator_model = "x-ai/grok-4.1-fast"
                from app.services.memory.memory_manager import MemoryManager

                _ = MemoryManager(user_id="test-user")

        mock_extractor_cls.assert_called_once_with(
            extraction_model="openai/gpt-4o-mini"
        )

    @patch("app.services.memory.memory_manager.MemoryExtractor")
    def test_falls_back_to_none_on_catalog_error(self, mock_extractor_cls):
        with patch(
            "app.services.models.get_model_catalog",
            side_effect=RuntimeError("No profiles"),
        ):
            from app.services.memory.memory_manager import MemoryManager

            _ = MemoryManager(user_id="test-user")

        mock_extractor_cls.assert_called_once_with(extraction_model=None)
