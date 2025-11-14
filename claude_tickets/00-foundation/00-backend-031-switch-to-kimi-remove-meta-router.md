# Backend-031: Switch to Kimi Direct API + Remove Meta-Router

## Problem
Current architecture makes **3 LLM queries per tool-using request**:
1. Meta-router (Polaris Alpha) - decides which tools to load
2. Main model - decides which tool to call
3. Main model - synthesizes response from tool result

**Cost impact:**
- 100 user requests/day = 300 LLM queries/day
- Meta-router adds 33% overhead
- Using OpenRouter instead of cheaper Kimi Direct

## Solution
1. **Remove meta-router** - let Kimi K2 self-route to tools
2. **Switch to Kimi Direct API** - 2.5-4.7x cheaper than OpenRouter
3. **Simplify to 2 queries per request** - 33% cost reduction

**Result:**
- 100 user requests/day = 200 LLM queries/day (down from 300)
- Monthly cost: $13.43 (down from $20.15 with meta-router)
- Simpler architecture, fewer failure points

---

## Implementation

### Step 1: Update LLM Service to Support Kimi Direct

**File:** `/margot-backend/app/services/llm_service.py`

**Current:**
```python
def __init__(self):
    self.client = AsyncOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=settings.openrouter_api_key,
        default_headers={
            "HTTP-Referer": settings.openrouter_site_url,
            "X-Title": settings.openrouter_app_name,
        }
    )
```

**Replace with:**
```python
def __init__(self):
    # Use Kimi Direct for main completions (cheaper + better)
    self.client = AsyncOpenAI(
        base_url="https://api.moonshot.ai/v1",
        api_key=settings.moonshot_api_key,
    )
```

**Note:** The Moonshot API is OpenAI-compatible, so no other changes needed in LLMService!

---

### Step 2: Update Config Settings

**File:** `/margot-backend/app/config.py`

**Add:**
```python
class Settings(BaseSettings):
    # Existing settings...
    openrouter_api_key: str  # Keep for now (fallback)
    moonshot_api_key: str    # NEW - for Kimi Direct
    
    # Update default model
    coordinator_model: str = "moonshot-v1-32k"  # Kimi K2 model name
```

**Verify `.env` has:**
```bash
MOONSHOT_API_KEY=sk-your-new-key-here
```

---

### Step 3: Remove Meta-Router from Chat Flow

**File:** `/margot-backend/app/routers/chat.py`

#### 3A: Remove meta-router import and initialization

**Delete these lines (~line 50-58):**
```python
# Initialize meta-router with diagnostic logging
try:
    meta_router = MetaRouter()
    logger.info("[OK] Meta-router initialized successfully")
    logger.info(f"   Meta-router type: {type(meta_router)}")
except Exception as e:
    logger.error(f"[ERROR] Meta-router initialization failed: {e}")
    import traceback
    traceback.print_exc()
    raise
```

#### 3B: Simplify get_tools_for_query()

**Replace entire function (~line 130-240) with:**

```python
async def get_tools_for_query(
    query: str,
    conversation_history: list[dict]
) -> tuple[list[dict], Optional[str]]:
    """
    Load relevant tools based on simple keyword detection.
    No meta-router needed - let Kimi K2 self-route.
    """
    logger.info(f"[CALL] get_tools_for_query() CALLED with query: {query[:80]}...")
    
    tools = []
    query_lower = query.lower()
    
    # Simple keyword-based tool loading
    needs_search = any(kw in query_lower for kw in [
        '2024', '2025', 'latest', 'recent', 'current', 
        'today', 'now', 'election', 'stock', 'price'
    ])
    
    needs_files = any(kw in query_lower for kw in [
        '/users/', '~/', 'file', 'directory', 'my code',
        'my project', 'my desktop'
    ])
    
    needs_github = any(kw in query_lower for kw in [
        'github', 'repo', 'repository', 'pull request', 'pr'
    ])
    
    needs_gcloud = any(kw in query_lower for kw in [
        'revenue', 'analytics', 'traffic', 'conversions',
        'search console', 'merchant center', 'ga4', 'gsc', 'gmc',
        'gate depot', 'light exports'
    ])
    
    # Load web search tool
    if needs_search:
        tools.append(SEARCH_TOOL)
        logger.info(f"   - Loaded: 1 web search tool")
    
    # Load Desktop Commander tools
    if needs_files:
        try:
            from app.mcp.desktop_commander_client import get_desktop_commander_client
            dc_client = await get_desktop_commander_client()
            dc_tools = dc_client.get_tools_for_llm()
            tools.extend(dc_tools)
            logger.info(f"   - Loaded: {len(dc_tools)} Desktop Commander tools")
        except Exception as e:
            logger.warning(f"Could not load Desktop Commander tools: {e}")
    
    # Load GitHub tools
    if needs_github:
        try:
            from app.mcp.github_client import get_github_client
            github_client = await get_github_client()
            github_tools = github_client.get_tools_for_llm()
            tools.extend(github_tools)
            logger.info(f"   - Loaded: {len(github_tools)} GitHub tools")
        except Exception as e:
            logger.warning(f"Could not load GitHub tools: {e}")
    
    # Load Google Cloud tools (with smart filtering)
    if needs_gcloud:
        try:
            from app.mcp.google_cloud_client import get_google_cloud_client
            gcloud_client = await get_google_cloud_client()
            all_gcloud_tools = gcloud_client.get_tools_for_llm()
            
            # Detect specific service
            is_gsc = any(kw in query_lower for kw in [
                'search console', 'gsc', 'search queries', 
                'search performance', 'top queries'
            ])
            is_ga4 = any(kw in query_lower for kw in [
                'analytics', 'ga4', 'traffic', 'revenue',
                'conversions', 'sessions', 'users'
            ])
            is_gmc = any(kw in query_lower for kw in [
                'merchant', 'gmc', 'products', 'product feed'
            ])
            
            # Filter tools by service
            filtered_tools = []
            for tool in all_gcloud_tools:
                tool_name = tool["function"]["name"]
                
                if (is_ga4 and "_ga4_" in tool_name) or \
                   (is_gsc and "_gsc_" in tool_name) or \
                   (is_gmc and "_gmc_" in tool_name) or \
                   tool_name in ["gcloud_summary", "gcloud_find_ga4_property",
                                "gcloud_find_gsc_site", "gcloud_find_gmc_account"]:
                    filtered_tools.append(tool)
            
            tools.extend(filtered_tools if filtered_tools else all_gcloud_tools)
            logger.info(f"   - Loaded: {len(filtered_tools)}/{len(all_gcloud_tools)} Google Cloud tools")
            
        except RuntimeError as e:
            logger.warning(f"Google Cloud not authenticated: {e}")
        except Exception as e:
            logger.warning(f"Could not load Google Cloud tools: {e}")
    
    # Determine tool_choice
    if not tools:
        tool_choice = None  # No tools loaded
    else:
        # Let Kimi K2 decide when to use tools (smart model!)
        tool_choice = "auto"
    
    logger.info(f"[TARGET] Tools selected: {len(tools)} total | tool_choice: {tool_choice}")
    return tools, tool_choice
```

**Key changes:**
- ❌ Removed meta_router.select_tools() call
- ✅ Simple keyword detection (faster, no LLM query)
- ✅ tool_choice="auto" - let Kimi K2 decide
- ✅ Only 2 LLM queries total instead of 3

#### 3C: Remove meta_router.py file

**Delete:** `/margot-backend/app/services/meta_router.py`

This file is no longer needed.

---

### Step 4: Update System Prompt for Self-Routing

**File:** `/margot-backend/prompts/coordinator.txt`

**Add at the top (after MODEL INFO section):**

```
## TOOL USAGE PHILOSOPHY
You have access to powerful tools. Use them intelligently:
- **Don't overthink** - if a query needs current info, call search_web
- **Don't hesitate** - if a query mentions analytics/revenue, call Google Cloud tools
- **Don't ask permission** - just use the tools when appropriate
- **You're smart** - trust your judgment on when tools are needed
```

This gives Kimi K2 confidence to self-route without needing a meta-router.

---

## Testing

### Test 1: Revenue Query (Google Cloud)
```
User: "Show me Gate Depot revenue from November 1-12, 2025"

Expected:
✅ Loads 9 GA4 tools (keyword: "revenue")
✅ Calls gcloud_run_ga4_report with tool_choice="auto"
✅ Synthesizes response
✅ Total: 2 LLM queries (down from 3)
```

### Test 2: Web Search Query
```
User: "Who won the election yesterday?"

Expected:
✅ Loads 1 search tool (keywords: "election", "yesterday")
✅ Calls search_web with tool_choice="auto"
✅ Synthesizes response
✅ Total: 2 LLM queries (down from 3)
```

### Test 3: Direct Answer (No Tools)
```
User: "What is the capital of France?"

Expected:
✅ Loads 0 tools (no keywords matched)
✅ Answers directly without tools
✅ Total: 1 LLM query (down from 2)
```

### Test 4: File Operations
```
User: "List files in /Users/patrickkidwell/Desktop/Margot"

Expected:
✅ Loads Desktop Commander tools (keyword: "/Users/")
✅ Calls list_directory with tool_choice="auto"
✅ Synthesizes response
✅ Total: 2 LLM queries (down from 3)
```

---

## Cost Impact

**Before (with meta-router + OpenRouter):**
- 100 user requests/day = 300 LLM queries/day
- Cost: ~$20.15/month

**After (Kimi Direct, no meta-router):**
- 100 user requests/day = 200 LLM queries/day (33% reduction)
- Cost: ~$13.43/month (33% reduction)

**At 1,000 user requests/day:**
- Before: $201.50/month
- After: $134.34/month
- **Savings: $67.16/month = $806/year**

---

## Rollback Plan

If Kimi K2 performs poorly at self-routing:

1. Keep Kimi Direct API (it's cheaper regardless)
2. Re-add simple pattern matching for tool_choice="required" on specific queries
3. Don't revert to meta-router (adds cost and latency)

**Alternative:** Use tool_choice="required" for queries matching specific patterns:
```python
# Force tool use for these patterns
force_tool_patterns = ['revenue', 'analytics', 'election', 'stock price']
if any(p in query_lower for p in force_tool_patterns):
    tool_choice = "required"
else:
    tool_choice = "auto"
```

---

## Success Criteria

✅ LLM queries reduced from 3 → 2 per tool-using request
✅ Monthly costs reduced by ~33%
✅ All test queries work correctly
✅ No degradation in tool calling accuracy
✅ Faster response times (1 less LLM query = lower latency)

---

**Priority:** HIGH
**Impact:** 33% cost reduction + simpler architecture
**Risk:** LOW (Kimi K2 is smart enough to self-route)
