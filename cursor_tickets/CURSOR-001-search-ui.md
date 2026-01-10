# CURSOR-001: Add Web Search UI to Margot

**Status**: 🔴 BLOCKED (waiting for backend)  
**Phase**: 00 - Foundation  
**Priority**: P1 - High value feature  
**Estimated Effort**: 2-3 hours  
**Assigned to**: Cursor AI

---

## 🎯 MISSION

Add web search capability to Margot's UI. Users should be able to trigger web searches and see results displayed inline with chat messages.

---

## 🔗 DEPENDENCIES

**Blocked by:** Backend Firecrawl integration (00-backend-003)

**Backend must have:**
- ✅ `/api/search/web` endpoint working
- ✅ `/api/search/scrape` endpoint working
- ✅ Returns JSON with search results

**Verify backend is ready:**
```bash
curl http://localhost:8000/api/search/web \
  -X POST \
  -H "Content-Type: application/json" \
  -d '{"query": "test", "num_results": 3}'
```

If this returns results, backend is ready!

---

## 📋 REQUIREMENTS

### User Stories

**As a user, I want to:**
1. Type "search for X" and see Margot search the web
2. See search results displayed clearly
3. Click on search result URLs to open them
4. Have search results appear inline with conversation

### UI Requirements

**Search Results Should Show:**
- Result title (clickable link)
- URL (shortened if long)
- Snippet/description
- Number of results found
- Visual distinction from regular chat messages

---

## 🎨 UI DESIGN

### Option A: Inline Search Results (Recommended)

```
┌─────────────────────────────────────┐
│ User: Search for MCP servers        │
├─────────────────────────────────────┤
│ Margot: I found 5 results:          │
│                                     │
│ 🔍 SEARCH RESULTS                   │
│ ┌─────────────────────────────────┐ │
│ │ 1. Model Context Protocol       │ │
│ │    https://modelcontextproto... │ │
│ │    Official MCP documentation...│ │
│ └─────────────────────────────────┘ │
│ ┌─────────────────────────────────┐ │
│ │ 2. FastMCP - Python MCP Library │ │
│ │    https://github.com/jlowin... │ │
│ │    Build MCP servers easily...  │ │
│ └─────────────────────────────────┘ │
│                                     │
│ Would you like me to explain more?  │
└─────────────────────────────────────┘
```

### Option B: Modal/Popup (Alternative)

Search results appear in a modal overlay when search is triggered.

---

## 🔌 BACKEND API REFERENCE

### Endpoint 1: Web Search

```typescript
POST http://localhost:8000/api/search/web

Request:
{
  "query": string,      // Search query
  "num_results": number // Optional, default 10
}

Response:
{
  "success": true,
  "results": [
    {
      "title": string,    // Page title
      "url": string,      // Full URL
      "snippet": string   // Description/preview
    }
  ],
  "query": string,        // Original query
  "num_results": number   // Count of results
}

Error Response:
{
  "success": false,
  "error": string,
  "retry_after": number   // Seconds to wait (if rate limited)
}
```

### Endpoint 2: Scrape URL (Optional for now)

```typescript
POST http://localhost:8000/api/search/scrape

Request:
{
  "url": string  // URL to scrape
}

Response:
{
  "success": true,
  "title": string,
  "markdown": string,
  "url": string
}
```

---

## 💻 IMPLEMENTATION GUIDE

### Step 1: Create Search Service (15 min)

**File:** `src/services/searchService.ts`

```typescript
export interface SearchResult {
  title: string;
  url: string;
  snippet: string;
}

export interface SearchResponse {
  success: boolean;
  results?: SearchResult[];
  query?: string;
  num_results?: number;
  error?: string;
  retry_after?: number;
}

const API_BASE = 'http://127.0.0.1:8000/api';

export async function searchWeb(
  query: string,
  numResults: number = 10
): Promise<SearchResponse> {
  try {
    const response = await fetch(`${API_BASE}/search/web`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, num_results: numResults }),
    });

    if (!response.ok) {
      return {
        success: false,
        error: `Search failed: ${response.status}`,
      };
    }

    return await response.json();
  } catch (error) {
    return {
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error',
    };
  }
}

export async function scrapeUrl(url: string): Promise<any> {
  try {
    const response = await fetch(`${API_BASE}/search/scrape`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    });

    if (!response.ok) {
      return { success: false, error: `Scrape failed: ${response.status}` };
    }

    return await response.json();
  } catch (error) {
    return {
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error',
    };
  }
}
```

---

### Step 2: Create Search Results Component (30 min)

**File:** `src/components/SearchResults.tsx`

```typescript
import React from 'react';
import { SearchResult } from '../services/searchService';

interface SearchResultsProps {
  results: SearchResult[];
  query: string;
}

export const SearchResults: React.FC<SearchResultsProps> = ({
  results,
  query,
}) => {
  return (
    <div className="search-results bg-blue-50 rounded-lg p-4 my-2">
      <div className="flex items-center gap-2 mb-3">
        <span className="text-2xl">🔍</span>
        <h3 className="font-semibold text-gray-700">
          Search Results for "{query}"
        </h3>
      </div>

      <div className="space-y-3">
        {results.map((result, index) => (
          <div
            key={index}
            className="bg-white rounded-md p-3 border border-gray-200 hover:border-blue-300 transition"
          >
            <a
              href={result.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-blue-600 hover:text-blue-800 font-medium block mb-1"
            >
              {index + 1}. {result.title}
            </a>
            <p className="text-xs text-gray-500 mb-2 truncate">{result.url}</p>
            <p className="text-sm text-gray-700">{result.snippet}</p>
          </div>
        ))}
      </div>

      <p className="text-xs text-gray-500 mt-3">
        Showing {results.length} results
      </p>
    </div>
  );
};
```

---

### Step 3: Detect Search Intent (30 min)

**Update:** `src/hooks/useChat.ts` (or wherever chat logic is)

**Add search detection:**

```typescript
import { searchWeb, SearchResult } from '../services/searchService';

// Inside your useChat hook or chat handler:

const detectSearchIntent = (message: string): boolean => {
  const searchTriggers = [
    'search for',
    'search the web',
    'look up',
    'find information about',
    'google',
    'web search',
  ];

  const lowerMessage = message.toLowerCase();
  return searchTriggers.some((trigger) => lowerMessage.includes(trigger));
};

const extractSearchQuery = (message: string): string => {
  // Remove common search prefixes
  let query = message
    .toLowerCase()
    .replace(/^(search for|search the web for|look up|find information about)/i, '')
    .trim();

  return query;
};

// In your sendMessage function, before calling LLM:

const sendMessage = async (userMessage: string) => {
  // Add user message
  setMessages((prev) => [...prev, { role: 'user', content: userMessage }]);

  // Check if user wants to search
  if (detectSearchIntent(userMessage)) {
    const query = extractSearchQuery(userMessage);

    // Show "searching..." status
    setMessages((prev) => [
      ...prev,
      { role: 'assistant', content: 'Searching the web...', isSearching: true },
    ]);

    // Perform search
    const searchResult = await searchWeb(query, 5);

    if (searchResult.success && searchResult.results) {
      // Replace "searching..." with results
      setMessages((prev) => {
        const updated = [...prev];
        updated[updated.length - 1] = {
          role: 'assistant',
          content: `I found ${searchResult.num_results} results for "${query}":`,
          searchResults: searchResult.results,
        };
        return updated;
      });

      // Optional: Also send to LLM for summary
      // await callLLMWithSearchResults(query, searchResult.results);
    } else {
      // Show error
      setMessages((prev) => {
        const updated = [...prev];
        updated[updated.length - 1] = {
          role: 'assistant',
          content: `Search failed: ${searchResult.error}`,
        };
        return updated;
      });
    }

    return; // Don't call LLM for search-only requests
  }

  // Regular message - call LLM as before
  await callLLM(userMessage);
};
```

---

### Step 4: Update Message Rendering (20 min)

**Update your message component to handle search results:**

```typescript
// In your ChatMessage component or similar:

interface Message {
  role: 'user' | 'assistant';
  content: string;
  searchResults?: SearchResult[];
  isSearching?: boolean;
}

const ChatMessage: React.FC<{ message: Message }> = ({ message }) => {
  return (
    <div className={`message ${message.role}`}>
      <div className="message-content">{message.content}</div>

      {/* Show search results if present */}
      {message.searchResults && (
        <SearchResults
          results={message.searchResults}
          query={extractQueryFromContent(message.content)}
        />
      )}

      {/* Show loading indicator */}
      {message.isSearching && (
        <div className="animate-pulse text-gray-500">
          Searching...
        </div>
      )}
    </div>
  );
};
```

---

### Step 5: Update Message Type (10 min)

**Update your types to include search results:**

```typescript
// In src/types.ts or similar:

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  searchResults?: SearchResult[];
  isSearching?: boolean;
  timestamp?: Date;
}
```

---

## 🧪 TESTING CHECKLIST

### Manual Testing

```
✅ Test Cases:
1. Type "search for MCP servers" → Should trigger search
2. Type "look up AI assistants" → Should trigger search
3. Type "what is an MCP server?" → Should NOT trigger search (regular LLM)
4. Search results display correctly with titles, URLs, snippets
5. Clicking URLs opens in new tab
6. Search errors show user-friendly message
7. Multiple searches in one conversation work
8. Search results are visually distinct from regular messages
```

### Backend Verification

```bash
# Before testing frontend, verify backend works:
curl -X POST http://localhost:8000/api/search/web \
  -H "Content-Type: application/json" \
  -d '{"query": "MCP servers", "num_results": 3}'

# Should return JSON with results array
```

---

## ✅ SUCCESS CRITERIA

- [ ] User can type "search for X" and see search triggered
- [ ] Search results display with title, URL, snippet
- [ ] URLs are clickable and open in new tabs
- [ ] Loading state shows while searching
- [ ] Errors display user-friendly messages
- [ ] Search results visually distinct from chat
- [ ] Multiple searches in conversation work
- [ ] Regular (non-search) messages still go to LLM

---

## 🎨 STYLING NOTES

**Recommended Tailwind classes:**

```css
/* Search Results Container */
bg-blue-50 rounded-lg p-4 my-2

/* Individual Result */
bg-white rounded-md p-3 border border-gray-200 hover:border-blue-300

/* Result Title (Link) */
text-blue-600 hover:text-blue-800 font-medium

/* Result URL */
text-xs text-gray-500 truncate

/* Result Snippet */
text-sm text-gray-700
```

---

## 🐛 TROUBLESHOOTING

### Issue: "Search endpoint not found"
**Fix:** Backend not running or Firecrawl not set up. Check:
```bash
curl http://localhost:8000/api/health
curl http://localhost:8000/api/search/web -X POST -H "Content-Type: application/json" -d '{"query": "test"}'
```

### Issue: Search results don't display
**Fix:** Check browser console for errors. Verify SearchResults component is imported and used.

### Issue: All messages trigger search
**Fix:** Review `detectSearchIntent` function. Make triggers more specific.

### Issue: CORS errors
**Fix:** Backend already has CORS configured. If still seeing errors, check backend logs.

---

## 🚀 FUTURE ENHANCEMENTS (Optional - Phase 2)

- [ ] Explicit /search command
- [ ] Search settings (number of results)
- [ ] Search history
- [ ] Automatic scraping of clicked results
- [ ] LLM summarization of search results
- [ ] Image search support
- [ ] Search filters (date, domain, etc.)

---

## 📝 COMPLETION CHECKLIST

When done, verify:
- [ ] Search service created and tested
- [ ] SearchResults component created
- [ ] Search detection logic works
- [ ] Message types updated
- [ ] UI displays search results correctly
- [ ] Manual testing completed
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Clean, readable code

---

## 🎯 WHAT THIS ENABLES

After completion:
- ✅ Margot can search the web
- ✅ Users get current, up-to-date information
- ✅ Research capability beyond training data
- ✅ Foundation for advanced research workflows

---

## 📚 REFERENCES

- Backend API: `http://localhost:8000/docs` (FastAPI auto-docs)
- Search service example in ticket
- Tailwind CSS: https://tailwindcss.com/docs
