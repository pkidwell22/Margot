# Backend-033: Fix Empty Assistant Messages for Kimi API Compatibility

**Status:** Ready for Implementation  
**Priority:** Critical (Blocking all tool calls)  
**Assignee:** Claude Code  
**Created:** 2024-11-13  
**Category:** Backend / API Compatibility

---

## Problem

After switching to Kimi Direct API (Backend-031, Backend-032), all tool calling is failing with:

```
Error code: 400 - {
  'error': {
    'message': "Invalid request: the message at position 2 with role 'assistant' must not be empty",
    'type': 'invalid_request_error'
  }
}
```

**Root Cause:**
When adding assistant tool call messages, the code uses `"content": None` which OpenAI API accepts but **Kimi/Moonshot API rejects**.

**Location:** `app/routers/chat.py`, line ~691-700

```python
# Current code (BROKEN):
messages.append({
    "role": "assistant",
    "content": None,  # ❌ Kimi rejects null content!
    "tool_calls": [{
        "id": tool_call["id"],
        "type": "function",
        "function": {
            "name": function_name,
            "arguments": arguments_str
        }
    }]
})
```

---

## Solution

Change `"content": None` to `"content": ""` (empty string) which Kimi API accepts.

### Fix Location
**File:** `app/routers/chat.py`  
**Line:** ~691-700 (in `stream_with_tool_calling` function)

```python
# Fix:
messages.append({
    "role": "assistant",
    "content": "",  # ✅ Empty string instead of None
    "tool_calls": [{
        "id": tool_call["id"],
        "type": "function",
        "function": {
            "name": function_name,
            "arguments": arguments_str
        }
    }]
})
```

---

## Implementation Steps

### Step 1: Locate the Tool Call Message Addition
```bash
# Find the line in chat.py:
grep -n '"content": None' app/routers/chat.py

# Should show line ~691-700
```

### Step 2: Apply Fix
Change:
```python
"content": None,
```

To:
```python
"content": "",
```

### Step 3: Verify No Other Instances
```bash
# Check for other places where we might set content to None:
grep -rn '"content": None' app/

# Also check for null content in dict creation:
grep -rn "'content': None" app/
```

---

## Additional Context

### Why OpenAI API Allows null but Kimi Doesn't

**OpenAI API Spec:**
```json
{
  "role": "assistant",
  "content": null,  // ✅ Optional when tool_calls present
  "tool_calls": [...]
}
```

**Kimi/Moonshot API Spec:**
```json
{
  "role": "assistant", 
  "content": "",  // ✅ Must be empty string, not null
  "tool_calls": [...]
}
```

### The Message Flow That Fails

1. User: "Show me Gate Depot revenue"
2. Kimi responds: `finish_reason="tool_calls"`
3. Backend adds message:
   ```python
   {
     "role": "assistant",
     "content": None,  # ❌ Kimi rejects this!
     "tool_calls": [...]
   }
   ```
4. Next request sent to Kimi → 400 Bad Request

### After Fix

1. User: "Show me Gate Depot revenue"
2. Kimi responds: `finish_reason="tool_calls"`
3. Backend adds message:
   ```python
   {
     "role": "assistant",
     "content": "",  # ✅ Kimi accepts this!
     "tool_calls": [...]
   }
   ```
4. Next request sent to Kimi → ✅ Success!

---

## Verification

### Test 1: Simple Tool Call
```bash
# Start backend
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
uvicorn app.main:app --reload

# Test via frontend or curl:
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "Show me Gate Depot revenue from November 1-12, 2025"}
    ],
    "stream": false
  }'

# Expected: 
# - Tool call executes successfully
# - Response synthesized
# - No 400 errors
```

### Test 2: Multiple Tool Calls
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "Compare Gate Depot and Light Exports revenue"}
    ],
    "stream": false
  }'

# Expected:
# - Multiple GA4 tool calls execute
# - All succeed without 400 errors
# - Response synthesized with comparison
```

### Test 3: Web Search Tool
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "Who won the NYC mayoral election in November 2025?"}
    ],
    "stream": false
  }'

# Expected:
# - Web search tool executes
# - Results returned
# - Response synthesized
# - No 400 errors
```

### Test 4: Check Logs
After running tests, verify logs show:
```
✅ No "message at position X with role 'assistant' must not be empty" errors
✅ Tool calls executing successfully
✅ HTTP 200 responses (not 400)
```

---

## Expected Impact

**Before Fix:**
- ❌ All tool calls fail with 400 Bad Request
- ❌ No Google Cloud queries work
- ❌ No web searches work
- ❌ Frontend shows errors

**After Fix:**
- ✅ Tool calls execute successfully
- ✅ Google Cloud queries work
- ✅ Web searches work
- ✅ Full Margot functionality restored

---

## Notes

### Why This Wasn't Caught with OpenRouter
- OpenRouter/GPT models accept `null` content for tool calls
- Kimi/Moonshot API is more strict (requires empty string)
- This is a provider-specific quirk

### Other Potential Issues
While fixing this, verify that:
- ✅ Tool response messages also have valid content
- ✅ System messages have content
- ✅ User messages have content
- ✅ No other places set `content: None`

### Prevention
Add validation in future:
```python
def validate_message(msg: dict) -> dict:
    """Ensure message has valid content field."""
    if msg.get("role") == "assistant" and msg.get("content") is None:
        msg["content"] = ""
    return msg

# Apply before sending to API
messages = [validate_message(msg) for msg in messages]
```

---

## Files Modified
- ✅ `app/routers/chat.py` - Change `content: None` → `content: ""`

## Completion Criteria
- [ ] Line ~691-700: `"content": None` changed to `"content": ""`
- [ ] Verified no other instances of `"content": None` in codebase
- [ ] Backend restarts without errors
- [ ] Simple tool call test passes (revenue query)
- [ ] Multiple tool call test passes (comparison query)
- [ ] Web search test passes
- [ ] No 400 "empty assistant message" errors in logs
- [ ] All tool calling functionality working end-to-end
