# DRV3-011b: Fallback Path Tool Calling Fix

## Priority: P1 (Completes DRV3-011)

## Problem Statement

The DRV3-011 implementation updated prompts to instruct models to call `submit_report`, but the fallback path in `_generate_report()` uses `stream_completion()` which doesn't support tool calling. This means:

1. If the model doesn't call `submit_report` during the ReAct loop → we enter fallback
2. Fallback prompts "call submit_report" but tools aren't available
3. Model outputs markdown anyway → duplicates occur

## Root Cause

```python
# In _generate_report() fallback path (line ~1600)
async for chunk in self.llm_service.stream_completion(
    messages=messages,
    model=self.config.model,
    temperature=0.3,
    max_tokens=8192,
    # NO tools parameter - can't call submit_report!
):
```

## Solution Options

### Option A: Force Tool Call in Fallback (Recommended)

Replace streaming with a tool-forced completion:

```python
async def _generate_report(self, messages: List[dict], start_time: float) -> ResearchReport:
    """Generate the final research report - uses structured data if available (DRV3-001)."""

    # DRV3-001: If structured report was submitted via function call, use it
    if self._structured_report:
        logger.info(f"[AGENT-{self.agent_id}] Using structured report from submit_report")
        return self._build_report_from_structured(self._structured_report, start_time)

    # DRV3-011b: Try ONE more time with forced tool call before streaming fallback
    if not self._fallback_tool_attempted:
        self._fallback_tool_attempted = True
        logger.warning(
            f"[AGENT-{self.agent_id}] submit_report not called, forcing tool call"
        )
        
        tools = self.get_available_tools()
        
        # Add explicit instruction
        messages.append({
            "role": "user", 
            "content": "Your research is complete. Call the submit_report function NOW with your findings. Do not output text."
        })
        
        try:
            response = await self.llm_service.get_completion(
                messages=messages,
                model=self.config.model,
                temperature=0.3,
                tools=tools,
                tool_choice={"type": "function", "function": {"name": "submit_report"}},
                max_tokens=8192,
            )
            
            if response.get("tool_calls"):
                for tool_call in response["tool_calls"]:
                    if tool_call.function.name == "submit_report":
                        args = json.loads(tool_call.function.arguments)
                        await self._handle_submit_report(args)
                        
                        if self._structured_report:
                            logger.info(
                                f"[AGENT-{self.agent_id}] Forced submit_report succeeded"
                            )
                            return self._build_report_from_structured(
                                self._structured_report, start_time
                            )
        except Exception as e:
            logger.warning(
                f"[AGENT-{self.agent_id}] Forced tool call failed: {e}, using streaming fallback"
            )

    # Original streaming fallback (only if forced tool call failed)
    logger.warning(
        f"[AGENT-{self.agent_id}] Using streaming fallback (submit_report not called)"
    )
    # ... rest of existing streaming code ...
```

### Option B: Add Tools to Streaming (Not Possible)

The `stream_completion` method doesn't support tools - this would require significant refactoring.

### Option C: Clarify Prompt Conflict

Update `deep_research_agent.txt` to make the Report Format section clearly reference-only:

```markdown
## Report Format Reference

**NOTE: This format is for REFERENCE ONLY. DO NOT output this as text.**
**When research is complete, call the `submit_report` function instead.**

The report structure (for understanding the schema):
...
```

## Implementation

### Files to Modify

1. `margot-backend/app/services/deep_research_v2/researcher_agent.py`
   - Add `_fallback_tool_attempted = False` to `__init__`
   - Update `_generate_report()` to try forced tool call first

2. `margot-backend/prompts/deep_research_agent.txt`
   - Update "Report Format" header to clarify it's reference-only

### Code Changes

```python
# In __init__ (around line 180)
self._fallback_tool_attempted = False

# In _generate_report (replace the fallback section)
# See Option A code above
```

## Testing

1. Run deep research with verbose logging
2. Check for log: `"Forced submit_report succeeded"` (good path)
3. Check for log: `"Using streaming fallback"` (only if forced call fails)
4. Verify no duplicates in output

## Acceptance Criteria

- [ ] Fallback path attempts forced tool call before streaming
- [ ] If forced call succeeds, uses structured report
- [ ] If forced call fails, falls back to streaming with dedup
- [ ] Logs clearly indicate which path was taken

## Effort Estimate

- **Implementation**: 20 minutes
- **Testing**: 20 minutes
- **Total**: 40 minutes

## Relationship to Other Tickets

- **DRV3-011**: Added prompt instructions (necessary but not sufficient)
- **DRV3-011a**: Enhanced dedup (safety net for streaming fallback)
- **DRV3-011b**: This ticket - makes fallback actually try to use tools
