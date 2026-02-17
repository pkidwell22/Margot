# CLEANUP-07 Follow-Up: Desktop Commander Naming Mismatch

## Problem

Desktop Commander tools have a triple naming mismatch across three subsystems:

| Subsystem | Names Used | Example |
|-----------|-----------|---------|
| DC MCP `get_tools_for_llm()` | Unprefixed | `read_file` |
| `tool_access.py` allowlist | Unprefixed | `read_file` |
| `tool_router.py` routing | `dc_` prefix | `dc_read_file` |
| `tool_definitions.py` fallback | `dc_` prefix | `dc_read_file` |

## Impact

- **Fallback tools in `tool_definitions.py`** use `dc_` prefixed names (`dc_read_file`, `dc_list_directory`, `dc_search_files`)
- **`tool_access.py` ReadOnlyToolFilter** expects unprefixed names (`read_file`, `list_directory`, `search_files`)
- Result: DC fallback tools are silently filtered out by `ReadOnlyToolFilter` in Deep Research — LLM never sees them
- If renamed to unprefixed: `tool_router.py` can't route them (no `dc_` prefix match, not in exact name list)

## Options

1. **Add unprefixed DC names to `tool_router.py` exact matches** — Simplest fix. Add `read_file`, `list_directory`, etc. as exact matches routing to `desktop_commander`.
2. **Prefix DC tools in `tool_access.py`** — Change allowlist to `dc_read_file` etc. But this breaks the MCP client's `get_tools_for_llm()` which returns unprefixed names.
3. **Have DC MCP client add `dc_` prefix** in `get_tools_for_llm()` — Matches GitHub/Google pattern. But requires updating `tool_access.py` to match.

## Recommendation

Option 1 is lowest risk. Add ~5 exact name entries to `tool_router.py`.

## Filed By

CLEANUP-07 (loose-wire and drift rewiring)
