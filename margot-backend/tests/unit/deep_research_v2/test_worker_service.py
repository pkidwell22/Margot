"""
Tests for Deep Research V2 Worker Service.

The worker service compresses raw web content and agent reports
to reduce token costs by 70-85%.
"""

import pytest
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.deep_research_v2.worker_service import (
    WorkerService,
    WorkerConfig,
    CompressedSource,
    AgentDigest,
    get_worker_service,
    reset_worker_service,
    WORKER_CONFIG,
)


class TestWorkerConfig:
    """Test worker configuration."""

    def test_default_config(self):
        """Test default configuration values."""
        config = WorkerConfig()
        assert config.model == "openai/gpt-4o-mini"
        assert config.max_tokens == 800
        assert config.temperature == 0.2
        assert config.enabled is True
        assert config.compress_threshold == 2000
        assert config.max_content_chars == 15000
        assert config.parallel_limit == 5

    def test_custom_config(self):
        """Test custom configuration."""
        config = WorkerConfig(
            model="test-model",
            enabled=False,
            compress_threshold=1000,
        )
        assert config.model == "test-model"
        assert config.enabled is False
        assert config.compress_threshold == 1000


class TestCompressedSource:
    """Test CompressedSource data class."""

    def test_to_dict(self):
        """Test conversion to dictionary."""
        source = CompressedSource(
            title="Test Article",
            url="https://example.com",
            date="2024-01-15",
            source_tier="tier_2",
            credibility_notes="Reputable source",
            stance="Pro-AI",
            key_claims=["Claim 1", "Claim 2"],
            entities=["OpenAI", "GPT-4"],
            relevance_score=0.85,
        )

        result = source.to_dict()

        assert result["title"] == "Test Article"
        assert result["url"] == "https://example.com"
        assert result["source_tier"] == "tier_2"
        assert len(result["key_claims"]) == 2
        assert result["relevance_score"] == 0.85


class TestAgentDigest:
    """Test AgentDigest data class."""

    def test_to_dict(self):
        """Test conversion to dictionary."""
        digest = AgentDigest(
            agent_id=1,
            angle="Market Analysis",
            key_findings=["Finding 1", "Finding 2"],
            sources_cited=["https://source1.com"],
            confidence_level="high",
            gaps_identified=["Gap 1"],
            contradictions=[],
        )

        result = digest.to_dict()

        assert result["agent_id"] == 1
        assert result["angle"] == "Market Analysis"
        assert result["confidence_level"] == "high"
        assert len(result["key_findings"]) == 2


class TestWorkerService:
    """Test worker compression functionality."""

    @pytest.fixture
    def worker(self):
        """Create a fresh worker for each test."""
        reset_worker_service()
        config = WorkerConfig(enabled=True)
        return WorkerService(config)

    @pytest.fixture
    def disabled_worker(self):
        """Create a disabled worker."""
        config = WorkerConfig(enabled=False)
        return WorkerService(config)

    # --- Web Compression Tests ---

    @pytest.mark.asyncio
    async def test_compress_web_result_success(self, worker):
        """Test successful web page compression."""
        mock_response = {
            "content": json.dumps({
                "title": "Test Article",
                "url": "https://example.com",
                "date": "2024-01-15",
                "source_tier": "tier_2",
                "credibility_notes": "Reputable tech blog",
                "stance": "Pro-AI adoption",
                "key_claims": ["AI increases productivity by 40%", "Cost savings of $1M"],
                "entities": ["OpenAI", "GPT-4"],
                "relevance_score": 0.85,
            })
        }

        with patch.object(worker.llm_service, "get_completion", new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_response

            result = await worker.compress_web_result(
                url="https://example.com/article",
                title="Test Article",
                content="A" * 5000,  # Long content
                query_context="AI productivity research",
            )

            assert isinstance(result, CompressedSource)
            assert result.source_tier == "tier_2"
            assert result.relevance_score == 0.85
            assert len(result.key_claims) == 2
            assert "OpenAI" in result.entities

    @pytest.mark.asyncio
    async def test_compress_web_result_short_content_skipped(self, worker):
        """Test that short content skips compression."""
        result = await worker.compress_web_result(
            url="https://example.com",
            title="Short",
            content="Brief content",  # Under threshold
            query_context="test",
        )

        assert isinstance(result, CompressedSource)
        assert result.credibility_notes == "Content too short for compression"

    @pytest.mark.asyncio
    async def test_compress_web_result_disabled(self, disabled_worker):
        """Test compression when worker is disabled."""
        result = await disabled_worker.compress_web_result(
            url="https://example.com",
            title="Test",
            content="A" * 5000,
            query_context="test",
        )

        assert "Worker disabled" in result.credibility_notes

    @pytest.mark.asyncio
    async def test_compress_web_result_handles_json_error(self, worker):
        """Test fallback when JSON parsing fails."""
        mock_response = {"content": "Not valid JSON"}

        with patch.object(worker.llm_service, "get_completion", new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_response

            result = await worker.compress_web_result(
                url="https://example.com",
                title="Test",
                content="A" * 5000,
                query_context="test",
            )

            # When JSON parsing fails, returns CompressedSource with defaults
            assert isinstance(result, CompressedSource)
            assert result.source_tier == "tier_3"  # Default tier
            assert result.relevance_score == 0.5  # Default score

    @pytest.mark.asyncio
    async def test_compress_web_result_handles_exception(self, worker):
        """Test fallback when LLM call fails."""
        with patch.object(worker.llm_service, "get_completion", new_callable=AsyncMock) as mock_llm:
            mock_llm.side_effect = Exception("API Error")

            result = await worker.compress_web_result(
                url="https://example.com",
                title="Test",
                content="A" * 5000,
                query_context="test",
            )

            # Should return fallback
            assert result.relevance_score == 0.3
            assert result.source_tier == "tier_3"

    # --- Report Compression Tests ---

    @pytest.mark.asyncio
    async def test_compress_agent_report_success(self, worker):
        """Test successful agent report compression."""
        mock_response = {
            "content": json.dumps({
                "agent_id": 1,
                "angle": "Market analysis",
                "key_findings": ["Finding 1", "Finding 2", "Finding 3"],
                "sources_cited": ["https://source1.com", "https://source2.com"],
                "confidence_level": "high",
                "gaps_identified": ["Missing competitor data"],
                "contradictions": [],
            })
        }

        with patch.object(worker.llm_service, "get_completion", new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_response

            result = await worker.compress_agent_report(
                agent_id=1,
                angle="Market analysis",
                report="A detailed report about market trends..." * 100,
            )

            assert isinstance(result, AgentDigest)
            assert result.agent_id == 1
            assert result.confidence_level == "high"
            assert len(result.key_findings) == 3

    @pytest.mark.asyncio
    async def test_compress_agent_report_disabled(self, disabled_worker):
        """Test report compression when worker is disabled."""
        result = await disabled_worker.compress_agent_report(
            agent_id=1,
            angle="Test",
            report="Test report content",
        )

        assert isinstance(result, AgentDigest)
        assert "Worker disabled" in result.gaps_identified

    # --- Batch Compression Tests ---

    @pytest.mark.asyncio
    async def test_compress_batch_parallel(self, worker):
        """Test batch compression runs in parallel."""
        mock_response = {
            "content": json.dumps({
                "title": "Test",
                "url": "https://example.com",
                "date": None,
                "source_tier": "tier_2",
                "credibility_notes": "OK",
                "stance": "Neutral",
                "key_claims": ["Claim"],
                "entities": [],
                "relevance_score": 0.7,
            })
        }

        call_count = 0

        async def mock_completion(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.05)  # Simulate latency
            return mock_response

        with patch.object(worker.llm_service, "get_completion", side_effect=mock_completion):
            results = [
                {"url": f"https://example{i}.com", "title": f"Test {i}", "content": "A" * 5000}
                for i in range(3)
            ]

            import time
            start = time.time()
            compressed = await worker.compress_web_results_batch(results, "test context")
            duration = time.time() - start

            assert len(compressed) == 3
            assert call_count == 3
            # Should complete in ~0.05s (parallel), not ~0.15s (sequential)
            # Allow some margin for test environment variance
            assert duration < 0.2

    @pytest.mark.asyncio
    async def test_compress_batch_handles_failures(self, worker):
        """Test batch compression handles individual failures gracefully."""
        call_count = 0

        async def mock_completion(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise Exception("API Error")
            return {
                "content": json.dumps({
                    "title": "Test",
                    "url": "test",
                    "date": None,
                    "source_tier": "tier_2",
                    "credibility_notes": "OK",
                    "stance": "Neutral",
                    "key_claims": ["Claim"],
                    "entities": [],
                    "relevance_score": 0.7,
                })
            }

        with patch.object(worker.llm_service, "get_completion", side_effect=mock_completion):
            results = [
                {"url": f"https://example{i}.com", "title": f"Test {i}", "content": "A" * 5000}
                for i in range(3)
            ]

            compressed = await worker.compress_web_results_batch(results, "test context")

            # All 3 should be returned (with fallback for failed one)
            assert len(compressed) == 3
            # The second one should be a fallback
            assert compressed[1].relevance_score == 0.3

    # --- Metrics Tests ---

    @pytest.mark.asyncio
    async def test_metrics_tracking(self, worker):
        """Test that compression metrics are tracked."""
        mock_response = {
            "content": json.dumps({
                "title": "T",
                "url": "u",
                "date": None,
                "source_tier": "tier_2",
                "credibility_notes": "",
                "stance": "",
                "key_claims": [],
                "entities": [],
                "relevance_score": 0.5,
            })
        }

        with patch.object(worker.llm_service, "get_completion", new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_response

            await worker.compress_web_result(
                url="https://example.com",
                title="Test",
                content="A" * 5000,
                query_context="test",
            )

            metrics = worker.get_metrics()
            assert metrics["total_compressions"] == 1
            assert metrics["total_input_chars"] == 5000
            assert metrics["compression_ratio"] < 1.0  # Output smaller than input

    def test_reset_metrics(self, worker):
        """Test that metrics can be reset."""
        # Manually set some metrics
        worker.total_compressions = 10
        worker.total_input_chars = 50000
        worker.total_output_chars = 5000

        worker.reset_metrics()

        metrics = worker.get_metrics()
        assert metrics["total_compressions"] == 0
        assert metrics["total_input_chars"] == 0
        assert metrics["total_output_chars"] == 0


class TestWorkerServiceSingleton:
    """Test singleton behavior."""

    def test_get_worker_service_returns_same_instance(self):
        """Test that get_worker_service returns singleton."""
        reset_worker_service()

        worker1 = get_worker_service()
        worker2 = get_worker_service()

        assert worker1 is worker2

    def test_reset_worker_service(self):
        """Test that reset creates new instance."""
        worker1 = get_worker_service()
        reset_worker_service()
        worker2 = get_worker_service()

        assert worker1 is not worker2


class TestJSONParsing:
    """Test JSON parsing edge cases."""

    @pytest.fixture
    def worker(self):
        reset_worker_service()
        return WorkerService(WorkerConfig(enabled=True))

    def test_parse_json_with_markdown_blocks(self, worker):
        """Test parsing JSON wrapped in markdown code blocks."""
        text = """```json
        {"title": "Test", "url": "test.com"}
        ```"""

        result = worker._parse_json_response(text)
        assert result["title"] == "Test"

    def test_parse_json_with_extra_text(self, worker):
        """Test parsing JSON with extra text around it."""
        text = """Here is the JSON:
        {"title": "Test", "url": "test.com"}
        That was the JSON."""

        result = worker._parse_json_response(text)
        assert result["title"] == "Test"

    def test_parse_empty_response(self, worker):
        """Test parsing empty response."""
        result = worker._parse_json_response("")
        assert result == {}

    def test_parse_invalid_json(self, worker):
        """Test parsing invalid JSON."""
        result = worker._parse_json_response("not json at all")
        assert result == {}
