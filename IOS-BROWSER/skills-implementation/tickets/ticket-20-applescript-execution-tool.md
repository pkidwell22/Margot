# Ticket 20: Add AppleScript Execution Tool

## Priority: P1 High
## Status: READY
## Estimated Effort: 90-120 minutes

---

## Problem Statement

We want a reliable, first-class tool for running AppleScript so the coordinator can execute AppleScript-based skills. There is currently no dedicated `run_applescript` tool in the backend tool set (and Desktop Commander tool availability is unknown).

Without a dedicated tool, AppleScript skills cannot execute safely or consistently.

---

## Implementation

### 1) Add a Backend Tool: `run_applescript`

**Files:**
- `margot-backend/app/mcp/tool_definitions.py`
- `margot-backend/app/routers/chat.py`

Add a new tool definition:

```json
{
  "type": "function",
  "function": {
    "name": "run_applescript",
    "description": "Execute AppleScript via osascript and return stdout/stderr",
    "parameters": {
      "type": "object",
      "properties": {
        "script": {"type": "string", "description": "AppleScript source"}
      },
      "required": ["script"]
    }
  }
}
```

In `execute_tool_call()` (chat router), add handling:

```python
if function_name == "run_applescript":
    # execute osascript -e <script>
```

Return structure should include:
- `success: bool`
- `content: str` (stdout or error summary)

### 2) Safety Rules

Add a guardrail before execution:

- Require **explicit user confirmation** for destructive scripts:
  - shutdown, restart, sleep
  - empty trash
  - delete operations outside Trash
- If unconfirmed, return a safe refusal message (ask for confirmation).

Implementation approach:
- Simple keyword scan for high‑risk verbs in the script
- Or an allowlist of safe AppleScript patterns

### 3) Tool Exposure

Add `run_applescript` to the tool cache in `initialize_tools_cache()` so the coordinator sees it.

---

## Verification

1) Basic run:
```
run_applescript({"script": "get name of startup disk"})
```

2) Finder safe action:
```
run_applescript({"script": "tell application \"Finder\" to get name of startup disk"})
```

3) Destructive action (should require confirmation):
```
run_applescript({"script": "tell application \"Finder\" to empty trash"})
```

---

## Rollback

Remove the tool definition and the `execute_tool_call()` branch.

---

## Notes

- If Desktop Commander already provides a script tool, we can alias that instead of implementing a new backend tool.
- All AppleScript skills should list `allowed-tools: [run_applescript]` after this tool exists.
