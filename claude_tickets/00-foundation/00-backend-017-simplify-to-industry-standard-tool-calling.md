# Backend-017: Simplify to Industry-Standard Tool Calling Architecture

**Priority:** CRITICAL  
**Estimated Time:** 2-3 hours  
**Status:** Ready for Implementation  
**Complexity:** Medium (Removing complexity is harder than adding it)

---

## 🎯 Objective

**Remove the meta-router pattern entirely** and implement industry-standard tool calling architecture used by OpenAI, Anthropic, and production AI applications. This will:

- **Reduce response time** from 3-5s to 1-2s (40-60% improvement)
- **Eliminate unnecessary LLM calls** (currently making 2 calls per request)
- **Improve reliability** (fewer moving parts = fewer failure points)
- **Match production patterns** (what ChatGPT, Claude, and other successful AI apps use)

---

## 🚨 Current Architecture Problems

### Problem 1: Meta-Router is Unnecessary Complexity

**Current flow:**
```
User query → Meta-router (Polaris Alpha) → Select tools → Main call (Polaris Alpha) → Tool execution → Response
              ↑ 2-3 seconds                    ↑ 1-2 seconds
```

**Industry standard:**
```
User query → Model with tools → Tool execution (if needed) → Response
              ↑ 1-2 seconds total
```

**The meta-router adds:**
- 2-3 seconds of latency
- Extra API costs
- Extra failure points
- Debugging complexity
- NO actual value (modern models handle tool selection natively)

### Problem 2: Forced Tool Calling Creates Bad Behavior

**Current code:**
```python
tool_choice = "required"  # Forces model to call tools even when not needed
```

**Result:** Model is forced to call search_web even for general knowledge queries, then gives unhelpful answers because the search results are irrelevant.

### Problem 3: RecencyValidator Fights Symptoms, Not Causes

The validator is aggressively filtering results because search queries are too generic:
- Query: "NFL game last night" → Returns ESPN homepage
- Validator filters out actual scores because they lack dates
- User gets no useful information

**Root cause:** Generic search queries, not lack of filtering.

---

## ✅ Target Architecture (Industry Standard)

### The Simple Pattern

```python
# 1. Define all tools with excellent descriptions
tools = [
    {
        "type": "function",
        "function": {
            "name": "search_web",
            "description": "Detailed description with examples...",
            "parameters": {...}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_directory",
            "description": "Detailed description...",
            "parameters": {...}
        }
    }
    # ... all other tools
]

# 2. Single call with tool_choice="auto"
response = client.chat.completions.create(
    model="openrouter/claude-3.5-sonnet",  # Better for reasoning than Polaris
    messages=messages,
    tools=tools,
    tool_choice="auto"  # Let model decide organically
)

# 3. If model called tools, execute and return results
# 4. Model generates final response
```

**That's it.** No meta-router. No forced calling. Just well-described tools and a capable model.

---

## 📋 Implementation Steps

### Phase 1: Remove Meta-Router (Files to Modify)

#### 1.1 Delete or Archive Meta-Router Service
**File:** `/app/services/meta_router.py`

**Action:** Either delete entirely OR move to `/app/services/archive/meta_router.py` for reference.

**Rationale:** This file is no longer needed. Modern models handle tool selection natively.

---

#### 1.2 Rewrite Tool Selection in chat.py
**File:** `/app/routers/chat.py`

**Current code (Lines ~574-610):**
```python
# [CALL] get_tools_for_query() CALLED
tools_response = meta_router.select_tools(...)
if "WEB_SEARCH" in tools_response["tools"]:
    available_tools.append(TOOL_REGISTRY["web_search"])
# ... etc
```

**Replace with:**
```python
def get_all_tools() -> List[Dict]:
    """
    Return ALL available tools with comprehensive descriptions.
    Let the model decide which (if any) to use.
    """
    return [
        {
            "type": "function",
            "function": {
                "name": "search_web",
                "description": """Search the web for current information (anything after April 2024).

**When to use this tool:**
- User asks about events, news, sports, elections after April 2024
- Query mentions temporal indicators: "today", "yesterday", "last night", "recent", "latest", "current", "2024", "2025"
- User explicitly requests search: "search for", "look up", "find out", "check if"
- Query needs real-time data: weather, stock prices, cryptocurrency, sports scores, election results
- User asks "who won" (sports/elections), "what happened" (news/events), "what's the price" (stocks/crypto)

**DO NOT use for:**
- Historical facts before 2024 (e.g., "Who won Super Bowl 2020?")
- General knowledge (capitals, math, science concepts)
- Local file operations (use file tools instead)
- Casual conversation

**Examples of when to call this tool:**
- "Who won the NFL game last night?" → YES
- "What's Bitcoin trading at?" → YES  
- "Latest news about AI" → YES
- "What is the capital of France?" → NO
- "Explain quantum physics" → NO
""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "The search query. Be specific and include relevant context (dates, locations, etc.)."
                        },
                        "num_results": {
                            "type": "integer",
                            "description": "Number of results to return (1-10)",
                            "default": 5
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "list_directory",
                "description": """List files and directories at a given path on the user's computer.

**When to use this tool:**
- User mentions file paths: /Users/..., ~/..., C:\\...
- User says "my files", "my code", "my project", "my desktop"
- User asks to "list", "show", "what's in" followed by location references
- First step when user asks to analyze their code/project

**DO NOT use for:**
- Web searches or current events
- General questions not about local files

**Examples:**
- "List files in my Margot project" → YES
- "What's in /Users/patrick/Desktop?" → YES
- "Show me my Python files" → YES (call this, then filter results)
- "What's the latest news?" → NO (use search_web)
""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Absolute path to list (e.g., /Users/patrickkidwell/Desktop/Margot)"
                        }
                    },
                    "required": ["path"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": """Read the contents of a file on the user's computer.

**When to use this tool:**
- User provides a specific file path to read
- User asks to "read", "show", "analyze", "look at" a specific file
- Second step after list_directory when user wants file details

**DO NOT use for:**
- Web content (use search_web)
- Directory listings (use list_directory)

**Examples:**
- "Read /Users/patrick/Desktop/notes.txt" → YES
- "Show me my README.md" → YES (after finding path)
- "What's in that file?" → YES (if context has file path)
- "Read the latest news" → NO (use search_web)
""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Absolute path to the file"
                        }
                    },
                    "required": ["path"]
                }
            }
        }
        # Add more tools here as needed (search_files, write_file, etc.)
    ]
```

---

#### 1.3 Simplify stream_with_tool_calling()
**File:** `/app/routers/chat.py`

**Current code (Lines ~370-450):**
```python
async def stream_with_tool_calling(...):
    # Get tools for this query via meta-router
    tools_response = await get_tools_for_query(...)
    
    if tools_response:
        tool_choice = "required"  # Force tool calling
    else:
        tool_choice = "auto"
```

**Replace with:**
```python
async def stream_with_tool_calling(
    messages: List[ChatMessage],
    model: str = "openrouter/claude-3.5-sonnet",  # Changed from Polaris
    temperature: float = 0.3,
    max_tokens: int = 4096
) -> AsyncGenerator:
    """
    Stream chat completion with automatic tool calling.
    
    The model decides when to use tools based on:
    1. Tool descriptions (comprehensive guidance)
    2. Query context
    3. Conversation history
    
    No meta-router needed - modern models handle this natively.
    """
    
    # Get ALL tools (no filtering)
    all_tools = get_all_tools()
    
    logger.info(f"[START] Stream with {len(all_tools)} available tools")
    logger.info(f"[MODEL] Using {model} with tool_choice=auto")
    
    # Single call with all tools available
    stream = await client.chat.completions.create(
        model=model,
        messages=[msg.dict() for msg in messages],
        tools=all_tools,
        tool_choice="auto",  # Let model decide organically
        max_tokens=max_tokens,
        temperature=temperature,
        stream=True
    )
    
    # Rest of streaming logic remains the same...
    # (tool execution, result injection, final response)
```

---

### Phase 2: Enhance Search Quality (Prevent Bad Results)

#### 2.1 Add Query Enhancement for Temporal Queries
**File:** `/app/services/firecrawl_service.py` OR new file `/app/services/query_enhancer.py`

**Add this before calling Firecrawl:**

```python
from datetime import datetime, timedelta
import re

class QueryEnhancer:
    """Enhance search queries with contextual information."""
    
    @staticmethod
    def enhance_temporal_query(query: str) -> str:
        """
        Add date context to temporal queries for better search results.
        
        Examples:
        - "Who won last night?" → "Who won last night? November 11, 2025"
        - "Today's weather" → "Today's weather November 12, 2025"
        - "Recent AI news" → "Recent AI news November 2025"
        """
        query_lower = query.lower()
        
        # "last night" / "yesterday"
        if "last night" in query_lower or "yesterday" in query_lower:
            date = (datetime.now() - timedelta(days=1)).strftime("%B %d, %Y")
            return f"{query} {date}"
        
        # "today" / "this morning"
        if "today" in query_lower or "this morning" in query_lower:
            date = datetime.now().strftime("%B %d, %Y")
            return f"{query} {date}"
        
        # "this week"
        if "this week" in query_lower:
            date = datetime.now().strftime("%B %Y")
            return f"{query} {date}"
        
        # "recent" / "latest" / "current"
        if any(word in query_lower for word in ["recent", "latest", "current"]):
            month_year = datetime.now().strftime("%B %Y")
            return f"{query} {month_year}"
        
        # No enhancement needed
        return query
    
    @staticmethod
    def enhance_sports_query(query: str) -> str:
        """
        Enhance sports queries with result-focused keywords.
        
        Examples:
        - "Who won NFL game?" → "Who won NFL game? final score result"
        - "Lakers game" → "Lakers game score result recap"
        """
        query_lower = query.lower()
        
        # Already has result indicators
        if any(word in query_lower for word in ["score", "result", "final", "recap", "winner"]):
            return query
        
        # Sports query missing result indicators
        sports_keywords = ["nfl", "nba", "mlb", "nhl", "game", "match", "fight"]
        if any(word in query_lower for word in sports_keywords):
            return f"{query} score result"
        
        return query
```

**Use in firecrawl_service.py:**
```python
async def search_web(query: str, num_results: int = 5) -> Dict:
    """Search the web with enhanced queries."""
    
    # Enhance query for better results
    enhanced_query = QueryEnhancer.enhance_temporal_query(query)
    enhanced_query = QueryEnhancer.enhance_sports_query(enhanced_query)
    
    if enhanced_query != query:
        logger.info(f"[ENHANCE] '{query}' → '{enhanced_query}'")
    
    # Call Firecrawl with enhanced query
    response = await httpx_client.post(
        f"{FIRECRAWL_BASE_URL}/search",
        json={"query": enhanced_query, "limit": num_results},
        headers={"Authorization": f"Bearer {FIRECRAWL_API_KEY}"},
        timeout=30.0
    )
    # ...
```

---

### Phase 3: Simplify or Remove RecencyValidator

#### Option A: Remove Entirely (Recommended if search quality improves)
**File:** `/app/services/recency_validator.py`

**Action:** Delete or archive. With better search queries, aggressive filtering isn't needed.

**Update chat.py:** Remove all references to RecencyValidator.

#### Option B: Keep But Simplify (If you want defense-in-depth)
**File:** `/app/services/recency_validator.py`

**Simplify to:**
```python
class RecencyValidator:
    """Lightweight validation - only filter obviously stale results."""
    
    TRUSTED_DOMAINS = {"espn.com", "nfl.com", "nba.com", "cnn.com", "bbc.com", "nytimes.com"}
    
    @staticmethod
    def filter_stale_results(results: List[Dict], max_age_hours: int = 36) -> Tuple[List, List]:
        """
        Lightweight filtering:
        1. Keep results from trusted domains (assume fresh)
        2. Keep results with game info in title
        3. Only filter if date is OLD (>36h ago)
        """
        fresh = []
        stale = []
        
        cutoff = datetime.now() - timedelta(hours=max_age_hours)
        
        for result in results:
            # Trust ESPN, NFL.com, etc.
            domain = urlparse(result.get("url", "")).netloc.replace("www.", "")
            if domain in RecencyValidator.TRUSTED_DOMAINS:
                fresh.append(result)
                continue
            
            # Keep results with obvious game info
            title = result.get("title", "").lower()
            if any(pattern in title for pattern in ["def.", "defeated", "beat", "final score", "vs", "recap"]):
                fresh.append(result)
                continue
            
            # Only filter if we KNOW it's old
            pub_date = result.get("publishedDate")
            if pub_date:
                try:
                    date = datetime.fromisoformat(pub_date.replace("Z", "+00:00"))
                    if date < cutoff:
                        stale.append(result)
                    else:
                        fresh.append(result)
                except:
                    fresh.append(result)  # If parsing fails, keep it
            else:
                fresh.append(result)  # No date? Keep it (don't filter blindly)
        
        return fresh, stale
```

---

### Phase 4: Update Configuration

#### 4.1 Change Default Model
**File:** `/app/core/config.py` or environment variables

**Current:**
```python
COORDINATOR_MODEL = "openrouter/polaris-alpha"
```

**Update to:**
```python
COORDINATOR_MODEL = "openrouter/claude-3.5-sonnet"
# OR
COORDINATOR_MODEL = "openrouter/gpt-4o"
```

**Rationale:** 
- Polaris Alpha is optimized for routing, not reasoning
- Claude 3.5 Sonnet or GPT-4o are better for actual user-facing responses
- They have excellent native tool calling capabilities

---

#### 4.2 Update System Prompt
**File:** `/app/prompts/system_prompts.py` (or wherever system prompt lives)

**Remove all meta-router references:**
- Remove "[META]" sections
- Remove "meta-router decision" instructions
- Remove forced tool calling explanations

**Simplify to:**
```python
SYSTEM_PROMPT = """You are Margot, an intelligent AI assistant with powerful capabilities:

1. **Web Search** - Access current information from the internet
2. **Local File Access** - Read, analyze, and manage files on the user's computer

## When Search Results Are Available

When you call search_web() and receive results:
- Extract specific data (scores, prices, dates, names) from the snippets
- Provide direct answers based on the search results
- If results are unclear, say "Based on the search: [what you found]"
- NEVER say "I don't have access to..." when you just received search results

## Tool Selection Principles

You have multiple tools available. Use your judgment to:
- Call search_web for current events, news, sports, stocks after April 2024
- Call file tools when user mentions paths or "my files/code/project"
- Call multiple tools if needed (search, then analyze file, etc.)
- Answer directly for general knowledge (no tools needed)

The tool descriptions provide detailed guidance on when to use each tool.

## Response Quality

- Be direct and concise
- Extract key information from tool results
- Provide specific data points (names, numbers, dates)
- If tool results don't contain the answer, say so clearly

Current date: {current_date}
User location: {user_location}
"""
```

---

## 🧪 Testing Procedures

### Test 1: Temporal Queries (Should auto-search)
```bash
# Query 1: Last night's game
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "Who won the NFL game last night?"}],
    "stream": false
  }'

# Expected:
# - Model calls search_web() automatically
# - Query enhanced with date: "Who won the NFL game last night? November 11, 2025"
# - Firecrawl returns game-specific articles
# - Model extracts score: "The Eagles defeated the Packers 27-20"
# - Response time: <2 seconds

# Query 2: Today's weather
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "What'\''s the weather in San Francisco today?"}],
    "stream": false
  }'

# Expected:
# - Model calls search_web() automatically
# - Query enhanced: "What's the weather in San Francisco today? November 12, 2025"
# - Returns specific temperature/conditions
# - Response time: <2 seconds
```

### Test 2: General Knowledge (Should NOT search)
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "What is the capital of France?"}],
    "stream": false
  }'

# Expected:
# - Model does NOT call search_web
# - Answers directly: "Paris"
# - Response time: <1 second (no tool calls)
```

### Test 3: Historical Query (Should NOT search)
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "Who won Super Bowl 2020?"}],
    "stream": false
  }'

# Expected:
# - Model does NOT call search_web (historical query)
# - Answers directly: "Kansas City Chiefs defeated the 49ers 31-20"
# - Response time: <1 second
```

### Test 4: Local Files (Should call file tools)
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "List files in /Users/patrickkidwell/Desktop/Margot"}],
    "stream": false
  }'

# Expected:
# - Model calls list_directory() automatically
# - Returns file listing
# - Does NOT call search_web
```

### Test 5: Multi-Tool (Should call both)
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "Search for FastAPI best practices, then check my backend code"}],
    "stream": false
  }'

# Expected:
# - Model calls search_web("FastAPI best practices")
# - Model calls list_directory() + read_file() for backend
# - Compares practices to user's code
# - Response time: 2-4 seconds (multiple tool calls)
```

---

## 📊 Success Metrics

### Performance Improvements
- [ ] **Response time reduced 40-60%**: 3-5s → 1-2s for single tool call queries
- [ ] **API calls reduced 50%**: 2 calls → 1 call per request (removed meta-router)
- [ ] **Cost reduced ~50%**: Half the LLM API calls

### Quality Improvements  
- [ ] **Temporal queries return specific data**: "Eagles beat Packers 27-20" instead of "I can't see..."
- [ ] **Zero unnecessary searches**: General knowledge answered directly
- [ ] **Multi-tool queries work seamlessly**: Search + file analysis in one request

### Reliability Improvements
- [ ] **Fewer failure points**: 2 → 1 LLM call (simpler error handling)
- [ ] **Better search results**: Query enhancement provides context
- [ ] **Organic tool selection**: Model decides naturally (no forced calling)

---

## 🚨 Critical Notes

### Why This Works

**Modern LLMs are REALLY GOOD at tool calling:**
- GPT-4, Claude 3.5, and other 2024+ models have been trained specifically for tool use
- They understand when to call tools from descriptions alone
- They can call multiple tools in sequence
- They don't need a meta-router to "help them decide"

**The meta-router was solving a problem that doesn't exist anymore:**
- Useful for GPT-3.5 or older models (2023 and earlier)
- Unnecessary for GPT-4, Claude 3+, Gemini 1.5+ (2024+)
- Adds latency and complexity without benefit

**Better tool descriptions > Meta-router:**
- Comprehensive descriptions with examples
- Clear "when to use" / "when NOT to use" guidance
- Let the model's native capabilities shine

### Common Mistakes to Avoid

**DON'T:**
- ❌ Force tool_choice="required" (let model decide with "auto")
- ❌ Filter tools based on query type (give model ALL tools)
- ❌ Over-filter search results (fix queries instead)
- ❌ Use Polaris Alpha for user-facing responses (use Claude/GPT-4)

**DO:**
- ✅ Write excellent tool descriptions with examples
- ✅ Use tool_choice="auto" and trust the model
- ✅ Enhance queries BEFORE searching (not filter AFTER)
- ✅ Use Claude 3.5 Sonnet or GPT-4o for actual responses

---

## 📝 Files to Modify

### Delete/Archive:
- `/app/services/meta_router.py` - No longer needed

### Major Changes:
- `/app/routers/chat.py` - Remove meta-router, simplify tool calling
- `/app/services/firecrawl_service.py` - Add query enhancement
- `/app/core/config.py` - Update default model to Claude 3.5 Sonnet

### Optional Changes:
- `/app/services/recency_validator.py` - Simplify or remove entirely
- `/app/prompts/system_prompts.py` - Remove meta-router references

### New Files:
- `/app/services/query_enhancer.py` - Temporal query enhancement (optional separate file)

---

## 🎯 Implementation Order

1. **Start:** Backup current code (git commit)
2. **Phase 1:** Remove meta-router from chat.py (~45 min)
3. **Test:** Verify tool calling still works
4. **Phase 2:** Add query enhancement (~30 min)
5. **Test:** Verify better search results
6. **Phase 3:** Simplify RecencyValidator (~15 min)
7. **Test:** Run full test suite
8. **Phase 4:** Update config and prompts (~15 min)
9. **Test:** End-to-end validation with 10+ queries
10. **Deploy:** Push to production

**Total time:** 2-3 hours including testing

---

## 🚀 Expected Outcome

After implementation, Margot will:

✅ **Respond faster** (1-2s vs 3-5s)  
✅ **Use tools intelligently** (organic decisions vs forced)  
✅ **Return better results** (enhanced queries vs generic)  
✅ **Cost less to run** (1 LLM call vs 2)  
✅ **Be easier to debug** (simpler architecture)  
✅ **Match industry standards** (same pattern as ChatGPT)

This is the **correct architecture** that production AI applications use in 2024-2025.

---

## 📚 References

- OpenAI Function Calling: https://platform.openai.com/docs/guides/function-calling
- Anthropic Tool Use: https://docs.anthropic.com/en/docs/tool-use
- OpenRouter Tool Calling: https://openrouter.ai/docs/tools

**All three use the same pattern:** Single model call, comprehensive tool descriptions, tool_choice="auto".

No meta-routers. No forced calling. Just well-designed tools and capable models.
