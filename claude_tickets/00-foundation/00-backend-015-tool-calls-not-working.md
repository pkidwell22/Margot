# CRITICAL: Tool Calls Not Working - Search Never Triggers

**Priority:** P0 - BLOCKING ALL TOOL FUNCTIONALITY  
**Assigned to:** Claude Code  
**Time estimate:** 2-3 hours  
**Status:** 🔴 CRITICAL

## Problem Statement

When users ask Margot questions that require web search (like "who won the NFL game last night?"), the system:

1. ❌ Does NOT call search tools
2. ❌ Responds with generic "I can't access that information" messages
3. ✅ Backend IS running on port 8000
4. ✅ Meta-router code IS implemented
5. ❓ Unknown if requests are reaching backend

## Evidence

### User Query & Response
```
User: "who won the NFL game last night?"

Margot Response:
"Short answer: I'm not able to reliably confirm that result right now 
due to a temporary limitation on my live-data tools."
```

### Backend Startup Logs (GOOD - Backend Running)
```
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Started reloader process [52915]
```

### Missing Backend Request Logs (BAD - No Requests Seen)
```
[... nothing ...]
```

**Expected logs when request arrives:**
```
INFO: POST /api/chat/completions
INFO: [CALLING] stream_with_tool_calling: About to call get_tools_for_query()
INFO: [META] Meta-router analyzing: who won the NFL game last night?
INFO: [META] Meta-router: ["WEB_SEARCH"] | Confidence: 0.95
INFO: Web search: NFL game results last night
```

## System Configuration

### Backend Running On
- Host: 127.0.0.1
- Port: 8000
- Endpoint: `/api/chat/completions`
- Full URL: `http://127.0.0.1:8000/api/chat/completions`

### Frontend Configuration
- File: `/Users/patrickkidwell/Desktop/Margot/margot-ui/src/hooks/useChat.ts`
- API_URL: `http://127.0.0.1:8000/api/chat/completions` ✅ CORRECT

### Meta-Router Implementation
- File: `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/services/meta_router.py` ✅ EXISTS
- Function: `get_tools_for_query()` in `/app/routers/chat.py` ✅ IMPLEMENTED
- Diagnostic logging: ✅ EXTENSIVE

## Diagnostic Steps (EXECUTE THESE IN ORDER)

### Step 1: Verify Backend Responds to Direct Requests

**On the USER'S macOS machine:**

```bash
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "who won the NFL game last night?"}
    ],
    "stream": true
  }' \
  --no-buffer \
  2>&1 | head -100
```

**Expected Result:**
- Backend logs IMMEDIATELY show:
  ```
  INFO: POST /api/chat/completions
  INFO: [CALLING] stream_with_tool_calling
  INFO: [META] Meta-router analyzing: who won...
  ```
- curl shows SSE stream with data

**If curl FAILS:**
- Backend isn't running (but user says it is)
- Wrong port
- Firewall blocking

**If curl SUCCEEDS:**
- Backend works! Problem is frontend → backend communication

### Step 2: Check if Frontend is Making Requests

**In Margot UI:**
1. Open Developer Tools (Cmd+Option+I on macOS)
2. Go to **Network tab**
3. Clear all requests
4. Ask Margot: "who won the NFL game last night?"
5. Look for requests to `api/chat/completions`

**Possible Outcomes:**

**A) No request appears:**
- Frontend isn't calling the API at all
- Check console for JavaScript errors
- Verify `useChat.ts` is being used

**B) Request appears with status 404:**
- Wrong endpoint URL
- Check `API_URL` in `useChat.ts`

**C) Request appears with status 500:**
- Backend error
- Check backend logs for Python exceptions

**D) Request appears, stuck on "pending":**
- CORS preflight failing
- Check backend CORS configuration

**E) Request appears with CORS error:**
- Origin not allowed
- Check `app/config.py` CORS settings

### Step 3: Enable Verbose Logging

**Add this to the TOP of `/app/routers/chat.py`:**

```python
import sys

# Force all logging to stdout immediately
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)],
    force=True
)
```

**Restart backend and test again.**

### Step 4: Check CORS Configuration

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/config.py`

**Verify:**
```python
cors_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "tauri://localhost",
    "http://tauri.localhost",
]
allow_all_localhost = True
```

**Tauri apps might use `tauri://localhost` origin!**

### Step 5: Test Meta-Router Directly

**Create test script:** `/Users/patrickkidwell/Desktop/Margot/test_meta_router.py`

```python
import asyncio
import sys
sys.path.insert(0, '/Users/patrickkidwell/Desktop/Margot/margot-backend')

from app.services.meta_router import MetaRouter

async def test():
    router = MetaRouter()
    
    queries = [
        "who won the NFL game last night?",
        "what is the capital of France?",
        "search for recent AI news",
    ]
    
    for query in queries:
        print(f"\n{'='*60}")
        print(f"Query: {query}")
        print('='*60)
        
        decision = await router.select_tools(query, [])
        print(f"Tools: {decision['tools']}")
        print(f"Confidence: {decision['confidence']}")
        print(f"Reasoning: {decision['reasoning']}")

asyncio.run(test())
```

**Run:**
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
source venv/bin/activate
python3 test_meta_router.py
```

**Expected:** Meta-router correctly identifies WEB_SEARCH for first query.

## Most Likely Root Causes (Ranked)

### 1. CORS Origin Mismatch (90% confidence)
Tauri apps use `tauri://localhost` origin, not `http://localhost:5173`.

**Fix:**
```python
# In app/config.py:
cors_origins = [
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
```

### 2. Frontend Not Making Requests (5% confidence)
Something broke in `useChat.ts`.

**Check:** Browser DevTools → Network tab

### 3. Backend Error Being Swallowed (3% confidence)
Exception happening before logs print.

**Fix:** Add try/catch with explicit prints in `stream_with_tool_calling()`

### 4. Wrong Model Not Supporting Tool Calls (2% confidence)
OpenRouter model doesn't support function calling.

**Check:** What model is being used? Should be `openrouter/polaris-alpha`

## Success Criteria

✅ Backend logs show incoming POST requests  
✅ Backend logs show meta-router execution  
✅ User asks "who won NFL game" → Firecrawl search executes  
✅ Margot responds with actual search results  

## Files to Investigate

**Priority 1 (Most Likely Issues):**
- `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/config.py` (CORS)
- `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/main.py` (CORS middleware)
- `/Users/patrickkidwell/Desktop/Margot/margot-ui/src/hooks/useChat.ts` (API calls)

**Priority 2 (Verify Correctness):**
- `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py`
- `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/services/meta_router.py`

## Notes

- Backend IS running (user confirmed)
- Meta-router code IS implemented (we added it)
- Frontend API URL IS correct (`http://127.0.0.1:8000/api/chat/completions`)
- **The missing piece:** Why aren't requests reaching the backend?

## Action Plan

1. Run curl test to verify backend responds (Step 1)
2. Open DevTools Network tab and test in UI (Step 2)
3. Based on findings, fix CORS or frontend issue
4. Test with "who won NFL game" query
5. Verify backend logs show meta-router execution

---

**EXECUTE THE DIAGNOSTIC STEPS ABOVE IN ORDER. Report findings after each step.**
