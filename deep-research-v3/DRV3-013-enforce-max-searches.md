# DRV3-013: Enforce max_searches Hard Exit

## Problem

Agent 3 performed 10 searches but never exited the ReAct loop - it kept calling LLM and requesting more searches until timeout. The `max_searches: 12` config exists but is **never enforced** as a hard exit condition.

**Evidence from logs:**
```
[AGENT-3] Iteration 7: Calling LLM (10 searches)...
<-- No "Exiting loop" message -->
<-- Timed out after 480s -->
```

Meanwhile Agent 1 exited correctly after 11 searches when the model returned 0 tool calls:
```
[AGENT-1] LLM responded: 0 tool calls
[AGENT-1] Exiting loop: 11 searches done
```

The problem: If the model keeps requesting searches (never returns 0 tool calls, never calls `submit_report`), the agent runs forever.

## Root Cause

In `researcher_agent.py`, the ReAct loop only exits when:
1. Model calls `submit_report` → `_report_submitted = True`
2. Model returns 0 tool calls after `min_searches_before_stop` (5)
3. Timeout occurs

There's **no enforcement** of `max_searches` as a hard cap.

## Solution

Add a hard exit condition when `search_count >= max_searches`.

## Implementation

### File: `margot-backend/app/services/deep_research_v2/researcher_agent.py`

**Location: Inside the ReAct loop (around line 1500-1550)**

Find the section after tool execution where we check exit conditions. Add max_searches enforcement:

```python
# After incrementing search_count for search tools
# Add this check BEFORE the next LLM call

# === HARD EXIT: Max searches reached ===
max_searches = self.config.get("max_searches", 12)
if self._search_count >= max_searches:
    print(f"[AGENT-{self._agent_number}] Max searches ({max_searches}) reached, forcing exit", flush=True)
    self.logger.info(f"[AGENT-{self._agent_number}] Forcing exit: max_searches limit reached")
    break  # Exit the ReAct loop
```

**More specifically, locate the main while loop and add the check at the TOP of each iteration:**

```python
# Main ReAct loop
iteration = 0
while not self._report_submitted:
    iteration += 1
    
    # === HARD EXIT: Max searches reached ===
    max_searches = self.config.get("max_searches", 12)
    if self._search_count >= max_searches:
        print(f"[AGENT-{self._agent_number}] Max searches ({max_searches}) reached, forcing exit", flush=True)
        self.logger.info(f"[AGENT-{self._agent_number}] Forcing exit: max_searches limit reached")
        break
    
    print(f"[AGENT-{self._agent_number}] Iteration {iteration}: Calling LLM ({self._search_count} searches)...", flush=True)
    # ... rest of loop
```

## Expected Behavior After Fix

```
[AGENT-3] Iteration 7: Calling LLM (10 searches)...
[AGENT-3] LLM responded: 1 tool calls
[AGENT-3] Executing: web_search
[AGENT-3] Iteration 8: Calling LLM (11 searches)...
[AGENT-3] LLM responded: 1 tool calls
[AGENT-3] Executing: web_search
[AGENT-3] Max searches (12) reached, forcing exit
[AGENT-3] Generating report...
```

## Test Cases

1. **Normal exit** - Agent calls submit_report before max_searches → exits normally
2. **Zero tool calls exit** - Agent returns 0 tool calls → exits normally  
3. **Max searches exit** - Agent keeps searching → exits at exactly max_searches
4. **Verify report generation** - After forced exit, fallback report generation triggers

## Acceptance Criteria

- [ ] Agents exit ReAct loop when `search_count >= max_searches`
- [ ] Log message clearly indicates forced exit reason
- [ ] Report generation proceeds after forced exit
- [ ] Existing exit conditions (submit_report, 0 tool calls) still work

## Effort

~15 minutes - Simple conditional check addition

## Priority

**High** - This is causing agent timeouts and wasted compute

## Rollback

Remove the max_searches check if it causes issues with report quality (agents may need flexibility in some cases).
