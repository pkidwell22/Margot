"""
Deep Research V2 - Pydantic Models

Data models for orchestration, angle assignment, and research state.
"""

from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime


# =============================================================================
# ENUMS
# =============================================================================

class ResearchComplexity(str, Enum):
    """Estimated complexity of the research query"""
    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"


class AgentStatus(str, Enum):
    """Status of an individual research agent"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    ERROR = "error"


class ResearchPhase(str, Enum):
    """Current phase of the deep research process"""
    QUALIFYING = "qualifying"  # Asking clarifying questions
    ANGLE_GENERATION = "angle_generation"  # Generating research angles
    ROUND_1 = "round_1"  # Independent research
    SUMMARY_EXTRACTION = "summary_extraction"  # Extracting summaries
    ROUND_2 = "round_2"  # Cross-pollination research
    SYNTHESIS = "synthesis"  # Final synthesis
    COMPLETE = "complete"
    ERROR = "error"


class SourceCredibilityTier(str, Enum):
    """Source credibility tier"""
    TIER_1 = "tier_1"  # Primary/Official
    TIER_2 = "tier_2"  # Expert/Reputable
    TIER_3 = "tier_3"  # Community/Secondary
    TIER_4 = "tier_4"  # Unreliable/Unknown


# =============================================================================
# ANGLE MODELS
# =============================================================================

class AngleAssignment(BaseModel):
    """A single research angle assigned to an agent"""
    angle_id: int = Field(..., ge=1, le=4, description="Angle ID (1-4)")
    title: str = Field(..., min_length=3, max_length=100, description="Short, specific title")
    description: str = Field(..., min_length=20, max_length=500, description="2-3 sentence explanation")
    key_questions: List[str] = Field(..., min_length=2, max_length=5, description="3-5 specific questions")
    suggested_search_types: List[str] = Field(
        default_factory=lambda: ["web"],
        description="Types of sources to prioritize"
    )
    assigned_agent: Optional[str] = Field(
        default=None,
        description="Model name assigned to this angle"
    )


class ResearchAngles(BaseModel):
    """Complete set of 4 research angles with metadata"""
    needs_clarification: bool = Field(
        default=False,
        description="Whether clarifying questions are needed"
    )
    questions: Optional[List[str]] = Field(
        default=None,
        description="Clarifying questions if needed"
    )
    angles: Optional[List[AngleAssignment]] = Field(
        default=None,
        description="The 4 research angles"
    )
    reasoning: str = Field(
        default="",
        description="Why these angles were chosen"
    )
    estimated_complexity: ResearchComplexity = Field(
        default=ResearchComplexity.MODERATE,
        description="Estimated query complexity"
    )


# =============================================================================
# SOURCE & FACT MODELS
# =============================================================================

class ResearchSource(BaseModel):
    """A source discovered during research"""
    url: str
    title: str
    snippet: Optional[str] = None
    credibility_tier: SourceCredibilityTier = SourceCredibilityTier.TIER_3
    credibility_reason: Optional[str] = None
    discovered_by: str  # agent_id
    search_query: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ResearchFact(BaseModel):
    """A fact extracted from research"""
    content: str
    confidence: float = Field(ge=0.0, le=1.0, default=0.7)
    source_urls: List[str] = Field(default_factory=list)
    agent_id: str
    is_criticism: bool = False  # Whether this is a counterargument/criticism
    category: Optional[str] = None


# =============================================================================
# RESEARCHER AGENT MODELS (DRP3-002)
# =============================================================================

class SearchType(str, Enum):
    """Type of search in the research methodology"""
    BROAD = "broad"  # Phase 2: Discovery
    DEEP = "deep"  # Phase 3: Deep dive
    CRITICISM = "criticism"  # Phase 4: Required counterargument
    VERIFICATION = "verification"  # Phase 4: Verification


class ConfidenceLevel(str, Enum):
    """Confidence level for findings"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class SearchRecord(BaseModel):
    """Record of a search performed during research"""
    query: str
    search_type: SearchType
    phase: int = Field(ge=1, le=5, description="Research phase 1-5")
    results_count: int = 0
    useful_results: int = 0
    strategy_type: str = "general"  # DRP3-004: Track strategy category
    tool_name: str = "web_search"  # Track which tool was used (web_search, search_arxiv, etc.)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class Source(BaseModel):
    """A source discovered and used during research"""
    url: str
    title: str
    snippet: str = ""
    credibility_tier: int = Field(ge=1, le=4, default=3, description="1=highest, 4=lowest")
    credibility_rationale: str = ""
    source_type: str = "web"  # academic, news, government, corporate, blog, social
    date_published: Optional[str] = None
    relevance_score: float = Field(ge=0.0, le=1.0, default=0.5)


class Finding(BaseModel):
    """A finding extracted from research"""
    claim: str  # Clear, declarative statement
    evidence: str  # Specific data, quotes, facts
    confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM
    implications: str  # What this means
    supporting_sources: List[str] = Field(default_factory=list)  # URLs


class CrossReference(BaseModel):
    """Connection to another agent's findings (Round 2)"""
    other_agent_id: int = Field(ge=1, le=4)
    connection_type: str  # supports, contradicts, extends, questions
    description: str
    additional_evidence: Optional[str] = None
    search_query: Optional[str] = None  # Query used to find this connection


class ResearchReport(BaseModel):
    """Complete research report from an agent"""
    # Agent identification
    agent_id: int = Field(ge=1, le=4)
    agent_model: str
    angle_title: str
    angle_description: str

    # Report content
    title: str  # Descriptive report title
    executive_summary: str
    key_questions: List[str] = Field(default_factory=list)
    findings: List[Finding] = Field(default_factory=list)
    contradictions: List[str] = Field(default_factory=list)
    information_gaps: List[str] = Field(default_factory=list)
    novel_insights: List[str] = Field(default_factory=list)
    sources: List[Source] = Field(default_factory=list)

    # Metadata
    word_count: int = 0
    searches_performed: int = 0
    criticism_search_completed: bool = False
    execution_time_seconds: float = 0.0

    # Raw content for display
    raw_report: str = ""  # Full markdown report

    # Round 2 additions
    cross_references: List[CrossReference] = Field(default_factory=list)
    round_2_additions: Optional[str] = None  # Additional content from cross-pollination


class AgentSummary(BaseModel):
    """Summary of an agent's findings for cross-pollination"""
    agent_id: int
    angle_title: str
    key_findings: List[str] = Field(default_factory=list, max_length=5)
    word_count: int = Field(default=150, description="Target ~150 words")


# =============================================================================
# AGENT PROGRESS MODELS
# =============================================================================

class AgentProgress(BaseModel):
    """Progress of a single research agent"""
    agent_id: str
    model: str
    angle: Optional[AngleAssignment] = None
    status: AgentStatus = AgentStatus.PENDING

    # Round 1 progress
    searches_completed: int = 0
    sources_found: int = 0
    facts_extracted: int = 0
    criticism_searches: int = 0

    # Round 2 progress (cross-pollination)
    cross_reference_searches: int = 0
    connections_found: int = 0

    # Results
    report: Optional[str] = None
    report_word_count: int = 0
    summary: Optional[str] = None  # Extracted for cross-pollination

    # Timing
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Error handling
    error: Optional[str] = None


# =============================================================================
# RESEARCH STATE MODEL
# =============================================================================

class DeepResearchState(BaseModel):
    """Complete state of a deep research session"""
    research_id: str
    user_id: str
    conversation_id: Optional[str] = None

    # Query
    original_query: str
    clarification_responses: Optional[Dict[str, str]] = None

    # Phases
    current_phase: ResearchPhase = ResearchPhase.QUALIFYING

    # Angles
    angles: Optional[ResearchAngles] = None

    # Agent Progress
    agents: Dict[str, AgentProgress] = Field(default_factory=dict)

    # Collected Results
    all_sources: List[ResearchSource] = Field(default_factory=list)
    all_facts: List[ResearchFact] = Field(default_factory=list)
    collected_images: List[Dict[str, Any]] = Field(default_factory=list)

    # Cross-References (Round 2)
    cross_references: List[Dict[str, Any]] = Field(default_factory=list)

    # Final Synthesis
    synthesis: Optional[str] = None
    consensus_points: List[str] = Field(default_factory=list)
    disagreements: List[str] = Field(default_factory=list)
    key_insights: List[str] = Field(default_factory=list)

    # Timing
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Error handling
    error: Optional[str] = None


# =============================================================================
# SSE EVENT MODELS
# =============================================================================

class DeepResearchEvent(BaseModel):
    """Base SSE event for deep research progress"""
    event_type: str
    research_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any] = Field(default_factory=dict)


# Event type constants
class EventTypes:
    QUALIFYING = "deep_v2_qualifying"
    ANGLES_GENERATED = "deep_v2_angles_generated"
    ROUND1_STARTED = "deep_v2_round1_started"
    AGENT_STARTED = "deep_v2_agent_started"
    AGENT_SEARCH = "deep_v2_agent_search"
    AGENT_SOURCE = "deep_v2_agent_source"
    AGENT_FACT = "deep_v2_agent_fact"
    AGENT_COMPLETE = "deep_v2_agent_complete"
    ROUND1_COMPLETE = "deep_v2_round1_complete"
    ROUND2_STARTED = "deep_v2_round2_started"
    SUMMARIES_EXTRACTED = "deep_v2_summaries_extracted"
    ROUND2_AGENT_STARTED = "deep_v2_round2_agent_started"
    ROUND2_AGENT_COMPLETE = "deep_v2_round2_agent_complete"
    ROUND2_COMPLETE = "deep_v2_round2_complete"
    SYNTHESIZING = "deep_v2_synthesizing"
    COMPLETE = "deep_v2_complete"
    ERROR = "deep_v2_error"


# =============================================================================
# REQUEST/RESPONSE MODELS
# =============================================================================

class StartDeepResearchRequest(BaseModel):
    """Request to start deep research"""
    query: str
    user_id: str
    conversation_id: Optional[str] = None
    skip_clarification: bool = False  # Force skip qualifying questions


class ContinueResearchRequest(BaseModel):
    """Request to continue research after answering clarifying questions"""
    research_id: str
    clarification_responses: Dict[str, str]  # question -> answer mapping


class DeepResearchResponse(BaseModel):
    """Response from deep research endpoints"""
    research_id: str
    status: str
    phase: ResearchPhase
    needs_clarification: bool = False
    clarifying_questions: Optional[List[str]] = None
    angles: Optional[List[AngleAssignment]] = None
    message: Optional[str] = None
