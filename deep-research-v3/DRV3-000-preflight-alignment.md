# DRV3-000: Preflight Alignment

## Priority: P0 (Blocker for all other tickets)
## Estimated Time: 1-2 hours
## Dependencies: None

---

## Problem Statement

Code review of V3 tickets against V2 implementation revealed several type mismatches, architectural gaps, and edge cases that will cause issues during implementation:

### Critical Issues

1. **`submit_report` can short-circuit minimum searches** - If added to tool list, model can call it before completing required searches even with `tool_choice="required"`

2. **Streaming report chunks will disappear** - V2 streams `deep_v2_agent_report_chunk` events. Function calling returns all-at-once. Frontend may rely on streaming.

3. **`StructuredFinding` vs `Finding` model mismatch** - V2 uses `Finding` with `supporting_sources: List[str]` (URLs). V3 expects `source_ids: List[int]`. Ripples through synthesis, validation, API responses.

4. **Tier type mismatch** - Tickets reference `CredibilityTier` enum, but V2 uses `SourceCredibilityTier` in `source_assessor.py` and `int` (1-4) in `Source.credibility_tier`

5. **`CompressedSource` converted to dict** - `_compress_search_results()` converts dataclasses to dicts, but DRV3-002 expects dataclass instances

6. **Source list won't update during session** - `get_sources_for_agent_prompt()` called once at prompt build. New sources from subsequent searches won't be visible to agent.

7. **Worker digest depends on `raw_report`** - If structured output replaces markdown, `raw_report` might be empty/JSON, breaking digest compression.

8. **Tool filter conflict** - `submit_report` isn't in `ReadOnlyToolFilter` allowlist

9. **Prompt gap** - `deep_research_agent.txt` doesn't instruct agents to use source ID citations

---

## Implementation Steps

### 1. Standardize SourceCredibilityTier Enum

**File:** `app/services/deep_research_v2/models.py`

```python
from enum import Enum

class SourceCredibilityTier(Enum):
    """
    Source credibility tiers for research quality assessment.
    
    Tier 1: Primary sources - official docs, peer-reviewed, .gov/.edu
    Tier 2: Expert sources - reputable news, industry reports, tech blogs
    Tier 3: Community sources - forums, Reddit, personal blogs
    Tier 4: Unreliable - outdated, SEO spam, anonymous, suspected bias
    """
    TIER_1 = "tier_1"
    TIER_2 = "tier_2"
    TIER_3 = "tier_3"
    TIER_4 = "tier_4"
    
    @classmethod
    def from_int(cls, value: int) -> "SourceCredibilityTier":
        """Convert legacy int (1-4) to enum."""
        mapping = {1: cls.TIER_1, 2: cls.TIER_2, 3: cls.TIER_3, 4: cls.TIER_4}
        return mapping.get(value, cls.TIER_3)
    
    @classmethod
    def from_string(cls, value: str) -> "SourceCredibilityTier":
        """Convert string like 'tier_1' or 'tier_2|tier_3' to enum."""
        value = value.lower().strip()
        if "|" in value:
            parts = value.split("|")
            value = parts[0].strip()
        
        for tier in cls:
            if tier.value == value:
                return tier
        return cls.TIER_3
    
    def to_int(self) -> int:
        """Convert to legacy int format for API backward compatibility."""
        mapping = {self.TIER_1: 1, self.TIER_2: 2, self.TIER_3: 3, self.TIER_4: 4}
        return mapping.get(self, 3)
    
    def weight(self) -> float:
        """Get credibility weight for scoring."""
        weights = {self.TIER_1: 1.0, self.TIER_2: 0.8, self.TIER_3: 0.5, self.TIER_4: 0.2}
        return weights.get(self, 0.5)
```

**Update `Source` model:**

```python
class Source(BaseModel):
    """A source cited in research."""
    url: str = ""
    title: str = ""
    credibility_tier: SourceCredibilityTier = SourceCredibilityTier.TIER_3
    
    @property
    def credibility_tier_int(self) -> int:
        """Backward compatibility for code expecting int."""
        return self.credibility_tier.to_int()
    
    class Config:
        # Allow int input for backward compat during transition
        use_enum_values = False
        
    @validator('credibility_tier', pre=True)
    def coerce_tier(cls, v):
        if isinstance(v, int):
            return SourceCredibilityTier.from_int(v)
        if isinstance(v, str):
            return SourceCredibilityTier.from_string(v)
        return v
```

### 2. Create Unified Finding Model with Both ID and URL Support

**File:** `app/services/deep_research_v2/models.py`

```python
class Finding(BaseModel):
    """
    A research finding with evidence.
    
    Supports both legacy URL-based sources and new ID-based sources
    for backward compatibility during V3 transition.
    """
    claim: str
    evidence: str = ""
    confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM
    implications: Optional[str] = None
    
    # NEW: Source registry IDs (V3)
    source_ids: List[int] = Field(default_factory=list)
    
    # LEGACY: URL strings (V2) - populated from registry for backward compat
    supporting_sources: List[str] = Field(default_factory=list)
    
    def populate_legacy_sources(self, source_registry: "SourceRegistry") -> None:
        """Populate supporting_sources from source_ids for backward compatibility."""
        if self.source_ids and source_registry:
            self.supporting_sources = [
                source_registry.get_source(sid).url 
                for sid in self.source_ids 
                if source_registry.get_source(sid)
            ]
```

### 3. Preserve CompressedSource Dataclasses

**File:** `app/services/deep_research_v2/researcher_agent.py`

Find `_compress_search_results()` and update the return:

```python
async def _compress_search_results(self, result: Any, query: str, tool_name: str = "web_search") -> Any:
    """
    Compress search results using the worker service.
    
    Returns List[CompressedSource] dataclass instances (not dicts).
    Conversion to dict should only happen at API serialization boundaries.
    """
    # ... existing compression logic ...
    
    # OLD: Convert to dicts (REMOVE THIS)
    # compressed_items = [cs.to_dict() for cs in compressed_sources]
    # return compressed_items
    
    # NEW: Preserve dataclass instances
    return compressed_sources  # List[CompressedSource]
```

**Update callers to handle both types during transition:**

```python
# Helper function for transition period
def _get_source_attr(item: Union[CompressedSource, dict], attr: str, default: Any = None) -> Any:
    """Get attribute from CompressedSource or dict."""
    if isinstance(item, CompressedSource):
        return getattr(item, attr, default)
    elif isinstance(item, dict):
        return item.get(attr, default)
    return default
```

### 4. Add Internal Tool Bypass Pattern with Search Gate

**File:** `app/services/deep_research_v2/researcher_agent.py`

```python
class ResearcherAgent:
    def __init__(self, ...):
        # ... existing init ...
        
        # Minimum searches before report submission allowed
        self._min_searches_before_submit = 5  # Match min_searches_before_stop
    
    async def execute_tool(self, tool_name: str, arguments: dict) -> Any:
        """
        Execute a tool call with read-only guard.
        
        Internal tools (submit_report, etc.) bypass the read-only filter
        but have their own validation gates.
        """
        # =========================================================
        # INTERNAL TOOLS - bypass read-only filter, apply custom gates
        # =========================================================
        INTERNAL_TOOLS = {"submit_report"}
        
        if tool_name in INTERNAL_TOOLS:
            return await self._handle_internal_tool(tool_name, arguments)
        
        # =========================================================
        # EXTERNAL TOOLS - apply read-only filter
        # =========================================================
        if not self.tool_filter.is_allowed(tool_name):
            reason = self.tool_filter.get_blocked_reason(tool_name)
            logger.warning(f"[AGENT-{self.agent_id}] Blocked tool '{tool_name}': {reason}")
            return {"error": f"Tool '{tool_name}' is not available for research."}
        
        # ... rest of existing implementation
    
    async def _handle_internal_tool(self, tool_name: str, arguments: dict) -> Any:
        """
        Handle internal tools with appropriate validation gates.
        
        These bypass ReadOnlyToolFilter but have custom enforcement.
        """
        if tool_name == "submit_report":
            # GATE: Minimum searches required before submission
            search_count = len(self.searches_performed)
            if search_count < self._min_searches_before_submit:
                return {
                    "error": f"Cannot submit report yet. You have performed {search_count} searches, "
                    f"but minimum required is {self._min_searches_before_submit}. "
                    f"Continue researching with web_search before submitting your report.",
                    "searches_completed": search_count,
                    "searches_required": self._min_searches_before_submit,
                }
            
            # GATE: Criticism search required
            if not self.criticism_search_completed:
                return {
                    "error": "Cannot submit report yet. You must perform at least one search "
                    "for criticism, counterarguments, or opposing viewpoints. "
                    "Try searching for 'criticism of [topic]' or 'problems with [topic]'.",
                    "criticism_search_completed": False,
                }
            
            # Gates passed - handle submission (implemented in DRV3-001)
            return await self._handle_submit_report(arguments)
        
        return {"error": f"Unknown internal tool: {tool_name}"}
    
    async def _handle_submit_report(self, arguments: dict) -> Any:
        """
        Handle report submission.
        
        Stub for DRV3-001 implementation.
        """
        # TODO: DRV3-001 will implement structured report handling
        # For now, just acknowledge the call
        logger.info(f"[AGENT-{self.agent_id}] submit_report called (stub)")
        return {"error": "submit_report not yet implemented - complete DRV3-001"}
```

### 5. Add Source List Injection Pattern

**File:** `app/services/deep_research_v2/researcher_agent.py`

Add method and call site for updating source list in conversation:

```python
def _get_source_list_message(self) -> Optional[dict]:
    """
    Generate a system message with current available sources.
    
    Called after each search to keep agent aware of source IDs.
    Returns None if no source registry or no sources yet.
    """
    if not self.source_registry:
        return None
    
    sources = self.source_registry.get_all_sources()
    if not sources:
        return None
    
    # Format concise source list
    lines = ["Available sources for citation:"]
    for source in sources[-10:]:  # Show last 10 to avoid context bloat
        tier_label = source.credibility_tier.value.replace("_", " ").title()
        lines.append(f"  [{source.source_id}] {source.title[:50]} ({tier_label})")
    
    if len(sources) > 10:
        lines.append(f"  ... and {len(sources) - 10} more sources")
    
    lines.append("\nUse [N] format to cite sources in your findings.")
    
    return {
        "role": "system",
        "content": "\n".join(lines),
    }
```

**In execute_tool, after search completes and sources are registered:**

```python
# After registering sources from search results
if tool_name in SEARCH_TOOLS and self.source_registry:
    # Inject updated source list for agent awareness
    source_msg = self._get_source_list_message()
    if source_msg:
        # Store for injection into messages on next LLM call
        self._pending_source_update = source_msg
```

**In research() ReAct loop, before LLM call:**

```python
# Inject any pending source updates
if hasattr(self, '_pending_source_update') and self._pending_source_update:
    messages.append(self._pending_source_update)
    self._pending_source_update = None
```

### 6. Ensure raw_report Always Has Markdown

**File:** `app/services/deep_research_v2/researcher_agent.py`

Add helper to render structured report to markdown:

```python
def _render_to_markdown(self, report: "StructuredReport") -> str:
    """
    Render a structured report to markdown format.
    
    Ensures raw_report is always populated for:
    - Worker digest compression
    - Streaming chunks to frontend
    - Human readability
    """
    lines = [
        f"# {report.title or 'Research Report'}",
        "",
        "## Executive Summary",
        report.executive_summary or "No summary provided.",
        "",
        "## Key Findings",
    ]
    
    for i, finding in enumerate(report.findings, 1):
        confidence = finding.confidence.value.title() if finding.confidence else "Medium"
        sources = ", ".join(f"[{sid}]" for sid in finding.source_ids) if finding.source_ids else "No sources"
        
        lines.extend([
            f"### Finding {i}: {finding.claim[:100]}",
            f"**Evidence:** {finding.evidence}",
            f"**Confidence:** {confidence}",
            f"**Sources:** {sources}",
            "",
        ])
    
    if report.contradictions:
        lines.extend(["## Contradictions", ""])
        for c in report.contradictions:
            lines.append(f"- {c}")
        lines.append("")
    
    if report.information_gaps:
        lines.extend(["## Information Gaps", ""])
        for g in report.information_gaps:
            lines.append(f"- {g}")
        lines.append("")
    
    if report.novel_insights:
        lines.extend(["## Novel Insights", ""])
        for i in report.novel_insights:
            lines.append(f"- {i}")
        lines.append("")
    
    return "\n".join(lines)
```

**Note for DRV3-001:** After handling `submit_report`, always call this to populate `raw_report`:

```python
# In _handle_submit_report (DRV3-001)
structured = StructuredReport(**arguments)
structured.raw_report = self._render_to_markdown(structured)
```

### 7. Update Research Agent Prompt

**File:** `app/services/deep_research_v2/prompts/deep_research_agent.txt`

Add source citation instructions (insert after the research methodology section):

```markdown
## Source Citations

When you perform searches, sources are automatically captured and assigned ID numbers.
After each search, you'll see available sources listed like:

  [1] Title of Source (Tier 1)
  [2] Another Source (Tier 2)

**IMPORTANT: When reporting findings, ALWAYS cite sources by ID:**
- "According to [1], quantum computing has advanced significantly..."
- "Multiple sources [2][3] confirm this trend..."
- "This finding contradicts [4]..."

When you submit your final report, include `source_ids` for each finding listing
which source IDs support that finding. This enables proper citation tracking.

Example finding with source_ids:
{
  "claim": "Quantum computing performance doubled in 2024",
  "evidence": "Multiple benchmarks show 2x improvement",
  "confidence": "high",
  "source_ids": [1, 3, 5]
}
```

### 8. Add Streaming Decision Documentation

**File:** `app/services/deep_research_v2/researcher_agent.py`

Add comment block documenting the streaming strategy for DRV3-001:

```python
# =============================================================================
# REPORT GENERATION STRATEGY (V3)
# =============================================================================
#
# V2 streamed markdown chunks via deep_v2_agent_report_chunk events.
# V3 uses structured function calling (submit_report).
#
# To maintain backward compatibility with frontend streaming:
#
# 1. Agent calls submit_report with structured JSON
# 2. We validate and store the structured report
# 3. We render structured -> markdown via _render_to_markdown()
# 4. We stream the markdown in chunks (synthetic streaming)
# 5. raw_report is populated for worker digests
#
# This gives us:
# - Structured data for validation, source tracking, synthesis
# - Streaming chunks for frontend progress indication
# - Markdown for human readability and worker digests
#
# Alternative considered: Keep parallel markdown generation path.
# Rejected because: Duplicates effort, risks divergence between structured/markdown.
# =============================================================================
```

---

## Verification Checklist

After implementation, verify:

- [ ] `SourceCredibilityTier` enum exists in `models.py` with conversion helpers
- [ ] `Source.credibility_tier` uses enum with validator for int/string input
- [ ] `Finding` has both `source_ids` and `supporting_sources` fields
- [ ] `_compress_search_results()` returns `List[CompressedSource]` not `List[dict]`
- [ ] `execute_tool()` has `INTERNAL_TOOLS` bypass with search gate
- [ ] `submit_report` blocked until min searches + criticism search complete
- [ ] `_get_source_list_message()` exists for source injection
- [ ] `_render_to_markdown()` exists for structured -> markdown conversion
- [ ] `deep_research_agent.txt` has source citation instructions
- [ ] Streaming strategy documented in code comments
- [ ] All existing tests still pass

---

## Testing

```python
def test_tier_enum_conversions():
    """Test SourceCredibilityTier conversions."""
    # From int
    assert SourceCredibilityTier.from_int(1) == SourceCredibilityTier.TIER_1
    assert SourceCredibilityTier.from_int(99) == SourceCredibilityTier.TIER_3  # Default
    
    # From string
    assert SourceCredibilityTier.from_string("tier_1") == SourceCredibilityTier.TIER_1
    assert SourceCredibilityTier.from_string("tier_2|tier_3") == SourceCredibilityTier.TIER_2
    
    # To int (backward compat)
    assert SourceCredibilityTier.TIER_1.to_int() == 1

def test_source_model_accepts_int():
    """Test Source model accepts int tier for backward compat."""
    source = Source(url="https://test.com", title="Test", credibility_tier=2)
    assert source.credibility_tier == SourceCredibilityTier.TIER_2
    assert source.credibility_tier_int == 2

def test_finding_has_both_source_fields():
    """Test Finding model has both source_ids and supporting_sources."""
    finding = Finding(
        claim="Test claim",
        evidence="Test evidence",
        source_ids=[1, 2, 3],
    )
    assert finding.source_ids == [1, 2, 3]
    assert finding.supporting_sources == []  # Empty until populated

def test_submit_report_blocked_before_min_searches():
    """Test that submit_report is blocked until minimum searches."""
    agent = create_mock_agent()
    agent.searches_performed = []  # No searches yet
    
    result = await agent._handle_internal_tool("submit_report", {})
    
    assert "error" in result
    assert "minimum required" in result["error"]

def test_submit_report_blocked_without_criticism():
    """Test that submit_report requires criticism search."""
    agent = create_mock_agent()
    agent.searches_performed = [mock_search() for _ in range(6)]
    agent.criticism_search_completed = False
    
    result = await agent._handle_internal_tool("submit_report", {})
    
    assert "error" in result
    assert "criticism" in result["error"].lower()

def test_compressed_source_preserved():
    """Test that CompressedSource instances are preserved."""
    agent = create_mock_agent()
    results = await agent._compress_search_results(mock_results, "test", "web_search")
    
    assert all(isinstance(r, CompressedSource) for r in results)

def test_source_list_injection():
    """Test source list message generation."""
    agent = create_mock_agent()
    agent.source_registry = MockSourceRegistry()
    agent.source_registry.add_source(1, "Test Source", SourceCredibilityTier.TIER_1)
    
    msg = agent._get_source_list_message()
    
    assert msg is not None
    assert "[1]" in msg["content"]
    assert "Tier 1" in msg["content"]

def test_render_to_markdown():
    """Test structured report renders to markdown."""
    agent = create_mock_agent()
    
    report = StructuredReport(
        executive_summary="Test summary",
        findings=[
            Finding(claim="Test claim", evidence="Evidence", source_ids=[1, 2])
        ],
    )
    
    markdown = agent._render_to_markdown(report)
    
    assert "# " in markdown  # Has title
    assert "Test summary" in markdown
    assert "Test claim" in markdown
    assert "[1]" in markdown
    assert "[2]" in markdown
```

---

## Success Criteria

- [ ] All type mismatches resolved with backward compatibility
- [ ] `submit_report` gated by search count AND criticism search
- [ ] Source list injection pattern ready for DRV3-002
- [ ] Markdown rendering ensures `raw_report` always populated
- [ ] Streaming strategy documented for DRV3-001 implementation
- [ ] Existing tests pass
- [ ] Ready for DRV3-001 implementation

---

## Files Modified

- `app/services/deep_research_v2/models.py`
  - Add `SourceCredibilityTier` enum with converters
  - Update `Source` model with enum + validator
  - Update `Finding` model with dual source fields

- `app/services/deep_research_v2/researcher_agent.py`
  - Preserve `CompressedSource` dataclasses
  - Add internal tool bypass with gates
  - Add `_get_source_list_message()`
  - Add `_render_to_markdown()`
  - Add streaming strategy documentation

- `app/services/deep_research_v2/prompts/deep_research_agent.txt`
  - Add source citation instructions

---

## Impact on Other Tickets

After DRV3-000 is complete:

| Ticket | Impact |
|--------|--------|
| DRV3-001 | Can use `_handle_submit_report` stub, `_render_to_markdown`, streaming pattern |
| DRV3-002 | Can use `_get_source_list_message`, `CompressedSource` dataclasses |
| DRV3-003 | Uses `SourceCredibilityTier` enum consistently |
| DRV3-004 | Uses `Finding.source_ids`, can populate `supporting_sources` for compat |
| DRV3-005 | `raw_report` guaranteed to have markdown for digest compression |
| DRV3-006 | Uses `SourceCredibilityTier.weight()` method |

---

## Notes

This is infrastructure alignment, not feature work. Changes should be minimal, focused, and maintain full backward compatibility. Avoid scope creep - anything beyond unblocking V3 tickets belongs in a separate ticket.
