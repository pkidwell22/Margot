# Ticket 27: Expose run_applescript in Tool Cache

## Priority: P0 Critical
## Status: READY
## Estimated Effort: 15-20 minutes

---

## Problem Statement

`run_applescript` is implemented, but it is **not added** to the coordinator’s tool cache in `initialize_tools_cache()`. The LLM never sees the tool and cannot call it, even though skills reference it.

---

## Implementation

**File:** `margot-backend/app/routers/chat.py`

Add AppleScript tool to cache build:

```python
from app.mcp.tool_definitions import get_applescript_tools
...
applescript_tools = get_applescript_tools()
tools.extend(applescript_tools)
logger.info(f"   - Loaded: {len(applescript_tools)} AppleScript tools")
```

Place this after knowledge tools and before browser tools (or any consistent placement).

---

## Verification

1) Restart backend and confirm tool list includes `run_applescript`.
2) Run a simple tool call:
```
run_applescript({"script": "get name of startup disk"})
```

---

## Rollback

Remove the tool addition from `initialize_tools_cache()`.
