# DRV3-015: Debug and Fix Fallback Report Generation Timeout

## Problem

Agent 1 correctly exited the ReAct loop after 11 searches, but then **timed out during fallback report generation**. The fallback path (added in DRV3-011b) is taking too long.

**Evidence from logs:**
```
[AGENT-1] LLM responded: 0 tool calls
[AGENT-1] Exiting loop: 11 searches done
[AGENT-1] Generating report...
WARNING: [AGENT-1] Using fallback report generation (submit_report not called)
<-- TIMED OUT HERE - no "Report done" message -->
```

Compare to successful agents:
```
[AGENT-2] Executing: submit_report
[AGENT-2] Generating report...
[AGENT-2] Report done: 580 words
```

## Suspected Causes

### Cause A: DRV3-011b's Forced Tool Call is Hanging
The forced `tool_choice={"type": "function", "function": {"name": "submit_report"}}` may be:
- Incompatible with Grok 4.1 Fast via OpenRouter
- Causing the model to hang trying to comply
- Taking excessively long to process

### Cause B: Streaming Fallback is Slow
If the forced tool call fails, it falls back to streaming which:
- Generates a full markdown report token-by-token
- May be slow with a large context (all search results)

## Solution

1. **Add detailed timing logs** to identify exactly where the slowdown occurs
2. **Add timeout to forced tool call attempt** (don't let it hang forever)
3. **Skip forced tool call if it's causing issues** (make it configurable)

## Implementation

### File: `margot-backend/app/services/deep_research_v2/researcher_agent.py`

**Location: `_generate_report()` method (around lines 1585-1650)**

#### Step 1: Add Timing Logs

```python
async def _generate_report(self) -> str:
    """Generate report using fallback methods."""
    import time
    
    # Check for structured report first
    if self._structured_report:
        print(f"[AGENT-{self._agent_number}] Using structured report from submit_report", flush=True)
        return self._structured_report
    
    print(f"[AGENT-{self._agent_number}] Fallback: No structured report, attempting forced tool call...", flush=True)
    start_time = time.time()
    
    # === FORCED TOOL CALL ATTEMPT (DRV3-011b) ===
    if not self._fallback_tool_attempted:
        self._fallback_tool_attempted = True
        print(f"[AGENT-{self._agent_number}] Fallback: Trying tool_choice=submit_report...", flush=True)
        
        try:
            # Add timeout for forced tool call (60 seconds max)
            forced_result = await asyncio.wait_for(
                self._attempt_forced_submit_report(),
                timeout=60.0
            )
            
            if forced_result:
                elapsed = time.time() - start_time
                print(f"[AGENT-{self._agent_number}] Forced submit_report succeeded in {elapsed:.1f}s", flush=True)
                return forced_result
            else:
                elapsed = time.time() - start_time
                print(f"[AGENT-{self._agent_number}] Forced submit_report returned empty after {elapsed:.1f}s", flush=True)
                
        except asyncio.TimeoutError:
            elapsed = time.time() - start_time
            print(f"[AGENT-{self._agent_number}] Forced submit_report TIMED OUT after {elapsed:.1f}s", flush=True)
        except Exception as e:
            elapsed = time.time() - start_time
            print(f"[AGENT-{self._agent_number}] Forced submit_report FAILED after {elapsed:.1f}s: {e}", flush=True)
    
    # === STREAMING FALLBACK ===
    print(f"[AGENT-{self._agent_number}] Fallback: Using streaming generation...", flush=True)
    stream_start = time.time()
    
    # ... existing streaming code ...
    
    stream_elapsed = time.time() - stream_start
    total_elapsed = time.time() - start_time
    print(f"[AGENT-{self._agent_number}] Streaming complete in {stream_elapsed:.1f}s (total fallback: {total_elapsed:.1f}s)", flush=True)
```

#### Step 2: Extract Forced Tool Call to Separate Method

```python
async def _attempt_forced_submit_report(self) -> Optional[str]:
    """Attempt to force the model to call submit_report."""
    
    # Build the forcing message
    forcing_message = {
        "role": "user",
        "content": "Your research is complete. Call the submit_report function NOW with your findings."
    }
    
    messages = self._build_messages() + [forcing_message]
    
    # Make the call with forced tool_choice
    response = await get_completion(
        messages=messages,
        model=self.model,
        tools=self._get_tools(),
        tool_choice={"type": "function", "function": {"name": "submit_report"}},
        temperature=0.3
    )
    
    # Check if submit_report was called
    if response.tool_calls:
        for tool_call in response.tool_calls:
            if tool_call.function.name == "submit_report":
                args = json.loads(tool_call.function.arguments)
                self._structured_report = args.get("report_markdown", "")
                return self._structured_report
    
    return None
```

#### Step 3: Add Config Flag to Skip Forced Tool Call (Optional)

In `config.py`:
```python
"skip_forced_tool_choice": False,  # Set True if Grok doesn't support tool_choice
```

In `_generate_report()`:
```python
skip_forced = self.config.get("skip_forced_tool_choice", False)
if not self._fallback_tool_attempted and not skip_forced:
    # ... forced tool call logic ...
```

## Expected Logs After Fix

**Successful forced call:**
```
[AGENT-1] Generating report...
[AGENT-1] Fallback: No structured report, attempting forced tool call...
[AGENT-1] Fallback: Trying tool_choice=submit_report...
[AGENT-1] Forced submit_report succeeded in 15.3s
[AGENT-1] Report done: 450 words
```

**Forced call timeout, streaming fallback:**
```
[AGENT-1] Generating report...
[AGENT-1] Fallback: No structured report, attempting forced tool call...
[AGENT-1] Fallback: Trying tool_choice=submit_report...
[AGENT-1] Forced submit_report TIMED OUT after 60.0s
[AGENT-1] Fallback: Using streaming generation...
[AGENT-1] Streaming complete in 45.2s (total fallback: 105.2s)
[AGENT-1] Report done: 380 words
```

## Test Cases

1. **Model supports tool_choice** - Forced call succeeds within 60s
2. **Model ignores tool_choice** - Times out, falls back to streaming
3. **Both methods fail** - Partial progress saved (DRV3-012)
4. **Config flag skip** - Skips forced call, goes straight to streaming

## Acceptance Criteria

- [ ] Detailed timing logs show exactly where time is spent
- [ ] Forced tool call has 60-second timeout (doesn't hang forever)
- [ ] Streaming fallback triggers after forced call failure
- [ ] Config flag allows skipping forced tool call if needed

## Effort

~30 minutes

## Priority

**High** - Agents are timing out during report generation

## Dependencies

- DRV3-011b (forced tool call logic already exists, needs timeout)
- DRV3-012 (partial progress on timeout)

## Rollback

Set `skip_forced_tool_choice: True` in config to bypass the forced tool call entirely.
