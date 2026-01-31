# Ticket 14: Add read_skill Intercept to Non-Streaming Path

**Status:** Ready  
**Priority:** P1 (High) - read_skill fails completely in non-streaming mode  
**Effort:** 20 minutes  

## Problem

The non-streaming chat endpoint calls `execute_tool_call()` directly without intercepting `read_skill`, causing it to fall through to Desktop Commander and fail.

**Streaming paths have the intercept:**
- Parallel execution: lines 1083-1086 ✅
- Sequential execution: lines 1706-1709 ✅
- **Non-streaming: lines 3433-3434 ❌ MISSING**

## Root Cause

Non-streaming tool execution at line 3433:
```python
# Execute tool
tool_result = await execute_tool_call(function_name, arguments, user_query=user_query)
```

No `read_skill` check, no `request_context` passed.

## Code Anchor

**File:** `margot-backend/app/routers/chat.py`  
**Function:** Non-streaming chat endpoint (around line 3380)  
**Lines:** 3427-3434 (tool call handling block)

## Fix

### Step 1: Add request_context to non-streaming path

Find where the non-streaming endpoint builds its context (around line 3380-3420) and add Skills V2 preparation:

```python
# Skills V2: Prepare skills for request
request_context = None
if settings.enable_skills_v2:
    skill_context, request_context = await prepare_skills_for_request(
        task=user_query,
        user_id=request.user_id,
    )
    # Optionally inject skill_context into system prompt if needed
```

### Step 2: Add read_skill intercept

Replace lines 3433-3434:
```python
# Execute tool
tool_result = await execute_tool_call(function_name, arguments, user_query=user_query)
```

With:
```python
# Skills V2: Intercept read_skill tool
if function_name == "read_skill" and request_context:
    skill_name = arguments.get("skill_name", "")
    tool_result = await handle_read_skill(skill_name, request_context)
else:
    tool_result = await execute_tool_call(
        function_name,
        arguments,
        user_query=user_query,
        user_id=request.user_id,
        connection_id=request.connection_id,
    )
```

## Test

```bash
# Non-streaming request that triggers read_skill
curl -X POST "http://localhost:8000/api/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Read the ga4-reporting skill",
    "user_id": "test",
    "stream": false
  }'

# Should return skill content, not Desktop Commander error
```

## Verification Checklist

- [ ] Non-streaming requests can use read_skill tool
- [ ] Skill content is returned correctly
- [ ] No "tool not found" or Desktop Commander errors
- [ ] Streaming paths still work (no regression)

## Notes

- Check if non-streaming path is even used in production (may be legacy)
- If non-streaming is deprecated, consider adding a warning log instead
- The non-streaming path may need the full `request_context` setup including skill injection into messages
