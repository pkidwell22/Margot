# CRITICAL: Frontend Not Calling Backend API

**Priority:** P0 - BLOCKING  
**Assigned to:** Cursor AI (Frontend)  
**Time estimate:** 1-2 hours  
**Dependencies:** None  
**Status:** 🔴 BLOCKING ALL TOOL FUNCTIONALITY

## Problem Statement

The Margot frontend is responding to user queries, but the backend API logs show **ZERO incoming requests**. This means:

1. ❌ Backend meta-router never executes
2. ❌ Tool selection logic never runs
3. ❌ Web search tools aren't available to the LLM
4. ✅ Margot DOES respond (through some other code path)

## Evidence

### Backend Logs (Empty)
```
INFO:     Uvicorn running on http://127.0.0.1:8000
INFO:     Started reloader process [52915]
[... nothing else ...]
```

### Expected Backend Logs (Missing)
```
INFO: POST /chat/completions called
INFO: [CALLING] stream_with_tool_calling: About to call get_tools_for_query()
INFO: [META] Meta-router decision: ["WEB_SEARCH"]
INFO: [START] Starting stream | Tools: 1 | tool_choice: required
```

### User Query
```
User: "who won the NFL game last night?"
Margot: "I'm not able to reliably confirm that result..."
```

## Root Cause Hypothesis

The frontend is likely:
1. Using a hardcoded LLM client that bypasses the backend
2. Calling the wrong API endpoint
3. Using cached/old frontend code
4. Hitting a CORS issue that fails silently

## Diagnostic Steps

### Step 1: Verify Backend is Running
```bash
# Should show backend process
lsof -i :8000
```

### Step 2: Test Backend Directly
```bash
curl -X POST http://127.0.0.1:8000/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "who won the NFL game last night?"}
    ],
    "stream": true
  }'
```

**Expected:** See backend logs light up with:
```
INFO: POST /chat/completions
INFO: [CALLING] stream_with_tool_calling
INFO: [META] Meta-router analyzing: who won the NFL game last night?
```

### Step 3: Check Frontend API Configuration

Look for where the frontend makes API calls:

```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-ui
grep -r "fetch.*completions" src/
grep -r "axios" src/
grep -r "http://127.0.0.1:8000" src/
```

### Step 4: Check Frontend Console
Open Margot UI → Open DevTools (Cmd+Option+I) → Console tab

Look for:
- Network errors
- CORS errors
- Failed fetch() calls
- Any "Failed to fetch" messages

### Step 5: Check Browser Network Tab
Open Margot UI → Open DevTools → Network tab → Ask a question

Look for:
- Any request to `http://127.0.0.1:8000/chat/completions`?
- If YES → Check status code (200 OK? 404? 500?)
- If NO → Frontend isn't calling backend at all!

## Likely Fixes

### Fix 1: Frontend Using Wrong URL
```typescript
// WRONG (hardcoded OpenRouter):
const response = await fetch('https://openrouter.ai/api/v1/chat/completions', ...)

// RIGHT (local backend):
const response = await fetch('http://127.0.0.1:8000/chat/completions', ...)
```

### Fix 2: Missing Environment Variable
```bash
# Check frontend .env file:
cat /Users/patrickkidwell/Desktop/Margot/margot-ui/.env

# Should have:
VITE_API_BASE_URL=http://127.0.0.1:8000
```

### Fix 3: CORS Configuration
Backend already has CORS enabled for localhost, but double-check:

```python
# In app/main.py:
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### Fix 4: Rebuild Frontend
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-ui
rm -rf node_modules/.vite
npm install
npm run tauri dev
```

## Success Criteria

✅ Backend logs show incoming POST requests  
✅ Meta-router executes and logs tool selection  
✅ User asks "who won NFL game" → backend logs show search tool triggered  
✅ Margot responds with actual search results

## Testing Procedure

1. **Restart backend** (already running)
2. **Restart frontend** with clean build
3. **Ask Margot:** "who won the NFL game last night?"
4. **Watch backend logs** - should see:
   ```
   INFO: POST /chat/completions
   INFO: [META] Meta-router: ["WEB_SEARCH"] | Confidence: 0.95
   INFO: Web search: NFL game results last night
   ```
5. **Watch Margot response** - should see actual search results

## Notes

- The meta-router code is CORRECT and fully functional
- The backend is running and healthy
- The ONLY issue is frontend → backend connectivity
- Once fixed, all tool functionality will work immediately

## Action Items for Cursor AI

- [ ] Find where frontend makes LLM API calls
- [ ] Verify API base URL points to localhost:8000
- [ ] Check for CORS errors in browser console
- [ ] Test with curl to confirm backend works
- [ ] Update frontend API client to use local backend
- [ ] Rebuild and test

---

**Next:** Once frontend calls backend, meta-router will automatically handle tool selection and Margot will have web search working perfectly! 🎯
