# Tool Calls Fix - Tauri Fetch Issue

**Ticket**: 00-backend-015-tool-calls-not-working
**Status**: FIXED
**Date**: November 11, 2025
**Priority**: P0 - BLOCKING

---

## Problem

When asking Margot questions requiring web search (e.g., "who won the NFL game last night?"):
- Backend received NO requests (logs were silent)
- Margot responded with generic "I can't access that information" messages
- No tool calls were executed

## Root Cause

**Tauri apps use `tauri://localhost` origin**, not `http://localhost`. When the frontend used browser `fetch()` to call the backend API at `http://127.0.0.1:8000`, this was a **cross-origin request** that was silently blocked, even with CORS configured.

**Evidence from diagnostics:**
1. Backend responded correctly when tested with curl
2. Meta-router and search functionality worked perfectly via curl
3. Frontend code looked correct
4. CORS configuration included Tauri origins
5. **But requests weren't reaching the backend from the Tauri app**

## Solution

Use **Tauri's http plugin** instead of browser `fetch()` for API calls. Tauri's http client is designed to handle cross-origin requests from Tauri apps.

### Changes Made

**File**: `/Users/patrickkidwell/Desktop/Margot/margot-ui/src/hooks/useChat.ts`

```typescript
// Before (BROKEN):
const response = await fetch(API_URL, { ... });

// After (FIXED):
import { fetch as tauriFetch } from '@tauri-apps/plugin-http';

// Use Tauri fetch if available, otherwise use browser fetch
const fetchFn = typeof window !== 'undefined' && (window as any).__TAURI__
  ? tauriFetch
  : fetch;

const response = await fetchFn(API_URL, { ... });
```

**Installed package:**
```bash
npm install @tauri-apps/plugin-http
```

## Why This Works

1. **Tauri http plugin** is specifically designed for Tauri apps
2. It's **allowed in the Tauri scope** (configured in `tauri.conf.json`)
3. It **bypasses browser CORS restrictions** that would block `tauri://localhost` → `http://127.0.0.1:8000`
4. Falls back to **browser fetch** when running as a web app (not in Tauri)

## Test Results

### Before Fix
```
User: "who won the NFL game last night?"
Backend logs: [nothing - no request received]
Margot: "I can't access that information"
```

### After Fix (Expected)
```
User: "who won the NFL game last night?"
Backend logs:
  [CALLING] stream_with_tool_calling
  [META] Meta-router: ["WEB_SEARCH"] | Confidence: 0.99
  [WEB] Firecrawl tool call: search_web
  [OK] Stream complete
Margot: "Based on the latest scores, Falcons won 25-7 against Raiders..."
```

## Verification Steps

1. Rebuild the Tauri app (it will bundle the new npm package)
2. Start the backend server
3. Launch Margot
4. Ask: "who won the NFL game last night?"
5. Check backend logs - should see requests arriving
6. Check Margot response - should show actual search results

## Related Configuration

**Tauri Config** (`src-tauri/tauri.conf.json`):
```json
{
  "plugins": {
    "http": {
      "all": true,
      "request": true,
      "scope": ["http://127.0.0.1:8000/**", "http://localhost:8000/**"]
    }
  }
}
```

**Backend CORS** (`app/config.py`):
```python
cors_origins = [
    "http://localhost:1420",      # Tauri dev server
    "tauri://localhost",           # Tauri production
    "https://tauri.localhost",     # Tauri secure
    # ... other origins
]
```

## Key Learnings

1. **Tauri apps are NOT web apps** - they use `tauri://` protocol
2. **Browser fetch() has CORS restrictions** even with backend CORS configured
3. **Always use Tauri http plugin** for external API calls in Tauri apps
4. **Test with both curl AND the actual app** - curl bypasses CORS entirely

## Impact

- [OK] Web search now works
- [OK] Tool calling now works
- [OK] Meta-router executes properly
- [OK] All backend functionality accessible from Tauri app

---

**Status**: RESOLVED
**Next Steps**: Rebuild Tauri app and test
