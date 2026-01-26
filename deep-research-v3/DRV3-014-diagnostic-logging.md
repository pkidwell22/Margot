# DRV3-014: Add Diagnostic Logging for Agent Debugging

## Priority: P0 (Blocking - Can't diagnose agent issues)

## Problem Statement

Agents are doing some searches (UI updates), then stopping with no visibility into what's happening. The terminal shows NO agent-level logs between request start and timeout - only SQLAlchemy and the final timeout warnings.

Despite `logging.basicConfig(level=logging.INFO)` in main.py, the `[AGENT-X]` logs from researcher_agent.py aren't appearing.

## Solution

Add explicit print statements and force-flush logging at critical points so we can see exactly where agents get stuck.

## Implementation

### File: `researcher_agent.py`

**Location:** `margot-backend/app/services/deep_research_v2/researcher_agent.py`

**Change 1:** Add forced console output at start of research() method (around line 1322)

```python
logger.info(
    f"[AGENT-{self.agent_id}] Starting research on: {self.angle.title} "
    f"(model: {self.config.model})"
)
# DRV3-014: Force print to console for debugging (uvicorn sometimes suppresses logger)
print(f"[AGENT-{self.agent_id}] Starting research: {self.angle.title}", flush=True)
```

**Change 2:** Add logging before each LLM call (around line 1371)

```python
try:
    # DRV3-014: Log before LLM call to track where we get stuck
    print(f"[AGENT-{self.agent_id}] Iteration {iteration}: Calling LLM ({len(self.searches_performed)} searches so far)...", flush=True)
    
    # Call LLM with tools
    response = await self.llm_service.get_completion(
        messages=messages,
        model=self.config.model,
        temperature=self.config.temperature,
        tools=tools,
        tool_choice=current_tool_choice,
        max_tokens=8192,
    )
    
    # DRV3-014: Log after LLM responds
    tool_calls = response.get("tool_calls", [])
    print(f"[AGENT-{self.agent_id}] LLM responded: {len(tool_calls)} tool calls", flush=True)
```

**Change 3:** Add logging for tool execution (around line 1387)

```python
for tool_call in tool_calls:
    try:
        # DRV3-014: Log tool execution
        print(f"[AGENT-{self.agent_id}] Executing tool: {tool_call.function.name}", flush=True)
        
        args = json.loads(tool_call.function.arguments)
        result = await self.execute_tool(
            tool_name=tool_call.function.name,
            arguments=args,
        )
```

**Change 4:** Add logging when exiting loop (around line 1440)

```python
# Agent has done enough research
logger.info(
    f"[AGENT-{self.agent_id}] Research complete "
    f"({search_count} searches)"
)
# DRV3-014: Force print
print(f"[AGENT-{self.agent_id}] Exiting ReAct loop: {search_count} searches done", flush=True)
break
```

**Change 5:** Add logging before report generation (around line 1480)

```python
# Get final report from LLM
# DRV3-014: Log before report generation
print(f"[AGENT-{self.agent_id}] Generating report...", flush=True)
report = await self._generate_report(messages, start_time)
print(f"[AGENT-{self.agent_id}] Report generated: {report.word_count} words", flush=True)
```

## Expected Output After Fix

```
[AGENT-1] Starting research: Transformer Architecture Fundamentals
[AGENT-1] Iteration 1: Calling LLM (0 searches so far)...
[AGENT-1] LLM responded: 1 tool calls
[AGENT-1] Executing tool: web_search
[AGENT-1] Iteration 2: Calling LLM (1 searches so far)...
[AGENT-1] LLM responded: 2 tool calls
[AGENT-1] Executing tool: web_search
[AGENT-1] Executing tool: web_search
... etc ...
[AGENT-1] Iteration 8: Calling LLM (7 searches so far)...
<-- If stuck here, we know LLM call is hanging -->
```

## Testing

1. Run deep research query
2. Watch terminal for `[AGENT-X]` print statements
3. Identify where agents get stuck (before LLM call, during tool execution, etc.)

## Acceptance Criteria

- [ ] Print statements appear in terminal during research
- [ ] Can see iteration count and search count at each step
- [ ] Can identify where agents get stuck (LLM call, tool execution, report generation)

## Effort Estimate

- **Implementation**: 10 minutes
- **Testing**: 5 minutes

## Note

This is diagnostic logging - can be removed or converted to proper DEBUG level once issue is identified.
