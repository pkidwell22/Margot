# DRV3-016: Add Agent-Level Timeout Guard for Tool Calls

## Problem

Individual tool calls (especially `web_fetch`/Firecrawl) can block for longer than the agent's time budget, causing agents to timeout with incomplete research.

**Evidence from logs:**
```
ERROR:app.services.firecrawl_service:Scrape failed: Scrape timeout
[AGENT-3] Timeout reached (141.2s), preserving 9 searches, 0 sources
```

Agent 3 spent 141.2 seconds before timing out, with a single Firecrawl scrape consuming a large portion of that time.

## Root Cause (per Codex analysis)

The Firecrawl service DOES have timeouts:
- `FirecrawlClient.scrape()` has a 60s HTTP timeout
- Retries can extend this further

However, there is **no agent-level timeout guard** around tool execution. A single tool call with retries can exceed the agent's loop budget, leaving no time for report generation.

**Code path:**
```
researcher_agent.py → execute_tool()
    → tool_router.py → web_fetch
    → firecrawl_service.py → scrape_url()
    → firecrawl_client.py → scrape() [60s timeout + retries]
```

## Solution

Wrap `execute_tool()` calls in `asyncio.wait_for()` with a reasonable per-tool timeout (e.g., 30 seconds). If a tool times out, return a graceful failure message so the agent can continue.

## Implementation

### File: `margot-backend/app/services/deep_research_v2/researcher_agent.py`

**Location: Where `execute_tool()` is called in the ReAct loop (around line 1450-1500)**

Find the tool execution section and wrap it:

```python
# Current code (approximate):
for tool_call in tool_calls:
    result = await self.execute_tool(tool_call.function.name, args)
    # ... process result

# New code with timeout guard:
TOOL_EXECUTION_TIMEOUT = 30.0  # seconds per tool call

for tool_call in tool_calls:
    tool_name = tool_call.function.name
    
    try:
        result = await asyncio.wait_for(
            self.execute_tool(tool_name, args),
            timeout=TOOL_EXECUTION_TIMEOUT
        )
    except asyncio.TimeoutError:
        print(f"[AGENT-{self._agent_number}] Tool '{tool_name}' timed out after {TOOL_EXECUTION_TIMEOUT}s", flush=True)
        self.logger.warning(f"[AGENT-{self._agent_number}] Tool execution timeout: {tool_name}")
        result = {
            "status": "timeout",
            "error": f"Tool '{tool_name}' timed out after {TOOL_EXECUTION_TIMEOUT}s. Consider using a different source or search query."
        }
    
    # ... process result (unchanged)
```

### Configuration Option

Add to `config.py`:
```python
"tool_execution_timeout_seconds": 30,  # Max time per individual tool call
```

Then in researcher_agent.py:
```python
TOOL_EXECUTION_TIMEOUT = self.config.get("tool_execution_timeout_seconds", 30)
```

## Expected Behavior After Fix

```
[AGENT-3] Executing: web_fetch
[AGENT-3] Tool 'web_fetch' timed out after 30.0s
[AGENT-3] Iteration 7: Calling LLM (6 searches)...
<-- Agent continues instead of being stuck -->
```

The agent receives a timeout error message and can:
1. Try a different URL
2. Move on to other searches
3. Generate report with available data

## Test Cases

1. **Fast tool** - Completes within 30s, normal behavior
2. **Slow tool** - Exceeds 30s, returns timeout error, agent continues
3. **Multiple slow tools** - Each times out independently, agent still progresses
4. **Timeout message** - LLM receives helpful error suggesting alternatives

## Acceptance Criteria

- [ ] Individual tool calls are wrapped in `asyncio.wait_for()`
- [ ] Timeout is configurable via config
- [ ] Timeout returns graceful error message (not exception)
- [ ] Agent continues research after tool timeout
- [ ] Log message clearly indicates which tool timed out

## Effort

~20 minutes

## Priority

**High** - Single slow tools are blocking entire agents

## Files to Modify

- `margot-backend/app/services/deep_research_v2/researcher_agent.py` - Add timeout wrapper
- `margot-backend/app/services/deep_research_v2/config.py` - Add timeout config

## Rollback

Increase `tool_execution_timeout_seconds` to a very high value (e.g., 300) to effectively disable.
