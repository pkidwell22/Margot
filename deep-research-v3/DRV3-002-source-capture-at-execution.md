# DRV3-002: Source Capture at Tool Execution Time

## Priority: P0
## Estimated Time: 2-3 hours
## Dependencies: DRV3-001 (Structured JSON Outputs)

---

## Problem Statement

Currently, sources are extracted from the **agent's written report text** via regex:

```python
# Current: Parse sources from markdown
sources_match = re.search(r'##\s+Sources.*', raw_report)
# Then regex each line for URLs and titles
```

This is backwards. The agent **already has** the source data from tool results - we're asking it to write it down, then parsing what it wrote.

Problems:
1. Agent may forget or misformat sources
2. Credibility tiers from worker compression are lost
3. URL/title accuracy depends on agent memory
4. No connection between findings and their supporting sources

---

## Solution

Capture sources **when the tool returns them**, before the agent even sees them. Build a source registry during research, then have the agent reference sources by ID.

---

## Implementation Steps

### 1. Create SourceRegistry class

**File:** `source_registry.py` (new file)

```python
"""
Source Registry - Captures and manages sources during research.

Sources are captured at tool execution time, assigned IDs, and made
available for agents to reference in their findings.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Union
from datetime import datetime
import hashlib

from app.services.deep_research_v2.models import Source, SourceCredibilityTier
from app.services.deep_research_v2.worker_service import CompressedSource


@dataclass
class RegisteredSource:
    """A source captured from tool results."""
    source_id: int
    url: str
    title: str
    credibility_tier: SourceCredibilityTier
    credibility_notes: str
    captured_at: datetime
    tool_name: str  # Which tool found this source
    query: str  # What search query found it
    
    # From worker compression (if available)
    key_claims: List[str] = field(default_factory=list)
    stance: Optional[str] = None
    relevance_score: float = 0.5
    
    # Usage tracking
    times_cited: int = 0
    cited_by_agents: List[int] = field(default_factory=list)


class SourceRegistry:
    """
    Manages sources captured during research.
    
    Each research session has one registry shared across all agents.
    Sources are deduplicated by URL and assigned stable IDs.
    """
    
    def __init__(self, research_id: str):
        self.research_id = research_id
        self._sources: Dict[int, RegisteredSource] = {}
        self._url_to_id: Dict[str, int] = {}  # Deduplication index
        self._next_id = 1
    
    def register_source(
        self,
        url: str,
        title: str,
        tool_name: str,
        query: str,
        compressed: Optional[CompressedSource] = None,
    ) -> int:
        """
        Register a source and return its ID.
        
        If URL already registered, returns existing ID (deduplication).
        """
        # Normalize URL for deduplication
        normalized_url = self._normalize_url(url)
        
        # Check if already registered
        if normalized_url in self._url_to_id:
            return self._url_to_id[normalized_url]
        
        # Determine credibility tier
        if compressed:
            tier = self._parse_tier(compressed.source_tier)
            tier_notes = compressed.credibility_notes
            key_claims = compressed.key_claims
            stance = compressed.stance
            relevance = compressed.relevance_score
        else:
            tier = self._infer_tier_from_url(url)
            tier_notes = "Tier inferred from domain"
            key_claims = []
            stance = None
            relevance = 0.5
        
        # Create registered source
        source_id = self._next_id
        self._next_id += 1
        
        registered = RegisteredSource(
            source_id=source_id,
            url=url,
            title=title or self._extract_title_from_url(url),
            credibility_tier=tier,
            credibility_notes=tier_notes,
            captured_at=datetime.utcnow(),
            tool_name=tool_name,
            query=query,
            key_claims=key_claims,
            stance=stance,
            relevance_score=relevance,
        )
        
        self._sources[source_id] = registered
        self._url_to_id[normalized_url] = source_id
        
        return source_id
    
    def register_from_compressed(
        self,
        compressed: CompressedSource,
        tool_name: str,
        query: str,
    ) -> int:
        """Register a source from worker-compressed result."""
        return self.register_source(
            url=compressed.url,
            title=compressed.title,
            tool_name=tool_name,
            query=query,
            compressed=compressed,
        )
    
    def get_source(self, source_id: int) -> Optional[RegisteredSource]:
        """Get source by ID."""
        return self._sources.get(source_id)
    
    def get_all_sources(self) -> List[RegisteredSource]:
        """Get all registered sources."""
        return list(self._sources.values())
    
    def mark_cited(self, source_id: int, agent_id: int):
        """Mark a source as cited by an agent."""
        if source_id in self._sources:
            source = self._sources[source_id]
            source.times_cited += 1
            if agent_id not in source.cited_by_agents:
                source.cited_by_agents.append(agent_id)
    
    def get_sources_for_agent_prompt(self) -> str:
        """
        Format sources for inclusion in agent prompt.
        
        Returns markdown list of available sources with IDs.
        """
        if not self._sources:
            return "No sources captured yet."
        
        lines = ["## Available Sources\n"]
        for source in sorted(self._sources.values(), key=lambda s: s.source_id):
            tier_label = source.credibility_tier.value.replace("_", " ").title()
            lines.append(
                f"[{source.source_id}] {source.title} ({tier_label})\n"
                f"    URL: {source.url}\n"
                f"    Claims: {', '.join(source.key_claims[:3]) if source.key_claims else 'N/A'}\n"
            )
        
        return "\n".join(lines)
    
    def to_legacy_sources(self) -> List[Source]:
        """Convert to legacy Source objects for backward compatibility."""
        return [
            Source(
                url=s.url,
                title=s.title,
                credibility_tier=s.credibility_tier,
            )
            for s in self._sources.values()
        ]
    
    def _normalize_url(self, url: str) -> str:
        """Normalize URL for deduplication."""
        url = url.lower().strip()
        # Remove trailing slashes
        url = url.rstrip("/")
        # Remove common tracking parameters
        if "?" in url:
            base, params = url.split("?", 1)
            # Keep only non-tracking params
            clean_params = []
            for param in params.split("&"):
                if not any(t in param.lower() for t in ["utm_", "ref=", "source="]):
                    clean_params.append(param)
            if clean_params:
                url = base + "?" + "&".join(clean_params)
            else:
                url = base
        return url
    
    def _parse_tier(self, tier_str: str) -> SourceCredibilityTier:
        """Parse tier string to enum."""
        return SourceCredibilityTier.from_string(tier_str)
    
    def _infer_tier_from_url(self, url: str) -> SourceCredibilityTier:
        """Infer credibility tier from URL domain."""
        url_lower = url.lower()
        
        # Tier 1: Primary sources
        if any(d in url_lower for d in [".gov", ".edu", "arxiv.org", "nature.com", "science.org"]):
            return SourceCredibilityTier.TIER_1
        
        # Tier 2: Expert sources
        if any(d in url_lower for d in ["reuters.com", "nytimes.com", "wsj.com", "bbc.com", "techcrunch.com"]):
            return SourceCredibilityTier.TIER_2
        
        # Tier 4: Known unreliable
        if any(d in url_lower for d in ["reddit.com", "quora.com", "medium.com"]):
            return SourceCredibilityTier.TIER_3
        
        # Default to Tier 3
        return SourceCredibilityTier.TIER_3
    
    def _extract_title_from_url(self, url: str) -> str:
        """Extract a readable title from URL if none provided."""
        from urllib.parse import urlparse
        parsed = urlparse(url)
        return parsed.netloc or "Unknown Source"
```

### 2. Integrate registry into researcher agent

**File:** `researcher_agent.py`

```python
class ResearcherAgent:
    def __init__(
        self,
        agent_id: int,
        config: ResearcherConfig,
        angle: AngleAssignment,
        user_id: str,
        source_registry: Optional[SourceRegistry] = None,  # NEW
        ...
    ):
        # ... existing init
        self.source_registry = source_registry
```

### 3. Capture sources in execute_tool (handles BOTH compressed and raw)

**File:** `researcher_agent.py`

**CRITICAL:** This must handle both `CompressedSource` dataclass instances AND raw dict results, as the system may have mixed types during the transition period.

```python
# Define all search tools that return sources
SEARCH_TOOLS = {
    "web_search",
    "web_fetch",
    # Future tools:
    # "knowledge_graph_search",
    # "arxiv_search",
    # "pubmed_search",
}

async def execute_tool(self, tool_name: str, arguments: dict) -> Any:
    # ... existing tool execution
    
    result = await execute_tool(...)
    
    # Capture sources from search results
    if tool_name in SEARCH_TOOLS and self.source_registry:
        query = arguments.get("query") or arguments.get("url", "")
        
        await self._capture_sources_from_results(result, tool_name, query)
    
    return result

async def _capture_sources_from_results(
    self,
    result: Any,
    tool_name: str,
    query: str,
) -> None:
    """
    Capture sources from tool results into the registry.
    
    Handles both:
    - CompressedSource dataclass instances (from worker compression)
    - Raw dict results (when worker is disabled or for certain tools)
    
    This dual handling is CRITICAL during the V2->V3 transition period.
    """
    if not isinstance(result, list):
        # Single result - wrap in list for uniform handling
        result = [result] if result else []
    
    for item in result:
        source_id = None
        
        # Path 1: CompressedSource dataclass (preferred - from worker compression)
        if isinstance(item, CompressedSource):
            source_id = self.source_registry.register_from_compressed(
                compressed=item,
                tool_name=tool_name,
                query=query,
            )
            # Attach source_id to the dataclass for agent reference
            item.source_id = source_id
        
        # Path 2: Dict with URL (raw results or mixed case)
        elif isinstance(item, dict) and item.get("url"):
            # Check if we have compression metadata
            compressed = None
            if "source_tier" in item:
                # This dict came from compressed source serialization
                compressed = CompressedSource(
                    url=item["url"],
                    title=item.get("title", ""),
                    source_tier=item.get("source_tier", "tier_3"),
                    credibility_notes=item.get("credibility_notes", ""),
                    key_claims=item.get("key_claims", []),
                    stance=item.get("stance"),
                    relevance_score=item.get("relevance_score", 0.5),
                    entities=item.get("entities", []),
                    date=item.get("date"),
                )
            
            source_id = self.source_registry.register_source(
                url=item["url"],
                title=item.get("title", ""),
                tool_name=tool_name,
                query=query,
                compressed=compressed,
            )
            # Attach source_id to the dict for agent reference
            item["source_id"] = source_id
        
        if source_id:
            logger.debug(
                f"[AGENT-{self.agent_id}] Registered source [{source_id}] "
                f"from {tool_name}: {item.get('url', getattr(item, 'url', 'unknown'))[:50]}..."
            )
```

### 4. Helper function for mixed type handling

**File:** `researcher_agent.py`

```python
def _get_source_attr(item: Union[CompressedSource, dict], attr: str, default: Any = None) -> Any:
    """
    Get attribute from CompressedSource or dict.
    
    Useful during transition when results may be either type.
    """
    if isinstance(item, CompressedSource):
        return getattr(item, attr, default)
    elif isinstance(item, dict):
        return item.get(attr, default)
    return default
```

### 5. Pass registry from orchestrator

**File:** `main_orchestrator.py`

```python
from app.services.deep_research_v2.source_registry import SourceRegistry

async def _execute_round_1(self, state: DeepResearchState, emit_event) -> List[ResearchReport]:
    # Create shared source registry for this research
    source_registry = SourceRegistry(state.research_id)
    state.source_registry = source_registry  # Store on state for later phases
    
    agents = []
    for i, angle in enumerate(state.angles.angles or []):
        agent = create_researcher_agent(
            agent_id=i + 1,
            angle=angle,
            user_id=state.user_id,
            source_registry=source_registry,  # Share registry across all agents
            emit_event=emit_event,
        )
        agents.append(agent)
    
    # ... rest of round 1 execution
```

### 6. Update StructuredFinding to use source_ids

**File:** `models.py`

```python
class StructuredFinding(BaseModel):
    claim: str
    evidence: str
    confidence: ConfidenceLevel
    source_ids: List[int] = Field(
        default_factory=list,
        description="IDs of sources supporting this finding (from Available Sources list)"
    )
```

---

## Testing Strategy

```python
def test_source_registry_deduplication():
    """Same URL should return same ID."""
    registry = SourceRegistry("test")
    id1 = registry.register_source("https://example.com/page", "Page 1", "web_search", "test")
    id2 = registry.register_source("https://example.com/page/", "Page 1", "web_search", "test")  # Trailing slash
    assert id1 == id2

def test_source_capture_from_compressed_source():
    """CompressedSource instances should be registered."""
    registry = SourceRegistry("test")
    agent = create_mock_agent(source_registry=registry)
    
    compressed = CompressedSource(
        url="https://arxiv.org/paper",
        title="Test Paper",
        source_tier="tier_1",
        credibility_notes="Peer reviewed",
        key_claims=["Claim 1"],
        stance="neutral",
        relevance_score=0.9,
        entities=[],
        date=None,
    )
    
    await agent._capture_sources_from_results([compressed], "web_search", "test query")
    
    # Verify registration
    assert len(registry.get_all_sources()) == 1
    assert compressed.source_id == 1
    
    source = registry.get_source(1)
    assert source.url == "https://arxiv.org/paper"
    assert source.credibility_tier == SourceCredibilityTier.TIER_1

def test_source_capture_from_dict():
    """Dict results should also be registered."""
    registry = SourceRegistry("test")
    agent = create_mock_agent(source_registry=registry)
    
    result = [
        {"url": "https://example.com", "title": "Example", "content": "..."},
        {"url": "https://another.com", "title": "Another"},
    ]
    
    await agent._capture_sources_from_results(result, "web_fetch", "test query")
    
    # Verify registration
    assert len(registry.get_all_sources()) == 2
    assert result[0]["source_id"] == 1
    assert result[1]["source_id"] == 2

def test_source_capture_mixed_types():
    """Should handle mixed CompressedSource and dict in same result set."""
    registry = SourceRegistry("test")
    agent = create_mock_agent(source_registry=registry)
    
    result = [
        CompressedSource(url="https://a.com", title="A", source_tier="tier_1", ...),
        {"url": "https://b.com", "title": "B"},
    ]
    
    await agent._capture_sources_from_results(result, "web_search", "test")
    
    assert len(registry.get_all_sources()) == 2

def test_source_ids_in_findings():
    """Agent findings should reference source IDs."""
    # Run agent research
    # Check that findings have source_ids
    # Verify source_ids exist in registry
```

---

## Success Criteria

- [ ] Sources captured at tool execution, not from report text
- [ ] URLs deduplicated across agents
- [ ] Worker compression credibility tiers preserved
- [ ] Handles both CompressedSource and dict result types
- [ ] Findings reference sources by ID
- [ ] 100% of search results have source_ids attached

---

## Files Modified

- `app/services/deep_research_v2/source_registry.py` (NEW)
- `app/services/deep_research_v2/researcher_agent.py`
- `app/services/deep_research_v2/main_orchestrator.py`
- `app/services/deep_research_v2/models.py`

---

## Revision History

| Date | Change | Rationale |
|------|--------|-----------|
| 2025-01-21 | Added explicit handling for both CompressedSource and dict types | Code review identified mixed types during V2->V3 transition |
| 2025-01-21 | Added `_capture_sources_from_results()` helper method | Centralizes source capture logic for clarity |
| 2025-01-21 | Added `_get_source_attr()` helper for mixed type access | Simplifies code that needs to work with both types |
| 2025-01-21 | Added SEARCH_TOOLS constant | Documents which tools produce sources |
| 2025-01-21 | Updated to use SourceCredibilityTier enum from DRV3-000 | Consistency with preflight alignment |
