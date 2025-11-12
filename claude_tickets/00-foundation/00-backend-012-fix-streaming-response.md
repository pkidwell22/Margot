# CRITICAL: Fix Broken Streaming Response

## Priority: P0 - BLOCKING ALL FUNCTIONALITY
**Time Estimate:** 30-45 minutes  
**Complexity:** Medium - Streaming/SSE debugging

---

## Problem Statement

The backend is accepting requests and calling OpenRouter successfully, but **no response chunks are being streamed back to the client**. The request appears to succeed but the frontend receives no data.

### Symptoms

```
✅ OPTIONS /api/chat/completions → 200 OK (CORS working)
✅ POST /api/chat/completions → Accepted
✅ 26 tools loaded (Firecrawl + Desktop Commander)
✅ OpenRouter API call → 200 OK
❌ No response chunks streamed to client
❌ Frontend shows loading state forever
```

### What Works
- CORS preflight (OPTIONS) returns 200 OK
- Request reaches the endpoint
- Tool loading (all 26 tools available)
- OpenRouter API connection
- OpenRouter returns 200 OK status

### What's Broken
- **No SSE events being sent to client**
- No content chunks appearing in logs
- Frontend never receives data
- Stream appears to hang after OpenRouter responds

---

## Root Cause Analysis

Recent changes to `app/routers/chat.py`:

1. **Tool availability logic changed** (line ~530):
   ```python
   # OLD (working):
   tools_to_use = all_tools if confidence > 0.7 else []
   
   # NEW (possibly broken):
   tools_to_use = all_tools  # Always provide all tools
   tool_choice_param = "none" if choice is None else choice
   ```

2. **Streaming generator might not be yielding properly**
   - `stream_with_tool_calling()` function
   - SSE format: `yield f"data: {json.dumps({'content': chunk})}\n\n"`
   - Completion signal: `yield "data: [DONE]\n\n"`

3. **Possible async/await issue**
   - Missing `await asyncio.sleep(0)` in tight loops?
   - Generator not properly awaiting LLM stream?

---

## Debugging Steps

### Phase 1: Verify OpenRouter Response (5 min)

Add debug logging in `stream_with_tool_calling()`:

```python
async for chunk in llm_service.stream_completion_with_tools(...):
    logger.info(f"📦 Received chunk from OpenRouter: {chunk}")
    
    delta = chunk.choices[0].delta
    if delta.content:
        logger.info(f"✍️ Content: {delta.content}")
        yield f"data: {json.dumps({'content': delta.content})}\n\n"
```

**Expected:** Logs showing chunk reception and yields

### Phase 2: Check LLM Service (10 min)

File: `app/services/llm_service.py`

Verify `stream_completion_with_tools()`:
- Is it properly async generator?
- Does it handle `tool_choice="none"` correctly?
- Is it yielding chunks properly?

Add logging:
```python
async def stream_completion_with_tools(...):
    logger.info(f"🚀 Starting stream with tool_choice={tool_choice}")
    
    async for chunk in response:
        logger.info(f"📦 Raw chunk: {chunk}")
        yield chunk
```

### Phase 3: Test SSE Format (5 min)

Use curl to test streaming:

```bash
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "Hello"}],
    "stream": true,
    "temperature": 0.3,
    "max_tokens": 100
  }' \
  --no-buffer
```

**Expected:** See SSE events in real-time:
```
data: {"content": "Hello"}

data: {"content": "!"}

data: [DONE]
```

### Phase 4: Compare Working vs Broken Code (10 min)

The tool availability logic changed recently. Try reverting to see if that's the issue:

```python
# TEST: Revert to simpler logic
force_search, reason = should_force_search(user_query, context)
tools_to_use = all_tools if force_search else [SEARCH_TOOL]
tool_choice_param = "required" if force_search else "auto"
```

### Phase 5: Check for Blocking Operations (5 min)

Search for any synchronous operations that might block:
- File I/O without `await`
- Blocking API calls
- Missing `asyncio.sleep(0)` in loops

---

## Files to Investigate

### Primary Suspects
1. `app/routers/chat.py` - Lines 450-600 (streaming function)
2. `app/services/llm_service.py` - `stream_completion_with_tools()`
3. `app/main.py` - Middleware that might buffer responses

### Key Functions
- `stream_with_tool_calling()` - Main streaming generator
- `llm_service.stream_completion_with_tools()` - OpenRouter streaming
- FastAPI `StreamingResponse` configuration

---

## Success Criteria

### Minimum Viable Fix
1. ✅ Send message "Hello Margot" in UI
2. ✅ See streaming response appear character by character
3. ✅ Backend logs show chunks being received and yielded
4. ✅ No hanging or timeout errors

### Complete Fix
1. ✅ All query types work (casual, web search, file operations)
2. ✅ Tool calls execute and stream results properly
3. ✅ Error handling works (no silent failures)
4. ✅ Performance acceptable (<500ms to first token)

---

## Testing Procedure

### Test Cases

**Test 1: Simple Greeting**
```
Input: "Hello Margot"
Expected: Immediate streaming response (no tools)
Log: tool_choice=none, 26 tools available
```

**Test 2: Web Search**
```
Input: "What's the latest Bitcoin price?"
Expected: Search executed, results streamed
Log: tool_choice=required, search_web called
```

**Test 3: File Operations**
```
Input: "List files on my Desktop"
Expected: Desktop Commander used, results streamed
Log: tool_choice=required, Desktop Commander called
```

### curl Test Script

```bash
#!/bin/bash
# test_streaming.sh

echo "Testing streaming endpoint..."

curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "Count to 5 slowly"}
    ],
    "stream": true,
    "temperature": 0.3,
    "max_tokens": 100
  }' \
  --no-buffer -v
```

Expected output:
```
< HTTP/1.1 200 OK
< content-type: text/event-stream
< cache-control: no-cache
...
data: {"content": "1"}

data: {"content": "..."}

data: {"content": "2"}

data: [DONE]
```

---

## Rollback Strategy

If the fix is complex, consider reverting to last known working version:

```bash
# Check git history
git log --oneline app/routers/chat.py

# Find last working commit (before tool availability changes)
git show <commit_hash>:app/routers/chat.py > app/routers/chat.py.backup

# Compare
diff app/routers/chat.py app/routers/chat.py.backup
```

---

## Additional Context

### Recent Changes That Might Have Broken Things
1. Tool availability logic (always provide 26 tools now)
2. Tool choice parameter (use "none" instead of empty tools)
3. OPTIONS handler modifications (but CORS is working)

### Working Configuration (Before Changes)
- Tools provided based on confidence score
- Empty tools list for casual conversation
- tool_choice="auto" or "required" based on pattern detection

### Current Configuration (Possibly Broken)
- All 26 tools always provided
- tool_choice="none" for casual conversation
- OpenRouter receives request but response not streaming

---

## Notes for Claude Code

- **DO NOT** modify frontend - this is 100% a backend issue
- **FOCUS ON** the streaming generator and LLM service
- **USE** comprehensive logging to trace exactly where stream stops
- **TEST** with curl before testing with UI
- **VERIFY** each fix with the test cases above

The OPTIONS/CORS issue is SOLVED. The streaming response issue is the ONLY remaining problem.

---

## Time Breakdown

- Debugging with logs: 10 min
- Testing LLM service: 10 min
- Fixing root cause: 15 min
- Testing all scenarios: 10 min
- Total: ~45 minutes

---

## Definition of Done

- [ ] Simple greeting streams successfully
- [ ] Web search queries stream results
- [ ] File operation queries stream results
- [ ] curl test shows SSE events in real-time
- [ ] Frontend receives and displays streaming responses
- [ ] Backend logs show chunk reception and yielding
- [ ] No timeout or hanging errors
- [ ] All 3 test cases pass

Once complete, Margot will be FULLY FUNCTIONAL for the first time! 🎉
