"""
Tests for DRP3-002: Unified Researcher Agent

Tests the ResearcherAgent class that performs independent research
on an assigned angle using a 5-phase methodology.
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.deep_research_v2.researcher_agent import ResearcherAgent
from app.services.deep_research_v2.models import (
    AngleAssignment,
    SearchRecord,
    Source,
    Finding,
    SearchType,
    ConfidenceLevel,
)
from app.services.deep_research_v2.config import RESEARCHER_CONFIGS


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def sample_angle():
    """Create a sample angle assignment."""
    return AngleAssignment(
        angle_id=1,
        title="Historical Context",
        description="Explore the historical background and evolution of the topic",
        key_questions=[
            "What are the origins of this phenomenon?",
            "How has it evolved over time?",
            "What were the key milestones?",
        ],
        assigned_agent="google/gemini-2.5-flash",
        suggested_search_types=["academic", "historical", "news archive"],
    )


@pytest.fixture
def researcher_agent(sample_angle):
    """Create a ResearcherAgent with mocked dependencies."""
    config = RESEARCHER_CONFIGS["agent_1"]

    agent = ResearcherAgent(
        agent_id=1,
        config=config,
        angle=sample_angle,
        user_id="test_user",
        connection_id="test_connection",
        emit_event=AsyncMock(),
    )

    return agent


@pytest.fixture
def mock_emit_event():
    """Create a mock event emitter."""
    return AsyncMock()


# =============================================================================
# INITIALIZATION TESTS
# =============================================================================

class TestResearcherAgentInit:
    """Test ResearcherAgent initialization."""

    def test_initialization(self, researcher_agent):
        """Test agent initializes correctly."""
        assert researcher_agent.agent_id == 1
        assert researcher_agent.user_id == "test_user"
        assert researcher_agent.connection_id == "test_connection"
        assert researcher_agent.angle.title == "Historical Context"

    def test_has_tool_filter(self, researcher_agent):
        """Agent should have tool filter initialized."""
        assert researcher_agent.tool_filter is not None
        # Should only allow read tools
        assert researcher_agent.tool_filter.is_allowed("web_search")
        assert not researcher_agent.tool_filter.is_allowed("write_file")

    def test_has_tool_guard(self, researcher_agent):
        """Agent should have tool guard initialized."""
        assert researcher_agent.tool_guard is not None

    def test_has_search_manager(self, researcher_agent):
        """Agent should have search manager initialized."""
        assert researcher_agent.search_manager is not None

    def test_has_insight_generator(self, researcher_agent):
        """Agent should have insight generator initialized."""
        assert researcher_agent.insight_generator is not None

    def test_has_source_assessor(self, researcher_agent):
        """Agent should have source assessor initialized."""
        assert researcher_agent.source_assessor is not None

    def test_initial_state(self, researcher_agent):
        """Agent should have clean initial state."""
        assert len(researcher_agent.searches_performed) == 0
        assert len(researcher_agent.sources_found) == 0
        assert len(researcher_agent.findings) == 0
        assert researcher_agent.tool_calls_made == 0
        assert researcher_agent.criticism_search_completed is False

    def test_system_prompt_built(self, researcher_agent):
        """System prompt should contain angle information."""
        prompt = researcher_agent.system_prompt

        assert "Historical Context" in prompt
        assert "origins" in prompt.lower() or "historical" in prompt.lower()


# =============================================================================
# TOOL AVAILABILITY TESTS
# =============================================================================

class TestToolAvailability:
    """Test tool filtering and availability."""

    def test_get_available_tools_returns_list(self, researcher_agent):
        """get_available_tools should return a list."""
        tools = researcher_agent.get_available_tools()
        assert isinstance(tools, list)

    def test_web_search_available(self, researcher_agent):
        """Web search should be in available tools."""
        tools = researcher_agent.get_available_tools()
        tool_names = []

        for tool in tools:
            if isinstance(tool, dict):
                if "function" in tool:
                    tool_names.append(tool["function"].get("name", ""))
                else:
                    tool_names.append(tool.get("name", ""))

        assert "web_search" in tool_names

    def test_web_fetch_available(self, researcher_agent):
        """Web fetch should be in available tools."""
        tools = researcher_agent.get_available_tools()
        tool_names = []

        for tool in tools:
            if isinstance(tool, dict):
                if "function" in tool:
                    tool_names.append(tool["function"].get("name", ""))
                else:
                    tool_names.append(tool.get("name", ""))

        assert "web_fetch" in tool_names


# =============================================================================
# SEARCH CLASSIFICATION TESTS
# =============================================================================

class TestSearchClassification:
    """Test search query classification."""

    def test_classify_criticism_search(self, researcher_agent):
        """Queries with criticism keywords should be classified as CRITICISM."""
        queries = [
            "criticism of climate change policy",
            "problems with renewable energy",
            "arguments against nuclear power",
            "limitations of solar panels",
        ]

        for query in queries:
            search_type = researcher_agent._classify_search_type(query)
            assert search_type == SearchType.CRITICISM, f"Failed for: {query}"

    def test_classify_verification_search(self, researcher_agent):
        """Queries with verification keywords should be classified as VERIFICATION."""
        queries = [
            "verify carbon emission statistics",
            "fact check renewable energy claims",
            "confirm solar panel efficiency data",
        ]

        for query in queries:
            search_type = researcher_agent._classify_search_type(query)
            assert search_type == SearchType.VERIFICATION, f"Failed for: {query}"

    def test_classify_broad_search_early(self, researcher_agent):
        """Early searches should be classified as BROAD."""
        # No searches performed yet
        search_type = researcher_agent._classify_search_type("solar energy overview")
        assert search_type == SearchType.BROAD

    def test_classify_deep_dive_after_initial(self, researcher_agent):
        """Later searches should be classified as DEEP_DIVE."""
        # Simulate 5 searches already performed
        for i in range(5):
            researcher_agent.searches_performed.append(SearchRecord(
                query=f"test query {i}",
                search_type=SearchType.BROAD,
                phase=2,  # Phase 2: Broad discovery
                results_count=10,
            ))

        search_type = researcher_agent._classify_search_type("specific technical detail")
        assert search_type == SearchType.DEEP


# =============================================================================
# TOOL EXECUTION TESTS
# =============================================================================

class TestToolExecution:
    """Test tool execution with guards."""

    @pytest.mark.asyncio
    async def test_execute_allowed_tool(self, researcher_agent):
        """Allowed tools should execute successfully."""
        mock_result = [{"title": "Test Result", "url": "https://example.com"}]

        with patch("app.mcp.tool_router.execute_tool", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            result = await researcher_agent.execute_tool(
                "web_search",
                {"query": "test query"}
            )

            # Result may be enriched with extra fields (source_tier, etc.)
            assert isinstance(result, list)
            assert len(result) == 1
            assert result[0]["title"] == "Test Result"
            assert result[0]["url"] == "https://example.com"
            assert researcher_agent.tool_calls_made == 1

    @pytest.mark.asyncio
    async def test_execute_blocked_tool(self, researcher_agent):
        """Blocked tools should return error."""
        result = await researcher_agent.execute_tool(
            "write_file",
            {"path": "/test", "content": "test"}
        )

        assert "error" in result
        assert "not available" in result["error"]
        # Blocked tools don't count as tool calls
        assert researcher_agent.tool_calls_made == 0

    @pytest.mark.asyncio
    async def test_search_tracking(self, researcher_agent):
        """Web searches should be tracked."""
        mock_result = [{"title": "Test", "url": "https://example.com"}]

        with patch("app.mcp.tool_router.execute_tool", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            await researcher_agent.execute_tool(
                "web_search",
                {"query": "criticism of topic"}
            )

            assert len(researcher_agent.searches_performed) == 1
            assert researcher_agent.searches_performed[0].query == "criticism of topic"
            assert researcher_agent.searches_performed[0].search_type == SearchType.CRITICISM

    @pytest.mark.asyncio
    async def test_criticism_search_tracking(self, researcher_agent):
        """Criticism searches should be flagged."""
        mock_result = []

        with patch("app.mcp.tool_router.execute_tool", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = mock_result

            assert researcher_agent.criticism_search_completed is False

            await researcher_agent.execute_tool(
                "web_search",
                {"query": "criticism of climate change policy"}
            )

            assert researcher_agent.criticism_search_completed is True

    @pytest.mark.asyncio
    async def test_tool_execution_error_handling(self, researcher_agent):
        """Tool execution errors should be handled gracefully."""
        with patch("app.mcp.tool_router.execute_tool", new_callable=AsyncMock) as mock_execute:
            mock_execute.side_effect = Exception("Network error")

            result = await researcher_agent.execute_tool(
                "web_search",
                {"query": "test"}
            )

            assert "error" in result
            assert "Network error" in result["error"]


# =============================================================================
# AGENT STATE TESTS
# =============================================================================

class TestAgentState:
    """Test agent state management."""

    def test_add_source(self, researcher_agent):
        """Adding sources should update state."""
        source = Source(
            url="https://example.com",
            title="Test Source",
            credibility_tier=1,
            credibility_rationale="Academic source",
            snippet="Test content",
        )

        researcher_agent.sources_found.append(source)
        assert len(researcher_agent.sources_found) == 1
        assert researcher_agent.sources_found[0].credibility_tier == 1

    def test_add_finding(self, researcher_agent):
        """Adding findings should update state."""
        finding = Finding(
            claim="Test claim",
            evidence="Supporting evidence",
            confidence=ConfidenceLevel.HIGH,
            implications="Important implication",
            supporting_sources=["https://example.com"],
        )

        researcher_agent.findings.append(finding)
        assert len(researcher_agent.findings) == 1
        assert researcher_agent.findings[0].confidence == ConfidenceLevel.HIGH


# =============================================================================
# CONFIG TESTS
# =============================================================================

class TestResearcherConfig:
    """Test researcher configuration."""

    def test_all_agents_have_configs(self):
        """All agent keys should have configs."""
        expected_agents = ["agent_1", "agent_2", "agent_3", "agent_4"]

        for agent in expected_agents:
            assert agent in RESEARCHER_CONFIGS, f"Missing config for {agent}"

    def test_configs_have_required_fields(self):
        """All configs should have required fields."""
        for agent_key, config in RESEARCHER_CONFIGS.items():
            assert config.model is not None, f"{agent_key} config missing model"
            assert config.timeout_seconds > 0, f"{agent_key} config missing timeout"
            assert config.min_searches > 0, f"{agent_key} config missing min_searches"
            assert config.max_searches > 0, f"{agent_key} config missing max_searches"

    def test_configs_have_expected_models(self):
        """All researcher agents should use grok-4.1-fast."""
        config_models = [c.model for c in RESEARCHER_CONFIGS.values()]
        assert all(m == "x-ai/grok-4.1-fast" for m in config_models), (
            f"Expected all agents to use x-ai/grok-4.1-fast, got {config_models}"
        )


# =============================================================================
# INLINE PROMPT TESTS
# =============================================================================

class TestInlinePrompt:
    """Test inline prompt fallback."""

    def test_inline_prompt_generation(self, researcher_agent):
        """Inline prompt should contain angle information."""
        prompt = researcher_agent._get_inline_prompt()

        assert "Historical Context" in prompt
        assert "origins" in prompt.lower()
        assert "5-12" in prompt  # Search count requirement
        assert "criticism" in prompt.lower()  # Criticism requirement
        assert "500-1500" in prompt  # Word count requirement


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
