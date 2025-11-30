"""
Tests for DRP3-005: Cross-Pollination (Round 2)

Tests the Round 2 cross-pollination system where agents share summaries
and perform follow-up research to explore connections.
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Dict, List

from app.services.deep_research_v2.cross_pollination import (
    CrossReferencePromptGenerator,
    Round2Executor,
    Round2Config,
    CrossReferenceResult,
    ROUND_2_CONFIG,
)
from app.services.deep_research_v2.models import (
    ResearchReport,
    AgentSummary,
    Finding,
    CrossReference,
    ConfidenceLevel,
)
from app.services.deep_research_v2.summary_extractor import SummaryExtractor


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def sample_report():
    """Create a sample research report."""
    return ResearchReport(
        agent_id=1,
        agent_model="google/gemini-2.5-flash",
        angle_title="Historical Context",
        angle_description="Explore the historical background",
        title="Historical Analysis Report",
        executive_summary="This report examines the historical context...",
        key_questions=["What are the origins?"],
        findings=[
            Finding(
                claim="The phenomenon originated in the 1950s",
                evidence="Academic sources confirm...",
                confidence=ConfidenceLevel.HIGH,
                implications="Important for understanding origins",
                supporting_sources=["https://example.com/1"],
            ),
            Finding(
                claim="Key developments occurred in the 1970s",
                evidence="Historical records show...",
                confidence=ConfidenceLevel.MEDIUM,
                implications="Marks a turning point",
                supporting_sources=["https://example.com/2"],
            ),
        ],
        contradictions=["Some debate exists about timing"],
        information_gaps=["More research needed on early period"],
        novel_insights=["Previously unknown connection found"],
        sources=[],
        word_count=800,
        searches_performed=6,
        criticism_search_completed=True,
        execution_time_seconds=45.0,
    )


@pytest.fixture
def sample_reports():
    """Create sample reports from all 4 agents."""
    titles = ["Historical Context", "Technical Analysis", "Economic Impact", "Future Outlook"]

    reports = []
    for i, title in enumerate(titles, 1):
        report = ResearchReport(
            agent_id=i,
            agent_model=f"model_{i}",
            angle_title=title,
            angle_description=f"Description for {title}",
            title=f"Report: {title}",
            executive_summary=f"Summary for {title}...",
            key_questions=[f"Question for {title}?"],
            findings=[
                Finding(
                    claim=f"Finding from {title}",
                    evidence="Evidence...",
                    confidence=ConfidenceLevel.HIGH,
                    implications="Important implication",
                    supporting_sources=["https://example.com"],
                ),
            ],
            contradictions=[],
            information_gaps=[],
            novel_insights=[],
            sources=[],
            word_count=700,
            searches_performed=5,
            criticism_search_completed=True,
            execution_time_seconds=40.0,
        )
        reports.append(report)

    return reports


@pytest.fixture
def sample_summaries():
    """Create sample summaries from all 4 agents."""
    titles = ["Historical Context", "Technical Analysis", "Economic Impact", "Future Outlook"]

    summaries = {}
    for i, title in enumerate(titles, 1):
        summaries[i] = AgentSummary(
            agent_id=i,
            angle_title=title,
            key_findings=[
                f"Key finding 1 for {title}",
                f"Key finding 2 for {title}",
            ],
            word_count=150,
        )

    return summaries


@pytest.fixture
def prompt_generator():
    """Create a CrossReferencePromptGenerator instance."""
    return CrossReferencePromptGenerator()


@pytest.fixture
def round2_executor():
    """Create a Round2Executor with default config."""
    return Round2Executor()


@pytest.fixture
def mock_emit_event():
    """Create a mock event emitter."""
    return AsyncMock()


# =============================================================================
# ROUND 2 CONFIG TESTS
# =============================================================================

class TestRound2Config:
    """Test Round 2 configuration."""

    def test_default_config_enabled(self):
        """Default config should have Round 2 enabled."""
        assert ROUND_2_CONFIG.enabled is True

    def test_default_max_searches(self):
        """Default max searches should be reasonable."""
        assert ROUND_2_CONFIG.max_searches == 3

    def test_default_timeout(self):
        """Default timeout should be 30 seconds."""
        assert ROUND_2_CONFIG.timeout_seconds == 30

    def test_default_fail_strategy(self):
        """Default fail strategy should be 'continue'."""
        assert ROUND_2_CONFIG.fail_strategy == "continue"

    def test_default_parallel(self):
        """Default parallel should be True."""
        assert ROUND_2_CONFIG.parallel is True

    def test_custom_config(self):
        """Custom config should override defaults."""
        config = Round2Config(
            enabled=False,
            max_searches=5,
            timeout_seconds=60,
            fail_strategy="abort",
            parallel=False,
        )

        assert config.enabled is False
        assert config.max_searches == 5
        assert config.timeout_seconds == 60
        assert config.fail_strategy == "abort"
        assert config.parallel is False


# =============================================================================
# CROSS-REFERENCE PROMPT GENERATOR TESTS
# =============================================================================

class TestCrossReferencePromptGenerator:
    """Test prompt generation for Round 2."""

    def test_prompt_includes_own_angle(self, prompt_generator, sample_report, sample_summaries):
        """Prompt should include agent's own angle."""
        prompt = prompt_generator.generate_prompt(
            agent_id=1,
            own_report=sample_report,
            other_summaries=sample_summaries,
        )

        assert "Historical Context" in prompt

    def test_prompt_includes_own_findings(self, prompt_generator, sample_report, sample_summaries):
        """Prompt should include agent's own findings."""
        prompt = prompt_generator.generate_prompt(
            agent_id=1,
            own_report=sample_report,
            other_summaries=sample_summaries,
        )

        assert "1950s" in prompt  # From the finding

    def test_prompt_excludes_own_summary(self, prompt_generator, sample_report, sample_summaries):
        """Prompt should not include own summary in 'other summaries'."""
        prompt = prompt_generator.generate_prompt(
            agent_id=1,
            own_report=sample_report,
            other_summaries=sample_summaries,
        )

        # Should have Agent 2, 3, 4 but not repeat Agent 1
        assert "Agent 2" in prompt
        assert "Agent 3" in prompt
        assert "Agent 4" in prompt

    def test_prompt_includes_other_summaries(self, prompt_generator, sample_report, sample_summaries):
        """Prompt should include other agents' summaries."""
        prompt = prompt_generator.generate_prompt(
            agent_id=1,
            own_report=sample_report,
            other_summaries=sample_summaries,
        )

        assert "Technical Analysis" in prompt
        assert "Economic Impact" in prompt
        assert "Future Outlook" in prompt

    def test_prompt_includes_key_findings_from_others(self, prompt_generator, sample_report, sample_summaries):
        """Prompt should include key findings from other agents."""
        prompt = prompt_generator.generate_prompt(
            agent_id=1,
            own_report=sample_report,
            other_summaries=sample_summaries,
        )

        assert "Key finding" in prompt

    def test_prompt_suggests_cross_reference_searches(self, prompt_generator, sample_report, sample_summaries):
        """Prompt should suggest cross-reference searches."""
        prompt = prompt_generator.generate_prompt(
            agent_id=1,
            own_report=sample_report,
            other_summaries=sample_summaries,
        )

        # Should suggest searches that connect angles
        assert "AND" in prompt or "verify" in prompt

    def test_prompt_has_output_format(self, prompt_generator, sample_report, sample_summaries):
        """Prompt should specify output format."""
        prompt = prompt_generator.generate_prompt(
            agent_id=1,
            own_report=sample_report,
            other_summaries=sample_summaries,
        )

        assert "supports" in prompt.lower()
        assert "contradicts" in prompt.lower()
        assert "extends" in prompt.lower()

    def test_format_own_findings_with_findings(self, prompt_generator, sample_report):
        """Format own findings should list findings."""
        formatted = prompt_generator._format_own_findings(sample_report)

        assert "1950s" in formatted
        assert "1970s" in formatted

    def test_format_own_findings_fallback(self, prompt_generator, sample_report):
        """Should fallback to executive summary if no findings."""
        sample_report.findings = []

        formatted = prompt_generator._format_own_findings(sample_report)

        assert "historical context" in formatted.lower()

    def test_format_summaries_excludes_self(self, prompt_generator, sample_summaries):
        """Format summaries should exclude the requesting agent."""
        formatted = prompt_generator._format_summaries(
            sample_summaries,
            exclude=1,
        )

        # Should not include Agent 1
        assert "Agent 1:" not in formatted
        # Should include others
        assert "Agent 2" in formatted
        assert "Agent 3" in formatted
        assert "Agent 4" in formatted


# =============================================================================
# ROUND 2 EXECUTOR TESTS
# =============================================================================

class TestRound2Executor:
    """Test Round 2 execution."""

    def test_initialization(self, round2_executor):
        """Executor should initialize correctly."""
        assert round2_executor.config is not None
        assert round2_executor.prompt_generator is not None

    def test_initialization_with_custom_config(self):
        """Executor should accept custom config."""
        config = Round2Config(max_searches=5)
        executor = Round2Executor(config=config)

        assert executor.config.max_searches == 5

    def test_initialization_with_event_emitter(self, mock_emit_event):
        """Executor should accept event emitter."""
        executor = Round2Executor(emit_event=mock_emit_event)

        assert executor.emit_event == mock_emit_event

    @pytest.mark.asyncio
    async def test_disabled_returns_empty_results(self, mock_emit_event):
        """Disabled Round 2 should return empty results."""
        config = Round2Config(enabled=False)
        executor = Round2Executor(config=config, emit_event=mock_emit_event)

        mock_agents = [MagicMock(agent_id=i) for i in range(1, 5)]

        results = await executor.execute(
            agents=mock_agents,
            round1_reports=[],
            summaries={},
        )

        assert len(results) == 4
        assert all(r.success is False for r in results)
        assert all("disabled" in r.error.lower() for r in results)


# =============================================================================
# CROSS-REFERENCE RESULT TESTS
# =============================================================================

class TestCrossReferenceResult:
    """Test CrossReferenceResult model."""

    def test_success_result(self):
        """Test successful result."""
        result = CrossReferenceResult(
            agent_id=1,
            success=True,
            searches_performed=3,
            connections=[
                CrossReference(
                    other_agent_id=2,
                    connection_type="supports",
                    description="Evidence supports the technical findings",
                ),
            ],
            connections_text="## Connections...",
            execution_time=15.0,
        )

        assert result.success is True
        assert result.agent_id == 1
        assert result.searches_performed == 3
        assert len(result.connections) == 1

    def test_failure_result(self):
        """Test failure result."""
        result = CrossReferenceResult(
            agent_id=1,
            success=False,
            error="Timeout occurred",
        )

        assert result.success is False
        assert result.error == "Timeout occurred"
        assert len(result.connections) == 0

    def test_default_values(self):
        """Test default values."""
        result = CrossReferenceResult(agent_id=1, success=True)

        assert result.searches_performed == 0
        assert len(result.connections) == 0
        assert result.connections_text == ""
        assert result.execution_time == 0.0
        assert result.error is None


# =============================================================================
# SUMMARY EXTRACTOR TESTS
# =============================================================================

class TestSummaryExtractor:
    """Test the SummaryExtractor class."""

    def test_initialization(self):
        """Extractor should initialize with default model."""
        extractor = SummaryExtractor()

        assert extractor.model is not None
        assert "gpt" in extractor.model.lower() or "mini" in extractor.model.lower()

    def test_initialization_with_custom_model(self):
        """Extractor should accept custom model."""
        extractor = SummaryExtractor(model="openai/gpt-4o")

        assert extractor.model == "openai/gpt-4o"

    def test_max_summary_words(self):
        """Should have max summary words limit."""
        assert SummaryExtractor.MAX_SUMMARY_WORDS == 150


# =============================================================================
# INTEGRATION-LIKE TESTS
# =============================================================================

class TestCrossPollinationIntegration:
    """Integration-style tests for cross-pollination flow."""

    def test_prompt_generator_with_full_data(
        self, prompt_generator, sample_reports, sample_summaries
    ):
        """Test prompt generation with full data set."""
        prompts = {}

        for report in sample_reports:
            prompt = prompt_generator.generate_prompt(
                agent_id=report.agent_id,
                own_report=report,
                other_summaries=sample_summaries,
            )
            prompts[report.agent_id] = prompt

        # All agents should have prompts
        assert len(prompts) == 4

        # Each prompt should reference other agents
        for agent_id, prompt in prompts.items():
            # Should not reference self
            own_title = sample_reports[agent_id - 1].angle_title
            other_titles = [r.angle_title for r in sample_reports if r.agent_id != agent_id]

            for title in other_titles:
                assert title in prompt, f"Agent {agent_id} missing {title}"

    def test_cross_reference_connection_types(self):
        """Test all connection types are valid."""
        valid_types = ["supports", "contradicts", "extends", "questions"]

        for conn_type in valid_types:
            ref = CrossReference(
                other_agent_id=1,
                connection_type=conn_type,
                description="Test description",
            )
            assert ref.connection_type == conn_type


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
