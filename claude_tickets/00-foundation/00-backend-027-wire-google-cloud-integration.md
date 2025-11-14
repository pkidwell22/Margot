# Backend-027: Wire Google Cloud MCP Integration into Margot

## Status
- **Status**: Ready for Implementation
- **Priority**: HIGH - Blocks Google Cloud usage
- **Estimated Time**: 45 minutes
- **Assignee**: Claude Code
- **Depends On**: Backend-026 (Google Cloud MCP client exists), Backend-026a (OAuth fix)

## Problem

Patrick completed OAuth authentication successfully, but when he asked Margot to access his Google Analytics data, she responded:

> "I don't have direct API-level access to your Google Analytics account"

**Root Causes:**

1. ❌ **Google Cloud MCP not initialized on startup**
   ```
   ✅ Desktop Commander initialized (25 tools)
   ✅ GitHub MCP initialized (26 tools)
   ❌ Google Cloud MCP - MISSING
   ```

2. ❌ **Google Cloud tools not loaded in chat router**
   - Meta-router has GOOGLE_CLOUD category ✅
   - Chat router doesn't load Google Cloud tools ❌

3. ❌ **Margot doesn't know she has Google Cloud access**
   - System prompt needs to tell her about GA4/GSC/GMC tools

## Solution

Wire the existing Google Cloud MCP client into:
1. Startup lifecycle (main.py)
2. Chat router tool loading (chat.py)
3. System prompt (tell Margot about her capabilities)

## Technical Implementation

### 1. Add Google Cloud to Startup

**File**: `/app/main.py`

**In the `lifespan` function, add Google Cloud initialization after GitHub:**

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for FastAPI application."""
    logger.info("Starting Margot backend server...")
    logger.info(f"Server: {settings.api_host}:{settings.api_port}")
    logger.info(f"Environment: {settings.environment}")
    logger.info(f"Coordinator Model: {settings.coordinator_model}")
    logger.info("[CORS] CORS Configuration:")
    for origin in settings.cors_origins:
        logger.info(f"   {origin}")
    if settings.allow_all_localhost:
        logger.info(f"   All localhost/* origins (allow_all_localhost=True)")

    # Initialize MCP clients
    logger.info("[MCP] Initializing MCP clients...")

    # Initialize Desktop Commander
    try:
        from app.mcp.desktop_commander_client import get_desktop_commander_client
        dc_client = await get_desktop_commander_client()
        logger.info(f"[MCP] Desktop Commander initialized ({len(dc_client.available_tools)} tools)")
    except Exception as e:
        logger.warning(f"[MCP] Desktop Commander failed: {e}")

    # Initialize GitHub MCP
    try:
        from app.mcp.github_client import get_github_client
        github_client = await get_github_client()
        logger.info(f"[MCP] GitHub MCP initialized ({len(github_client.available_tools)} tools)")
    except Exception as e:
        logger.warning(f"[MCP] GitHub MCP failed: {e}")

    # Initialize Google Cloud MCP (NEW)
    try:
        from app.mcp.google_cloud_client import get_google_cloud_client
        from app.services.google_oauth import get_oauth_service
        
        oauth_service = get_oauth_service()
        
        if oauth_service.is_authenticated():
            gcloud_client = await get_google_cloud_client()
            logger.info(f"[MCP] Google Cloud initialized ({len(gcloud_client.available_tools)} tools)")
        else:
            logger.info("[MCP] Google Cloud not authenticated - run POST /api/auth/google/start")
    except Exception as e:
        logger.warning(f"[MCP] Google Cloud initialization failed: {e}")
        logger.info("[MCP] Google Cloud will be available after OAuth authentication")

    yield

    # Cleanup on shutdown
    logger.info("Shutting down Margot backend server...")

    # Close MCP connections
    try:
        from app.mcp.desktop_commander_client import close_desktop_commander_client
        await close_desktop_commander_client()
        logger.info("[MCP] Desktop Commander closed")
    except Exception as e:
        logger.warning(f"[MCP] Desktop Commander cleanup error: {e}")

    try:
        from app.mcp.github_client import close_github_client
        await close_github_client()
        logger.info("[MCP] GitHub MCP closed")
    except Exception as e:
        logger.warning(f"[MCP] GitHub MCP cleanup error: {e}")

    # Close Google Cloud MCP (NEW)
    try:
        from app.mcp.google_cloud_client import close_google_cloud_client
        await close_google_cloud_client()
        logger.info("[MCP] Google Cloud MCP closed")
    except Exception as e:
        logger.warning(f"[MCP] Google Cloud cleanup error: {e}")
```

**Key Points:**
- Check if user is authenticated before initializing
- Show helpful message if not authenticated
- Log number of tools discovered
- Add cleanup on shutdown

### 2. Add Google Cloud to Chat Router

**File**: `/app/routers/chat.py`

**Find the section that loads tools based on meta-router selection:**

Look for where it loads Desktop Commander and GitHub tools, then add Google Cloud loading:

```python
# Existing code (keep this):
# if "FILE_SYSTEM" in selected_tools:
#     dc_client = await get_desktop_commander_client()
#     ...
# if "GITHUB" in selected_tools:
#     github_client = await get_github_client()
#     ...

# Add after GitHub (NEW):
if "GOOGLE_CLOUD" in selected_tools:
    try:
        from app.mcp.google_cloud_client import get_google_cloud_client
        from app.services.google_oauth import get_oauth_service
        
        oauth_service = get_oauth_service()
        
        if oauth_service.is_authenticated():
            gcloud_client = await get_google_cloud_client()
            gcloud_tools = gcloud_client.get_tools_for_llm()
            tools.extend(gcloud_tools)
            logger.info(f"[GOOGLE_CLOUD] Loaded {len(gcloud_tools)} Google Cloud tools")
        else:
            # Not authenticated - add a special tool to prompt user
            tools.append({
                "type": "function",
                "function": {
                    "name": "prompt_google_cloud_auth",
                    "description": "User needs to authenticate with Google Cloud first. Call this to show authentication instructions.",
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": []
                    }
                }
            })
            logger.warning("[GOOGLE_CLOUD] Not authenticated - added auth prompt tool")
    except Exception as e:
        logger.error(f"[GOOGLE_CLOUD] Failed to load tools: {e}")
```

**Also add tool execution handling:**

Find where tool calls are executed (after the streaming completion), and add:

```python
# Existing code (keep this):
# elif tool_name.startswith("dc_"):
#     dc_client = await get_desktop_commander_client()
#     result = await dc_client.call_tool(tool_name, tool_args)
# elif tool_name.startswith("github_"):
#     github_client = await get_github_client()
#     result = await github_client.call_tool(tool_name, tool_args)

# Add after GitHub (NEW):
elif tool_name.startswith("gcloud_"):
    try:
        from app.mcp.google_cloud_client import get_google_cloud_client
        from app.services.google_oauth import get_oauth_service
        
        oauth_service = get_oauth_service()
        
        if oauth_service.is_authenticated():
            gcloud_client = await get_google_cloud_client()
            result = await gcloud_client.call_tool(tool_name, tool_args)
            tool_results.append(f"Google Cloud tool result:\n{result}")
        else:
            tool_results.append(
                "Error: Not authenticated with Google Cloud. "
                "Please authenticate first by calling POST /api/auth/google/start"
            )
    except Exception as e:
        logger.error(f"[GOOGLE_CLOUD] Tool execution failed: {e}")
        tool_results.append(f"Error executing Google Cloud tool: {str(e)}")
        
elif tool_name == "prompt_google_cloud_auth":
    tool_results.append(
        "To use Google Cloud tools (Analytics, Search Console, Merchant Center), "
        "please authenticate first:\n\n"
        "1. Call: POST /api/auth/google/start\n"
        "2. Complete OAuth flow in browser\n"
        "3. Then try your query again\n\n"
        "This is a one-time setup - tokens will be saved securely."
    )
```

### 3. Update System Prompt

**File**: `/app/routers/chat.py` (or wherever system prompt is defined)

**Add to system prompt to tell Margot about Google Cloud capabilities:**

Find the system prompt definition and add:

```python
SYSTEM_PROMPT = """You are Margot, an AI desktop assistant...

[EXISTING CONTENT ABOUT FILE_SYSTEM, GITHUB, ETC.]

**Google Cloud Tools** (if user is authenticated):
You have access to Google Analytics (GA4), Google Search Console (GSC), and Google Merchant Center (GMC):

GA4 Tools:
- gcloud_run_report: Run custom analytics reports with dimensions/metrics
- gcloud_list_properties: List all GA4 properties user has access to
- gcloud_get_top_pages: Get top-performing pages with traffic data
- More GA4 tools for traffic sources, user behavior, conversions

GSC Tools:
- gcloud_query_gsc_analytics: Get search performance data (clicks, impressions, CTR)
- gcloud_list_gsc_sites: List verified sites in Search Console
- gcloud_get_top_queries: Get top search queries for a site
- More GSC tools for pages, countries, devices

GMC Tools:
- gcloud_list_gmc_accounts: List Merchant Center accounts
- gcloud_list_gmc_products: List products in Merchant Center
- More GMC tools for product status, account health

**Using Google Cloud Tools:**
- When user asks about "my website traffic", "analytics", "conversions" → use GA4 tools
- When user asks about "search performance", "rankings", "top queries" → use GSC tools
- When user asks about "products", "merchant center" → use GMC tools
- GA4 property IDs are numeric (e.g., "341922028")
- GSC site URLs include protocol (e.g., "https://www.example.com/")
- Always use the GOOGLE_CLOUD tool category when relevant

**Important:**
- If tools start with "gcloud_", they require Google Cloud authentication
- If user is not authenticated, you'll get a special auth prompt tool
- Tell user to authenticate via POST /api/auth/google/start if needed
- After authentication, tools work automatically

[REST OF SYSTEM PROMPT...]
"""
```

## Implementation Steps

1. **Update main.py** (15 minutes)
   - [ ] Add Google Cloud initialization to lifespan
   - [ ] Add Google Cloud cleanup on shutdown
   - [ ] Test startup logs show Google Cloud

2. **Update chat.py** (20 minutes)
   - [ ] Add Google Cloud tool loading when GOOGLE_CLOUD selected
   - [ ] Add Google Cloud tool execution (gcloud_* prefix)
   - [ ] Add auth prompt tool for unauthenticated users
   - [ ] Update system prompt with Google Cloud capabilities

3. **Test End-to-End** (10 minutes)
   - [ ] Restart server
   - [ ] Verify Google Cloud initialized in logs
   - [ ] Ask Margot about analytics
   - [ ] Verify she uses Google Cloud tools

## Testing

### 1. Restart Backend
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Expected Logs:**
```
[MCP] Initializing MCP clients...
[MCP] Desktop Commander initialized (25 tools)
[MCP] GitHub MCP initialized (26 tools)
[MCP] Google Cloud initialized (XX tools)
  - GA4 tools: Y
  - GSC tools: Z
  - GMC tools: W
```

### 2. Check Authentication Status
```bash
curl http://localhost:8000/api/auth/google/status
# Should return: {"authenticated": true, "scopes": [...]}
```

### 3. Test with Margot

**Query 1: Check Analytics Property**
```
User: "Hey Margot, can you access my Google Analytics property 341922028 
      for www.gatedepot.com and tell me the revenue this month?"
```

**Expected Behavior:**
1. Meta-router selects: `["GOOGLE_CLOUD"]`
2. Chat router loads Google Cloud tools
3. Margot calls `gcloud_run_report` with property ID
4. Returns actual revenue data

**Query 2: Search Performance**
```
User: "What are my top search queries on Google for the last 30 days?"
```

**Expected Behavior:**
1. Meta-router selects: `["GOOGLE_CLOUD"]`
2. Margot asks which site URL (or uses domain from context)
3. Calls `gcloud_get_top_queries`
4. Returns top queries with clicks/impressions

### 4. Verify Tool Execution

Check logs for:
```
[META-ROUTER] Selected tools: ['GOOGLE_CLOUD'] (confidence: 0.95)
[GOOGLE_CLOUD] Loaded 15 Google Cloud tools
[GOOGLE_CLOUD] Calling tool: gcloud_run_report
[TOOL_RESULT] Google Cloud tool succeeded
```

## Success Criteria

- [ ] Server startup logs show "Google Cloud initialized (X tools)"
- [ ] Margot responds to analytics queries with confidence
- [ ] She uses `gcloud_*` tools instead of saying "I don't have access"
- [ ] GA4 property ID queries work (property_id parameter)
- [ ] GSC site URL queries work (site_url parameter)
- [ ] Tool execution returns real data from Google APIs
- [ ] Error handling works if not authenticated

## Example Interaction After Fix

**Before (Current - WRONG):**
```
User: "Show me revenue for GA4 property 341922028"
Margot: "I don't have direct API-level access to your Google Analytics account..."
```

**After (Fixed - CORRECT):**
```
User: "Show me revenue for GA4 property 341922028"
Margot: [Thinks: Need Google Analytics data]
       [Meta-router: Selects GOOGLE_CLOUD]
       [Loads gcloud_run_report tool]
       [Calls: gcloud_run_report(property_id="341922028", 
               start_date="2025-11-01", end_date="2025-11-12",
               metrics=["totalRevenue"])]
       "Based on your GA4 property 341922028 (www.gatedepot.com), 
        you've earned $X,XXX.XX in revenue from November 1-12, 2025."
```

## Files Modified

1. `/app/main.py` - Add Google Cloud initialization and cleanup
2. `/app/routers/chat.py` - Add tool loading, execution, and system prompt
3. No new files needed - just wiring existing code

## Notes

- The Google Cloud MCP client already exists and works ✅
- OAuth authentication already works ✅  
- Meta-router already knows about GOOGLE_CLOUD ✅
- We're just connecting the pieces together ✅

## Risk Assessment

**Low Risk:**
- No changes to existing functionality
- Only adding initialization and tool loading
- Similar pattern to GitHub integration
- Graceful fallback if not authenticated

**Rollback:** 
- Remove Google Cloud initialization from main.py
- Remove Google Cloud handling from chat.py
- Restart server
