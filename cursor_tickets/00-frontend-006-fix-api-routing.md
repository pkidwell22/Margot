# Frontend Ticket 006: Fix API Routing - Use Chat Endpoint

**Status:** CRITICAL FIX  
**Time Estimate:** 10-15 minutes  
**Priority:** HIGHEST  
**Tool:** Cursor

---

## 🐛 CRITICAL BUG IDENTIFIED

**Problem:** Frontend is calling `/api/search/web` directly, which **bypasses the coordinator** and all intelligent routing logic!

**Impact:**
- ❌ Pattern detection doesn't work
- ❌ Desktop Commander never gets called
- ❌ Tool forcing logic is bypassed
- ❌ All queries go to web search regardless of content

**Example failure:**
```
User: "Look at /Users/.../backend"
Frontend: POST /api/search/web
Backend: Searches WEB (wrong!)
Should: Call Desktop Commander (correct!)
```

---

## 🔧 THE FIX

**Current (BROKEN) Architecture:**
```
Frontend → /api/search/web → Firecrawl directly
          ↓
    Bypasses coordinator!
```

**New (CORRECT) Architecture:**
```
Frontend → /api/chat/completions → Coordinator
                                       ↓
                                Pattern detection
                                       ↓
                            Firecrawl OR Desktop Commander
```

---

## 📝 IMPLEMENTATION

### Step 1: Find where frontend calls `/api/search/web`

Look for:
- `fetch('/api/search/web')`
- `POST /api/search/web`
- Any direct Firecrawl calls

Likely locations:
- `src/hooks/useChat.ts`
- `src/hooks/useSearch.ts`
- `src/services/api.ts`

### Step 2: Replace with chat completions endpoint

**Before:**
```typescript
// WRONG - Bypasses coordinator
const response = await fetch('http://localhost:8000/api/search/web', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    query: userMessage,
    num_results: 10
  })
});
```

**After:**
```typescript
// CORRECT - Goes through coordinator
const response = await fetch('http://localhost:8000/api/chat/completions', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    messages: [
      { role: 'user', content: userMessage }
    ],
    stream: true  // For streaming responses
  })
});
```

### Step 3: Handle streaming response

The chat endpoint returns SSE (Server-Sent Events), not a plain JSON response.

**Example handling:**
```typescript
const response = await fetch('http://localhost:8000/api/chat/completions', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    messages: conversationHistory,
    stream: true
  })
});

// Handle SSE stream
const reader = response.body.getReader();
const decoder = new TextDecoder();

while (true) {
  const { done, value } = await reader.read();
  if (done) break;
  
  const chunk = decoder.decode(value);
  const lines = chunk.split('\n');
  
  for (const line of lines) {
    if (line.startsWith('data: ')) {
      const data = line.slice(6);
      if (data === '[DONE]') {
        break;
      }
      
      try {
        const parsed = JSON.parse(data);
        const content = parsed.choices[0]?.delta?.content;
        if (content) {
          // Append to message
          setMessages(prev => {
            const updated = [...prev];
            updated[updated.length - 1].content += content;
            return updated;
          });
        }
      } catch (e) {
        console.error('Parse error:', e);
      }
    }
  }
}
```

### Step 4: Remove any search-specific UI code

If there's special handling for "search results" vs "chat responses", it can probably be removed since everything now goes through chat.

---

## 🧪 TESTING

After fix, test these queries:

**Test 1: Web search (should still work)**
```
"What's the latest Bitcoin price?"
```
Expected: Searches web, returns price

**Test 2: File path (NOW WORKS!)**
```
"Look at /Users/patrickkidwell/Desktop/Margot/margot-backend"
```
Expected: Lists backend files (not web search!)

**Test 3: Combined (NOW WORKS!)**
```
"Search for FastAPI docs, then list my backend files"
```
Expected: Does BOTH web search AND file listing

---

## ✅ SUCCESS CRITERIA

After fix:
- [ ] All messages go through `/api/chat/completions`
- [ ] No calls to `/api/search/web`
- [ ] File paths trigger Desktop Commander
- [ ] Web queries trigger Firecrawl
- [ ] Combined queries work properly
- [ ] Streaming responses work
- [ ] UI updates smoothly

---

## 🚨 CRITICAL

**This is why Desktop Commander wasn't working!** The frontend was never giving the coordinator a chance to route to it!

After this fix:
- ✅ Pattern detection works
- ✅ Desktop Commander routing works
- ✅ Combined web + local queries work
- ✅ Tool forcing logic applies

---

## 📝 FILES TO MODIFY

Look for and update:
- `src/hooks/useChat.ts` (or similar)
- `src/services/api.ts` (if exists)
- Any component calling search directly

**Key change:** 
```
/api/search/web → /api/chat/completions
```

---

## ⏱️ TIME ESTIMATE

- Find search calls: 2 min
- Update to chat endpoint: 5 min
- Handle SSE streaming: 5 min
- Test all scenarios: 3 min
- **Total: ~15 minutes**

---

## 💡 WHY THIS HAPPENED

Likely someone created a quick "search" endpoint early in development, and the frontend was built to use it directly. Now that we have a proper coordinator, everything should go through the chat endpoint.

The direct search endpoint has been deprecated and now returns HTTP 410 (Gone) to force migration.
