# LR-001: Fix Event Schema in models.py

## Problem
1. V2 emits SSE strings but production router uses dict events in a queue
2. Missing `sources_found` and `facts_extracted` counters in events

## Changes

### Add to_dict() method (router uses dicts, not SSE strings)

```python
def to_dict(self) -> dict:
    """Return event as dict for queue-based emission"""
    return {
        "type": "research_progress",
        "data": {
            "state": self._map_phase_to_state(),
            "progress_percent": self.progress_percent,
            "sources_found": self.data.get("sources_found", 0),
            "facts_extracted": self.data.get("facts_extracted", 0),
            "message": self.data.get("message", self.event_type),
            "phase": self.phase.value,
            "event_type": self.event_type,
            **{k: v for k, v in self.data.items() if k not in ["sources_found", "facts_extracted", "message"]}
        }
    }

def _map_phase_to_state(self) -> str:
    mapping = {
        ResearchPhase.PLANNING: "exploring",
        ResearchPhase.RESEARCHING: "exploring",
        ResearchPhase.SYNTHESIZING: "generating_report",
        ResearchPhase.COMPLETE: "complete",
        ResearchPhase.FAILED: "error",
    }
    return mapping.get(self.phase, "exploring")

def to_sse(self) -> str:
    """Format as SSE string (for direct streaming)"""
    import json
    return f"data: {json.dumps(self.to_dict(), default=str)}\n\n"
```

### Add OrchestrationResult class

Production router expects this return type from `run_parallel()`:

```python
@dataclass
class OrchestrationResult:
    """Result from orchestrator.run_parallel() - matches production interface"""
    findings: List[SubtopicFindings] = field(default_factory=list)
    report: Optional[FinalReport] = None
    state: Optional[ResearchState] = None
    
    @property
    def success_count(self) -> int:
        return sum(1 for f in self.findings if f.key_facts)
    
    @property
    def all_sources(self) -> List[Source]:
        sources = []
        for f in self.findings:
            sources.extend(f.sources)
        return sources
    
    @property
    def all_facts(self) -> List[str]:
        facts = []
        for f in self.findings:
            facts.extend(f.key_facts)
        return facts
    
    @property
    def all_entities(self) -> List[str]:
        # V2 doesn't track entities separately - extract from facts
        return []
    
    @property
    def total_time(self) -> float:
        return self.state.duration_seconds if self.state else 0.0
```

## Test
```python
event = ResearchEvent(
    event_type="subtopic_complete",
    phase=ResearchPhase.RESEARCHING,
    progress_percent=50,
    data={"sources_found": 5, "facts_extracted": 10}
)

# to_dict for queue
d = event.to_dict()
assert d["type"] == "research_progress"
assert d["data"]["state"] == "exploring"
assert d["data"]["sources_found"] == 5

# to_sse for streaming
sse = event.to_sse()
assert "research_progress" in sse
```
