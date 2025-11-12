# Backend Ticket 011: Fix CORS OPTIONS 400 Error

**Priority:** CRITICAL  
**Estimated Time:** 20-30 minutes  
**Status:** Ready for Implementation

---

## 🐛 PROBLEM

Frontend OPTIONS (CORS preflight) requests return 400 Bad Request instead of 200 OK.

**Error Logs:**
```
INFO: 127.0.0.1:58356 - "OPTIONS /api/chat/completions HTTP/1.1" 400 Bad Request
```

**Frontend Error:**
```
Error: Load failed
```

**What Should Happen:**
1. Frontend sends OPTIONS /api/chat/completions (CORS preflight)
2. Backend returns 200 OK with CORS headers
3. Frontend sends actual POST request
4. Backend processes request normally

**What's Actually Happening:**
1. Frontend sends OPTIONS request
2. Backend returns 400 Bad Request
3. Browser blocks POST request
4. Chat fails

---

## 🔍 ROOT CAUSE INVESTIGATION

The issue could be:

1. **OPTIONS handler missing or not working**
   - Added `@router.options("/completions")` but still failing
   - Route may not be registered correctly
   - Router prefix `/chat` may need explicit OPTIONS at `/api/chat/completions`

2. **Body validation running before CORS middleware**
   - OPTIONS request has no body
   - FastAPI tries to validate against `ChatRequest` model
   - Validation fails with 400 before CORS headers added

3. **Middleware order issue**
   - CORS middleware not running first
   - Other middleware blocking OPTIONS
   - Need to ensure CORS runs before validation

4. **Missing CORS headers**
   - Even if 200 OK returned, might be missing headers
   - Need: `Access-Control-Allow-Origin`, `Access-Control-Allow-Methods`, etc.

---

## 🎯 REQUIRED FIXES

### 1. Add Explicit OPTIONS Handlers
Add OPTIONS handlers that bypass ALL validation and immediately return success:

```python
# In app/routers/chat.py
from fastapi import Response

@router.options("/completions")
async def options_completions():
    """Handle CORS preflight for chat completions."""
    return Response(
        content="",
        status_code=200,
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
        }
    )
```

### 2. Check Router Prefix
The router has prefix `/chat`, so OPTIONS handler must be at:
- Route: `@router.options("/completions")`
- Full path: `/api/chat/completions`

Verify this matches frontend request path exactly!

### 3. Add Global OPTIONS Handler (Backup)
In `app/main.py`, add catch-all OPTIONS before routers:

```python
from fastapi import Response

@app.options("/{full_path:path}")
async def options_handler(full_path: str):
    """Catch-all OPTIONS handler for CORS preflight."""
    return Response(
        content="",
        status_code=200,
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "*",
            "Access-Control-Allow-Headers": "*",
        }
    )
```

### 4. Verify CORS Middleware Order
Ensure CORS middleware is added FIRST in `main.py`:

```python
# Create app
app = FastAPI(...)

# FIRST: Add CORS (before anything else!)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],  # Important!
    allow_headers=["*"],  # Important!
)

# THEN: Add routers
app.include_router(...)
```

### 5. Debug Logging
Add logging to see what's happening:

```python
@router.options("/completions")
async def options_completions():
    """Handle CORS preflight."""
    logger.info("✅ OPTIONS /completions - returning 200 OK")
    return Response(content="", status_code=200)
```

---

## 🧪 TESTING PROCEDURE

### Test 1: OPTIONS Request (curl)
```bash
curl -X OPTIONS http://127.0.0.1:8000/api/chat/completions \
  -H "Origin: tauri://localhost" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: Content-Type" \
  -v
```

**Expected:**
```
< HTTP/1.1 200 OK
< Access-Control-Allow-Origin: *
< Access-Control-Allow-Methods: POST, OPTIONS
< Access-Control-Allow-Headers: Content-Type
```

### Test 2: Backend Logs
Start backend with reload:
```bash
python -m uvicorn app.main:app --reload
```

Look for log:
```
✅ OPTIONS /completions - returning 200 OK
```

### Test 3: Frontend Test
Send message in Margot UI:
```
"Who's your favorite author?"
```

**Expected:**
- No "Load failed" error
- Response streams correctly
- Server logs show 200 OK for OPTIONS

### Test 4: Browser DevTools
Open Margot → Right-click → Inspect → Network tab

Look for:
1. OPTIONS request → Status 200
2. POST request → Status 200
3. Response streaming

---

## 📋 IMPLEMENTATION CHECKLIST

### Phase 1: Quick Fix (10 min)
- [ ] Add OPTIONS handler to `app/routers/chat.py`
- [ ] Use `Response` with explicit headers
- [ ] Add debug logging
- [ ] Restart backend
- [ ] Test with curl

### Phase 2: Robust Fix (10 min)
- [ ] Add global OPTIONS handler to `app/main.py`
- [ ] Verify CORS middleware is first
- [ ] Check `allow_methods=["*"]` and `allow_headers=["*"]`
- [ ] Ensure router prefix matches frontend path
- [ ] Test with Margot UI

### Phase 3: Verification (5 min)
- [ ] Test casual conversation query
- [ ] Test web search query
- [ ] Test file operation query
- [ ] Check all return 200 OK for OPTIONS
- [ ] Verify no "Load failed" errors

---

## ✅ SUCCESS CRITERIA

1. **curl test passes**: OPTIONS returns 200 OK with CORS headers
2. **Backend logs show**: `✅ OPTIONS /completions - returning 200 OK`
3. **Frontend works**: No "Load failed" error
4. **Conversation flows**: Margot responds to any query
5. **Browser DevTools**: Shows OPTIONS 200 → POST 200

---

## 🚨 COMMON PITFALLS

### Pitfall 1: Route Path Mismatch
```python
# WRONG: Won't match /api/chat/completions
@router.options("/completions")  # Only matches /chat/completions

# RIGHT: Matches full path with prefix
Router has prefix="/chat"
@router.options("/completions")  # Matches /api/chat/completions ✓
```

### Pitfall 2: Body Validation Still Running
```python
# WRONG: Still validates body
@router.options("/completions")
async def options_completions(request: ChatRequest):  # ← NO!
    return {"ok"}

# RIGHT: No parameters, no validation
@router.options("/completions")
async def options_completions():  # ← YES!
    return Response(content="", status_code=200)
```

### Pitfall 3: Missing CORS Headers
```python
# WRONG: Returns 200 but no CORS headers
return {"ok"}

# RIGHT: Explicit CORS headers
return Response(
    content="",
    status_code=200,
    headers={
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
    }
)
```

---

## 📄 DOCUMENTATION

After fixing, document the solution in:
```
/Users/patrickkidwell/Desktop/Margot/CORS_FIX_IMPLEMENTATION.md
```

Include:
- What was broken
- Why it was broken
- What fixed it
- How to verify it works
- Curl test commands

---

## 🎯 PRIORITY

**CRITICAL:** App is completely broken without this fix. No chat functionality works.

**BLOCKER:** All other development is blocked until this is resolved.

**ESTIMATE:** 20-30 minutes to implement and thoroughly test.

---

## 💡 HELPFUL CONTEXT

**Current State:**
- Backend runs: ✓
- Frontend runs: ✓
- Desktop Commander integrated: ✓
- Web search working: ✓
- UI polished: ✓
- **CORS blocking everything**: ✗

**Once Fixed:**
All features will work! User can test:
- Casual conversation
- Web search
- File operations
- Combined operations

This is the LAST blocker before MVP is fully functional! 🚀
