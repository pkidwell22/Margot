"""
Tests for Deep Research Part 2 - Specialized Research System

DRP2-010: Testing & Validation

Tests cover:
1. KnowledgeGraph - Entity storage, deduplication, relationships
2. SpecializedResearchOrchestrator - Parallel execution, timeouts
3. ResearchSynthesizer - Report generation, knowledge graph building
4. API endpoints - REST + SSE streaming
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from dataclasses import dataclass
from datetime import datetime
from typing import List

# Import the modules we're testing
from app.services.deep_research.knowledge_graph import KnowledgeGraph, KGNode, KGEdge
from app.services.deep_research.specialized_orchestrator import (
    SpecializedResearchOrchestrator,
    OrchestrationResult,
    AgentResult,
)
from app.services.deep_research.specialized_synthesis import (
    ResearchSynthesizer,
    SynthesisResult,
)
from app.models.research import (
    SpecializedAgentType,
    SubagentOutput,
    SpecializedSource,
    SpecializedFact,
    SpecializedEntity,
    SourceType,
    SourceCredibility,
    EntityType,
)


# =============================================================================
# FIXTURES - Test Data
# =============================================================================

@pytest.fixture
def sample_entities():
    """Sample entities for testing"""
    return [
        SpecializedEntity(
            name="OpenAI",
            type=EntityType.ORGANIZATION,
            description="AI research company",
        ),
        SpecializedEntity(
            name="GPT-4",
            type=EntityType.PRODUCT,
            description="Large language model by OpenAI",
        ),
        SpecializedEntity(
            name="Sam Altman",
            type=EntityType.PERSON,
            description="CEO of OpenAI",
        ),
    ]


@pytest.fixture
def sample_sources():
    """Sample sources for testing"""
    return [
        SpecializedSource(
            url="https://openai.com/research",
            title="OpenAI Research",
            type=SourceType.WEB,
            credibility=SourceCredibility.HIGH,
            domain="openai.com",
        ),
        SpecializedSource(
            url="https://techcrunch.com/ai-news",
            title="TechCrunch AI News",
            type=SourceType.WEB,
            credibility=SourceCredibility.MEDIUM,
            domain="techcrunch.com",
        ),
    ]


@pytest.fixture
def sample_facts():
    """Sample facts for testing"""
    return [
        SpecializedFact(
            claim="GPT-4 was released in March 2023",
            confidence=0.95,
            sources=["https://openai.com/gpt-4"],
            date="2023-03-14",
            entities=["GPT-4", "OpenAI"],
        ),
        SpecializedFact(
            claim="OpenAI has over 700 employees",
            confidence=0.75,
            sources=["https://techcrunch.com/openai-growth"],
            entities=["OpenAI"],
        ),
    ]


@pytest.fixture
def sample_subagent_output(sample_entities, sample_sources, sample_facts):
    """Sample subagent output for testing"""
    return SubagentOutput(
        agent=SpecializedAgentType.EXPLORER,
        summary="Found information about OpenAI and GPT-4",
        sources=sample_sources,
        facts=sample_facts,
        entities=sample_entities,
        gaps=["Could not find employee count breakdown by role"],
        contradictions=[],
    )


# =============================================================================
# KNOWLEDGE GRAPH TESTS
# =============================================================================

class TestKnowledgeGraph:
    """Tests for KnowledgeGraph class"""

    def test_add_node_creates_new_node(self):
        """Test adding a new node to the graph"""
        kg = KnowledgeGraph()

        name_key = kg.add_node(
            name="OpenAI",
            entity_type="org",
            description="AI research company",
        )

        assert name_key == "openai"
        assert kg.node_count == 1
        node = kg.get_node("OpenAI")
        assert node is not None
        assert node.name == "OpenAI"
        assert node.entity_type == "org"
        assert node.mention_count == 1

    def test_add_node_deduplicates_by_name(self):
        """Test that adding same entity twice deduplicates"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("openai", "org", "AI research company with more detail")

        assert kg.node_count == 1
        node = kg.get_node("OpenAI")
        assert node.mention_count == 2
        # Should keep longer description
        assert "more detail" in node.description

    def test_add_node_with_source_url(self):
        """Test adding nodes with source URLs"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company", source_url="https://openai.com")
        kg.add_node("OpenAI", "org", "AI company", source_url="https://example.com")

        node = kg.get_node("OpenAI")
        assert len(node.source_urls) == 2
        assert "https://openai.com" in node.source_urls
        assert "https://example.com" in node.source_urls

    def test_add_edge_creates_relationship(self):
        """Test adding edges between nodes"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("GPT-4", "product", "Language model")
        kg.add_edge("OpenAI", "GPT-4", "created")

        assert kg.edge_count == 1
        connections = kg.get_connections("OpenAI")
        assert len(connections) == 1
        assert connections[0].relationship == "created"

    def test_add_edge_increases_weight_for_duplicates(self):
        """Test that duplicate edges increase weight"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("GPT-4", "product", "Language model")
        kg.add_edge("OpenAI", "GPT-4", "created")
        kg.add_edge("OpenAI", "GPT-4", "created")

        assert kg.edge_count == 1
        connections = kg.get_connections("OpenAI")
        assert connections[0].weight == 2.0

    def test_get_related_entities(self):
        """Test finding related entities"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("GPT-4", "product", "Language model")
        kg.add_node("Sam Altman", "person", "CEO")

        kg.add_edge("OpenAI", "GPT-4", "created")
        kg.add_edge("Sam Altman", "OpenAI", "leads")

        related = kg.get_related_entities("OpenAI")
        assert len(related) == 2
        assert "GPT-4" in related
        assert "Sam Altman" in related

    def test_infer_relationships_from_facts(self, sample_facts):
        """Test automatic relationship inference from co-occurring entities"""
        kg = KnowledgeGraph()

        kg.add_node("GPT-4", "product", "Language model")
        kg.add_node("OpenAI", "org", "AI company")

        inferred_count = kg.infer_relationships_from_facts(sample_facts)

        # First fact has 2 entities (GPT-4, OpenAI), should create 1 relationship
        assert inferred_count == 1
        assert kg.edge_count == 1

        edge = kg.edges[0]
        assert edge.relationship == "related_to"

    def test_get_top_entities(self):
        """Test getting most mentioned entities"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("OpenAI", "org", "AI company")  # 2nd mention
        kg.add_node("OpenAI", "org", "AI company")  # 3rd mention
        kg.add_node("GPT-4", "product", "Model")

        top = kg.get_top_entities(limit=2)

        assert len(top) == 2
        assert top[0].name == "OpenAI"
        assert top[0].mention_count == 3

    def test_get_entities_by_type(self):
        """Test filtering entities by type"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("Anthropic", "org", "AI safety company")
        kg.add_node("GPT-4", "product", "Model")

        orgs = kg.get_entities_by_type("org")

        assert len(orgs) == 2
        assert all(n.entity_type == "org" for n in orgs)

    def test_to_dict_export(self):
        """Test dictionary export"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("GPT-4", "product", "Model")
        kg.add_edge("OpenAI", "GPT-4", "created")

        data = kg.to_dict()

        assert "nodes" in data
        assert "edges" in data
        assert "stats" in data
        assert len(data["nodes"]) == 2
        assert len(data["edges"]) == 1
        assert data["stats"]["node_count"] == 2
        assert data["stats"]["edge_count"] == 1

    def test_to_mermaid_export(self):
        """Test Mermaid diagram export"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("GPT-4", "product", "Model")
        kg.add_edge("OpenAI", "GPT-4", "created")

        mermaid = kg.to_mermaid()

        assert "graph TD" in mermaid
        assert "openai" in mermaid
        assert "gpt_4" in mermaid
        assert "created" in mermaid
        assert "classDef orgStyle" in mermaid

    def test_to_cytoscape_export(self):
        """Test Cytoscape.js export"""
        kg = KnowledgeGraph()

        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("GPT-4", "product", "Model")
        kg.add_edge("OpenAI", "GPT-4", "created")

        cyto = kg.to_cytoscape()

        assert "elements" in cyto
        # Should have 2 nodes + 1 edge = 3 elements
        assert len(cyto["elements"]) == 3

    def test_merge_knowledge_graphs(self):
        """Test merging two knowledge graphs"""
        kg1 = KnowledgeGraph()
        kg1.add_node("OpenAI", "org", "AI company")

        kg2 = KnowledgeGraph()
        kg2.add_node("OpenAI", "org", "Better AI company description")
        kg2.add_node("GPT-4", "product", "Model")
        kg2.add_edge("OpenAI", "GPT-4", "created")

        kg1.merge(kg2)

        assert kg1.node_count == 2
        assert kg1.edge_count == 1
        # Merged node should have combined mentions
        node = kg1.get_node("OpenAI")
        assert node.mention_count >= 2

    def test_sanitize_for_mermaid(self):
        """Test Mermaid ID sanitization"""
        kg = KnowledgeGraph()

        # Test various problematic characters
        assert kg._sanitize_for_mermaid("Hello World") == "hello_world"
        assert kg._sanitize_for_mermaid("AT&T") == "atandt"
        assert kg._sanitize_for_mermaid("OpenAI (company)") == "openai_company"
        assert kg._sanitize_for_mermaid("version-2.0") == "version_2_0"


# =============================================================================
# ORCHESTRATOR TESTS
# =============================================================================

class TestOrchestrationResult:
    """Tests for OrchestrationResult dataclass"""

    def test_is_successful_with_minimum_agents(self):
        """Test success condition with minimum 2 agents"""
        result = OrchestrationResult(
            research_id="test-123",
            query="test query",
            agent_results=[],
            all_sources=[],
            all_facts=[],
            all_entities=[],
            contradictions=[],
            gaps=[],
            total_time=10.0,
            success_count=2,
        )

        assert result.is_successful is True

    def test_is_not_successful_with_one_agent(self):
        """Test failure condition with only 1 agent"""
        result = OrchestrationResult(
            research_id="test-123",
            query="test query",
            agent_results=[],
            all_sources=[],
            all_facts=[],
            all_entities=[],
            contradictions=[],
            gaps=[],
            total_time=10.0,
            success_count=1,
        )

        assert result.is_successful is False

    def test_get_agent_output(self, sample_subagent_output):
        """Test retrieving specific agent output"""
        agent_result = AgentResult(
            agent_type=SpecializedAgentType.EXPLORER,
            output=sample_subagent_output,
            success=True,
            execution_time=5.0,
        )

        result = OrchestrationResult(
            research_id="test-123",
            query="test query",
            agent_results=[agent_result],
            all_sources=[],
            all_facts=[],
            all_entities=[],
            contradictions=[],
            gaps=[],
            total_time=10.0,
            success_count=1,
        )

        output = result.get_agent_output(SpecializedAgentType.EXPLORER)
        assert output is not None
        assert output.agent == SpecializedAgentType.EXPLORER

    def test_get_agent_output_returns_none_for_missing(self):
        """Test None returned for missing agent"""
        result = OrchestrationResult(
            research_id="test-123",
            query="test query",
            agent_results=[],
            all_sources=[],
            all_facts=[],
            all_entities=[],
            contradictions=[],
            gaps=[],
            total_time=10.0,
            success_count=0,
        )

        output = result.get_agent_output(SpecializedAgentType.EXPLORER)
        assert output is None


class TestSpecializedResearchOrchestrator:
    """Tests for SpecializedResearchOrchestrator class"""

    @pytest.mark.asyncio
    async def test_orchestrator_initialization(self):
        """Test orchestrator initializes correctly"""
        orchestrator = SpecializedResearchOrchestrator(
            user_id="test-user",
            connection_id="test-connection",
        )

        assert orchestrator.user_id == "test-user"
        assert orchestrator.connection_id == "test-connection"
        assert orchestrator.research_id is not None

    @pytest.mark.asyncio
    async def test_progress_callback_registration(self):
        """Test adding progress callbacks"""
        orchestrator = SpecializedResearchOrchestrator(user_id="test-user")

        callback_called = False
        async def test_callback(progress):
            nonlocal callback_called
            callback_called = True

        orchestrator.add_progress_callback(test_callback)
        assert len(orchestrator.progress_callbacks) == 1

    @pytest.mark.asyncio
    async def test_agent_timeout_handling(self):
        """Test that agent timeouts are handled gracefully"""
        orchestrator = SpecializedResearchOrchestrator(user_id="test-user")
        orchestrator.AGENT_TIMEOUT = 0.1  # Very short timeout for testing

        # Mock agent that takes too long - use a proper async function
        async def slow_run(query):
            await asyncio.sleep(1)
            return None

        mock_agent = MagicMock()
        mock_agent.run = slow_run
        mock_agent.sources_found = []
        mock_agent.facts_extracted = []
        mock_agent.entities_discovered = []

        orchestrator.agents = {SpecializedAgentType.EXPLORER: mock_agent}

        result = await orchestrator._run_agent_with_timeout(
            SpecializedAgentType.EXPLORER,
            "test query"
        )

        assert result.success is False
        assert result.error == "Timeout"
        assert result.output is not None  # Partial output

    @pytest.mark.asyncio
    async def test_agent_exception_handling(self):
        """Test that agent exceptions are handled gracefully"""
        orchestrator = SpecializedResearchOrchestrator(user_id="test-user")

        # Mock agent that throws exception
        mock_agent = AsyncMock()
        mock_agent.run = AsyncMock(side_effect=ValueError("Test error"))

        orchestrator.agents = {SpecializedAgentType.EXPLORER: mock_agent}

        result = await orchestrator._run_agent_with_timeout(
            SpecializedAgentType.EXPLORER,
            "test query"
        )

        assert result.success is False
        assert "Test error" in result.error
        assert result.output is None


# =============================================================================
# SYNTHESIS TESTS
# =============================================================================

class TestResearchSynthesizer:
    """Tests for ResearchSynthesizer class"""

    def test_build_knowledge_graph_from_entities(self, sample_entities, sample_facts):
        """Test knowledge graph construction from orchestration results"""
        synthesizer = ResearchSynthesizer()

        # Create mock orchestration result
        result = OrchestrationResult(
            research_id="test-123",
            query="test query",
            agent_results=[],
            all_sources=[],
            all_facts=sample_facts,
            all_entities=sample_entities,
            contradictions=[],
            gaps=[],
            total_time=10.0,
            success_count=2,
        )

        kg = synthesizer._build_knowledge_graph(result)

        assert kg.node_count == 3
        assert "openai" in kg.nodes
        assert "gpt-4" in kg.nodes
        assert "sam altman" in kg.nodes

    def test_format_facts_handles_empty_list(self):
        """Test facts formatting with empty list"""
        synthesizer = ResearchSynthesizer()

        result = synthesizer._format_facts([])

        assert result == "No facts extracted"

    def test_format_facts_with_facts(self, sample_facts):
        """Test facts formatting with data"""
        synthesizer = ResearchSynthesizer()

        result = synthesizer._format_facts(sample_facts)

        assert "GPT-4 was released" in result
        assert "Confidence:" in result

    def test_format_sources_handles_empty_list(self):
        """Test sources formatting with empty list"""
        synthesizer = ResearchSynthesizer()

        result = synthesizer._format_sources([])

        assert result == "No sources found"

    def test_format_sources_with_sources(self, sample_sources):
        """Test sources formatting with data"""
        synthesizer = ResearchSynthesizer()

        result = synthesizer._format_sources(sample_sources)

        assert "OpenAI Research" in result
        assert "[1]" in result

    def test_format_entities_handles_empty_list(self):
        """Test entities formatting with empty list"""
        synthesizer = ResearchSynthesizer()

        result = synthesizer._format_entities([])

        assert result == "No entities identified"

    def test_parse_report_json_valid_json(self):
        """Test JSON parsing with valid JSON"""
        synthesizer = ResearchSynthesizer()

        json_str = '{"summary": "Test summary", "sections": []}'

        result = synthesizer._parse_report_json(json_str)

        assert result["summary"] == "Test summary"

    def test_parse_report_json_with_markdown_wrapper(self):
        """Test JSON parsing with markdown code block"""
        synthesizer = ResearchSynthesizer()

        json_str = '```json\n{"summary": "Test summary"}\n```'

        result = synthesizer._parse_report_json(json_str)

        assert result["summary"] == "Test summary"

    def test_parse_report_json_invalid_returns_fallback(self):
        """Test JSON parsing fallback for invalid JSON"""
        synthesizer = ResearchSynthesizer()

        json_str = "This is not valid JSON"

        result = synthesizer._parse_report_json(json_str)

        assert "summary" in result
        assert "sections" in result

    def test_fallback_report_structure(self):
        """Test fallback report has required structure"""
        synthesizer = ResearchSynthesizer()

        fallback = synthesizer._fallback_report("test query", "test context")

        assert "summary" in fallback
        assert "sections" in fallback
        assert "contradictions" in fallback
        assert "gaps" in fallback
        assert len(fallback["sections"]) == 1


# =============================================================================
# PYDANTIC MODEL TESTS
# =============================================================================

class TestSpecializedModels:
    """Tests for Pydantic models"""

    def test_specialized_source_creation(self):
        """Test SpecializedSource model creation"""
        source = SpecializedSource(
            url="https://example.com",
            title="Example Source",
            type=SourceType.WEB,
            credibility=SourceCredibility.HIGH,
            domain="example.com",
        )

        assert source.url == "https://example.com"
        # With use_enum_values=True, it returns the string value
        assert source.credibility in [SourceCredibility.HIGH, "high"]

    def test_specialized_fact_confidence_validation(self):
        """Test SpecializedFact confidence is bounded 0-1"""
        fact = SpecializedFact(
            claim="Test claim",
            confidence=0.85,
            sources=["https://example.com"],
        )

        assert 0.0 <= fact.confidence <= 1.0

    def test_specialized_entity_creation(self):
        """Test SpecializedEntity model creation"""
        entity = SpecializedEntity(
            name="Test Entity",
            type=EntityType.ORGANIZATION,
            description="A test entity",
        )

        assert entity.name == "Test Entity"
        # With use_enum_values=True, it returns the string value
        assert entity.type in [EntityType.ORGANIZATION, "org"]

    def test_subagent_output_creation(self, sample_sources, sample_facts, sample_entities):
        """Test SubagentOutput model creation"""
        output = SubagentOutput(
            agent=SpecializedAgentType.EXPLORER,
            summary="Test summary",
            sources=sample_sources,
            facts=sample_facts,
            entities=sample_entities,
            gaps=[],
            contradictions=[],
        )

        assert output.agent == SpecializedAgentType.EXPLORER
        assert len(output.sources) == 2
        assert len(output.facts) == 2


# =============================================================================
# AGENT RESULT TESTS
# =============================================================================

class TestAgentResult:
    """Tests for AgentResult dataclass"""

    def test_agent_result_creation(self, sample_subagent_output):
        """Test AgentResult creation"""
        result = AgentResult(
            agent_type=SpecializedAgentType.EXPLORER,
            output=sample_subagent_output,
            success=True,
            execution_time=5.5,
        )

        assert result.agent_type == SpecializedAgentType.EXPLORER
        assert result.success is True
        assert result.execution_time == 5.5
        assert result.error is None

    def test_agent_result_with_error(self):
        """Test AgentResult with error"""
        result = AgentResult(
            agent_type=SpecializedAgentType.ANALYST,
            output=None,
            success=False,
            error="Connection timeout",
            execution_time=30.0,
        )

        assert result.success is False
        assert result.error == "Connection timeout"
        assert result.output is None


# =============================================================================
# API ENDPOINT TESTS
# =============================================================================

class TestAPIModels:
    """Tests for API request/response models"""

    def test_start_research_request_validation(self):
        """Test StartResearchRequest model validation"""
        from app.routers.specialized_research import StartResearchRequest

        request = StartResearchRequest(
            query="What is the latest in AI research?",
            user_id="test-user-123",
        )

        assert request.query == "What is the latest in AI research?"
        assert request.user_id == "test-user-123"
        assert request.connection_id is None
        assert request.options == {}

    def test_start_research_request_with_options(self):
        """Test StartResearchRequest with optional fields"""
        from app.routers.specialized_research import StartResearchRequest

        request = StartResearchRequest(
            query="Research query",
            user_id="test-user",
            connection_id="gcloud-conn-123",
            options={"depth": "deep", "timeout": 120},
        )

        assert request.connection_id == "gcloud-conn-123"
        assert request.options["depth"] == "deep"

    def test_start_research_request_query_min_length(self):
        """Test query minimum length validation"""
        from app.routers.specialized_research import StartResearchRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            StartResearchRequest(
                query="Hi",  # Too short
                user_id="test-user",
            )

    def test_research_status_response_model(self):
        """Test ResearchStatusResponse model"""
        from app.routers.specialized_research import ResearchStatusResponse

        response = ResearchStatusResponse(
            research_id="test-123",
            query="Test query",
            state="exploring",
            progress_percent=45,
            sources_found=10,
            facts_extracted=5,
            entities_found=3,
            started_at=datetime.utcnow(),
        )

        assert response.progress_percent == 45
        assert response.completed_at is None
        assert response.error is None

    def test_research_history_item_model(self):
        """Test ResearchHistoryItem model"""
        from app.routers.specialized_research import ResearchHistoryItem

        item = ResearchHistoryItem(
            research_id="test-123",
            query="Historical query",
            state="complete",
            sources_count=25,
            facts_count=15,
            started_at=datetime.utcnow(),
            completed_at=datetime.utcnow(),
            execution_time_seconds=45.5,
        )

        assert item.execution_time_seconds == 45.5


class TestActiveResearchStorage:
    """Tests for in-memory research storage"""

    def test_active_research_initialization(self):
        """Test active_research dict structure"""
        from app.routers.specialized_research import active_research

        # Should be a dict
        assert isinstance(active_research, dict)

    @pytest.mark.asyncio
    async def test_research_state_transitions(self):
        """Test research state transitions during lifecycle"""
        from app.routers.specialized_research import active_research
        from app.models.research import SpecializedResearchState

        # Simulate research lifecycle
        test_id = "test-lifecycle-123"
        active_research[test_id] = {
            "id": test_id,
            "state": SpecializedResearchState.INITIALIZING.value,
        }

        # Verify initial state
        assert active_research[test_id]["state"] == "initializing"

        # Transition to exploring
        active_research[test_id]["state"] = SpecializedResearchState.EXPLORING.value
        assert active_research[test_id]["state"] == "exploring"

        # Cleanup
        del active_research[test_id]


# =============================================================================
# INTEGRATION TEST UTILITIES
# =============================================================================

class TestEndToEndUtilities:
    """Utility tests for end-to-end research flow"""

    def test_uuid_generation_is_unique(self):
        """Test that research IDs are unique"""
        from uuid import uuid4

        ids = [str(uuid4()) for _ in range(100)]
        assert len(set(ids)) == 100  # All unique

    def test_json_serialization_of_report(self, sample_sources, sample_facts, sample_entities):
        """Test that report can be JSON serialized"""
        import json
        from app.models.research import SpecializedResearchReport

        report = SpecializedResearchReport(
            id="test-report-123",
            query="Test query",
            summary="Test summary",
            sections=[
                {"title": "Section 1", "content": "Content 1", "key_facts": []}
            ],
            sources=sample_sources,
            facts=sample_facts,
            entities=sample_entities,
            contradictions=[],
            gaps=[],
            created_at=datetime.utcnow(),
            execution_time_seconds=30.5,
            agent_outputs={},
        )

        # Should serialize without error
        json_str = report.model_dump_json()
        assert isinstance(json_str, str)
        assert "test-report-123" in json_str

    def test_knowledge_graph_json_serialization(self):
        """Test that knowledge graph can be JSON serialized"""
        import json

        kg = KnowledgeGraph()
        kg.add_node("OpenAI", "org", "AI company")
        kg.add_node("GPT-4", "product", "Language model")
        kg.add_edge("OpenAI", "GPT-4", "created")

        # Should serialize without error
        data = kg.to_dict()
        json_str = json.dumps(data)
        assert isinstance(json_str, str)
        assert "OpenAI" in json_str


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
