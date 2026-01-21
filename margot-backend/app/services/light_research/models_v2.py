"""
Light Research V2 - Data Models

Core data structures for the research pipeline:
- ResearchPhase: Enum for pipeline stages
- Subtopic: Individual research focus
- ResearchPlan: Decomposed query with subtopics
- Source: Web source with metadata
- SubtopicFindings: Results from one researcher
- Citation: Final report citation
- FinalReport: Complete synthesized report
- ResearchState: Session state tracking
- ResearchEvent: SSE event with to_dict() and to_sse() methods
- OrchestrationResult: Router-compatible return type
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
import json


class ResearchPhase(Enum):
    """Pipeline stages for research process"""
    PLANNING = "planning"
    RESEARCHING = "researching"
    SYNTHESIZING = "synthesizing"
    COMPLETE = "complete"
    FAILED = "failed"


@dataclass
class Subtopic:
    """Individual research focus area derived from query decomposition"""
    id: str
    title: str
    description: str
    search_queries: List[str] = field(default_factory=list)
    priority: int = 1  # 1 = highest priority

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "search_queries": self.search_queries,
            "priority": self.priority,
        }


@dataclass
class ResearchPlan:
    """Decomposed research query with subtopics"""
    query: str
    subtopics: List[Subtopic] = field(default_factory=list)
    reasoning: str = ""
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def subtopic_count(self) -> int:
        return len(self.subtopics)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "subtopics": [s.to_dict() for s in self.subtopics],
            "reasoning": self.reasoning,
            "created_at": self.created_at.isoformat(),
            "subtopic_count": self.subtopic_count,
        }


@dataclass
class Source:
    """Web source with metadata"""
    url: str
    title: str
    snippet: str = ""
    domain: str = ""
    published_date: Optional[str] = None
    confidence_score: float = 0.5
    content: str = ""  # Full scraped content (if available)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "snippet": self.snippet,
            "domain": self.domain,
            "published_date": self.published_date,
            "confidence_score": self.confidence_score,
        }


@dataclass
class SubtopicFindings:
    """Results from researching one subtopic"""
    subtopic: Subtopic
    sources: List[Source] = field(default_factory=list)
    key_facts: List[str] = field(default_factory=list)
    summary: str = ""
    analysis: str = ""
    confidence: float = 0.5
    error: Optional[str] = None

    @property
    def source_count(self) -> int:
        return len(self.sources)

    @property
    def fact_count(self) -> int:
        return len(self.key_facts)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "subtopic": self.subtopic.to_dict(),
            "sources": [s.to_dict() for s in self.sources],
            "key_facts": self.key_facts,
            "summary": self.summary,
            "analysis": self.analysis,
            "confidence": self.confidence,
            "source_count": self.source_count,
            "fact_count": self.fact_count,
            "error": self.error,
        }


@dataclass
class Citation:
    """Citation for final report"""
    index: int
    url: str
    title: str
    domain: str = ""
    accessed_date: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "url": self.url,
            "title": self.title,
            "domain": self.domain,
            "accessed_date": self.accessed_date,
        }

    def to_markdown(self) -> str:
        """Format citation as markdown"""
        return f"[{self.index}] [{self.title}]({self.url}) - {self.domain}"


@dataclass
class FinalReport:
    """Complete synthesized research report"""
    query: str
    executive_summary: str
    sections: List[Dict[str, str]] = field(default_factory=list)  # {"title": "", "content": ""}
    key_findings: List[str] = field(default_factory=list)
    citations: List[Citation] = field(default_factory=list)
    methodology: str = ""
    limitations: str = ""
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def citation_count(self) -> int:
        return len(self.citations)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "executive_summary": self.executive_summary,
            "sections": self.sections,
            "key_findings": self.key_findings,
            "citations": [c.to_dict() for c in self.citations],
            "methodology": self.methodology,
            "limitations": self.limitations,
            "created_at": self.created_at.isoformat(),
            "citation_count": self.citation_count,
        }

    def to_markdown(self) -> str:
        """Format report as markdown"""
        lines = []

        # Title
        lines.append(f"# Research Report: {self.query}")
        lines.append("")

        # Executive Summary
        lines.append("## Executive Summary")
        lines.append(self.executive_summary)
        lines.append("")

        # Key Findings
        if self.key_findings:
            lines.append("## Key Findings")
            for finding in self.key_findings:
                lines.append(f"- {finding}")
            lines.append("")

        # Main Sections
        for section in self.sections:
            lines.append(f"## {section['title']}")
            lines.append(section['content'])
            lines.append("")

        # Methodology
        if self.methodology:
            lines.append("## Methodology")
            lines.append(self.methodology)
            lines.append("")

        # Limitations
        if self.limitations:
            lines.append("## Limitations")
            lines.append(self.limitations)
            lines.append("")

        # Citations
        if self.citations:
            lines.append("## Sources")
            for citation in self.citations:
                lines.append(citation.to_markdown())
            lines.append("")

        return "\n".join(lines)


@dataclass
class ResearchState:
    """Session state tracking for research process"""
    query: str
    phase: ResearchPhase = ResearchPhase.PLANNING
    plan: Optional[ResearchPlan] = None
    findings: List[SubtopicFindings] = field(default_factory=list)
    report: Optional[FinalReport] = None
    started_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    error: Optional[str] = None

    # Counters for progress tracking
    total_sources: int = 0
    total_facts: int = 0
    subtopics_completed: int = 0
    subtopics_total: int = 0

    @property
    def duration_seconds(self) -> float:
        end_time = self.completed_at or datetime.now()
        return (end_time - self.started_at).total_seconds()

    @property
    def progress_percent(self) -> int:
        """Calculate overall progress percentage"""
        if self.phase == ResearchPhase.COMPLETE:
            return 100
        if self.phase == ResearchPhase.FAILED:
            return 0
        if self.phase == ResearchPhase.PLANNING:
            return 5
        if self.phase == ResearchPhase.SYNTHESIZING:
            return 90

        # RESEARCHING phase - calculate based on subtopic completion
        if self.subtopics_total > 0:
            research_progress = (self.subtopics_completed / self.subtopics_total) * 80
            return int(10 + research_progress)  # 10-90% range
        return 10

    def start_planning(self):
        """Mark planning phase started"""
        self.phase = ResearchPhase.PLANNING

    def set_plan(self, plan: ResearchPlan):
        """Set research plan and transition to researching"""
        self.plan = plan
        self.subtopics_total = len(plan.subtopics)
        self.phase = ResearchPhase.RESEARCHING

    def add_finding(self, finding: SubtopicFindings):
        """Add subtopic finding and update counters"""
        self.findings.append(finding)
        self.subtopics_completed += 1
        self.total_sources += finding.source_count
        self.total_facts += finding.fact_count

    def start_synthesis(self):
        """Mark synthesis phase started"""
        self.phase = ResearchPhase.SYNTHESIZING

    def complete(self, report: FinalReport):
        """Mark research complete with final report"""
        self.report = report
        self.phase = ResearchPhase.COMPLETE
        self.completed_at = datetime.now()

    def fail(self, error: str):
        """Mark research failed with error"""
        self.error = error
        self.phase = ResearchPhase.FAILED
        self.completed_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "phase": self.phase.value,
            "progress_percent": self.progress_percent,
            "total_sources": self.total_sources,
            "total_facts": self.total_facts,
            "subtopics_completed": self.subtopics_completed,
            "subtopics_total": self.subtopics_total,
            "duration_seconds": self.duration_seconds,
            "error": self.error,
        }


@dataclass
class ResearchEvent:
    """
    SSE event for research progress updates.

    Provides both dict format (for queue-based emission) and SSE format (for streaming).
    All events use type "research_progress" with state/counters in data for production compatibility.
    """
    event_type: str  # Original event name (planning_started, subtopic_complete, etc.)
    phase: ResearchPhase
    progress_percent: int = 0
    data: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)

    def _map_phase_to_state(self) -> str:
        """Map internal phase to frontend-expected state string"""
        mapping = {
            ResearchPhase.PLANNING: "planning",
            ResearchPhase.RESEARCHING: "researching",
            ResearchPhase.SYNTHESIZING: "synthesizing",
            ResearchPhase.COMPLETE: "complete",
            ResearchPhase.FAILED: "failed",
        }
        return mapping.get(self.phase, "researching")

    def to_dict(self) -> dict:
        """
        Return event as dict for queue-based emission.

        Production router expects:
        {
            "type": "research_progress",
            "data": {
                "state": "exploring" | "generating_report" | "complete" | "error",
                "progress_percent": int,
                "sources_found": int,
                "facts_extracted": int,
                "message": str,
                ...
            }
        }
        """
        # Extract standard counters, defaulting to 0
        sources_found = self.data.get("sources_found", 0)
        facts_extracted = self.data.get("facts_extracted", 0)
        message = self.data.get("message", self.event_type)

        # Build data payload with standard fields first
        data_payload = {
            "state": self._map_phase_to_state(),
            "progress_percent": self.progress_percent,
            "sources_found": sources_found,
            "facts_extracted": facts_extracted,
            "message": message,
            "phase": self.phase.value,
            "event_type": self.event_type,
            "timestamp": self.timestamp.isoformat(),
        }

        # Add any additional data fields (excluding already-added standard fields)
        excluded_keys = {"sources_found", "facts_extracted", "message"}
        for k, v in self.data.items():
            if k not in excluded_keys:
                data_payload[k] = v

        return {
            "type": "research_progress",
            "data": data_payload,
        }

    def to_sse(self) -> str:
        """Format as SSE string for direct streaming"""
        return f"data: {json.dumps(self.to_dict(), default=str)}\n\n"


@dataclass
class OrchestrationResult:
    """
    Result from orchestrator.run_parallel() - matches production interface.

    This is the return type expected by the production router.
    """
    findings: List[SubtopicFindings] = field(default_factory=list)
    report: Optional[FinalReport] = None
    state: Optional[ResearchState] = None

    @property
    def success_count(self) -> int:
        """Count of subtopics that returned findings"""
        return sum(1 for f in self.findings if f.key_facts)

    @property
    def all_sources(self) -> List[Source]:
        """Aggregate all sources from all findings"""
        sources = []
        for f in self.findings:
            sources.extend(f.sources)
        return sources

    @property
    def all_facts(self) -> List[str]:
        """Aggregate all facts from all findings"""
        facts = []
        for f in self.findings:
            facts.extend(f.key_facts)
        return facts

    @property
    def all_entities(self) -> List[str]:
        """
        Get all entities (V2 doesn't track entities separately).
        Returns empty list for compatibility.
        """
        return []

    @property
    def total_time(self) -> float:
        """Total research duration in seconds"""
        return self.state.duration_seconds if self.state else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success_count": self.success_count,
            "findings": [f.to_dict() for f in self.findings],
            "report": self.report.to_dict() if self.report else None,
            "state": self.state.to_dict() if self.state else None,
            "all_sources_count": len(self.all_sources),
            "all_facts_count": len(self.all_facts),
            "total_time": self.total_time,
        }


# Factory functions for creating events

def create_planning_started_event() -> ResearchEvent:
    """Create event for planning phase start"""
    return ResearchEvent(
        event_type="planning_started",
        phase=ResearchPhase.PLANNING,
        progress_percent=5,
        data={"message": "Analyzing query and planning research approach..."},
    )


def create_planning_complete_event(plan: ResearchPlan) -> ResearchEvent:
    """Create event for planning phase completion"""
    return ResearchEvent(
        event_type="planning_complete",
        phase=ResearchPhase.PLANNING,
        progress_percent=10,
        data={
            "message": f"Identified {plan.subtopic_count} research areas",
            "subtopics": [
                {"id": s.id, "title": s.title, "status": "pending", "sources": 0, "facts": 0}
                for s in plan.subtopics
            ],
            "subtopic_count": plan.subtopic_count,
        },
    )


def create_subtopic_started_event(
    subtopic: Subtopic,
    index: int,
    total: int,
    cumulative_sources: int = 0,
    cumulative_facts: int = 0,
    subtopics_completed: int = 0,
    subtopics: Optional[List[Dict[str, Any]]] = None,
) -> ResearchEvent:
    """Create event for subtopic research start"""
    # Base progress from completed subtopics (70% of research phase)
    base_progress = 10 + int((subtopics_completed / total) * 70)
    # Small bonus for in-progress work (max 5%)
    in_progress_bonus = min(5, int((1 / total) * 10))
    progress = min(base_progress + in_progress_bonus, 80)

    data = {
        "message": f"Researching: {subtopic.title}",
        "subtopic": subtopic.title,
        "index": index + 1,
        "total": total,
        "sources_found": cumulative_sources,
        "facts_extracted": cumulative_facts,
    }
    if subtopics is not None:
        data["subtopics"] = subtopics

    return ResearchEvent(
        event_type="subtopic_started",
        phase=ResearchPhase.RESEARCHING,
        progress_percent=progress,
        data=data,
    )


def create_subtopic_complete_event(
    finding: SubtopicFindings,
    index: int,
    total: int,
    cumulative_sources: int,
    cumulative_facts: int,
    subtopics_completed: int = 0,
    subtopics: Optional[List[Dict[str, Any]]] = None,
) -> ResearchEvent:
    """Create event for subtopic research completion"""
    # Progress based on completed subtopics (including this one)
    progress = 10 + int((subtopics_completed / total) * 70)

    data = {
        "message": f"Completed: {finding.subtopic.title}",
        "subtopic": finding.subtopic.title,
        "index": index + 1,
        "total": total,
        "new_sources": finding.source_count,
        "new_facts": finding.fact_count,
        "sources_found": cumulative_sources,
        "facts_extracted": cumulative_facts,
    }
    if subtopics is not None:
        data["subtopics"] = subtopics

    return ResearchEvent(
        event_type="subtopic_complete",
        phase=ResearchPhase.RESEARCHING,
        progress_percent=progress,
        data=data,
    )


def create_subtopic_search_complete_event(
    subtopic: Subtopic,
    index: int,
    total: int,
    urls_found: int,
    cumulative_sources: int = 0,
    cumulative_facts: int = 0,
    subtopics_completed: int = 0,
    subtopics: Optional[List[Dict[str, Any]]] = None,
) -> ResearchEvent:
    """Create event for subtopic search completion (30% of subtopic allocation)"""
    subtopic_allocation = 70 / total
    base_progress = 10 + int((subtopics_completed / total) * 70)
    step_bonus = int(subtopic_allocation * 0.30)  # 30% of subtopic allocation
    progress = base_progress + step_bonus

    data = {
        "message": f"Found {urls_found} sources for: {subtopic.title}",
        "subtopic": subtopic.title,
        "index": index + 1,
        "total": total,
        "urls_found": urls_found,
        "sources_found": cumulative_sources,
        "facts_extracted": cumulative_facts,
        "step": "search",
    }
    if subtopics is not None:
        data["subtopics"] = subtopics

    return ResearchEvent(
        event_type="subtopic_search_complete",
        phase=ResearchPhase.RESEARCHING,
        progress_percent=progress,
        data=data,
    )


def create_subtopic_scrape_complete_event(
    subtopic: Subtopic,
    index: int,
    total: int,
    urls_scraped: int,
    cumulative_sources: int = 0,
    cumulative_facts: int = 0,
    subtopics_completed: int = 0,
    subtopics: Optional[List[Dict[str, Any]]] = None,
) -> ResearchEvent:
    """Create event for subtopic scraping completion (60% of subtopic allocation)"""
    subtopic_allocation = 70 / total
    base_progress = 10 + int((subtopics_completed / total) * 70)
    step_bonus = int(subtopic_allocation * 0.60)  # 60% of subtopic allocation
    progress = base_progress + step_bonus

    data = {
        "message": f"Scraped {urls_scraped} pages for: {subtopic.title}",
        "subtopic": subtopic.title,
        "index": index + 1,
        "total": total,
        "urls_scraped": urls_scraped,
        "sources_found": cumulative_sources,
        "facts_extracted": cumulative_facts,
        "step": "scrape",
    }
    if subtopics is not None:
        data["subtopics"] = subtopics

    return ResearchEvent(
        event_type="subtopic_scrape_complete",
        phase=ResearchPhase.RESEARCHING,
        progress_percent=progress,
        data=data,
    )


def create_subtopic_compress_complete_event(
    subtopic: Subtopic,
    index: int,
    total: int,
    facts_extracted: int,
    cumulative_sources: int = 0,
    cumulative_facts: int = 0,
    subtopics_completed: int = 0,
    subtopics: Optional[List[Dict[str, Any]]] = None,
) -> ResearchEvent:
    """Create event for subtopic compression completion (90% of subtopic allocation)"""
    subtopic_allocation = 70 / total
    base_progress = 10 + int((subtopics_completed / total) * 70)
    step_bonus = int(subtopic_allocation * 0.90)  # 90% of subtopic allocation
    progress = base_progress + step_bonus

    data = {
        "message": f"Extracted {facts_extracted} facts for: {subtopic.title}",
        "subtopic": subtopic.title,
        "index": index + 1,
        "total": total,
        "sources_found": cumulative_sources,
        "facts_extracted": cumulative_facts,
        "step": "compress",
    }
    if subtopics is not None:
        data["subtopics"] = subtopics

    return ResearchEvent(
        event_type="subtopic_compress_complete",
        phase=ResearchPhase.RESEARCHING,
        progress_percent=progress,
        data=data,
    )


def create_synthesis_started_event(
    total_sources: int,
    total_facts: int,
) -> ResearchEvent:
    """Create event for synthesis phase start"""
    return ResearchEvent(
        event_type="synthesis_started",
        phase=ResearchPhase.SYNTHESIZING,
        progress_percent=90,
        data={
            "message": "Synthesizing findings into final report...",
            "sources_found": total_sources,
            "facts_extracted": total_facts,
        },
    )


def create_research_complete_event(
    report: FinalReport,
    total_sources: int,
    total_facts: int,
    duration_seconds: float,
) -> ResearchEvent:
    """Create event for research completion"""
    return ResearchEvent(
        event_type="research_complete",
        phase=ResearchPhase.COMPLETE,
        progress_percent=100,
        data={
            "message": "Research complete",
            "sources_found": total_sources,
            "facts_extracted": total_facts,
            "citation_count": report.citation_count,
            "duration_seconds": round(duration_seconds, 2),
        },
    )


def create_error_event(error: str, phase: ResearchPhase = ResearchPhase.FAILED) -> ResearchEvent:
    """Create event for error"""
    return ResearchEvent(
        event_type="error",
        phase=phase,
        progress_percent=0,
        data={
            "message": f"Error: {error}",
            "error": error,
        },
    )
