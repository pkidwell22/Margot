"""Tests for research models"""

import pytest
from datetime import datetime
from app.models.research import (
    ResearchState, ResearchPhase, Perspective, PerspectiveType,
    Source, SourceType, Finding, FindingConfidence, SubagentTask,
    SubagentStatus, ResearchPlan, ResearchEvent, ResearchEventType,
    KnowledgeGraph, KnowledgeGraphNode, ResearchRequest, ResearchOptions
)


class TestResearchState:
    """Tests for ResearchState model"""

    def test_create_research_state(self):
        """Test basic state creation"""
        state = ResearchState(
            user_id="user-123",
            original_query="What are the latest AI agent developments?"
        )

        assert state.user_id == "user-123"
        assert state.phase == ResearchPhase.INITIALIZING
        assert state.progress_percent == 0
        assert state.sources_count == 0
        assert state.findings_count == 0

    def test_add_source(self):
        """Test adding sources"""
        state = ResearchState(
            user_id="user-123",
            original_query="Test query"
        )

        source = Source(
            type=SourceType.WEB,
            title="Test Article",
            url="https://example.com/article",
            domain="example.com"
        )

        source_id = state.add_source(source)
        assert state.sources_count == 1
        assert source_id in state.sources

    def test_add_finding(self):
        """Test adding findings"""
        state = ResearchState(
            user_id="user-123",
            original_query="Test query"
        )

        finding = Finding(
            content="AI agents have improved by 90%",
            source_ids=["src-1"],
            perspective_id="p-1",
            confidence=FindingConfidence.HIGH
        )

        finding_id = state.add_finding(finding)
        assert state.findings_count == 1
        assert finding_id in state.findings

    def test_phase_transitions(self):
        """Test phase transitions"""
        state = ResearchState(
            user_id="user-123",
            original_query="Test query"
        )

        state.set_phase(ResearchPhase.ANALYZING, "Understanding query...", 10)
        assert state.phase == ResearchPhase.ANALYZING
        assert state.progress_percent == 10

        state.set_phase(ResearchPhase.RESEARCHING, "Searching...", 40)
        assert state.phase == ResearchPhase.RESEARCHING
        assert state.progress_percent == 40

    def test_complete_research(self):
        """Test completing research"""
        state = ResearchState(
            user_id="user-123",
            original_query="Test query"
        )

        state.complete("# Research Report\n\nFindings...")

        assert state.phase == ResearchPhase.COMPLETE
        assert state.progress_percent == 100
        assert state.final_report is not None
        assert state.completed_at is not None

    def test_fail_research(self):
        """Test failing research"""
        state = ResearchState(
            user_id="user-123",
            original_query="Test query"
        )

        state.fail("Network timeout")

        assert state.phase == ResearchPhase.FAILED
        assert state.completed_at is not None
        assert "Network timeout" in state.status_message
        assert len(state.errors) == 1

    def test_add_error(self):
        """Test error logging"""
        state = ResearchState(
            user_id="user-123",
            original_query="Test query"
        )

        state.add_error("Search failed")
        state.add_error("Timeout occurred")

        assert len(state.errors) == 2
        assert "Search failed" in state.errors[0]

    def test_active_subagents(self):
        """Test counting active subagents"""
        state = ResearchState(
            user_id="user-123",
            original_query="Test query"
        )

        perspective1 = Perspective(
            type=PerspectiveType.INDUSTRY,
            name="Industry",
            description="Industry perspective",
            key_questions=["Q1"],
            suggested_sources=[SourceType.WEB]
        )
        perspective2 = Perspective(
            type=PerspectiveType.ACADEMIC,
            name="Academic",
            description="Academic perspective",
            key_questions=["Q2"],
            suggested_sources=[SourceType.WEB]
        )

        task1 = SubagentTask(perspective=perspective1, status=SubagentStatus.SEARCHING)
        task2 = SubagentTask(perspective=perspective2, status=SubagentStatus.COMPLETE)

        state.subagent_tasks = [task1, task2]

        assert state.active_subagents == 1

    def test_duration_tracking(self):
        """Test duration calculation"""
        state = ResearchState(
            user_id="user-123",
            original_query="Test query"
        )

        # Duration should be > 0 even without completion
        assert state.duration_seconds >= 0


class TestPerspective:
    """Tests for Perspective model"""

    def test_create_perspective(self):
        """Test perspective creation"""
        perspective = Perspective(
            type=PerspectiveType.INDUSTRY,
            name="Industry Analysis",
            description="Analysis from industry practitioners",
            key_questions=[
                "What companies are leading in this space?",
                "What are the main challenges?"
            ],
            suggested_sources=[SourceType.WEB, SourceType.GITHUB]
        )

        assert perspective.type == PerspectiveType.INDUSTRY
        assert len(perspective.key_questions) == 2
        assert perspective.priority == 1  # Default

    def test_perspective_priority_bounds(self):
        """Test priority is bounded 1-5"""
        perspective = Perspective(
            type=PerspectiveType.INDUSTRY,
            name="Test",
            description="Test",
            key_questions=["Q1"],
            suggested_sources=[SourceType.WEB],
            priority=5
        )
        assert perspective.priority == 5

        with pytest.raises(ValueError):
            Perspective(
                type=PerspectiveType.INDUSTRY,
                name="Test",
                description="Test",
                key_questions=["Q1"],
                suggested_sources=[SourceType.WEB],
                priority=6  # Out of bounds
            )


class TestSource:
    """Tests for Source model"""

    def test_create_source(self):
        """Test source creation"""
        source = Source(
            type=SourceType.WEB,
            title="Test Article",
            url="https://example.com/test",
            domain="example.com",
            relevance_score=0.85
        )

        assert source.type == SourceType.WEB
        assert source.relevance_score == 0.85
        assert source.discovered_at is not None

    def test_relevance_score_bounds(self):
        """Test relevance score is bounded 0-1"""
        source = Source(
            type=SourceType.WEB,
            title="Test",
            relevance_score=1.0
        )
        assert source.relevance_score == 1.0

        with pytest.raises(ValueError):
            Source(
                type=SourceType.WEB,
                title="Test",
                relevance_score=1.5  # Out of bounds
            )


class TestFinding:
    """Tests for Finding model"""

    def test_create_finding(self):
        """Test finding creation"""
        finding = Finding(
            content="AI agents improved by 90% in multi-agent setups",
            summary="Multi-agent AI improved 90%",
            source_ids=["src-1", "src-2"],
            perspective_id="p-1",
            confidence=FindingConfidence.HIGH,
            importance=0.9,
            entities=["AI agents", "multi-agent"]
        )

        assert finding.confidence == FindingConfidence.HIGH
        assert len(finding.source_ids) == 2
        assert finding.importance == 0.9

    def test_default_confidence(self):
        """Test default confidence is medium"""
        finding = Finding(
            content="Some finding",
            source_ids=["src-1"],
            perspective_id="p-1"
        )

        assert finding.confidence == FindingConfidence.MEDIUM


class TestKnowledgeGraph:
    """Tests for KnowledgeGraph"""

    def test_add_and_merge_nodes(self):
        """Test node deduplication"""
        kg = KnowledgeGraph()

        node1 = KnowledgeGraphNode(
            name="OpenAI",
            type="company",
            source_ids=["src-1"]
        )

        node2 = KnowledgeGraphNode(
            name="openai",  # Same entity, different case
            type="company",
            source_ids=["src-2"]
        )

        id1 = kg.add_node(node1)
        id2 = kg.add_node(node2)

        assert id1 == id2  # Should merge
        assert len(kg.nodes) == 1
        assert kg.nodes[id1].mention_count == 2
        assert len(kg.nodes[id1].source_ids) == 2

    def test_add_edge(self):
        """Test adding edges"""
        kg = KnowledgeGraph()

        node1 = KnowledgeGraphNode(
            name="Sam Altman",
            type="person"
        )
        node2 = KnowledgeGraphNode(
            name="OpenAI",
            type="company"
        )

        id1 = kg.add_node(node1)
        id2 = kg.add_node(node2)

        from app.models.research import KnowledgeGraphEdge
        edge = KnowledgeGraphEdge(
            source_node_id=id1,
            target_node_id=id2,
            relationship="leads"
        )

        kg.add_edge(edge)

        assert len(kg.edges) == 1
        assert kg.edges[0].relationship == "leads"

    def test_confidence_max_on_merge(self):
        """Test that higher confidence wins on merge"""
        kg = KnowledgeGraph()

        node1 = KnowledgeGraphNode(
            name="Test Entity",
            type="company",
            confidence=0.3
        )
        node2 = KnowledgeGraphNode(
            name="test entity",
            type="company",
            confidence=0.9
        )

        id1 = kg.add_node(node1)
        kg.add_node(node2)

        assert kg.nodes[id1].confidence == 0.9


class TestResearchEvent:
    """Tests for SSE events"""

    def test_event_to_sse(self):
        """Test SSE formatting"""
        event = ResearchEvent(
            event_type=ResearchEventType.SOURCE_FOUND,
            research_id="res-123",
            phase=ResearchPhase.RESEARCHING,
            progress_percent=45,
            data={
                "source": {
                    "title": "Test Article",
                    "domain": "example.com"
                }
            }
        )

        sse = event.to_sse()
        assert "event: source_found" in sse
        assert "data:" in sse
        assert "res-123" in sse

    def test_all_event_types(self):
        """Test all event types can be created"""
        for event_type in ResearchEventType:
            event = ResearchEvent(
                event_type=event_type,
                research_id="test",
                phase=ResearchPhase.RESEARCHING,
                progress_percent=50
            )
            assert event.event_type == event_type


class TestResearchRequest:
    """Tests for API request models"""

    def test_valid_request(self):
        """Test valid research request"""
        request = ResearchRequest(
            query="What are the implications of quantum computing for cryptography?",
            user_id="user-123",
            options=ResearchOptions(
                max_perspectives=4,
                include_drive=True
            )
        )

        assert request.query is not None
        assert request.options.max_perspectives == 4
        assert request.options.include_drive is True

    def test_query_too_short(self):
        """Test query validation"""
        with pytest.raises(ValueError):
            ResearchRequest(
                query="Short",  # Less than 10 chars
                user_id="user-123"
            )

    def test_default_options(self):
        """Test default options are applied"""
        request = ResearchRequest(
            query="What are AI agents and how do they work?",
            user_id="user-123"
        )

        assert request.options.max_perspectives == 4
        assert request.options.include_memory is True
        assert request.options.include_drive is False


class TestSubagentTask:
    """Tests for SubagentTask model"""

    def test_create_subagent_task(self):
        """Test subagent task creation"""
        perspective = Perspective(
            type=PerspectiveType.TECHNICAL,
            name="Technical",
            description="Technical analysis",
            key_questions=["How is it implemented?"],
            suggested_sources=[SourceType.GITHUB]
        )

        task = SubagentTask(perspective=perspective)

        assert task.status == SubagentStatus.PENDING
        assert task.iterations == 0
        assert task.coverage_score == 0.0

    def test_subagent_task_tracking(self):
        """Test task progress tracking"""
        perspective = Perspective(
            type=PerspectiveType.INDUSTRY,
            name="Industry",
            description="Industry analysis",
            key_questions=["Q1"],
            suggested_sources=[SourceType.WEB]
        )

        task = SubagentTask(perspective=perspective)
        task.status = SubagentStatus.SEARCHING
        task.queries_executed.append("AI agents 2025")
        task.sources_found.append("src-1")
        task.iterations = 1

        assert task.status == SubagentStatus.SEARCHING
        assert len(task.queries_executed) == 1
        assert task.iterations == 1


class TestResearchPlan:
    """Tests for ResearchPlan model"""

    def test_create_research_plan(self):
        """Test research plan creation"""
        perspectives = [
            Perspective(
                type=PerspectiveType.INDUSTRY,
                name="Industry",
                description="Industry analysis",
                key_questions=["Q1"],
                suggested_sources=[SourceType.WEB]
            ),
            Perspective(
                type=PerspectiveType.ACADEMIC,
                name="Academic",
                description="Academic analysis",
                key_questions=["Q2"],
                suggested_sources=[SourceType.ACADEMIC]
            )
        ]

        plan = ResearchPlan(
            original_query="What are AI agents?",
            perspectives=perspectives,
            outline=["Introduction", "Key Concepts", "Conclusion"]
        )

        assert plan.original_query == "What are AI agents?"
        assert len(plan.perspectives) == 2
        assert len(plan.outline) == 3


class TestResearchOptions:
    """Tests for ResearchOptions model"""

    def test_default_options(self):
        """Test default options"""
        options = ResearchOptions()

        assert options.max_perspectives == 4
        assert options.max_sources_per_perspective == 15
        assert options.max_iterations_per_subagent == 5
        assert options.include_memory is True

    def test_options_bounds(self):
        """Test options are bounded correctly"""
        options = ResearchOptions(
            max_perspectives=6,
            max_sources_per_perspective=30,
            max_iterations_per_subagent=10
        )

        assert options.max_perspectives == 6
        assert options.max_sources_per_perspective == 30

        with pytest.raises(ValueError):
            ResearchOptions(max_perspectives=7)  # Max is 6

        with pytest.raises(ValueError):
            ResearchOptions(max_perspectives=0)  # Min is 1
