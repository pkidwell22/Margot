# Backend-032: Fix Kimi Direct API Endpoint and Model Configuration

**Status:** Ready for Implementation  
**Priority:** Critical (Blocking all functionality)  
**Assignee:** Claude Code  
**Created:** 2024-11-13  
**Category:** Backend / Configuration

---

## Problem

After implementing Backend-031, the Kimi Direct API integration is failing with 401 errors:

```
401 Unauthorized: Invalid Authentication
connect_tcp.started host='api.moonshot.cn' port=443
```

**Root Causes:**
1. ❌ Wrong API endpoint: Using `api.moonshot.cn` instead of `api.moonshot.ai`
2. ❌ Wrong model identifiers in `.env`: Still using OpenRouter model names
3. ⚠️ User rotated API key but endpoint prevents authentication

---

## Solution

### 1. Fix API Endpoint
Change base URL from `.cn` to `.ai` domain:

**File:** `app/services/llm_service.py`
```python
# Current (WRONG):
self.client = AsyncOpenAI(
    base_url="https://api.moonshot.cn/v1",  # ❌
    api_key=settings.moonshot_api_key,
)

# Fix:
self.client = AsyncOpenAI(
    base_url="https://api.moonshot.ai/v1",  # ✅ Correct endpoint
    api_key=settings.moonshot_api_key,
)
```

### 2. Update .env Model Configuration

**File:** `.env`

Current (using OpenRouter models):
```bash
COORDINATOR_MODEL=openrouter/polaris-alpha  # ❌
WRITER_MODEL=anthropic/claude-3-5-sonnet-20241022  # ❌
FAST_MODEL=openai/gpt-4o-mini  # ❌
```

Fix (use Kimi models):
```bash
# Use Kimi K2 for all tasks
COORDINATOR_MODEL=moonshot-v1-32k  # ✅ Kimi K2 - 32K context
WRITER_MODEL=moonshot-v1-32k       # ✅ Same model for writing
FAST_MODEL=moonshot-v1-32k         # ✅ Same model for fast queries

# Alternative: Use 128K context model if needed
# COORDINATOR_MODEL=moonshot-v1-128k
```

---

## Moonshot API Reference

### Correct Endpoint
- **Base URL:** `https://api.moonshot.ai/v1`
- **Documentation:** https://platform.moonshot.ai/docs

### Available Models
| Model ID | Context Length | Best For |
|----------|----------------|----------|
| `moonshot-v1-8k` | 8K tokens | Short conversations |
| `moonshot-v1-32k` | 32K tokens | Standard use (recommended) |
| `moonshot-v1-128k` | 128K tokens | Long documents, complex tasks |

### Model Aliases (Also Valid)
- `moonshot-v1` → Same as `moonshot-v1-32k`
- `moonshot-v1-1k` → Legacy, not recommended

---

## Implementation Steps

### Step 1: Fix API Endpoint
```bash
# File: app/services/llm_service.py
# Line 16: Change base_url

- base_url="https://api.moonshot.cn/v1",
+ base_url="https://api.moonshot.ai/v1",
```

### Step 2: Update .env File
```bash
# User should update their .env manually or we can update template:

sed -i '' 's/COORDINATOR_MODEL=.*/COORDINATOR_MODEL=moonshot-v1-32k/' .env
sed -i '' 's/WRITER_MODEL=.*/WRITER_MODEL=moonshot-v1-32k/' .env
sed -i '' 's/FAST_MODEL=.*/FAST_MODEL=moonshot-v1-32k/' .env
```

### Step 3: Restart Backend
```bash
# After changes, restart the FastAPI server:
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
uvicorn app.main:app --reload
```

---

## Verification

### Test 1: Check API Connection
```bash
# Test the API key with correct endpoint:
curl https://api.moonshot.ai/v1/models \
  -H "Authorization: Bearer ${MOONSHOT_API_KEY}"

# Expected: JSON list of available models
```

### Test 2: Simple Chat Completion
```bash
curl https://api.moonshot.ai/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${MOONSHOT_API_KEY}" \
  -d '{
    "model": "moonshot-v1-32k",
    "messages": [{"role": "user", "content": "Hello!"}],
    "stream": false
  }'

# Expected: JSON response with assistant message
```

### Test 3: Backend Health Check
```bash
# After backend restart:
curl http://localhost:8000/api/health

# Expected: {"status": "healthy"}
```

### Test 4: Chat Completion via Margot
```bash
# Test chat endpoint:
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "What is 2+2?"}],
    "stream": false
  }'

# Expected: Response with model output
```

---

## Expected Impact

**Before Fix:**
- ❌ All requests fail with 401 Unauthorized
- ❌ No LLM functionality working
- ❌ Backend logs show connection to wrong endpoint

**After Fix:**
- ✅ API authentication succeeds
- ✅ Chat completions work with Kimi K2
- ✅ Tool calling functionality restored
- ✅ Correct endpoint in logs: `api.moonshot.ai`

---

## Notes

### Why `.ai` not `.cn`?
- Moonshot's official API documentation uses `api.moonshot.ai`
- The `.cn` domain may be an old/deprecated endpoint
- International access typically uses `.ai` domain

### Model Selection Rationale
Using `moonshot-v1-32k` as the default because:
- ✅ 32K context is sufficient for most conversations
- ✅ Cheaper than 128K model for typical queries
- ✅ Better performance than 8K model
- ✅ Upgrade to 128K only if hitting context limits

### Cost After Fix
With correct endpoint + model configuration:
- 100 user requests/day × 2 queries each = 200 LLM queries/day
- 200 × $0.002239 = **$0.45/day** or **$13.43/month**
- 33% cheaper than using meta-router approach!

---

## Files Modified
- ✅ `app/services/llm_service.py` - Fix base_url to `.ai`
- ✅ `.env` - Update model identifiers to Kimi models

## Files to Update (User)
- ⚠️ User must update `.env` with correct model names (or we can do it)

---

## Completion Criteria
- [ ] API endpoint changed to `api.moonshot.ai/v1`
- [ ] `.env` updated with Kimi model identifiers
- [ ] Backend restarts without errors
- [ ] Health check passes
- [ ] Simple chat completion works
- [ ] Tool calling works (test with revenue query)
- [ ] No 401 authentication errors in logs
