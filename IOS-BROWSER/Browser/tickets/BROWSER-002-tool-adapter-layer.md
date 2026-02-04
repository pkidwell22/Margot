# BROWSER-002: Tool Adapter Layer

## Overview
Implement a tool adapter that normalizes browser tool calls, enforces input schemas, and fixes naming mismatches across Playwright MCP/CDP and internal APIs.

## Priority
P0 - Critical

## Effort
2-3 hours

## Dependencies
- BROWSER-001

---

## Requirements
1. Provide a single `BrowserToolAdapter` interface with methods:
   - `snapshot()`
   - `screenshot()`
   - `navigate(url)`
   - `click(ref, element)`
   - `type(ref, element, text)`
   - `press_key(key)`
   - `tab_list()`
   - `tab_select(index)`
2. Normalize tool naming mismatches (example: `browser_tabs` vs `browser_tab_list`).
3. Enforce a canonical selector schema:
   - Use `ref` when available.
   - If `ref` missing, allow `role+name`.
   - Use `css` only as a last resort.
4. Add validation for required fields and return typed errors when inputs are invalid.
5. Provide an adapter-level timeout and consistent error surface for executor and verifier.

## Implementation Notes
1. Wrap the underlying Playwright MCP client and map its API to adapter methods.
2. Convert raw MCP responses into a consistent `ToolResult` structure.
3. Centralize retry and timeout logic here to keep executor logic clean.
4. Reject ambiguous selectors early to avoid mismatched tool calls.

## Success Criteria
1. Executor can call a stable tool interface regardless of underlying MCP tool names.
2. Snapshot and tab operations return normalized outputs usable by verifier.
