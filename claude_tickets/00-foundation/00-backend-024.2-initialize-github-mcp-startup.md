# Backend-024.2: Initialize GitHub MCP on Backend Startup

**Status**: Ready for Implementation  
**Priority**: High (Blocker)
**Estimated Time**: 10 minutes  
**Dependencies**: Backend-024.1 (npx PATH fix - completed)

## Problem

GitHub MCP client exists but **never gets initialized** during backend startup:

- ✅ `github_client.py` created
- ✅ `get_all_available_tools()` tries to load GitHub tools
- ❌ **Backend startup doesn't initialize GitHub MCP**
- ❌ **No logs showing "GitHub MCP initialized"**

**Result**: Margot says "I don't have GitHub MCP access" because tools never load.

## Solution

Add GitHub MCP initialization to the backend's `lifespan` manager (same pattern as Desktop Commander).

## Implementation

**File**: `/app/main.py`

**Find** the lifespan function (around line 17):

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
        logger.info(f"   ✓ {origin}")
    if settings.allow_all_localhost:
        logger.info(f"   ✓ All localhost/* origins (allow_all_localhost=True)")
    yield
    logger.info("Shutting down Margot backend server...")
```

**Replace with**:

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
        logger.info(f"   ✓ {origin}")
    if settings.allow_all_localhost:
        logger.info(f"   ✓ All localhost/* origins (allow_all_localhost=True)")
    
    # Initialize MCP clients
    logger.info("[MCP] Initializing MCP clients...")
    
    # Initialize Desktop Commander
    try:
        from app.mcp.desktop_commander_client import get_desktop_commander_client
        dc_client = await get_desktop_commander_client()
        logger.info(f"[MCP] ✅ Desktop Commander initialized ({len(dc_client.available_tools)} tools)")
    except Exception as e:
        logger.warning(f"[MCP] ⚠️  Desktop Commander failed: {e}")
    
    # Initialize GitHub MCP
    try:
        from app.mcp.github_client import get_github_client
        github_client = await get_github_client()
        logger.info(f"[MCP] ✅ GitHub MCP initialized ({len(github_client.available_tools)} tools)")
    except Exception as e:
        logger.warning(f"[MCP] ⚠️  GitHub MCP failed: {e}")
    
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
```

## Testing

After implementation, restart backend:

```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Expected logs**:

```
Starting Margot backend server...
Server: 127.0.0.1:8000
Environment: development
Coordinator Model: openrouter/polaris-alpha
[CORS] CORS Configuration:
   ✓ tauri://localhost
   ✓ http://localhost:1420
   ✓ All localhost/* origins (allow_all_localhost=True)
[MCP] Initializing MCP clients...
Initializing Desktop Commander MCP client...
Desktop Commander initialized with 25 tools
[MCP] ✅ Desktop Commander initialized (25 tools)
Initializing GitHub MCP client...
Using npx at: /opt/homebrew/bin/npx
✅ GitHub MCP server initialized
Discovered 26 GitHub tools
[MCP] ✅ GitHub MCP initialized (26 tools)
[ROUTES] Registered routes...
```

## Then Test with Margot

Ask Margot:
```
"Use GitHub MCP to check which repos I have starred"
```

**Expected behavior**:
1. Meta-router detects GitHub query
2. Loads GitHub tools (already initialized!)
3. LLM calls `github_list_starred` or similar
4. Returns your starred repos

## Success Criteria

- ✅ Backend logs show "[MCP] ✅ GitHub MCP initialized (26 tools)"
- ✅ Both Desktop Commander AND GitHub tools available
- ✅ Margot can route to GitHub tools
- ✅ "Check starred repos" query works
- ✅ Clean shutdown closes both MCP connections

## Why This Works

**Before**: GitHub MCP client was created but never initialized
- Code existed but wasn't called
- Tools never loaded into registry
- Margot didn't know GitHub tools existed

**After**: GitHub MCP initialized on backend startup
- Client connects during lifespan startup
- Tools registered before first request
- Margot has access to all 26 GitHub tools
- Proper cleanup on shutdown

## Notes

- This follows the same pattern as Desktop Commander
- Initialization happens once at startup (not per-request)
- Failures are graceful (logged warnings, backend continues)
- Proper cleanup prevents resource leaks
- Startup logs clearly show which MCP clients loaded successfully
