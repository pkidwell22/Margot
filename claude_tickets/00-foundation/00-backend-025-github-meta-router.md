# Backend-025: Add GitHub to Meta-Router and Tool Loading

**Status**: Ready for Implementation  
**Priority**: HIGH (blocks GitHub MCP functionality)  
**Estimated Time**: 30-45 minutes

---

## Problem

GitHub MCP tools are initialized on startup (26 tools available), but the meta-router and chat router don't know how to select/load them.

**Current flow**:
```
User: "Use GitHub MCP to check my starred repos"
  ↓
Meta-router: Returns ["FILE_SYSTEM"] (doesn't recognize GitHub queries)
  ↓  
Chat router: Loads only Desktop Commander tools
  ↓
LLM: Says "I don't have GitHub MCP access"
```

---

## Solution

### Part 1: Update Meta-Router to Recognize GitHub Queries

**File**: `/app/services/meta_router.py`

**Update META_ROUTER_PROMPT** (lines 13-42):

```python
META_ROUTER_PROMPT = """You are a tool selection specialist. Given a user query and conversation context, determine which tools are needed.

Available tool categories:
- WEB_SEARCH: For current events, news, prices, anything after April 2024
- FILE_SYSTEM: For local files, code analysis, file operations, terminal commands
- GITHUB: For GitHub operations, code search, repository management
- NONE: For general knowledge, math, casual conversation

Rules:
1. WEB_SEARCH if:
   - Query mentions dates (2024, 2025, "latest", "recent")
   - Query asks about events, elections, sports results, news
   - Query asks for current prices, stocks, weather
   - User explicitly requests search ("search for", "look up", "find out")

2. FILE_SYSTEM if:
   - Query contains file paths (/Users/..., ~/..., C:\\...)
   - Query mentions "my files", "my code", "my project", "my desktop"
   - Query says "read", "list", "analyze", "look at" + files/code
   - Query asks to run commands or scripts

3. GITHUB if:
   - Query mentions "GitHub", "repo", "repository", "pull request", "PR"
   - Query asks about "starred repos", "my repos", "GitHub code"
   - Query says "search GitHub", "find on GitHub", "GitHub MCP"
   - Query asks to create/update repos, issues, PRs
   - User explicitly says "use GitHub MCP" or "check GitHub"

4. NONE if:
   - General knowledge (capitals, history, science)
   - Math calculations
   - Casual conversation ("hi", "hello", "how are you")
   - Explanations of concepts

You can select multiple categories if needed (e.g., GITHUB + WEB_SEARCH).

Respond with ONLY a JSON object (no markdown, no code blocks):
{
  "tools": ["GITHUB"],
  "confidence": 0.95,
  "reasoning": "User explicitly requested GitHub MCP to check starred repos"
}"""
```

**Update _fallback_routing** (lines 180-205):

```python
def _fallback_routing(self, query: str) -> Dict[str, Any]:
    """Fallback to simple pattern matching if LLM routing fails."""
    logger.warning(f"Using fallback routing for: {query[:50]}...")
    
    query_lower = query.lower()
    tools = []
    
    # Check for GitHub indicators
    github_patterns = [
        'github', 'repo', 'repository', 'pull request', 'pr',
        'starred', 'my repos', 'github mcp', 'github code',
        'create repo', 'search github', 'github issues'
    ]
    if any(p in query_lower for p in github_patterns):
        tools.append("GITHUB")
    
    # Check for web search indicators
    web_patterns = [
        '2024', '2025', '2026',
        'latest', 'recent', 'current', 'now', 'today',
        'search', 'look up', 'find out',
        'election', 'news', 'price', 'stock'
    ]
    if any(p in query_lower for p in web_patterns):
        tools.append("WEB_SEARCH")
    
    # Check for file system indicators
    import re
    file_path_patterns = [
        r'/[Uu]sers/\w+',
        r'~/[\w/]+',
        r'C:\\',
        r'D:\\',
    ]
    
    has_file_path = any(re.search(pattern, query) for pattern in file_path_patterns)
    
    file_patterns = ['my file', 'my code', 'my project', 'my desktop', 'my backend', 
                    'read file', 'list directory', 'look at']
    has_file_mention = any(p in query_lower for p in file_patterns)
    
    if has_file_path or has_file_mention:
        tools.append("FILE_SYSTEM")
    
    if not tools:
        tools = ["NONE"]
    
    return {
        "tools": tools,
        "confidence": 0.5,
        "reasoning": "Fallback pattern matching (meta-router failed)"
    }
```

---

### Part 2: Update Chat Router to Load GitHub Tools

**File**: `/app/routers/chat.py`

**Add GitHub tool loading** (after line 167):

```python
# Load requested tool categories
if "WEB_SEARCH" in tool_categories:
    tools.append(SEARCH_TOOL)
    logger.info("   Loaded: Web Search tool")

if "FILE_SYSTEM" in tool_categories:
    try:
        dc_client = await get_desktop_commander_client()
        dc_tools = dc_client.get_tools_for_llm()
        tools.extend(dc_tools)
        logger.info(f"   - Loaded: {len(dc_tools)} Desktop Commander tools")
    except Exception as e:
        logger.warning(f"Could not load Desktop Commander tools: {e}")

# NEW: Load GitHub tools if requested
if "GITHUB" in tool_categories:
    try:
        from app.mcp.github_client import get_github_client
        github_client = await get_github_client()
        github_tools = github_client.get_tools_for_llm()
        tools.extend(github_tools)
        logger.info(f"   - Loaded: {len(github_tools)} GitHub tools")
    except Exception as e:
        logger.warning(f"Could not load GitHub tools: {e}")
```

---

## Testing

### Test 1: GitHub-Specific Query

**Query**: "Use GitHub MCP to check my starred repos"

**Expected logs**:
```
[META] Meta-router analyzing: Use GitHub MCP to check my starred repos
[OK] Meta-router: ['GITHUB'] (confidence: 0.95)
   - Reasoning: User explicitly requested GitHub MCP
[TARGET] Tools selected: 26 total | tool_choice: required
   - Loaded: 26 GitHub tools
```

**Expected response**: Margot calls a GitHub MCP tool to fetch starred repos

---

### Test 2: GitHub + Web Search

**Query**: "Search GitHub for the most popular FastAPI projects in 2025"

**Expected logs**:
```
[META] Meta-router: ['GITHUB', 'WEB_SEARCH'] (confidence: 0.90)
[TARGET] Tools selected: 27 total
   - Loaded: Web Search tool
   - Loaded: 26 GitHub tools
```

---

### Test 3: Fallback Pattern Matching

Stop the backend, test with meta-router failure:

**Query**: "Show me my GitHub starred repositories"

**Expected**:
```
[WARNING] Using fallback routing
[OK] Fallback: ['GITHUB'] (confidence: 0.5)
```

---

## Success Criteria

✅ **Meta-router recognizes GitHub queries**  
✅ **Chat router loads GitHub tools when "GITHUB" category selected**  
✅ **Margot can call GitHub MCP tools**  
✅ **Backend logs show GitHub tools loaded**  
✅ **User can ask GitHub questions and get results**

---

## Implementation Steps

1. **Update meta_router.py**:
   - Add GITHUB to META_ROUTER_PROMPT categories
   - Add GitHub detection rules
   - Add GitHub patterns to _fallback_routing()

2. **Update chat.py**:
   - Add GitHub tool loading block after FILE_SYSTEM block
   - Import get_github_client
   - Add error handling

3. **Restart backend and test**

4. **Verify logs show GitHub tools loaded for GitHub queries**

---

## Notes

- GitHub tools are ALREADY initialized on startup (26 tools)
- This ticket just makes them SELECTABLE by the meta-router
- No changes to GitHub MCP client needed - it's working perfectly!
