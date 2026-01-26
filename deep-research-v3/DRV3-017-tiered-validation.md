# DRV3-017: Graceful Validation Bypass for Timeout/Partial Reports

## Problem

Reports generated after timeouts or via streaming fallback fail validation because they're missing required data (sources, criticism search), triggering repair loops that consume more time.

**Evidence from logs:**
```
[AGENT-3] Timeout reached (141.2s), preserving 9 searches, 0 sources
[AGENT-3] Report done: 591 words
WARNING: [AGENT-3] Report failed validation, attempting repair (1/2)
```

```
[AGENT-4] Report done: 527 words
WARNING: [AGENT-4] Report failed validation, attempting repair (1/2)
```

## Root Cause (per Codex analysis)

The validator (`validation.py`) checks for:
- `has_sources` - Report must reference sources
- `criticism_search` - Agent must have performed a criticism/counterargument search
- `findings_count` - Minimum number of findings
- `domain_diversity` - Sources from multiple domains

In timeout scenarios:
- **Agent 3**: Had 9 searches but **0 sources** (Firecrawl timeouts returned no data)
- **Agent 4**: Exited after 5 searches with **no criticism search** performed

The streaming fallback can't fix these issues because:
1. It can't call tools (uses `stream_completion` without tools)
2. It can only generate markdown from whatever data the agent collected
3. Missing data = validation failure regardless of format

## Solution

Implement tiered validation rules:
1. **Full validation** - For normal reports (submit_report called, no timeout)
2. **Relaxed validation** - For timeout/fallback reports (skip criticism_search, reduce source requirements)
3. **Skip validation** - For severely degraded reports (mark as partial, no repair attempts)

## Implementation

### File: `margot-backend/app/services/deep_research_v2/researcher_agent.py`

**Add a flag to track report generation context:**

```python
class ResearcherAgent:
    def __init__(self, ...):
        # ... existing init
        self._report_context: str = "normal"  # "normal", "timeout", "fallback"
```

**Set context when generating report:**

```python
# In the timeout handler (after DRV3-012 partial progress)
self._report_context = "timeout"

# In _generate_report() streaming fallback
self._report_context = "fallback"

# When submit_report is called successfully
self._report_context = "normal"
```

**Pass context to validation:**

```python
# When validating report
validation_result = await self._validate_report(
    report=report,
    context=self._report_context
)
```

### File: `margot-backend/app/services/deep_research_v2/validation.py`

**Modify validation to accept context:**

```python
async def validate_report(
    report: str,
    agent_data: dict,
    context: str = "normal"  # "normal", "timeout", "fallback"
) -> ValidationResult:
    
    errors = []
    warnings = []
    
    # Always check basic structure
    if not report or len(report.strip()) < 100:
        errors.append("Report too short")
    
    if context == "normal":
        # Full validation
        if not has_sources(report, agent_data):
            errors.append("Missing source citations")
        if not has_criticism_search(agent_data):
            errors.append("No criticism/counterargument search performed")
        if count_findings(report) < 3:
            errors.append("Insufficient findings (need at least 3)")
            
    elif context == "timeout":
        # Relaxed validation - agent ran out of time
        if not has_sources(report, agent_data):
            warnings.append("Missing sources (timeout scenario)")  # Warning, not error
        # Skip criticism_search check entirely
        if count_findings(report) < 1:
            errors.append("No findings extracted")
            
    elif context == "fallback":
        # Minimal validation - streaming fallback
        # Just check it's not empty and has some structure
        if "Finding" not in report and "Claim" not in report:
            warnings.append("Report may lack structured findings")
        # No hard errors for fallback reports
    
    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        context=context
    )
```

### File: `margot-backend/app/services/deep_research_v2/researcher_agent.py`

**Skip repair for degraded contexts:**

```python
# In report generation, after validation
if not validation_result.valid:
    if self._report_context in ["timeout", "fallback"]:
        # Don't attempt repair for degraded reports - just log and continue
        self.logger.warning(
            f"[AGENT-{self._agent_number}] Report has issues but skipping repair "
            f"(context: {self._report_context}): {validation_result.errors}"
        )
        print(
            f"[AGENT-{self._agent_number}] Skipping repair for {self._report_context} report",
            flush=True
        )
        # Return report as-is with warnings
        return report
    else:
        # Normal context - attempt repair
        return await self._repair_report(report, validation_result)
```

## Expected Behavior After Fix

**Timeout scenario:**
```
[AGENT-3] Timeout reached (141.2s), preserving 9 searches, 0 sources
[AGENT-3] Generating report...
[AGENT-3] Report done: 591 words
[AGENT-3] Skipping repair for timeout report (warnings: Missing sources)
```

**Fallback scenario:**
```
[AGENT-4] Fallback: Using streaming generation...
[AGENT-4] Streaming complete in 9.6s
[AGENT-4] Report done: 527 words
[AGENT-4] Skipping repair for fallback report
```

## Test Cases

1. **Normal report** - Full validation, repair if needed
2. **Timeout with some sources** - Relaxed validation, skip criticism check
3. **Timeout with 0 sources** - Warning only, no repair attempt
4. **Streaming fallback** - Minimal validation, always accept
5. **Empty report** - Still rejected (basic structure check)

## Acceptance Criteria

- [ ] Report context tracked (normal/timeout/fallback)
- [ ] Validation rules tiered by context
- [ ] Timeout reports skip criticism_search requirement
- [ ] Fallback reports skip most validation
- [ ] Repair loops not triggered for degraded reports
- [ ] Warnings logged but don't block report completion

## Effort

~30 minutes

## Priority

**High** - Repair loops waste time on unfixable reports

## Files to Modify

- `margot-backend/app/services/deep_research_v2/researcher_agent.py` - Track context, skip repair
- `margot-backend/app/services/deep_research_v2/validation.py` - Tiered validation rules

## Rollback

Set all contexts to "normal" to restore original strict validation.
