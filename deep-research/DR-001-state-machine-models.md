# DR-001: Research State Machine & Models

## Overview

Create the foundational Pydantic models and state machine for tracking deep research progress. This is the backbone that all other components build upon.

## Estimated Time: 1.5 hours

## Dependencies
- None (this is the foundation)

## Files to Create

### 1. `app/models/research.py`

```python
"""
Deep Research Models

Pydantic models for tracking research state, findings, and reports.
Designed for SSE streaming and real-time UI updates.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from uuid import uuid4


# ============================================================================
# ENUMS
# ============================================================================

class ResearchPhase(str, Enum):
    """Current phase of the research process"""
    INITIALIZING = "initializing"
    ANALYZING = "analyzing"           # Understanding the query
    DISCOVERING = "discovering"       # Finding perspectives
    PLANNING = "planning"             # Creating research plan
    RESEARCHING = "researching"       # Parallel subagent execution
    SYNTHESIZING = "synthesizing"     # Combining findings
    WRITING = "writing"               # Generating report
    CITING = "citing"                 # Verifying citations
    COMPLETE = "complete"
    FAILED = "failed"


class PerspectiveType(str, Enum):
    """Types of research perspectives"""
    ACADEMIC = "academic"           # Research papers, studies
    INDUSTRY = "industry"           # Company blogs, case studies
    HISTORICAL = "historical"       # Context, background
    CONTRARIAN = "contrarian"       # Critical views, alternatives
    FUTURE = "future"               # Trends, predictions
    TECHNICAL = "technical"         # Implementation details
    POLICY = "policy"               # Regulations, guidelines
    USER = "user"                   # User experiences, reviews
    CUSTOM = "custom"               # User-specified perspective


class SourceType(str, Enum):
    """Types of information sources"""
    WEB = "web"                     # Web search results
    GOOGLE_DRIVE = "google_drive"   # User's Drive documents
    GMAIL = "gmail"                 # User's emails
    MEMORY = "memory"               # Past conversations/research
    GA4 = "ga4"                     # Analytics data
    GITHUB = "github"               # Code repositories
    ACADEMIC = "academic"           # Academic papers


class SubagentStatus(str, Enum):
    """Status of a research subagent"""
    PENDING = "pending"
    SEARCHING = "searching"
    EVALUATING = "evaluating"
    EXTRACTING = "extracting"
    ITERATING = "iterating"
    COMPLETE = "complete"
    FAILED = "failed"


class FindingConfidence(str, Enum):
    """Confidence level of extracted findings"""
    HIGH = "high"         # Multiple corroborating sources
    MEDIUM = "medium"     # Single authoritative source
    LOW = "low"           # Single non-authoritative source
    UNVERIFIED = "unverified"


# ============================================================================
# CORE MODELS
# ============================================================================

class Perspective(BaseModel):
    """A research perspective/angle to explore"""
    id: str = Field(default_factory=lambda: str(uuid4())[:8])
    type: PerspectiveType
    name: str                              # e.g., "Industry Analysis"
    description: str                       # Why this perspective matters
    key_questions: List[str]               # Questions to answer
    suggested_sources: List[SourceType]    # Where to look
    priority: int = Field(default=1, ge=1, le=5)  # 1=highest
    
    class Config:
        use_enum_values = True


class Source(BaseModel):
    """An information source discovered during research"""
    id: str = Field(default_factory=lambda: str(uuid4())[:8])
    type: SourceType
    title: str
    url: Optional[str] = None
    domain: Optional[str] = None           # Extracted from URL
    snippet: Optional[str] = None          # Preview text
    content: Optional[str] = None          # Full content (if fetched)
    publish_date: Optional[datetime] = None
    author: Optional[str] = None
    relevance_score: float = Field(default=0.0, ge=0.0, le=1.0)
    perspective_id: Optional[str] = None   # Which perspective found this
    discovered_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        use_enum_values = True


class Finding(BaseModel):
    """A key finding/fact extracted from sources"""
    id: str = Field(default_factory=lambda: str(uuid4())[:8])
    content: str                           # The actual finding
    summary: Optional[str] = None          # One-line summary
    source_ids: List[str]                  # Supporting sources
    perspective_id: str                    # Which perspective extracted this
    confidence: FindingConfidence = FindingConfidence.MEDIUM
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    entities: List[str] = Field(default_factory=list)  # Extracted entities
    extracted_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        use_enum_values = True


class KnowledgeGraphNode(BaseModel):
    """An entity in the knowledge graph"""
    id: str = Field(default_factory=lambda: str(uuid4())[:8])
    name: str
    type: str                              # person, company, concept, etc.
    description: Optional[str] = None
    source_ids: List[str] = Field(default_factory=list)
    mention_count: int = 1
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class KnowledgeGraphEdge(BaseModel):
    """A relationship in the knowledge graph"""
    id: str = Field(default_factory=lambda: str(uuid4())[:8])
    source_node_id: str
    target_node_id: str
    relationship: str                      # e.g., "founded", "competes_with"
    source_ids: List[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class KnowledgeGraph(BaseModel):
    """Knowledge graph built during research"""
    nodes: Dict[str, KnowledgeGraphNode] = Field(default_factory=dict)
    edges: List[KnowledgeGraphEdge] = Field(default_factory=list)
    
    def add_node(self, node: KnowledgeGraphNode) -> str:
        """Add or merge a node"""
        # Simple dedup by name (can be enhanced with embeddings)
        for existing_id, existing in self.nodes.items():
            if existing.name.lower() == node.name.lower():
                existing.mention_count += 1
                existing.source_ids.extend(node.source_ids)
                existing.confidence = max(existing.confidence, node.confidence)
                return existing_id
        self.nodes[node.id] = node
        return node.id
    
    def add_edge(self, edge: KnowledgeGraphEdge):
        """Add relationship"""
        self.edges.append(edge)


class Citation(BaseModel):
    """A citation for a claim in the report"""
    id: str = Field(default_factory=lambda: str(uuid4())[:8])
    claim: str                             # The claim being cited
    source_id: str                         # Which source supports it
    source_title: str
    source_url: Optional[str] = None
    quote: Optional[str] = None            # Relevant quote from source
    verified: bool = False
    citation_text: str = ""                # Formatted citation


class ReportSection(BaseModel):
    """A section of the research report"""
    id: str = Field(default_factory=lambda: str(uuid4())[:8])
    title: str
    content: str
    order: int
    finding_ids: List[str] = Field(default_factory=list)
    citation_ids: List[str] = Field(default_factory=list)


# ============================================================================
# SUBAGENT STATE
# ============================================================================

class SubagentTask(BaseModel):
    """Task assigned to a research subagent"""
    id: str = Field(default_factory=lambda: str(uuid4())[:8])
    perspective: Perspective
    status: SubagentStatus = SubagentStatus.PENDING
    queries_executed: List[str] = Field(default_factory=list)
    sources_found: List[str] = Field(default_factory=list)  # Source IDs
    findings_extracted: List[str] = Field(default_factory=list)  # Finding IDs
    iterations: int = 0
    max_iterations: int = 5
    coverage_score: float = 0.0            # How well key questions are answered
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    
    class Config:
        use_enum_values = True


# ============================================================================
# RESEARCH PLAN
# ============================================================================

class ResearchPlan(BaseModel):
    """The research plan generated during planning phase"""
    id: str = Field(default_factory=lambda: str(uuid4())[:8])
    original_query: str
    clarified_query: Optional[str] = None
    perspectives: List[Perspective]
    estimated_duration_seconds: int = 60
    outline: List[str] = Field(default_factory=list)  # Report section titles
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ============================================================================
# MAIN RESEARCH STATE
# ============================================================================

class ResearchState(BaseModel):
    """
    Complete state of a deep research session.
    This is the main model passed through the research pipeline.
    """
    # Identity
    id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str
    conversation_id: Optional[str] = None
    
    # Query
    original_query: str
    clarified_query: Optional[str] = None
    
    # Phase tracking
    phase: ResearchPhase = ResearchPhase.INITIALIZING
    progress_percent: int = 0
    status_message: str = "Initializing research..."
    
    # Research plan
    plan: Optional[ResearchPlan] = None
    
    # Subagent execution
    subagent_tasks: List[SubagentTask] = Field(default_factory=list)
    
    # Findings
    sources: Dict[str, Source] = Field(default_factory=dict)
    findings: Dict[str, Finding] = Field(default_factory=dict)
    knowledge_graph: KnowledgeGraph = Field(default_factory=KnowledgeGraph)
    
    # Report
    report_sections: List[ReportSection] = Field(default_factory=list)
    citations: Dict[str, Citation] = Field(default_factory=dict)
    final_report: Optional[str] = None
    
    # Timing
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    
    # Error handling
    errors: List[str] = Field(default_factory=list)
    
    # Options
    options: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        use_enum_values = True
    
    # ========================================================================
    # COMPUTED PROPERTIES
    # ========================================================================
    
    @property
    def sources_count(self) -> int:
        return len(self.sources)
    
    @property
    def findings_count(self) -> int:
        return len(self.findings)
    
    @property
    def active_subagents(self) -> int:
        return sum(1 for t in self.subagent_tasks 
                   if t.status not in [SubagentStatus.COMPLETE, SubagentStatus.FAILED])
    
    @property
    def duration_seconds(self) -> float:
        end = self.completed_at or datetime.utcnow()
        return (end - self.started_at).total_seconds()
    
    # ========================================================================
    # STATE MUTATION HELPERS
    # ========================================================================
    
    def set_phase(self, phase: ResearchPhase, message: str = "", progress: int = None):
        """Update phase with optional message and progress"""
        self.phase = phase
        if message:
            self.status_message = message
        if progress is not None:
            self.progress_percent = progress
    
    def add_source(self, source: Source) -> str:
        """Add a source, return its ID"""
        self.sources[source.id] = source
        return source.id
    
    def add_finding(self, finding: Finding) -> str:
        """Add a finding, return its ID"""
        self.findings[finding.id] = finding
        return finding.id
    
    def add_error(self, error: str):
        """Log an error"""
        self.errors.append(f"[{datetime.utcnow().isoformat()}] {error}")
    
    def complete(self, report: str):
        """Mark research as complete"""
        self.final_report = report
        self.phase = ResearchPhase.COMPLETE
        self.progress_percent = 100
        self.completed_at = datetime.utcnow()
        self.status_message = "Research complete"
    
    def fail(self, error: str):
        """Mark research as failed"""
        self.add_error(error)
        self.phase = ResearchPhase.FAILED
        self.completed_at = datetime.utcnow()
        self.status_message = f"Research failed: {error}"


# ============================================================================
# SSE EVENT MODELS
# ============================================================================

class ResearchEventType(str, Enum):
    """Types of SSE events emitted during research"""
    PHASE_CHANGE = "phase_change"
    PERSPECTIVE_DISCOVERED = "perspective_discovered"
    SUBAGENT_STARTED = "subagent_started"
    SUBAGENT_UPDATE = "subagent_update"
    SUBAGENT_COMPLETE = "subagent_complete"
    SOURCE_FOUND = "source_found"
    FACT_EXTRACTED = "fact_extracted"
    GAP_IDENTIFIED = "gap_identified"
    SYNTHESIS_UPDATE = "synthesis_update"
    REPORT_SECTION = "report_section"
    CITATION_ADDED = "citation_added"
    ERROR = "error"
    COMPLETE = "complete"


class ResearchEvent(BaseModel):
    """SSE event emitted during research"""
    event_type: ResearchEventType
    research_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    phase: ResearchPhase
    progress_percent: int
    data: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        use_enum_values = True
    
    def to_sse(self) -> str:
        """Format as Server-Sent Event"""
        import json
        return f"event: {self.event_type}\ndata: {json.dumps(self.model_dump(), default=str)}\n\n"


# ============================================================================
# REQUEST/RESPONSE MODELS
# ============================================================================

class ResearchOptions(BaseModel):
    """Options for a research request"""
    max_perspectives: int = Field(default=4, ge=1, le=6)
    max_sources_per_perspective: int = Field(default=15, ge=5, le=30)
    max_iterations_per_subagent: int = Field(default=5, ge=1, le=10)
    include_drive: bool = False
    include_gmail: bool = False
    include_memory: bool = True
    include_github: bool = False
    target_report_length: str = "medium"  # "short", "medium", "long"
    custom_perspectives: List[str] = Field(default_factory=list)


class ResearchRequest(BaseModel):
    """Request to start deep research"""
    query: str = Field(..., min_length=10, max_length=2000)
    user_id: str
    conversation_id: Optional[str] = None
    options: ResearchOptions = Field(default_factory=ResearchOptions)


class ResearchSummary(BaseModel):
    """Summary of completed research"""
    id: str
    query: str
    phase: ResearchPhase
    duration_seconds: float
    sources_count: int
    findings_count: int
    perspectives_explored: int
    report_preview: Optional[str] = None  # First 500 chars
    completed_at: Optional[datetime] = None
    
    class Config:
        use_enum_values = True
```

## Testing

Create `tests/test_research_models.py`:

```python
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
```

## Acceptance Criteria

- [ ] All Pydantic models created with proper validation
- [ ] Enums cover all possible states
- [ ] SSE event model properly formats events
- [ ] Knowledge graph supports node deduplication
- [ ] All tests pass
- [ ] Models documented with docstrings

## Notes

- These models are designed to be serializable for SSE streaming
- The ResearchState is the main "god object" passed through the pipeline
- Knowledge graph is intentionally simple (can be enhanced later with embeddings)
- Event types map directly to frontend UI updates
