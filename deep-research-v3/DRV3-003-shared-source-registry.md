# DRV3-003: Shared Source Registry with Normalized Citations

## Priority: P1
## Estimated Time: 2-3 hours
## Dependencies: DRV3-002 (Source Capture at Execution)

---

## Problem Statement

Currently, each agent tracks its own sources independently:
- Agent 1 finds arxiv.org/paper123 and calls it "Paper A"
- Agent 2 finds the same paper and calls it "Research Paper on X"
- Agent 3 references it differently again

In synthesis, we have no way to know these are the same source. Citations are inconsistent and consensus detection is harder.

---

## Solution

Build on DRV3-002's SourceRegistry to:
1. Deduplicate sources across all 4 agents
2. Assign canonical citation identifiers `[1]`, `[2]`, etc.
3. Generate consistent citation format for synthesis
4. Track which agents cited which sources (multi-agent validation signal)

---

## Implementation Steps

### 1. Enhance SourceRegistry with citation formatting

**File:** `source_registry.py`

```python
class SourceRegistry:
    # ... existing from DRV3-002
    
    def get_citation_map(self) -> Dict[int, str]:
        """
        Generate citation map: source_id -> formatted citation.
        
        Example: {1: "[1]", 2: "[2]", ...}
        """
        return {sid: f"[{sid}]" for sid in self._sources.keys()}
    
    def format_citations_for_synthesis(self) -> str:
        """
        Format all sources as a references section for synthesis.
        
        Returns:
            Markdown-formatted references list with credibility tiers.
        """
        if not self._sources:
            return "## References\n\nNo sources cited."
        
        lines = ["## References\n"]
        
        # Group by credibility tier
        by_tier: Dict[CredibilityTier, List[RegisteredSource]] = {}
        for source in self._sources.values():
            tier = source.credibility_tier
            if tier not in by_tier:
                by_tier[tier] = []
            by_tier[tier].append(source)
        
        # Output in tier order (most credible first)
        for tier in [CredibilityTier.TIER_1, CredibilityTier.TIER_2, 
                     CredibilityTier.TIER_3, CredibilityTier.TIER_4]:
            if tier not in by_tier:
                continue
            
            tier_name = {
                CredibilityTier.TIER_1: "Primary Sources",
                CredibilityTier.TIER_2: "Expert Sources",
                CredibilityTier.TIER_3: "Community Sources",
                CredibilityTier.TIER_4: "Other Sources",
            }[tier]
            
            lines.append(f"\n### {tier_name}\n")
            
            for source in sorted(by_tier[tier], key=lambda s: s.source_id):
                cited_by = f"(cited by {len(source.cited_by_agents)} agents)" if source.cited_by_agents else ""
                lines.append(f"[{source.source_id}] {source.title} {cited_by}")
                lines.append(f"    {source.url}")
                if source.key_claims:
                    lines.append(f"    Key claims: {'; '.join(source.key_claims[:2])}")
                lines.append("")
        
        return "\n".join(lines)
    
    def get_multi_agent_sources(self) -> List[RegisteredSource]:
        """
        Get sources cited by multiple agents (higher confidence signal).
        """
        return [s for s in self._sources.values() if len(s.cited_by_agents) > 1]
    
    def get_source_credibility_weight(self, source_id: int) -> float:
        """
        Get credibility weight for source (for weighted synthesis).
        
        Tier 1: 1.0
        Tier 2: 0.8
        Tier 3: 0.5
        Tier 4: 0.2
        
        Multi-agent citation bonus: +0.1 per additional agent
        """
        source = self._sources.get(source_id)
        if not source:
            return 0.0
        
        tier_weights = {
            CredibilityTier.TIER_1: 1.0,
            CredibilityTier.TIER_2: 0.8,
            CredibilityTier.TIER_3: 0.5,
            CredibilityTier.TIER_4: 0.2,
        }
        
        base_weight = tier_weights.get(source.credibility_tier, 0.5)
        
        # Multi-agent bonus
        multi_agent_bonus = max(0, (len(source.cited_by_agents) - 1) * 0.1)
        
        return min(1.0, base_weight + multi_agent_bonus)
```

### 2. Add citation tracking to agent findings

**File:** `researcher_agent.py`

When agent submits report with source_ids, mark them as cited:

```python
async def execute_tool(self, tool_name: str, arguments: dict) -> Any:
    if tool_name == "submit_report":
        report = StructuredReport(**arguments)
        
        # Track citations
        if self.source_registry:
            for finding in report.findings:
                for source_id in finding.source_ids:
                    self.source_registry.mark_cited(source_id, self.agent_id)
        
        self._structured_report = report
        self._report_submitted = True
        return {"status": "Report submitted"}
```

### 3. Include available sources in agent context

**File:** `researcher_agent.py`

After each search, update the agent's context with available sources:

```python
def _build_research_prompt(self) -> str:
    """Build the initial user prompt for research."""
    base_prompt = f"""Begin your research on: **{self.angle.title}**
    
{self.angle.description}

Remember:
1. Follow the 5-phase methodology
2. Perform 5-12 searches total
3. At least ONE search MUST look for criticism/counterarguments
4. When submitting your report, reference sources by their [ID] numbers
5. Produce a 500-1500 word report at the end
"""
    
    # Add available sources if registry exists
    if self.source_registry and self.source_registry.get_all_sources():
        base_prompt += f"\n\n{self.source_registry.get_sources_for_agent_prompt()}"
    
    return base_prompt
```

### 4. Update synthesis to use citation map

**File:** `synthesis_service.py`

```python
async def generate_synthesis(
    self,
    original_query: str,
    angles: List[AngleAssignment],
    reports: List[ResearchReport],
    clarifications: Dict[str, str],
    source_registry: Optional[SourceRegistry] = None,  # NEW
) -> SynthesisResult:
    # ... existing synthesis logic
    
    # Add formatted references if registry available
    if source_registry:
        references = source_registry.format_citations_for_synthesis()
        
        # Add multi-agent sources as high-confidence findings
        multi_agent = source_registry.get_multi_agent_sources()
        if multi_agent:
            consensus_note = f"\n\n**Sources cited by multiple researchers:** " + \
                ", ".join(f"[{s.source_id}]" for s in multi_agent)
```

---

## Testing Strategy

```python
def test_citation_consistency():
    """Same source should have same citation across agents."""
    registry = SourceRegistry("test")
    
    # Agent 1 finds source
    id1 = registry.register_source("https://arxiv.org/paper123", "Paper Title", "web_search", "q1")
    registry.mark_cited(id1, agent_id=1)
    
    # Agent 2 finds same source (different title)
    id2 = registry.register_source("https://arxiv.org/paper123", "Different Title", "web_search", "q2")
    registry.mark_cited(id2, agent_id=2)
    
    # Should be same ID
    assert id1 == id2
    
    # Should track both agents
    source = registry.get_source(id1)
    assert 1 in source.cited_by_agents
    assert 2 in source.cited_by_agents

def test_multi_agent_sources():
    """Sources cited by multiple agents should be flagged."""
    registry = SourceRegistry("test")
    
    id1 = registry.register_source("https://example.com", "Test", "web_search", "q")
    registry.mark_cited(id1, agent_id=1)
    registry.mark_cited(id1, agent_id=2)
    registry.mark_cited(id1, agent_id=3)
    
    multi = registry.get_multi_agent_sources()
    assert len(multi) == 1
    assert multi[0].source_id == id1

def test_credibility_weighting():
    """Higher tier sources should have higher weights."""
    registry = SourceRegistry("test")
    
    # Tier 1 source
    id1 = registry.register_source("https://arxiv.org/test", "Paper", "web_search", "q")
    
    # Tier 3 source  
    id2 = registry.register_source("https://reddit.com/test", "Post", "web_search", "q")
    
    assert registry.get_source_credibility_weight(id1) > registry.get_source_credibility_weight(id2)
```

---

## Success Criteria

- [ ] All sources have canonical `[N]` citations
- [ ] Duplicate URLs across agents are merged
- [ ] Multi-agent citations tracked and surfaced
- [ ] Synthesis includes tier-grouped references
- [ ] Credibility weights available for DRV3-006

---

## Files Modified

- `app/services/deep_research_v2/source_registry.py` (enhanced)
- `app/services/deep_research_v2/researcher_agent.py`
- `app/services/deep_research_v2/synthesis_service.py`
- `app/services/deep_research_v2/main_orchestrator.py`

---

## Backward Compatibility Note

The `Finding` model has both `source_ids` (V3) and `supporting_sources` (V2). To ensure synthesis and other downstream systems continue working during the transition, explicitly call `populate_legacy_sources()` after agent completes:

```python
# In main_orchestrator.py after agent completes
for finding in report.findings:
    finding.populate_legacy_sources(source_registry)
```

This is defined in DRV3-000's `Finding` model:

```python
def populate_legacy_sources(self, source_registry: "SourceRegistry") -> None:
    """Populate supporting_sources from source_ids for backward compatibility."""
    if self.source_ids and source_registry:
        self.supporting_sources = [
            source_registry.get_source(sid).url 
            for sid in self.source_ids 
            if source_registry.get_source(sid)
        ]
```

---

## Revision History

| Date | Change | Rationale |
|------|--------|-----------|
| 2025-01-21 | Added backward compatibility note for populate_legacy_sources | Ensure synthesis/validation continue working during V2->V3 transition |
