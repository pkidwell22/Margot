# LOBSTER3 Sprint — Architecture Review Handoff

## What This Is

You're continuing an architecture review session for the LOBSTER3 sprint in Margot (Patrick's AI desktop assistant). LOBSTER3 wires 7 tickets into an autonomous learning loop: trace tool calls → classify outcomes → diagnose failures → adapt behavior → gate quality → daily digest.

## What's Already Done

### Review Round 1
An initial architecture review identified cross-ticket ambiguities and missing contracts. All 7 tickets were updated with warnings, integration notes, and explicit cross-references.

### Review Round 2 (Codex)
Codex performed a second review and found 6 issues. We validated each against the actual codebase:

| # | Finding | Severity | Status |
|---|---------|----------|--------|
| 1a | `metadata` column convention (004, 006) | LOW | ✅ Fixed |
| 1b | `user_id` nullable mismatch (001) | MEDIUM | ✅ Fixed |
| 2 | Sampling bias — success-only conversations never classified | **HIGH** | ✅ Fixed |
| 3 | Trace-ID correlation breaks 3+ callers via return signature change | MEDIUM | ✅ Fixed |
| 4 | Method name `extract_procedural_memories()` → actual `identify_workflow_patterns()` (003) | LOW | ✅ Fixed |
| 5 | Digest delivery needs explicit config + fallback (007) | LOW | ✅ Fixed |
| 6a | Cleanup contradiction with `diagnosed` flag on non-coordinator traces | LOW | ✅ Fixed |
| 6b | Worker signature mismatch — missing `user_query`, `final_response` args (007→003/004) | **HIGH** | ✅ Fixed |
| 6c | Buffer flush → worker notify ordering | MEDIUM | ✅ Fixed |

### Edits Applied
All fixes were written directly into the ticket files and sprint README. Here's the summary:

**001** (4 edits): `user_id` default="system", sampling moved to retention policy (all traces persist at 100%, cleanup after 48h), trace-ID correlation via dict instead of return signature change, notify-after-flush contract added.

**003** (1 edit): Method name corrected to `identify_workflow_patterns()`, Option 1 (replace existing extractor path) marked as decided.

**004** (1 edit): `metadata` → `meta = Column("metadata", JSONB)`.

**006** (1 edit): Same `metadata` → `meta` fix in `LearningAuditLog`.

**007** (4 edits): Worker fetches `user_query`/`final_response` from conversation record and passes correct signatures, notification moved to post-flush hook, cleanup tiers rewritten (48h processed success, 30d unprocessed success safety net, 90d diagnosed failures, 14d non-coordinator), digest delivery Option 1 recommended with config key.

**Sprint README** (6 edits): Sampling→retention policy, updated key decision #2, metadata convention lists all 3 models, added `user_id` default contract, added 3 new contracts (trace-ID correlation, worker signatures, buffer/notify ordering), workflow extraction decision made, digest delivery recommendation added.

### Codex Review Prompt Written
A review prompt was prepared for Codex to do a third-pass review of the now-updated tickets. It's at:
`february-sprint/call-of-the-lobster-3/codex-review-prompt.md`

The prompt asks Codex to check 7 categories: cross-ticket consistency, data flow integrity, race conditions/ordering, schema/model issues, error handling, cost/performance, and completeness. It includes specific codebase file paths to validate against.

## What's Next

1. **Run the Codex review** — Feed the prompt to Codex with access to the ticket files and codebase. Address any findings.

2. **Begin implementation** — Once the review is clean, tickets are ready for Claude Code. Implementation order per dependency chain:
   - 001 (Trace Emitter) — no dependencies, start here
   - 002 (Procedural Pre-Check) — no dependencies, can parallel with 001
   - 003 (Outcome Feedback) — depends on 001
   - 004 (Failure Diagnosis) — depends on 001, 003
   - 005 (Adaptive Response Router) — depends on 004
   - 006 (Quality Gates) — depends on 005
   - 007 (Integration + Digest) — depends on all above

3. **Open questions from review prompt** that haven't been answered yet:
   - Is the `_trace_correlation` dict in 001 safe across concurrent conversations? Multiple ReAct loops could write to it simultaneously.
   - The 5-second debounce assumes conversations finish within 5s of their last trace. Should there be an explicit "conversation complete" signal instead?
   - Worker processes conversations sequentially. If 20 conversations queue during a slow period, that's potentially 100s+ of serial processing. Consider `asyncio.gather` with a semaphore.
   - 003/004 LLM prompts could blow up with 50+ traces in a single conversation. No token truncation strategy is specified.

## Key File Paths

- Sprint README: `/Users/user/Projects/Margot/margot/february-sprint/call-of-the-lobster-3/README.md`
- Tickets: `/Users/user/Projects/Margot/margot/february-sprint/call-of-the-lobster-3/tickets/LOBSTER3-{001-007}/README.md`
- Codex review prompt: `/Users/user/Projects/Margot/margot/february-sprint/call-of-the-lobster-3/codex-review-prompt.md`
- Codebase: `/Users/user/Projects/Margot/margot-backend/`

## Codebase References (for validation)

- `app/routers/chat.py` — ReAct loop, `execute_tool_call()` ~1414, summarization ~2760, `ChatRequest.user_id` Optional[str] ~1150
- `app/models/memory.py:42` — `meta = Column("metadata", JSONB)` convention
- `app/services/memory/extractor.py:382` — `identify_workflow_patterns()`
- `app/services/memory/memory_manager.py:327` — `extract_and_store_memories()`
- `app/services/memory/procedural.py:291` — `record_usage()`
- `app/services/oauth_service.py:43` — Gmail scopes
- `app/services/connection_manager.py:321` — Token retrieval
- `app/main.py:43` — FastAPI lifespan context manager
- `app/services/heartbeat_service.py:687` — Calls `execute_tool_call()`
- `app/services/watch_registry.py:834` — Calls `execute_tool_call()`

## Conversation Style

Patrick prefers direct, technical communication. Skip preamble. When reviewing or editing tickets, validate claims against the actual codebase before accepting them. When writing implementation specs, be precise about file paths, line numbers, and function signatures. Patrick uses a ticket-based workflow where Claude writes specs and Claude Code implements them.
