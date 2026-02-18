# LOBSTER-02: Browser Lite — Always-Available Browser Tools

**Feature**: Unrestricted Computer Use  
**Priority**: P0  
**Est. Time**: 4-6 hours  
**Dependencies**: LOBSTER-01

---

## Problem

Browser tools are only available when the user explicitly toggles "Browser Control" mode via the globe icon in ChatInput.tsx. This means the coordinator cannot visit a URL, read a page, or interact with a website during normal conversation. The toggle was designed for heavy multi-step orchestration (LinkedIn apply, PageSpeed audits), but it also gates simple one-shot browser actions.

## Goal

Split browser capability into two tiers:
- **Browser Lite** (always available): Simple navigation, reading pages, basic interactions
- **Browser Full** (toggle required): Multi-step Ralph Loop orchestration with BrowserOrchestrator

## Architecture Review — Tool Assembly Path (February 16, 2026)

The tool assembly path has been fully traced. Here are the concrete injection points for Browser Lite:

**Registration:** `chat.py:initialize_tools_cache()` (line 627). Browser tools currently load at line 737 via `tool_definitions.get_browser_tools()`, which returns the single `browser_control` meta-tool. Browser Lite tools should be appended **after** this (around line 740), as a separate `get_browser_lite_tools()` call. Append the 6 individual tool dicts to the `tools` list before `_TOOLS_CACHE = tools` at line 870.

**Dispatch:** `chat.py:execute_tool_call()` (line 1414). The existing `browser_control` handler is at line 1640+. Add a new `elif` block **before** the existing `browser_control` handler to catch `browser_navigate`, `browser_snapshot`, `browser_click`, `browser_type`, `browser_press_key`, `browser_wait_for` and route them directly to the Playwright MCP client — bypassing the BrowserAgent/RalphLoop.

**Display names:** Add entries to `TOOL_DISPLAY_NAMES` dict at `chat.py:386`.

**Chrome connection check strategy:** Use **Option 3 (execution-time check)**. Tools always appear in `_TOOLS_CACHE` regardless of Chrome state. When executed, check Chrome connection first; return graceful error with Chrome launch instructions if disconnected. This avoids per-request overhead and handles mid-session disconnects cleanly.

**Decision logic for browser vs web_search** (add to coordinator prompt):
- `search_web` → discover/find information across multiple sources, no specific URL known
- `browser_navigate` → visit a specific known URL, read rendered content, interact with a page
- Rule: "If you have a URL, use browser. If you need to find a URL, use search."

**Conflict with `use_browser_control` toggle:** When toggle is ON, requests bypass the coordinator entirely and go to BrowserAgent. Browser Lite tools in `_TOOLS_CACHE` are irrelevant in that path. When toggle is OFF, coordinator has Browser Lite tools. No conflict — they're mutually exclusive code paths.

**Rate limiting note:** Browser Lite `browser_snapshot` triggers CDP screenshots. The coordinator's ReAct loop is limited to MAX_TOOL_ITERATIONS=30, and the tool execution semaphore is 5 concurrent. No additional rate limiting needed unless snapshot calls become a cost concern.

---

## Current Architecture

### How browser tools are currently gated

1. **Frontend** (`margot-ui/src/components/ChatInput.tsx`): Globe icon toggle sets `use_browser_control: true` on the ChatRequest.

2. **Backend routing** (`margot-backend/app/routers/chat.py` or similar): When `use_browser_control` is true, the message is routed to the BrowserAgent instead of the standard coordinator flow. When false, the coordinator has NO browser tools in its tool set.

3. **Tool assembly** (`margot-backend/app/routers/chat.py:initialize_tools_cache()`, line 627): The coordinator's tool list is built at startup from MCP clients. Browser tools load at line 737 via `get_browser_tools()` as a single meta-tool. Browser/Playwright individual tools are NOT included.

4. **Browser tool definitions** (`margot-backend/app/mcp/tools/browser_control.py`): Defines the browser_control tool that routes to BrowserAgent. This is a single "meta-tool" that wraps the full orchestration pipeline.

### What needs to change

The coordinator needs direct access to individual Playwright MCP tools (browser_navigate, browser_snapshot, etc.) without the orchestration layer, while the full BrowserAgent/RalphLoop/Orchestrator pipeline remains toggle-gated.

### CRITICAL DECISION: Browser V1 vs Browser V2

Two browser architectures exist in the codebase:

- **Browser V1** (`app/mcp/tools/browser_control.py`): Single `browser_control` meta-tool that routes to BrowserAgent/RalphLoop. This is what the toggle currently activates.
- **Browser V2** (`app/services/browser_v2/`): Full pipeline with `agent.py`, `planner/service.py`, `executor/loop.py`, `verifier/engine.py`, `skills/loader.py`, `telemetry/tracer.py`, and workflow modules like `audit_to_sheet.py`.

**Browser Lite MUST use the V1 Playwright MCP client path** (`app/mcp/playwright_client.py`) — calling individual Playwright tools directly without the BrowserAgent wrapper. This is the thin path. Browser V2's pipeline is too heavyweight for one-shot coordinator actions and has its own orchestration assumptions.

**Claude Code MUST verify** that `playwright_client.py` can handle standalone `call_tool()` invocations outside the BrowserAgent session context (Step 1 below covers this). If the client requires BrowserAgent state (page tracking, session IDs), a lightweight standalone mode needs to be added to the client — do NOT try to instantiate a full BrowserAgent for Lite calls.

## Implementation

### Step 1: Verify Playwright MCP Client Standalone Call Capability

Before writing any tool definitions, confirm that `playwright_client.py` can handle individual tool calls outside the BrowserAgent flow. Test:

```python
# In a scratch test or shell:
from app.mcp.playwright_client import get_playwright_client
client = await get_playwright_client()
result = await client.call_tool("browser_navigate", {"url": "https://example.com"})
```

If this works, Browser Lite is straightforward. If it requires BrowserAgent context (session state, page tracking), you'll need to add a lightweight standalone mode to the client.

### Step 2: Create Browser Lite Tool Definitions

**New file**: `margot-backend/app/mcp/tools/browser_lite.py`

```python
"""
Browser Lite tools — always available to the coordinator when Chrome is connected.
These are thin wrappers around Playwright MCP tools for simple browser operations.
The full BrowserAgent/RalphLoop is NOT involved.
"""

from app.services.browser_control.connection import check_chrome_connection

BROWSER_LITE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "browser_navigate",
            "description": "Navigate to a URL in the browser. Use this to visit specific websites. Requires Chrome to be running with remote debugging enabled.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The URL to navigate to"
                    }
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_snapshot",
            "description": "Get the current page content as an accessibility tree. Use after browser_navigate to read page content. Returns structured text representation of the page.",
            "parameters": {
                "type": "object",
                "properties": {}
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_click",
            "description": "Click an element on the page. Use ref IDs from browser_snapshot to identify elements.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ref": {
                        "type": "string",
                        "description": "Element reference ID from browser_snapshot"
                    },
                    "element": {
                        "type": "string",
                        "description": "Human-readable description of the element"
                    }
                },
                "required": ["ref", "element"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_type",
            "description": "Type text into a form field on the page.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ref": {
                        "type": "string",
                        "description": "Element reference ID from browser_snapshot"
                    },
                    "element": {
                        "type": "string",
                        "description": "Human-readable description of the field"
                    },
                    "text": {
                        "type": "string",
                        "description": "Text to type"
                    }
                },
                "required": ["ref", "element", "text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_press_key",
            "description": "Press a keyboard key (Enter, Tab, Escape, etc.).",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {
                        "type": "string",
                        "description": "Key to press (Enter, Tab, Escape, ArrowDown, etc.)"
                    }
                },
                "required": ["key"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_wait_for",
            "description": "Wait for text or an element to appear on the page.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "Text to wait for on the page"
                    },
                    "timeout": {
                        "type": "integer",
                        "description": "Maximum seconds to wait (default: 10)",
                        "default": 10
                    }
                },
                "required": ["text"]
            }
        }
    }
]


def get_browser_lite_tools() -> list[dict]:
    """Return browser lite tool definitions. Always returns the list —
    Chrome connection is checked at execution time, not registration time."""
    return BROWSER_LITE_TOOLS
```

### Step 3: Register Browser Lite Tools in `chat.py:initialize_tools_cache()`

**File**: `margot-backend/app/routers/chat.py`

In `initialize_tools_cache()` (line 627), after the existing browser tools load at line 737, add:

```python
from app.mcp.tools.browser_lite import get_browser_lite_tools

# Inside initialize_tools_cache(), around line 740 (after get_browser_tools):
try:
    browser_lite_tools = get_browser_lite_tools()
    tools.extend(browser_lite_tools)
    logger.info(f"[TOOLS] Loaded {len(browser_lite_tools)} browser lite tools")
except Exception as e:
    logger.warning(f"[TOOLS] Failed to load browser lite tools: {e}")
```

### Step 4: Route Browser Lite Tool Calls in `chat.py:execute_tool_call()`

**File**: `margot-backend/app/routers/chat.py`

In `execute_tool_call()` (line 1414), add a new `elif` block **before** the existing `browser_control` handler at line 1640. The prefix-based routing makes this clean:

```python
BROWSER_LITE_TOOLS = {"browser_navigate", "browser_snapshot", "browser_click", 
                       "browser_type", "browser_press_key", "browser_wait_for"}

# In execute_tool_call(), add before the browser_control handler:
elif function_name in BROWSER_LITE_TOOLS:
    return await _execute_browser_lite(function_name, arguments)
```

```python
# In the tool execution handler

async def _execute_tool(self, tool_name: str, arguments: dict) -> str:
    # Browser lite tools — route directly to Playwright MCP
    if tool_name.startswith("browser_"):
        return await self._execute_browser_lite(tool_name, arguments)
    
    # ... existing tool routing ...

async def _execute_browser_lite(self, tool_name: str, arguments: dict) -> str:
    """Execute a browser lite tool via Playwright MCP."""
    from app.services.browser_control.connection import check_chrome_connection
    from app.mcp.playwright_client import get_playwright_client
    
    # Check Chrome connection first
    if not await check_chrome_connection():
        return json.dumps({
            "error": "Chrome is not connected. Browser tools require Chrome running with remote debugging.",
            "instructions": "Launch Chrome with: margot-chrome (or /Applications/Google Chrome.app/Contents/MacOS/Google Chrome --remote-debugging-port=9222 --user-data-dir=\"$HOME/.margot-chrome\")",
            "fallback": "You can try using web_search instead for information lookup, or execute_command with curl for simple HTTP requests."
        })
    
    try:
        client = await get_playwright_client()
        result = await asyncio.wait_for(
            client.call_tool(tool_name, arguments),
            timeout=30  # 30 second timeout for browser operations
        )
        return result
    except asyncio.TimeoutError:
        return json.dumps({"error": f"Browser operation '{tool_name}' timed out after 30 seconds"})
    except Exception as e:
        return json.dumps({"error": f"Browser operation failed: {str(e)}"})
```

**IMPORTANT**: Check how existing tool calls are dispatched. The Playwright MCP client may already have a method for calling individual tools. The key is routing `browser_navigate`, `browser_snapshot`, etc. directly to Playwright WITHOUT going through the BrowserAgent/RalphLoop.

### Step 5: Keep Full Browser Mode for Toggle

The existing Browser Control toggle should continue working as-is for multi-step orchestration. The only change is what the toggle means:

- **Toggle OFF** (default): Coordinator has browser lite tools (navigate, snapshot, click, type, press_key, wait_for). Good for one-shot browser actions within the ReAct loop.
- **Toggle ON**: Full BrowserAgent with RalphLoop, Orchestrator, skills framework. For complex multi-step workflows.

**No frontend changes needed** unless you want to update the tooltip. The toggle behavior is gated in the backend routing — when `use_browser_control=True`, the message routes to BrowserAgent instead of the coordinator. This continues unchanged.

### Step 6: Handle Edge Case — Both Browser Lite and Full Mode

If the user has the toggle ON and the coordinator is NOT involved (message goes straight to BrowserAgent), browser lite tools in the coordinator's tool set are irrelevant. This is fine — they'll just never be called in that path.

If for some reason the coordinator is involved even with the toggle on (e.g., the browser agent returns control), the browser lite tools being available is actually helpful.

### Step 7: Add to Coordinator Prompt

This was covered in LOBSTER-01's Tier 3 section, but verify the prompt includes:

```
BROWSER TOOLS (available when Chrome is connected):
- browser_navigate: Go to any URL
- browser_snapshot: Get page content as accessibility tree  
- browser_click: Click elements (use ref ID from snapshot)
- browser_type: Type into form fields
- browser_press_key: Press keyboard keys (Enter, Tab, etc.)
- browser_wait_for: Wait for text/elements to appear

These tools let you visit specific URLs, read page content, and do simple interactions.
For complex multi-step web workflows (applying to jobs, filling long forms), the user
should enable Browser Automation mode.

Use browser tools INSTEAD of web_search when:
- You need the full rendered content of a specific URL
- You need to interact with a page (click, type)
- The user asks about a specific website's current state

Use web_search INSTEAD of browser when:
- You need to discover/find information across the web
- You don't know the specific URL
```

## Files Modified

- `margot-backend/app/mcp/tools/browser_lite.py` (NEW) — Browser lite tool definitions
- `margot-backend/app/routers/chat.py` — Register in `initialize_tools_cache()` (~line 740), dispatch in `execute_tool_call()` (~line 1640), add display names in `TOOL_DISPLAY_NAMES` (line 386)
- `margot-backend/prompts/coordinator.txt` — Ensure browser tool guidance exists (may already be done in LOBSTER-01)

## Files to Examine (Read-Only, for Understanding)

- `margot-backend/app/mcp/playwright_client.py` — How to call Playwright MCP tools
- `margot-backend/app/services/browser_control/connection.py` — Chrome connection check
- `margot-backend/app/mcp/tools/browser_control.py` — Current browser tool routing (for reference, don't modify)
- `margot-backend/app/routers/chat.py` — How browser toggle routes to BrowserAgent

## Testing

| Test | Expected |
|------|----------|
| Chrome NOT running, ask "Check vercel.com/status" | Graceful error with Chrome launch instructions, then falls back to web_search or curl |
| Chrome running, ask "Go to mountainmeadowsystems.com and tell me what's on the homepage" | Uses browser_navigate + browser_snapshot, returns page content |
| Chrome running, ask "Check my GA4 traffic" | Uses Google Cloud tools (Tier 1), NOT browser |
| Chrome running, Browser toggle ON, ask "Apply to a job on LinkedIn" | Routes to full BrowserAgent (existing behavior unchanged) |
| Chrome running, ask "What does the error page at localhost:3000/404 look like?" | Uses browser_navigate + browser_snapshot |

## Rollback

Remove browser lite tools from the tool assembly method. The coordinator reverts to having no browser access without the toggle. All existing functionality unchanged.

## Success Criteria

- [ ] Coordinator uses browser tools for URL-specific tasks without the toggle
- [ ] Chrome connection check prevents crashes when Chrome isn't running
- [ ] Graceful fallback with helpful error message when Chrome is disconnected
- [ ] Full BrowserAgent/RalphLoop still works identically when toggle is ON
- [ ] No regression in existing tool routing (GA4, Gmail, GitHub, etc.)
