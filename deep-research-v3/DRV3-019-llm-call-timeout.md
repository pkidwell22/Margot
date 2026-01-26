# DRV3-019: LLM Call Timeout Guard

## Problem

LLM API calls can hang indefinitely, causing agents to waste their entire 480s time budget waiting for a response that never comes.

**Evidence from logs:**
```
[AGENT-1] Iteration 8: Calling LLM (7 searches)...
[AGENT-3] Iteration 8: Calling LLM (9 searches)...
# ... silence for ~7 minutes ...
WARNING:app.services.deep_research_v2.main_orchestrator:[MAIN_ORCH] Agent agent_3 timed out after 480s
WARNING:app.services.deep_research_v2.main_orchestrator:[MAIN_ORCH] Agent agent_1 timed out after 480s
```

Agents 1 and 3 completed 7-9 searches successfully but then hung on an LLM call. The 30s tool timeout from DRV3-016 doesn't help here because the **LLM API call itself** is hanging, not tool execution.

## Root Cause

The LLM call in the ReAct loop has no timeout wrapper:

```python
# researcher_agent.py ~line 1401
response = await self.llm_service.get_completion(
    messages=messages,
    model=self.config.model,
    temperature=self.config.temperature,
    tools=tools,
    tool_choice=current_tool_choice,
    max_tokens=8192,
)
```

When OpenRouter/Grok experiences:
- API overload
- Rate limiting
- Token limit issues (large context)
- Network problems

...the call blocks indefinitely until the orchestrator's 480s per-agent timeout kills the entire agent, losing all collected research.

## Solution

1. Wrap LLM calls in `asyncio.wait_for()` with configurable timeout (default 60s)
2. On timeout, implement graceful degradation:
   - First timeout: Retry once (API might recover)
   - Second timeout: Force report generation with collected data
3. Add timeout to all LLM call sites in researcher_agent.py

## Implementation

### File: `config.py`

Add to `ResearcherConfig` dataclass (~line 12):

```python
@dataclass
class ResearcherConfig:
    """Configuration for an independent research agent"""
    model: str
    name: str
    description: str
    min_searches: int = 5
    max_searches: int = 12
    require_criticism_search: bool = True
    require_source_credibility: bool = True
    min_report_words: int = 500
    max_report_words: int = 1500
    timeout_seconds: int = 120
    tool_execution_timeout_seconds: int = 30
    llm_call_timeout_seconds: int = 60  # NEW: Max time per LLM API call
    temperature: float = 0.3
```

### File: `researcher_agent.py`

#### Change 1: Main ReAct loop (~line 1398)

```python
# Before
response = await self.llm_service.get_completion(
    messages=messages,
    model=self.config.model,
    temperature=self.config.temperature,
    tools=tools,
    tool_choice=current_tool_choice,
    max_tokens=8192,
)

# After
llm_timeout = self.config.llm_call_timeout_seconds
llm_retries = 0
max_llm_retries = 1

while True:
    try:
        response = await asyncio.wait_for(
            self.llm_service.get_completion(
                messages=messages,
                model=self.config.model,
                temperature=self.config.temperature,
                tools=tools,
                tool_choice=current_tool_choice,
                max_tokens=8192,
            ),
            timeout=llm_timeout
        )
        break  # Success, exit retry loop
        
    except asyncio.TimeoutError:
        llm_retries += 1
        print(f"[AGENT-{self.agent_id}] LLM call timed out after {llm_timeout}s (attempt {llm_retries})", flush=True)
        logger.warning(f"[AGENT-{self.agent_id}] LLM timeout after {llm_timeout}s")
        
        if llm_retries > max_llm_retries:
            # Force exit and generate report with what we have
            print(f"[AGENT-{self.agent_id}] LLM timeout after {max_llm_retries + 1} attempts, forcing report generation", flush=True)
            logger.warning(f"[AGENT-{self.agent_id}] Max LLM retries exceeded, forcing report")
            self._report_context = "timeout"
            response = None
            break
        
        # Retry with potentially smaller context
        print(f"[AGENT-{self.agent_id}] Retrying LLM call...", flush=True)
        continue

# Handle forced exit from LLM timeout
if response is None:
    break  # Exit ReAct loop, proceed to report generation
```

#### Change 2: Fallback report generation (~line 1590)

The fallback `_generate_report_forced()` also calls LLM - wrap it too:

```python
# In _generate_report_forced method
try:
    response = await asyncio.wait_for(
        self.llm_service.get_completion(
            messages=report_messages,
            model=self.config.model,
            temperature=self.config.temperature,
            tools=[submit_report_tool],
            tool_choice={"type": "function", "function": {"name": "submit_report"}},
            max_tokens=8192,
        ),
        timeout=self.config.llm_call_timeout_seconds
    )
except asyncio.TimeoutError:
    logger.error(f"[AGENT-{self.agent_id}] Forced report generation also timed out")
    # Return minimal report with collected data
    return self._generate_emergency_report()
```

#### Change 3: Add emergency report method

Follow the existing `_create_partial_report` pattern from `main_orchestrator.py`. Use actual data structures:

```python
def _generate_emergency_report(self) -> ResearchReport:
    """
    Generate minimal report when all LLM calls fail.
    Uses only the data we've collected without LLM synthesis.
    Follows _create_partial_report pattern from main_orchestrator.
    """
    logger.warning(f"[AGENT-{self.agent_id}] Generating emergency report from collected data")
    print(f"[AGENT-{self.agent_id}] Emergency report: {len(self.searches_performed)} searches collected", flush=True)
    
    # Get sources from registry (matches existing partial report pattern)
    sources = []
    if self.source_registry:
        sources = self._get_sources_from_registry()
    
    # Build minimal findings from structured_report if available
    findings = []
    if hasattr(self, 'structured_report') and self.structured_report:
        findings = self.structured_report.findings or []
    
    # Calculate execution time
    exec_time = 0.0
    if hasattr(self, '_start_time') and self._start_time:
        exec_time = time.time() - self._start_time
    
    return ResearchReport(
        agent_id=self.agent_id,
        agent_model=self.config.model,
        angle_title=self.angle.title,
        title=f"[Incomplete] {self.angle.title}",
        executive_summary=(
            f"Research incomplete due to LLM timeout. "
            f"{len(self.searches_performed)} searches performed, "
            f"{len(sources)} sources collected. Data not fully synthesized."
        ),
        key_questions=self.angle.key_questions or [],
        findings=findings,
        contradictions=["Analysis incomplete - LLM timeout"],
        information_gaps=["Full synthesis not completed due to timeout"],
        novel_insights=[],
        sources=sources,
        cross_references=[],
        word_count=len(self.angle.title.split()) + 50,  # Approximate
        searches_performed=len(self.searches_performed),
        criticism_search_completed=getattr(self, 'criticism_search_done', False),
        execution_time_seconds=exec_time,
        raw_report=f"[Emergency report - LLM calls timed out after {len(self.searches_performed)} searches]",
    )
```

#### Change 4: Cross-reference loop (~line 2448)

Same pattern for the Round 2 cross-reference LLM call:

```python
try:
    response = await asyncio.wait_for(
        self.llm_service.get_completion(...),
        timeout=self.config.llm_call_timeout_seconds
    )
except asyncio.TimeoutError:
    logger.warning(f"[AGENT-{self.agent_id}] Cross-reference LLM call timed out")
    return []  # Return empty connections, don't block Round 2
```

## LLM Call Sites to Update

1. **Main ReAct loop** (`research()`) - Primary research loop ✓
2. **Forced report generation** (`_generate_report()`) - Fallback when submit_report not called ✓
3. **Repair loop** (`_repair_report()`) - Validation repair passes
4. **Cross-reference loop** (`cross_reference_with_prompt()`) - Round 2 cross-pollination ✓
5. **Query reformulation** (`_reformulate_query()`) - Search refinement (lower priority)

## Expected Behavior After Fix

**Normal operation:**
```
[AGENT-1] Iteration 8: Calling LLM (7 searches)...
[AGENT-1] LLM responded: 1 tool calls
```

**Single timeout with recovery:**
```
[AGENT-1] Iteration 8: Calling LLM (7 searches)...
[AGENT-1] LLM call timed out after 60s (attempt 1)
[AGENT-1] Retrying LLM call...
[AGENT-1] LLM responded: 1 tool calls
```

**Double timeout - forced report:**
```
[AGENT-1] Iteration 8: Calling LLM (7 searches)...
[AGENT-1] LLM call timed out after 60s (attempt 1)
[AGENT-1] Retrying LLM call...
[AGENT-1] LLM call timed out after 60s (attempt 2)
[AGENT-1] LLM timeout after 2 attempts, forcing report generation
[AGENT-1] Generating report...
[AGENT-1] Report done: 450 words
```

**Complete failure - emergency report:**
```
[AGENT-1] Generating report...
[AGENT-1] Forced report generation also timed out
[AGENT-1] Generating emergency report from collected data
[AGENT-1] Report done: 100 words (emergency)
```

## Test Cases

1. **Normal LLM response** - No timeout, works as before
2. **Single transient timeout** - Retries once, succeeds
3. **Persistent timeout** - Fails after 2 attempts, forces report generation
4. **Fallback also fails** - Emergency report with raw search data
5. **Cross-reference timeout** - Returns empty connections, doesn't block synthesis

## Acceptance Criteria

- [ ] Config value `llm_call_timeout_seconds` added to `ResearcherConfig` (default: 60)
- [ ] Main ReAct loop LLM call wrapped with timeout + retry
- [ ] Forced report generation (`_generate_report()`) LLM call wrapped with timeout
- [ ] Repair loop (`_repair_report()`) LLM call wrapped with timeout  
- [ ] Cross-reference LLM call wrapped with timeout
- [ ] Single retry on first timeout, then degrade gracefully
- [ ] Emergency report fallback uses `_get_sources_from_registry()` pattern
- [ ] Timeout logged clearly with attempt count
- [ ] No regression in normal operation (LLM responds within timeout)

## Effort

~45-60 minutes (multiple call sites + emergency report logic)

## Priority

**High** - This is causing agents to waste their entire time budget on hung API calls, producing 0-word reports when they had 7+ successful searches.

## Files to Modify

- `config.py` - Add `llm_call_timeout_seconds` to ResearcherConfig
- `researcher_agent.py` - Wrap all LLM calls with timeout + retry + fallback logic

## Rollback

Set `llm_call_timeout_seconds: 999` to effectively disable (not recommended).

## Notes

This complements DRV3-016 (tool timeout) and DRV3-017 (tiered validation). Together they form a complete timeout defense:

| Layer | Timeout | Handles |
|-------|---------|---------|
| DRV3-016 | 30s | Individual tool calls (web_fetch, etc.) |
| **DRV3-019** | **60s** | **LLM API calls** |
| DRV3-018 | 90s | Round 2 cross-pollination per agent |
| Orchestrator | 480s | Total per-agent time budget |

The 60s LLM timeout ensures an agent can make ~6-7 LLM calls before hitting the 480s total budget, even if some timeout and retry.

## Review Notes (Codex)

**2025-01-25:** Initial ticket reviewed by Codex. Key feedback:

1. **Core solution validated** - Timeout + retry + degrade strategy is correct
2. **Emergency report fixed** - Original implementation assumed non-existent fields (`search.result_summary`, `self.sources.values()`, `self._criticism_search_done`). Updated to use:
   - `_get_sources_from_registry()` for sources
   - `self.structured_report.findings` if available
   - `getattr()` for safe attribute access
3. **Additional call site identified** - `_reformulate_query()` also uses LLM (lower priority)
4. **Pattern alignment** - Emergency report now follows `_create_partial_report` pattern from `main_orchestrator.py`

**Scope confirmation:** This ticket is scoped to researcher agent LLM calls only. Synthesis service and other orchestrator-level LLM calls are out of scope.
