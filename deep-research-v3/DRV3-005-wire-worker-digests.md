# DRV3-005: Wire Up Worker Digests for Round 2

## Priority: P0
## Estimated Time: 1-2 hours
## Dependencies: None (scaffolding already exists)

---

## Problem Statement

The worker service has `compress_agent_reports_batch()` that creates `AgentDigest` objects for cross-pollination, but **it's not being used**.

Current Round 2 flow:
```python
# main_orchestrator.py
extractor = get_summary_extractor(emit_event=research_emit_event)
summaries = await extractor.extract_all_summaries(round1_reports)  # Uses SummaryExtractor
```

The `SummaryExtractor` is a separate LLM call that extracts summaries. Meanwhile, `WorkerService.compress_agent_reports_batch()` exists and does the same thing but:
- Uses cheaper model (GPT-4o-mini)
- Already produces structured `AgentDigest` objects
- Has better extraction prompts with specific fields

Additionally, `cross_pollination.py` has `prepare_worker_digests()` that's **never called**.

---

## Solution

Wire up the existing worker digest pipeline:
1. Use `WorkerService.compress_agent_reports_batch()` instead of `SummaryExtractor`
2. Pass `AgentDigest` objects to Round 2 cross-pollination prompts
3. Remove or deprecate `SummaryExtractor` (redundant)

---

## Implementation Steps

### 1. Update main_orchestrator to use worker digests

**File:** `main_orchestrator.py`

```python
async def _execute_research(self, state: DeepResearchState):
    # ... Round 1 code ...
    
    # =========================================================
    # SUMMARY EXTRACTION -> WORKER DIGESTS
    # =========================================================
    state.current_phase = ResearchPhase.SUMMARY_EXTRACTION
    
    # OLD (remove):
    # extractor = get_summary_extractor(emit_event=research_emit_event)
    # summaries = await extractor.extract_all_summaries(round1_reports)
    
    # NEW: Use worker service for digest compression
    if WORKER_CONFIG.enabled:
        worker = get_worker_service()
        
        report_data = [
            {
                "agent_id": r.agent_id,
                "angle": r.angle_title,
                "report": r.raw_report,
            }
            for r in round1_reports
        ]
        
        digests = await worker.compress_agent_reports_batch(report_data)
        
        # Convert AgentDigest to AgentSummary for compatibility
        summaries = {
            d.agent_id: AgentSummary(
                agent_id=d.agent_id,
                angle_title=d.angle,
                key_findings=d.key_findings,
                sources_cited=d.sources_cited,
                confidence_level=d.confidence_level,
                gaps_identified=d.gaps_identified,
            )
            for d in digests
        }
        
        logger.info(f"[MAIN_ORCH] Created {len(digests)} worker digests for Round 2")
    else:
        # Fallback to SummaryExtractor if worker disabled
        extractor = get_summary_extractor(emit_event=research_emit_event)
        summaries = await extractor.extract_all_summaries(round1_reports)
    
    await self._emit_event({
        "type": EventTypes.SUMMARIES_EXTRACTED,
        "research_id": state.research_id,
        "summary_count": len(summaries),
        "method": "worker_digests" if WORKER_CONFIG.enabled else "summary_extractor",
    })
```

### 2. Update AgentSummary model to include worker digest fields

**File:** `models.py`

```python
class AgentSummary(BaseModel):
    """Summary of an agent's research for cross-pollination."""
    agent_id: int
    angle_title: str
    key_findings: List[str] = Field(default_factory=list)
    
    # Fields from worker digest
    sources_cited: List[str] = Field(default_factory=list)
    confidence_level: str = "medium"  # high, medium, low
    gaps_identified: List[str] = Field(default_factory=list)
    contradictions: List[str] = Field(default_factory=list)  # NEW from digest
    
    # Legacy fields (for backward compatibility)
    executive_summary: Optional[str] = None
```

### 3. Update cross-pollination prompt to use richer digest data

**File:** `cross_pollination.py`

```python
class CrossReferencePromptGenerator:
    
    def _format_summaries(
        self,
        summaries: Dict[int, AgentSummary],
        exclude: int
    ) -> str:
        """Format other agents' summaries for prompt."""
        lines = []
        for agent_id, summary in summaries.items():
            if agent_id == exclude:
                continue

            lines.append(f"### Agent {agent_id}: {summary.angle_title}")
            lines.append(f"**Confidence:** {summary.confidence_level}")
            lines.append("")

            if summary.key_findings:
                lines.append("**Key Findings:**")
                for finding in summary.key_findings[:5]:  # Include more findings
                    lines.append(f"- {finding}")
                lines.append("")
            
            # NEW: Include gaps identified (useful for cross-pollination)
            if summary.gaps_identified:
                lines.append("**Gaps Identified:**")
                for gap in summary.gaps_identified[:3]:
                    lines.append(f"- {gap}")
                lines.append("")
            
            # NEW: Include contradictions found
            if summary.contradictions:
                lines.append("**Contradictions Found:**")
                for contradiction in summary.contradictions[:2]:
                    lines.append(f"- {contradiction}")
                lines.append("")

        return "\n".join(lines)
```

### 4. Remove or deprecate SummaryExtractor

**File:** `summary_extractor.py`

```python
"""
DEPRECATED: Use WorkerService.compress_agent_reports_batch() instead.

This module is kept for backward compatibility but should not be used
in new code. Worker digests provide better structured output at lower cost.
"""

import warnings

def get_summary_extractor(*args, **kwargs):
    warnings.warn(
        "SummaryExtractor is deprecated. Use WorkerService.compress_agent_reports_batch() instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    return SummaryExtractor(*args, **kwargs)
```

---

## Cost/Performance Impact

| Metric | Before (SummaryExtractor) | After (Worker Digests) |
|--------|---------------------------|------------------------|
| Model | Grok 4.1 Fast | GPT-4o-mini |
| Cost per report | ~$0.002 | ~$0.0005 |
| Total for 4 reports | ~$0.008 | ~$0.002 |
| Output structure | Freeform text | Structured JSON |
| Fields extracted | 3 (findings, summary, title) | 6 (+ sources, confidence, gaps, contradictions) |

**Savings: 75% cost reduction + richer data**

---

## Testing Strategy

```python
def test_worker_digests_used_in_round2():
    """Verify worker digests are used instead of SummaryExtractor."""
    # Run deep research
    # Check logs for "Created X worker digests for Round 2"
    # Verify AgentSummary objects have worker digest fields

def test_digest_fields_in_cross_pollination_prompt():
    """Verify cross-pollination prompts include digest fields."""
    generator = CrossReferencePromptGenerator()
    
    summary = AgentSummary(
        agent_id=1,
        angle_title="Test Angle",
        key_findings=["Finding 1"],
        confidence_level="high",
        gaps_identified=["Gap 1"],
        contradictions=["Contradiction 1"],
    )
    
    prompt = generator.generate_prompt(
        agent_id=2,
        own_report=create_mock_report(),
        other_summaries={1: summary},
    )
    
    assert "Confidence: high" in prompt
    assert "Gap 1" in prompt
    assert "Contradiction 1" in prompt

def test_fallback_to_summary_extractor():
    """When worker disabled, should fall back to SummaryExtractor."""
    # Disable worker
    # Run research
    # Verify SummaryExtractor used (with deprecation warning)
```

---

## Success Criteria

- [ ] Worker digests used for Round 2 summaries
- [ ] Cross-pollination prompts include confidence, gaps, contradictions
- [ ] 75% cost reduction in summary extraction
- [ ] SummaryExtractor deprecated with warning
- [ ] Backward compatibility maintained

---

## Files Modified

- `app/services/deep_research_v2/main_orchestrator.py`
- `app/services/deep_research_v2/cross_pollination.py`
- `app/services/deep_research_v2/models.py`
- `app/services/deep_research_v2/summary_extractor.py` (deprecate)
