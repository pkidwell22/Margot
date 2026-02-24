# Call of the Lobster 3 — The Nervous System

Mission: wire Margot's existing learning components (memory system, skill generation, trace capture, memory extraction) into an autonomous feedback loop so that **when Margot fails, Margot learns** — without Patrick writing new code for every workflow.

## The Problem

LOBSTER 1 built the organs: skill generation pipeline, procedural memory, browser trace capture, memory extraction.
LOBSTER 2 hardened the browser path: failure taxonomy, candidate skills from traces, eval gates.
Post-LOBSTER patches (7e35bf3) added evidence-bound reporting for Gmail/browser.

But none of these systems talk to each other. Failures die in logs. Procedural memory is never consulted before acting. Success rates never update. Skill generation never triggers autonomously. Every new workflow still requires hand-coded patches.

## The Solution

Build the connective tissue — 7 tickets that wire the existing components into a closed learning loop:

```
┌─────────────────────────────────────────────────────────┐
│                   COORDINATOR ReAct LOOP                │
│                                                         │
│  ┌──────────┐    ┌──────────┐    ┌──────────────────┐   │
│  │ PRE-CHECK│───▶│ EXECUTE  │───▶│ TRACE + FEEDBACK │   │
│  │ procedural    │ tool calls│    │ on every result  │   │
│  │ memory   │    │ as normal │    │                  │   │
│  └──────────┘    └──────────┘    └────────┬─────────┘   │
│       ▲                                   │             │
└───────┼───────────────────────────────────┼─────────────┘
        │                                   │
        │            POST-CONVERSATION      ▼
        │          ┌─────────────────────────────┐
        │          │  DIAGNOSE failures (LLM)    │
        │          │  Classify outcome            │
        │          │  Update success rates        │
        │          └──────────────┬──────────────┘
        │                         │
        │                         ▼
        │          ┌─────────────────────────────┐
        │          │  ADAPT                       │
        │          │  • Store new procedure       │
        │          │  • Trigger skill generation  │
        │          │  • Update existing workflow  │
        │          └──────────────┬──────────────┘
        │                         │
        │          ┌──────────────▼──────────────┐
        │          │  QUALITY GATE               │
        │          │  Confidence threshold        │
        │          │  Noise filter                │
        │          │  Validation before persist   │
        └──────────┤                              │
                   │  → Procedural memory         │
                   │  → Skill registry            │
                   └─────────────────────────────┘
```

## Definition of Done

1. A conversation that fails at a tool-based task automatically produces a structured trace (not just a log line).
2. The coordinator checks procedural memory before attempting tasks it hasn't seen before.
3. After a conversation, procedural memory success rates update based on actual outcomes.
4. Diagnosed failures can autonomously create new procedural memories or trigger skill generation.
5. Quality gates prevent garbage from polluting memory or the skill registry.
6. End-to-end: a deliberately failed task on Day 1 is handled better on Day 2 without code changes.

## Ticket Index

| Ticket | Title | Effort | Dependencies |
|--------|-------|--------|-------------|
| LOBSTER3-001 | Universal Trace Emitter | 4-6h | None |
| LOBSTER3-002 | Procedural + Episodic Memory Pre-Check (CONSULT) | 3-4h | None (parallel with 001) |
| LOBSTER3-003 | Outcome Feedback Loop | 4-6h | 001 |
| LOBSTER3-004 | Automatic Failure Diagnosis | 6-8h | 001, 003 |
| LOBSTER3-005 | Adaptive Response Router | 4-6h | 004 |
| LOBSTER3-006 | Learning Quality Gates | 4-6h | 005 |
| LOBSTER3-007 | Learning Loop Integration + Daily Digest | 6-8h | All |

**Critical path**: 001 → 003 → 004 → 005 → 006 → 007
**Parallel track**: 002 can run alongside 001-003

**Total estimate**: 31-44 hours (~4-5 focused days)

## Key Architectural Decisions

### Where traces are emitted
Inside `execute_tool_call()` (chat.py:1414) — after every tool dispatch, regardless of success or failure. This captures the ground truth before the summarizer compresses anything.

### Where procedural + episodic memory is consulted
At `stream_with_tool_calling()` (chat.py:1929) — before the first ReAct iteration. Query both procedural and episodic memory with the user's intent. Inject relevant workflows (max 3) and past conversation summaries (max 2) as context. Total budget: ~250-500 tokens.

### Where outcome feedback runs
In LOBSTER3-007's DiagnosisWorker (`_process_conversation()`), after traces are flushed and the worker is notified. LOBSTER3-003 provides pure service functions; it does not own orchestration.

### Where diagnosis runs
Event-driven background worker (DiagnosisWorker) triggered after post-conversation `flush_traces()` + notify, with 5-second debounce. Batches multi-failure conversations into single diagnosis calls. Uses gpt-4o-mini to keep costs low. Only fires for coordinator conversations (`conversation_id IS NOT NULL`).

### Where adaptation decisions happen
New service (`app/services/learning/adaptation.py`) that reads diagnosis output and routes to: procedural memory creation, skill generation trigger, or existing workflow update.

## Key Design Decisions (Finalized)

1. **Autonomous with daily digest.** No manual approval gates. Confidence thresholds are the approval mechanism. Daily digest email provides visibility.
2. **100% trace persistence, retention-based cleanup.** All traces persisted for worker processing. Processed success traces cleaned up after 48h (configurable via `TRACE_SUCCESS_RETENTION_HOURS`). This avoids outcome classification bias from sampling at persist time.
3. **Skill auto-disable: 5 failures + <40% + 24h grace period.** Transient API outages don't kill good skills.
4. **Event-driven diagnosis with 5s debounce.** Faster than polling, naturally batches multi-failure conversations.
5. **CONSULT queries both procedural AND episodic memory.** Episodic context resolves ambiguous references.

## Cross-Ticket Contracts (Post-Review Clarifications)

These clarifications resolve ambiguities identified during architecture review. All tickets have been updated to reflect these decisions.

### Sampling Policy (Retention-Based)
ALL tool calls are persisted at 100% for worker processing. Sampling is applied as a *retention* policy by 007's cleanup job, not a persistence filter. This prevents outcome classification bias — conversations with only successful tool calls must still be classified so procedural memory success rates remain accurate. After worker processing, success traces are cleaned up after `TRACE_SUCCESS_RETENTION_HOURS` (default 48h). Unprocessed success traces have a 30-day safety-net cleanup (if the worker hasn't processed them in 30 days, something is broken). The net storage effect is similar to 10% sampling, but the worker sees 100% of conversations.

### Trace Schema: conversation_id is NULLABLE
`execute_tool_call()` is shared across coordinator, heartbeat_service.py:687, and watch_registry.py:834. Non-coordinator callers have no conversation context. Traces from these paths store `conversation_id=NULL` and `source="heartbeat"|"watch"`. Diagnosis pipeline filters on `conversation_id IS NOT NULL`.

### No `severity` field on task_traces
The design doc referenced severity (critical/degraded/minor/info) but the 001 schema uses `outcome` (success/error/empty/partial). Cleanup retention and digest stats use `outcome`, not `severity`. The `diagnosed` boolean field IS in the 001 schema — set to `True` by 007's DiagnosisWorker after processing, used by cleanup to protect undiagnosed failure traces from deletion.

### SQLAlchemy `metadata` column convention
All new models must name the column attribute `meta` with `Column("metadata", JSONB)` to avoid collision with `Base.metadata`. See `app/models/memory.py:42`. Applies to: `TaskTrace` (001), `FailureDiagnosis` (004), `LearningAuditLog` (006).

### TaskTrace `user_id` default
`ChatRequest.user_id` is `Optional[str]` (chat.py:1150) and heartbeat/watch callers have no user context. `TaskTrace.user_id` defaults to `"system"` (NOT NULL with default) so indexing stays clean without requiring callers to fabricate user IDs.

### Alembic migration chain
Project uses merged branch chain. New migrations must target current single head via `alembic heads`. Do not create branch migrations.

### Alembic model discovery
`alembic/env.py:22` only imports `from app.models import memory`. New model files (`task_trace.py`, `failure_diagnosis.py`, `learning_audit_log.py`) will NOT be auto-discovered by `alembic revision --autogenerate`. Each ticket creating new models must either define the model in `app/models/memory.py` or add an explicit import to `alembic/env.py` (e.g., `from app.models import task_trace  # noqa: F401`).

### Existing workflow extraction path
`memory_manager.py:327` → `extractor.identify_workflow_patterns():382` already creates procedural memories. LOBSTER3-003 replaces this path for procedural creation (Option 1): disable procedural writes in the existing extractor, keep semantic/episodic extraction untouched. The trace-based pipeline owns all procedural workflow creation.

### Pseudocode API mismatches
Ticket pseudocode was written from the design doc, not verified against actual method signatures. `generate_and_register()`, `update_workflow()`, and `record_usage()` signatures must be reconciled at implementation time. See 005 ticket for specific table.

### Trace-ID correlation for summarizer
Uses a `tool_call_id → trace_id` correlation map, NOT `(conversation_id, iteration)` and NOT a return signature change to `execute_tool_call()`. The `(conversation_id, iteration)` key was rejected because a single ReAct iteration can execute multiple tool calls in parallel, causing overwrites. `tool_call_id` is unique per tool invocation and is already available from the model's tool_use response block. See 001 ticket for implementation.

### Worker function signatures (007 → 003/004)
The DiagnosisWorker must pass `user_query` and `final_response` to `classify_conversation_outcome(traces, final_response, user_query)` (003), `diagnose_failure(conversation_id, traces, user_query, final_response, db)` (004), and `maybe_create_procedural_memory(traces, outcome, user_query, consulted_procedures, db)` (003). These are fetched via `get_conversation_bookends()` which queries the messages table (first user message, last assistant message) — the Conversation model does NOT have `initial_query` or `final_response` fields.

### 003 provides services, 007 owns orchestration
003's functions (`classify_conversation_outcome`, `update_procedural_feedback`, `maybe_create_procedural_memory`) are pure service functions called by 007's DiagnosisWorker. 003 does NOT hook into the post-conversation background task directly and does NOT own the orchestration sequence.

### Consulted-procedure handoff (002 -> 003/007)
`consulted_procedure_ids` must be stored durably for async worker access. Request-local `request_context` is not sufficient because the DiagnosisWorker runs after the HTTP request completes. Store IDs in `conversations.metadata` (JSONB) during pre-check, then read them in 007's `get_consulted_procedures()` helper.

### Token truncation for diagnosis prompts
Max 20 traces per diagnosis prompt (`MAX_TRACES_PER_DIAGNOSIS`). Strategy: include all error/empty/partial traces first, fill remaining slots with success traces for context. If error traces alone exceed cap, take first 5 + last 5 + summary. This bounds diagnosis cost at ~$0.002 per call regardless of conversation length.

### Buffer flush → worker notify ordering
The DiagnosisWorker is notified AFTER `flush_traces()` commits to DB, in the post-conversation hook. NOT inside `persist_trace()` or triggered by individual buffer appends. If notified before commit, the worker wakes and finds no traces. `flush_traces()` returns the set of flushed `conversation_id`s so the hook can notify for ALL flushed conversations, not just the one that triggered the flush (the buffer is global).

### Application lifecycle
The app uses FastAPI `lifespan` context manager (`main.py:43`). All learning loop startup/shutdown integrates there. No `@app.on_event()` usage.

### Digest email delivery
No `send_email()` utility exists. Recommended: stored OAuth for direct Gmail API calls (Option 1) — `gmail.send` scope exists (`oauth_service.py:43`), refresh tokens are retrievable via `connection_manager.py:321`. Requires `DIGEST_GMAIL_CONNECTION_ID` config key and re-auth failure handling. See 007 ticket for alternatives.

### Single-process assumption
DiagnosisWorker uses in-process `asyncio.Event`. Fine for current single-worker uvicorn deployment. Would need Redis/PG NOTIFY for multi-worker.

## What We're NOT Building

- No new database for traces (reuse existing tables + a lightweight new one).
- No changes to the skill generation pipeline itself (LOBSTER 1 built it, we just wire the trigger).
- No changes to memory layer APIs (semantic, episodic, procedural — all already work).
- No human-in-the-loop approval flow (confidence thresholds + quality gates + digest email).
- No UI changes (learning is invisible to the user; they just notice Margot getting better).
- No multi-user scoping (single-user assumption continues).
