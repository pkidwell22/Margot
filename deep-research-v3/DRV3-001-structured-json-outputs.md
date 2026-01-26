# DRV3-001: Structured JSON Outputs for Agent Reports

## Priority: P0
## Estimated Time: 3-4 hours
## Dependencies: DRV3-000 (Preflight Alignment)

---

## Problem Statement

Currently, agent reports are generated as freeform markdown and parsed via regex in `_extract_sources()` and `_extract_findings()`. This is brittle:

```python
# Current approach in researcher_agent.py
sources_match = re.search(
    r'(?:#{1,4}\s+|\*\*)?(?:Sources?|References|Citations?)...',
    raw_report,
    re.DOTALL | re.IGNORECASE
)
```

When agents format reports slightly differently, parsing fails silently and sources/findings are lost.

---

## Solution

Replace freeform report generation with structured JSON output using function calling or JSON mode.

### Approach A: Function Calling (Recommended)

Define a `submit_report` function that the agent must call to complete research:

```python
REPORT_FUNCTION = {
    "type": "function",
    "function": {
        "name": "submit_report",
        "description": "Submit your completed research report with structured findings",
        "parameters": {
            "type": "object",
            "properties": {
                "executive_summary": {
                    "type": "string",
                    "description": "2-3 sentence summary of key findings"
                },
                "findings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "claim": {"type": "string"},
                            "evidence": {"type": "string"},
                            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                            "source_ids": {"type": "array", "items": {"type": "integer"}}
                        },
                        "required": ["claim", "evidence", "confidence"]
                    }
                },
                "contradictions": {
                    "type": "array",
                    "items": {"type": "string"}
                },
                "information_gaps": {
                    "type": "array",
                    "items": {"type": "string"}
                },
                "novel_insights": {
                    "type": "array",
                    "items": {"type": "string"}
                }
            },
            "required": ["executive_summary", "findings"]
        }
    }
}
```

### Approach B: JSON Mode Response

Force final report generation to use JSON mode:

```python
response = await self.llm_service.get_completion(
    messages=messages,
    model=self.config.model,
    response_format={"type": "json_object"},
    ...
)
```

---

## Implementation Steps

### 1. Define Pydantic models for structured report

**File:** `models.py`

```python
class StructuredFinding(BaseModel):
    """A single research finding with evidence."""
    claim: str
    evidence: str
    confidence: ConfidenceLevel
    implications: Optional[str] = None
    source_ids: List[int] = Field(default_factory=list)  # References to source registry

class StructuredReport(BaseModel):
    """Complete structured research report."""
    executive_summary: str
    findings: List[StructuredFinding]
    contradictions: List[str] = Field(default_factory=list)
    information_gaps: List[str] = Field(default_factory=list)
    novel_insights: List[str] = Field(default_factory=list)
    
    # Metadata (populated by system, not LLM)
    agent_id: Optional[int] = None
    angle_title: Optional[str] = None
    word_count: Optional[int] = None
    raw_report: Optional[str] = None  # Markdown rendering for streaming/digests
```

### 2. Add submit_report function to agent tools

**File:** `researcher_agent.py`

```python
def get_available_tools(self) -> List[dict]:
    """Return available tools including report submission."""
    tools = self.tool_filter.filter_tools(all_tools)
    
    # Add report submission function
    tools.append({
        "type": "function",
        "function": {
            "name": "submit_report",
            "description": "Submit your completed research report. Call this ONCE when research is complete.",
            "parameters": StructuredReport.model_json_schema()
        }
    })
    
    return tools
```

### 3. Implement _render_to_markdown (CRITICAL)

**File:** `researcher_agent.py`

This method is **critical** for maintaining backward compatibility. Without it:
- Worker digests will fail (they depend on `raw_report`)
- Frontend streaming will break (no `deep_v2_agent_report_chunk` events)

```python
def _render_to_markdown(self, report: StructuredReport) -> str:
    """
    Render structured report to markdown.
    
    CRITICAL: This ensures:
    1. raw_report is always populated for worker digests
    2. Frontend can receive streaming chunks
    3. Human-readable output preserved
    
    Args:
        report: The structured report from submit_report function call
        
    Returns:
        Markdown-formatted report string
    """
    lines = []
    
    # Title from executive summary (first sentence or truncated)
    title = report.executive_summary.split('.')[0][:100] if report.executive_summary else "Research Report"
    lines.append(f"# {title}")
    lines.append("")
    
    # Executive Summary
    lines.append("## Executive Summary")
    lines.append("")
    lines.append(report.executive_summary)
    lines.append("")
    
    # Key Findings
    lines.append("## Key Findings")
    lines.append("")
    
    for i, finding in enumerate(report.findings, 1):
        # Get confidence as string
        if hasattr(finding.confidence, 'value'):
            confidence = finding.confidence.value.title()
        else:
            confidence = str(finding.confidence).title()
        
        # Format source citations
        if finding.source_ids:
            sources = ", ".join(f"[{sid}]" for sid in finding.source_ids)
        else:
            sources = "No sources cited"
        
        lines.append(f"### Finding {i}")
        lines.append("")
        lines.append(f"**Claim:** {finding.claim}")
        lines.append("")
        lines.append(f"**Evidence:** {finding.evidence}")
        lines.append("")
        lines.append(f"**Confidence:** {confidence}")
        lines.append("")
        lines.append(f"**Sources:** {sources}")
        lines.append("")
        
        if finding.implications:
            lines.append(f"**Implications:** {finding.implications}")
            lines.append("")
    
    # Contradictions
    if report.contradictions:
        lines.append("## Contradictions")
        lines.append("")
        for contradiction in report.contradictions:
            lines.append(f"- {contradiction}")
        lines.append("")
    
    # Information Gaps
    if report.information_gaps:
        lines.append("## Information Gaps")
        lines.append("")
        for gap in report.information_gaps:
            lines.append(f"- {gap}")
        lines.append("")
    
    # Novel Insights
    if report.novel_insights:
        lines.append("## Novel Insights")
        lines.append("")
        for insight in report.novel_insights:
            lines.append(f"- {insight}")
        lines.append("")
    
    return "\n".join(lines)
```

### 4. Handle submit_report with synthetic streaming

**File:** `researcher_agent.py`

The `_handle_submit_report` method (stub created in DRV3-000) must:
1. Validate the structured report
2. Render to markdown
3. Emit synthetic streaming chunks for frontend
4. Store the report

```python
async def _handle_submit_report(self, arguments: dict) -> dict:
    """
    Handle report submission via function call.
    
    This replaces freeform markdown generation with structured data
    while maintaining backward compatibility for:
    - Frontend streaming (synthetic chunks)
    - Worker digests (raw_report field)
    - Human readability (markdown rendering)
    """
    try:
        # Validate structured report
        structured = StructuredReport(**arguments)
        
        # Populate metadata
        structured.agent_id = self.agent_id
        structured.angle_title = self.angle.title if self.angle else None
        
        # CRITICAL: Render to markdown for backward compatibility
        markdown = self._render_to_markdown(structured)
        structured.raw_report = markdown
        structured.word_count = len(markdown.split())
        
        # Synthetic streaming for frontend compatibility
        # V2 streamed deep_v2_agent_report_chunk events; we simulate this
        if self.emit_event:
            chunk_size = 500  # Characters per chunk
            total_length = len(markdown)
            
            for i in range(0, total_length, chunk_size):
                chunk = markdown[i:i + chunk_size]
                progress = min(1.0, (i + chunk_size) / total_length)
                
                await self.emit_event({
                    "type": "deep_v2_agent_report_chunk",
                    "agent_id": self.agent_id,
                    "chunk": chunk,
                    "progress": progress,
                    "is_final": progress >= 1.0,
                })
                
                # Small delay to simulate streaming (optional, can remove if not needed)
                # await asyncio.sleep(0.01)
        
        # Store for later retrieval
        self._structured_report = structured
        self._report_submitted = True
        
        logger.info(
            f"[AGENT-{self.agent_id}] Report submitted: "
            f"{len(structured.findings)} findings, "
            f"{structured.word_count} words"
        )
        
        return {
            "status": "Report submitted successfully",
            "findings_count": len(structured.findings),
            "word_count": structured.word_count,
        }
        
    except ValidationError as e:
        logger.warning(f"[AGENT-{self.agent_id}] Invalid report format: {e}")
        return {
            "error": f"Invalid report format: {e}",
            "hint": "Ensure all required fields are present and correctly formatted.",
        }
```

### 5. Update ReAct loop termination

**File:** `researcher_agent.py`

```python
# In research() method
while iteration < max_iterations:
    # ... existing loop logic
    
    # Check if report was submitted via function call
    if self._report_submitted:
        logger.info(f"[AGENT-{self.agent_id}] Report submitted via function call")
        break
```

### 6. Update _generate_report to use structured data

**File:** `researcher_agent.py`

```python
async def _generate_report(self, messages: List[dict], start_time: float) -> ResearchReport:
    """Generate final report - now uses structured data if available."""
    
    if self._structured_report:
        # Use the structured report from function call
        return self._build_report_from_structured(self._structured_report, start_time)
    
    # Fallback: Force JSON mode for report generation (if submit_report wasn't called)
    if DEEP_RESEARCH_V2_CONFIG.get("fallback_to_regex_parsing", True):
        logger.warning(f"[AGENT-{self.agent_id}] Using fallback report generation")
        report_prompt = """Output your research report as JSON with this exact structure:
        {
            "executive_summary": "...",
            "findings": [...],
            "contradictions": [...],
            "information_gaps": [...],
            "novel_insights": [...]
        }"""
        
        # ... rest of fallback generation with JSON parsing
    else:
        raise ValueError("No structured report submitted and fallback disabled")
```

### 7. Add feature flags to config

**File:** `config.py`

```python
DEEP_RESEARCH_V2_CONFIG = {
    # ... existing config
    
    # Structured output configuration
    "use_structured_outputs": True,      # Enable submit_report function calling
    "fallback_to_regex_parsing": True,   # Safety net during transition
}
```

### 8. Mark regex parsing as deprecated

**File:** `researcher_agent.py`

Keep for backward compatibility but mark deprecated:

```python
def _extract_sources(self, raw_report: str) -> List[Source]:
    """
    DEPRECATED: Use structured reports instead.
    
    This method is kept for backward compatibility during the V3 transition.
    It will be removed once all agents reliably use submit_report.
    """
    logger.warning(
        f"[AGENT-{self.agent_id}] Using deprecated regex source extraction. "
        "This indicates submit_report was not called."
    )
    # ... existing implementation
```

---

## Testing Strategy

### Unit Tests

```python
def test_structured_report_validation():
    """Test that StructuredReport validates correctly."""
    valid = StructuredReport(
        executive_summary="Test summary",
        findings=[
            StructuredFinding(
                claim="Test claim",
                evidence="Test evidence",
                confidence=ConfidenceLevel.HIGH
            )
        ]
    )
    assert valid.executive_summary == "Test summary"

def test_submit_report_tool_handling():
    """Test that submit_report is handled correctly."""
    # Mock agent and call execute_tool with submit_report
    # Verify _structured_report is populated

def test_render_to_markdown():
    """Test that structured reports render to valid markdown."""
    agent = create_mock_agent()
    
    report = StructuredReport(
        executive_summary="This is a test summary about quantum computing.",
        findings=[
            StructuredFinding(
                claim="Quantum computers are faster",
                evidence="Benchmarks show 100x improvement",
                confidence=ConfidenceLevel.HIGH,
                source_ids=[1, 2, 3],
            ),
            StructuredFinding(
                claim="Adoption is limited",
                evidence="Only 5% of enterprises use quantum",
                confidence=ConfidenceLevel.MEDIUM,
                source_ids=[4],
            ),
        ],
        contradictions=["Some studies show no improvement"],
        information_gaps=["Long-term reliability unknown"],
    )
    
    markdown = agent._render_to_markdown(report)
    
    # Verify structure
    assert "# " in markdown  # Has title
    assert "## Executive Summary" in markdown
    assert "## Key Findings" in markdown
    assert "### Finding 1" in markdown
    assert "### Finding 2" in markdown
    assert "[1]" in markdown  # Source citations
    assert "## Contradictions" in markdown
    assert "## Information Gaps" in markdown
    
    # Verify content
    assert "quantum computing" in markdown.lower()
    assert "100x improvement" in markdown

def test_synthetic_streaming_emits_chunks():
    """Test that submit_report emits streaming chunks."""
    events = []
    
    async def mock_emit(event):
        events.append(event)
    
    agent = create_mock_agent(emit_event=mock_emit)
    
    await agent._handle_submit_report({
        "executive_summary": "Test summary " * 100,  # Long enough for multiple chunks
        "findings": [
            {"claim": "Test", "evidence": "Test", "confidence": "high"}
        ],
    })
    
    # Should have emitted multiple chunks
    chunk_events = [e for e in events if e["type"] == "deep_v2_agent_report_chunk"]
    assert len(chunk_events) > 1
    
    # Last chunk should be marked final
    assert chunk_events[-1]["is_final"] == True
    assert chunk_events[-1]["progress"] == 1.0

def test_raw_report_always_populated():
    """Test that raw_report is never empty after submit_report."""
    agent = create_mock_agent()
    
    await agent._handle_submit_report({
        "executive_summary": "Test",
        "findings": [
            {"claim": "Test", "evidence": "Test", "confidence": "high"}
        ],
    })
    
    assert agent._structured_report.raw_report is not None
    assert len(agent._structured_report.raw_report) > 0
    assert "Test" in agent._structured_report.raw_report
```

### Integration Tests

```python
async def test_agent_uses_structured_output():
    """Test that agent produces structured report via function call."""
    agent = create_researcher_agent(...)
    report = await agent.research()
    
    # Verify report has all required fields
    assert report.findings
    assert all(f.confidence for f in report.findings)
    assert report.raw_report  # Must be populated for worker digests

async def test_worker_digest_works_with_structured_output():
    """Test that worker digests can compress structured report output."""
    agent = create_researcher_agent(...)
    report = await agent.research()
    
    # Simulate worker digest compression
    worker = get_worker_service()
    digest = await worker.compress_agent_report({
        "agent_id": report.agent_id,
        "angle": report.angle_title,
        "report": report.raw_report,  # This must work
    })
    
    assert digest is not None
    assert digest.key_findings
```

---

## Rollback Plan

1. Keep existing regex parsing as fallback
2. Feature flag: `DEEP_RESEARCH_V2_CONFIG["use_structured_outputs"] = True`
3. Fallback flag: `DEEP_RESEARCH_V2_CONFIG["fallback_to_regex_parsing"] = True`
4. If structured output fails, fall back to regex parsing with warning log
5. Monitor logs for "deprecated regex" warnings to track adoption

---

## Success Criteria

- [ ] Agent reports are generated via `submit_report` function call
- [ ] All reports pass Pydantic validation
- [ ] `raw_report` is ALWAYS populated (never empty)
- [ ] Streaming chunks emitted for frontend compatibility
- [ ] No regex parsing needed for findings/sources (in normal flow)
- [ ] Backward compatibility maintained via fallback
- [ ] Worker digests work with structured output
- [ ] Test coverage > 80% for new code

---

## Files Modified

- `app/services/deep_research_v2/models.py` - Add StructuredReport, StructuredFinding
- `app/services/deep_research_v2/researcher_agent.py` - Function call handling, markdown rendering, synthetic streaming
- `app/services/deep_research_v2/config.py` - Feature flags

---

## Notes

- This is foundational for DRV3-002 (source capture) and DRV3-003 (source registry)
- Consider using `instructor` library for structured output enforcement if native function calling proves unreliable
- Grok 4.1 Fast supports function calling well; verify with testing
- The `_render_to_markdown()` method is CRITICAL - without it, worker digests and frontend streaming break

---

## Revision History

| Date | Change | Rationale |
|------|--------|-----------|
| 2025-01-21 | Added full `_render_to_markdown()` implementation | Code review identified this as critical for worker digests and streaming |
| 2025-01-21 | Added synthetic streaming in `_handle_submit_report()` | Maintains frontend compatibility with `deep_v2_agent_report_chunk` events |
| 2025-01-21 | Added `raw_report` field to `StructuredReport` model | Ensures markdown is always available |
| 2025-01-21 | Added `fallback_to_regex_parsing` config flag | Safety net during transition |
| 2025-01-21 | Updated dependency to DRV3-000 | Preflight alignment must complete first |
| 2025-01-21 | Added tests for streaming and raw_report | Verify critical backward compatibility |
