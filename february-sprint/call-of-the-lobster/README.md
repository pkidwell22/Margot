# Call of the Lobster 🦞

**Sprint: February 16–22, 2026**

Margot 10x capability sprint — reaching parity (or better) with OpenClaw's core differentiators while preserving Margot's architectural strengths (memory system, research tiers, Google Cloud depth).

## Three Pillars

1. **Unrestricted Computer Use** — Shell execution and browser navigation as always-available coordinator fallbacks
2. **Self-Extending Skills** — Autonomous tool generation: write → test → register → reuse
3. **Proactive Behavior** — Background monitors with push notifications and morning briefings

## Ticket Execution Order

Tickets are numbered by implementation order, not feature number. Feature 3 (Unrestricted Computer Use) goes first because the other two features depend on it.

**LOBSTER-00 (Preflight Audit) is RESOLVED.** The Tool Assembly Path document traces the complete tool registration and dispatch path through `chat.py`. All tickets now have concrete line numbers for injection points.

| # | Ticket | Feature | Est. Time | Dependencies |
|---|--------|---------|-----------|-------------|
| 01 | LOBSTER-01: Coordinator Prompt — Tiered Tool Selection | Unrestricted Use | 2-3 hrs | None |
| 02 | LOBSTER-02: Browser Lite — Always-Available Browser Tools | Unrestricted Use | 4-6 hrs | LOBSTER-01 |
| 03 | LOBSTER-03: Shell Safety Guardrails | Unrestricted Use | 2-3 hrs | LOBSTER-01 |
| -- | **CHECKPOINT:** Test shell + browser fallbacks with adversarial inputs | | | |
| 04 | LOBSTER-04: Skill Generator Pipeline | Self-Extending Skills | 6-8 hrs | LOBSTER-01 |
| 05 | LOBSTER-05: Skill Executor & Hot-Registration | Self-Extending Skills | 4-6 hrs | LOBSTER-04 |
| 06 | LOBSTER-06: Coordinator Skill Integration | Self-Extending Skills | 3-4 hrs | LOBSTER-05 |
| -- | **CHECKPOINT:** Test full skill lifecycle (create → execute → hot-reload → delete) | | | |
| 07 | LOBSTER-07: Heartbeat Schema Extension & Flexible Scheduling | Proactive Behavior | 4-5 hrs | None (extends existing) |
| 08 | LOBSTER-08: New Watch Evaluator Types | Proactive Behavior | 3-4 hrs | LOBSTER-07 |
| 09 | LOBSTER-09: Coordinator Watch Tools & Pending Alert Injection | Proactive Behavior | 5-7 hrs | LOBSTER-07, LOBSTER-08 |
| -- | **CHECKPOINT:** Test watch creation → trigger → alert → acknowledgment full flow | | | |
| 13 | LOBSTER-13: Notification Tap → Contextual Conversation | Proactive Behavior | 4-6 hrs | LOBSTER-09 |
| -- | **CHECKPOINT:** Test on all three iOS states (killed/background/foreground) | | | |
| 12 | LOBSTER-12: Integration Testing & agents.md Update | All | 3-4 hrs | All above |

**Note:** Old LOBSTER-07 (monitor schema), 08 (scheduler), 09 (built-in monitors), 10 (alert dispatcher), and 11 (monitor CRUD) were consolidated into new LOBSTER-07, 08, and 09 which extend the existing production heartbeat/watch system rather than building parallel infrastructure. LOBSTER-10 and LOBSTER-11 no longer exist as separate tickets.

## Key Principles

- **LLM-driven decisions over hardcoded routing** — The coordinator prompt guides Grok to choose the right approach, not if/else chains in Python.
- **Fail gracefully** — Every new capability has a fallback path. Chrome not running? Fall back to web_search. Skill test fails? Return error, don't register. Monitor crashes? Log and backoff.
- **Don't break what works** — All 132+ existing tools, memory system, research tiers, and specialized agents continue unchanged. New capabilities are additive.
- **Feature flags** — Each pillar can be disabled independently via .env if issues arise.

## Reference Files

- `margot-backend/app/routers/chat.py` — **Core file for all tool registration and dispatch.** See Tool Assembly Path document for complete trace:
  - `initialize_tools_cache()` (line 627) — tool registration
  - `execute_tool_call()` (line 1414) — tool dispatch
  - `TOOL_DISPLAY_NAMES` (line 386) — display names
  - `get_tools_for_query()` (line 895) — returns `_TOOLS_CACHE` as-is
  - `stream_with_tool_calling()` (line 1929) — ReAct loop, MAX_TOOL_ITERATIONS=30
- `margot-backend/prompts/coordinator.txt` — Coordinator system prompt (core of LOBSTER-01)
- `margot-backend/app/services/heartbeat_service.py` — Heartbeat scheduler loop (LOBSTER-07/08/09)
- `margot-backend/app/services/watch_registry.py` — Watch CRUD and evaluation (LOBSTER-07/08/09)
- `margot-backend/app/services/watch_evaluators.py` — Evaluator registry (LOBSTER-08)
- `margot-backend/app/mcp/tools/browser_control.py` — Current browser routing
- `margot-backend/app/services/browser_control/` — Ralph Loop, orchestrator, connection
- `margot-backend/app/services/skills/` — Skills V2 framework (types, selector, manager) — separate from LOBSTER generated skills
- `margot-backend/agents.md` — Full architecture reference
