# 00-frontend-001: Search UI Integration - IMPLEMENTATION GUIDE FOR CURSOR

**Status**: 🟡 WAITING FOR BACKEND (Depends on backend Firecrawl MCP completion)  
**Phase**: 00 - Foundation  
**Priority**: P1 - High (enables web search feature)  
**Estimated Effort**: 3-4 hours  
**Assigned to**: Cursor  
**Depends on**: backend-003-firecrawl-mcp

---

## 🎯 MISSION

Add search functionality to Margot's UI. Users should be able to:
- Type "Search for X" or "Find information about Y"
- See search results appear inline in the chat
- Click URLs to open in browser
- See clear loading/error states

---

## ✅ PRE-FLIGHT CHECKLIST

Before starting, verify:
- [ ] Backend running on port 8000
- [ ] Backend has `/api/chat/completions` working (already does!)
- [ ] Firecrawl MCP integrated in backend (wait for Claude Code to finish)
- [ ] Frontend already has basic chat working (already does!)

---

## 🎨 UI/UX REQUIREMENTS

### What Users See

**When user types search query:**
```
User: "Search for MCP server examples"

[Loading indicator: "🔍 Searching..."]

Margot: I found 10 results for "MCP server examples":

1. **FastMCP Documentation**
   https://github.com/jlowin/fastmcp
   Official FastMCP docs with examples...
   
2. **Model Context Protocol Guide**
   https://modelcontextprotocol.io/introduction
   Complete guide to building MCP servers...
   
[Continue with remaining results...]

Would you like me to read any of these articles in detail?
```

### Key UI Elements

1. **Search Results Display**
   - Numbered list (1, 2, 3...)
   - Title in bold (clickable)
   - URL in blue (clickable, opens in browser)
   - Snippet/description in gray text
   - Spacing between results

2. **Loading State**
   - Show "🔍 Searching..." while waiting
   - Replace with results when done
   - Show "❌ Search failed: [reason]" on error

3. **Interactive Elements**
   - URLs should be clickable links
   - Open in system default browser
   - Hover state on links (underline)

---

## 📋 IMPLEMENTATION STEPS

### STEP 1: Add URL Rendering to Messages (30 min)

**Why:** Search results include URLs that should be clickable

**File to modify:** `margot-ui/src/components/ChatMessage.tsx` (or wherever messages render)

**Add URL detection and rendering:**

```typescript
// Add this helper function
const renderMessageWithLinks = (content: string) => {
  // Regex to detect URLs
  const urlRegex = /(https?:\/\/[^\s]+)/g;
  
  const parts = content.split(urlRegex);
  
  return parts.map((part, i) => {
    if (urlRegex.test(part)) {
      return (
        <a
          key={i}
          href={part}
          target="_blank"
          rel="noopener noreferrer"
          className="text-blue-500 hover:underline"
          onClick={(e) => {
            e.preventDefault();
            window.open(part, '_blank');
          }}
        >
          {part}
        </a>
      );
    }
    return <span key={i}>{part}</span>;
  });
};

// Use in your message component
<div className="message-content">
  {renderMessageWithLinks(message.content)}
</div>
```

**Test:**
- Backend should return URLs in search results
- URLs should be blue and clickable
- Clicking opens in new browser tab

---

### STEP 2: Add Loading Indicators (30 min)

**Why:** Search takes 2-5 seconds, users need feedback

**File to modify:** `margot-ui/src/App.tsx` (or main chat component)

**Add loading state:**

```typescript
const [isSearching, setIsSearching] = useState(false);

// When sending message, detect if it's a search query
const handleSendMessage = async (message: string) => {
  const isSearch = message.toLowerCase().includes('search') || 
                   message.toLowerCase().includes('find');
  
  if (isSearch) {
    setIsSearching(true);
  }
  
  // ... existing SSE code ...
  
  eventSource.onmessage = (event) => {
    setIsSearching(false); // Clear loading state
    // ... rest of SSE handling ...
  };
  
  eventSource.onerror = () => {
    setIsSearching(false); // Clear on error too
    // ... error handling ...
  };
};

// Display loading indicator
{isSearching && (
  <div className="searching-indicator">
    🔍 Searching...
  </div>
)}
```

**Styling:**
```css
.searching-indicator {
  padding: 12px;
  background: #f0f0f0;
  border-radius: 8px;
  text-align: center;
  font-style: italic;
  color: #666;
}
```

---

### STEP 3: Style Search Results (1 hour)

**Why:** Search results should be visually distinct from regular chat

**File to modify:** `margot-ui/src/styles.css` (or component CSS)

**Add search result styles:**

```css
/* Search results container */
.search-results {
  margin: 16px 0;
  padding: 16px;
  background: #f9f9f9;
  border-left: 4px solid #4a90e2;
  border-radius: 8px;
}

/* Individual result */
.search-result {
  margin-bottom: 16px;
  padding-bottom: 16px;
  border-bottom: 1px solid #e0e0e0;
}

.search-result:last-child {
  border-bottom: none;
  margin-bottom: 0;
  padding-bottom: 0;
}

/* Result number */
.result-number {
  color: #666;
  font-weight: 600;
  margin-right: 8px;
}

/* Result title */
.result-title {
  font-weight: 600;
  color: #333;
  margin-bottom: 4px;
}

/* Result URL */
.result-url {
  color: #4a90e2;
  font-size: 14px;
  margin-bottom: 4px;
  word-break: break-all;
}

.result-url:hover {
  text-decoration: underline;
}

/* Result snippet */
.result-snippet {
  color: #666;
  font-size: 14px;
  line-height: 1.5;
}
```

**Optional:** Detect if message contains search results and apply special formatting

---

### STEP 4: Add Error Handling (30 min)

**Why:** Search can fail (rate limits, network issues, etc.)

**Add error display:**

```typescript
const [searchError, setSearchError] = useState<string | null>(null);

eventSource.onerror = (error) => {
  setIsSearching(false);
  
  // Check if it's a search-related error
  if (/* message was a search query */) {
    setSearchError("Search failed. Please try again in a moment.");
  }
  
  // ... existing error handling ...
};

// Display errors
{searchError && (
  <div className="search-error">
    ❌ {searchError}
    <button onClick={() => setSearchError(null)}>Dismiss</button>
  </div>
)}
```

**Styling:**
```css
.search-error {
  padding: 12px;
  background: #ffebee;
  border: 1px solid #ef5350;
  border-radius: 8px;
  color: #c62828;
  margin: 8px 0;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.search-error button {
  background: none;
  border: none;
  color: #c62828;
  cursor: pointer;
  font-weight: 600;
}
```

---

### STEP 5: Polish & Test (1 hour)

**Manual Testing Checklist:**

1. **Basic Search:**
   - [ ] Type: "Search for FastMCP examples"
   - [ ] See loading indicator
   - [ ] Results appear with titles, URLs, snippets
   - [ ] URLs are clickable

2. **URL Opening:**
   - [ ] Click a URL in results
   - [ ] Opens in system browser
   - [ ] Doesn't navigate away from Margot

3. **Error Cases:**
   - [ ] Test with backend offline
   - [ ] See error message (not crash)
   - [ ] Can dismiss error and continue

4. **Regular Chat Still Works:**
   - [ ] Type: "Hello Margot"
   - [ ] Regular response (no search formatting)
   - [ ] No loading indicators for non-search

5. **Visual Polish:**
   - [ ] Search results look distinct from chat
   - [ ] Spacing is comfortable
   - [ ] Colors match app theme
   - [ ] Mobile responsive (if applicable)

---

## 🎨 DESIGN NOTES

### Visual Hierarchy
```
User Message (right, blue bubble)
   ↓
Loading Indicator (center, gray)
   ↓
Margot's Response (left, white bubble with search results)
   ├─ Title line
   ├─ Results (numbered list)
   │  ├─ Bold title (clickable)
   │  ├─ Blue URL (clickable)
   │  └─ Gray snippet
   └─ Follow-up question
```

### Responsive Behavior
- Desktop: Full width for results
- Mobile: Slightly smaller padding, still readable
- URLs should wrap on small screens

### Accessibility
- Links should have `rel="noopener noreferrer"` for security
- Loading state should be announced to screen readers
- Keyboard navigation should work for URL clicks

---

## 🚨 COMMON ISSUES & FIXES

### Issue: URLs not clickable
**Fix:** Make sure URL regex captures full URLs including query params
```typescript
const urlRegex = /(https?:\/\/[^\s)]+)/g; // Note: excludes ) to avoid markdown issues
```

### Issue: Search results look like regular chat
**Fix:** Backend should include metadata in response that frontend can detect:
```typescript
// Check if response contains search results
if (message.includes('found') && message.includes('results')) {
  // Apply search result styling
}
```

### Issue: Loading indicator doesn't clear
**Fix:** Always clear loading state in both success AND error handlers
```typescript
eventSource.onmessage = () => { setIsSearching(false); };
eventSource.onerror = () => { setIsSearching(false); };
```

---

## ✅ DEFINITION OF DONE

Checklist for completion:

- [ ] User can type "Search for X" and see results
- [ ] URLs in results are clickable and open in browser
- [ ] Loading state shows "🔍 Searching..." while waiting
- [ ] Results are visually distinct (border, background, formatting)
- [ ] Error handling works (network failures, rate limits)
- [ ] Regular chat still works normally (no regressions)
- [ ] Code is clean and commented
- [ ] Tested on both sample search queries

---

## 📚 REFERENCE

### Example Search Queries to Test:
```
1. "Search for FastMCP documentation"
2. "Find information about Model Context Protocol"
3. "Look up Tauri desktop apps"
4. "Search for React SSE streaming examples"
5. "Find GitHub repositories about AI assistants"
```

### Expected Backend Response Format:
```json
{
  "type": "search_results",
  "query": "FastMCP documentation",
  "results": [
    {
      "title": "FastMCP Docs",
      "url": "https://...",
      "snippet": "Official documentation..."
    }
  ]
}
```

(This is streamed word-by-word through SSE like regular chat)

---

## 🎯 NEXT STEPS AFTER COMPLETION

Once this works:
1. Test with real search queries
2. Get user feedback on result formatting
3. Consider adding: "Scrape URL" feature (click to read full article)
4. Consider adding: Result caching (avoid duplicate searches)

---

**Questions? Check with Patrick or Claude before starting!**
