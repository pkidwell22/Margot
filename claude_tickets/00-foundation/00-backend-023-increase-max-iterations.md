# Backend-023: Increase MAX_TOOL_ITERATIONS to 10 and Improve Warning Message

**Status**: Ready for Implementation  
**Priority**: Medium  
**Estimated Time**: 15 minutes  
**Dependencies**: Backend-022 (ReAct loop - if implemented)

## Context

User tested multi-tool workflow: "Research quantum computing and write a report to /Desktop/file.md"

**What happened**:
- ✅ Iteration 1: search_web (8 results)
- ✅ Iteration 2: create_directory  
- ✅ Iteration 3: write_file (73-line report)
- ❌ Iteration 4 blocked: Margot wanted to respond but couldn't

**Current behavior**:
```
[Note: Reached maximum tool iterations]
```

**Problem**: Warning appears even though task succeeded. Margot wanted to provide conversational confirmation ("I've researched X and saved the report...") but was blocked by MAX_TOOL_ITERATIONS = 3.

**User decision**: Bump to 10 iterations - system is working well, give it more headroom for complex workflows.

## Changes

### 1. Increase MAX_TOOL_ITERATIONS from 3 → 10

**File**: `/app/routers/chat.py`

**Find**:
```python
MAX_TOOL_ITERATIONS = 3  # Allow up to 3 rounds of tool calling
```

**Replace with**:
```python
MAX_TOOL_ITERATIONS = 10  # Pattern: N tool calls + 1 text response
                          # Simple: 1 tool + response = 2 iterations
                          # Medium: 3-4 tools + response = 4-5 iterations  
                          # Complex: 7-8 tools + response = 8-9 iterations
                          # Allows multi-step research, analysis, and file operations
                          # Still prevents infinite loops as safety net
```

### 2. Improve Warning Message

The warning should:
- Only appear if loop was forced to stop (hit max)
- Explain that task may have succeeded but Margot couldn't respond
- Be informative, not alarming

**Find** (in the ReAct loop, around the max iterations check):
```python
# Send completion signal
logger.info(f"[REACT] Stream complete after {iteration + 1} iterations")
yield "data: [DONE]\n\n"
```

**Replace with**:
```python
# Check if we hit max iterations
if iteration + 1 >= MAX_TOOL_ITERATIONS:
    logger.warning(f"[REACT] Reached MAX_TOOL_ITERATIONS ({MAX_TOOL_ITERATIONS})")
    # Send informative warning to user
    warning_msg = (
        f"Note: Used all {MAX_TOOL_ITERATIONS} available tool iterations. "
        f"Task may be complete, but I couldn't provide my usual summary. "
        f"Please verify the results."
    )
    yield f"data: {json.dumps({'warning': warning_msg})}\n\n"
else:
    logger.info(f"[REACT] Stream complete after {iteration + 1} iterations")

# Send completion signal  
yield "data: [DONE]\n\n"
```

### 3. Add Success Logging

Log when tasks complete successfully before hitting max:

**Add** after the ReAct loop exit:
```python
# Check if we should exit ReAct loop
if finish_reason == "stop":
    logger.info(f"[REACT] ✅ Task completed successfully in {iteration + 1} iterations")
    break
elif finish_reason != "tool_calls":
    logger.info(f"[REACT] Exiting loop: finish_reason={finish_reason}")
    break
```

## Why This Works

**MAX_TOOL_ITERATIONS = 7**:
- Most workflows (1-3 tools + response) comfortably fit
- Complex workflows (4-5 tools + response) still work
- Pathological cases (6+ tools) hit the limit as safety net
- The typical "research + write" pattern uses 3-4 iterations (well under limit)

**Improved Warning**:
- Clear that MAX iterations were used
- Explains that task may have completed
- Asks user to verify (good practice)
- Not scary/alarming

**Success Logging**:
- Clear "✅" indicator when tasks finish naturally
- Helps debugging by showing iteration count for successful tasks

## Testing

### Test Case 1: Simple Query (Should NOT show warning)
```bash
User: "Who won Monday Night Football?"

Expected:
- Iteration 1: search_web
- Iteration 2: Text response  
- Total: 2 iterations (well under 7)
- No warning shown
- Logs: "[REACT] ✅ Task completed successfully in 2 iterations"
```

### Test Case 2: Multi-Tool Query (Should NOT show warning)
```bash
User: "Research quantum computing and write to /Desktop/quantum.md"

Expected:
- Iteration 1: search_web
- Iteration 2: create_directory
- Iteration 3: write_file
- Iteration 4: Text response
- Total: 4 iterations (under 7)
- No warning shown
- Logs: "[REACT] ✅ Task completed successfully in 4 iterations"
```

### Test Case 3: Very Complex Query (May show warning)
```bash
User: "Research 5 different topics, compare them, and write 5 separate reports"

Expected:
- May use 6-7+ iterations
- If hits 7: Shows informative warning
- User can verify files were created
- Logs: "[REACT] Reached MAX_TOOL_ITERATIONS (7)"
```

## Success Criteria

- ✅ MAX_TOOL_ITERATIONS increased to 7
- ✅ "Research + write" workflow completes without warning
- ✅ Warning only appears when truly hitting max
- ✅ Warning message is informative, not alarming
- ✅ Success logging shows "✅" for natural completions
- ✅ Single-tool queries still work (no regression)

## Benefits

**User Experience**:
- Margot can complete multi-step workflows AND provide confirmation
- Warnings only appear when genuinely needed
- Clear success indicators in logs

**Safety**:
- Still prevents infinite loops (7 iteration limit)
- Informative warning helps users verify task completion
- Developers can see iteration counts in logs

**Flexibility**:
- Handles simple queries (1-2 iterations)
- Handles complex queries (4-6 iterations)
- Safety net for pathological cases (7 iterations)

## Notes

- The pattern is typically: N tool calls + 1 text response
- So MAX_TOOL_ITERATIONS should be: (max expected tools) + 1
- 7 allows up to 6 sequential tool calls + final response
- Most real-world tasks use 2-4 iterations total
- Can increase further if needed (10, 15, etc.) but 7 is good starting point

## Example Logs (After Implementation)

**Simple query**:
```
[REACT] Iteration 1/7
[REACT] Tool calls requested: 1 tools
[REACT] Tool executed: search_web
[REACT] Iteration 2/7
[REACT] ✅ Task completed successfully in 2 iterations
[REACT] Stream complete after 2 iterations
```

**Multi-tool query**:
```
[REACT] Iteration 1/7
[REACT] Tool executed: search_web
[REACT] Iteration 2/7
[REACT] Tool executed: create_directory
[REACT] Iteration 3/7
[REACT] Tool executed: write_file
[REACT] Iteration 4/7
[REACT] ✅ Task completed successfully in 4 iterations
[REACT] Stream complete after 4 iterations
```

**Hit max iterations** (rare):
```
[REACT] Iteration 7/7
[REACT] Tool executed: write_file
[REACT] Reached MAX_TOOL_ITERATIONS (7)
[WARNING] Note: Used all 7 available tool iterations...
[REACT] Stream complete after 7 iterations
```
