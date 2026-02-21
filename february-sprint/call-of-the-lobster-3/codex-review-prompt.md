# LOBSTER3 Sprint Architecture Review — Round 4 Codex Prompt

## Your Role

You are reviewing 7 sprint tickets for Margot, a macOS AI desktop assistant. These tickets wire a learning loop: trace tool calls → classify outcomes → diagnose failures → adapt behavior → gate quality → daily digest. The tickets have been through **three prior review rounds** with fixes applied after each. Your job is to do a final validation pass before implementation begins.

## Prior Review History

- **Round 1**: Identified cross-ticket ambiguities. All 7 tickets updated with warnings and integration notes.
- **Round 2 (Codex)**: 9 findings. All fixed — sampling→retention, metadata→meta convention, user_id defaults, method name corrections, worker signature fixes, notification ordering.
- **Round 3 (Codex)**: 17 findings. All fixed in this round:
  - **001**: Correlation key changed from `(conversation_id, iteration)` to `tool_call_id` (parallel tool calls broke the old key). `user_id` emission now uses `or "system"`. `flush_traces()` now returns `set[UUID | None]` of flushed conversation_ids. Stale "subject to success sampling" removed from acceptance criteria. Unprocessed success retention aligned to 30-day safety net.
  - **002**: Line references updated (`chat.py:4202` → `chat.py:3024`/`~4567`). `retrieve_by_query()` → `retrieve()` with filters dict.
  - **003**: `record_usage()` call corrected to actual signature `record_usage(memory_id=str(id), db=db, success=success)`. Section renamed from "Integration with Existing Background Task" to "Integration with DiagnosisWorker" with explicit ownership: 003 provides pure service functions, 007 owns orchestration.
  - **005**: `diagnosis.metadata` → `diagnosis.meta`. `procedural.py:291` → `procedural.py:237`. `retrieve_by_query()` → `retrieve()`.
  - **007**: `notify()` docstring corrected. `conversation.initial_query`/`final_response` replaced with `get_conversation_bookends()` helper (queries messages table). `maybe_create_procedural_memory` now passes `user_query`. Global flush notification fixed — iterates over all returned conversation_ids. Digest "sampled 10%" → retention-based language. E2E tests now include `flush_traces()`. Added `MAX_TRACES_PER_DIAGNOSIS = 20` truncation spec.
  - **Sprint README**: Updated correlation key docs, added 003/007 ownership contract, added token truncation contract, updated flush notification contract, aligned retention policy.

**Your job is NOT to re-find things already fixed.** Focus on: (1) verifying the fixes are internally consistent, (2) finding anything the prior rounds missed, (3) validating against the actual codebase files listed below.

## Project Context

- **Stack**: Tauri 2.0 + React frontend, FastAPI/Python backend, PostgreSQL with pgvector
- **Backend location**: `margot-backend/`

## Key Codebase Files to Validate Against

Read these to verify ticket pseudocode matches reality:

- `app/routers/chat.py` — ReAct loop, `execute_tool_call()` at ~line 1414, summarization at ~line 2760, `inject_memory_context()` at ~line 3024 (called ~line 4567), `ChatRequest.user_id` is `Optional[str]` at ~line 1150
- `app/models/memory.py` — SQLAlchemy models. `Conversation` model at line 24 (has `id`, `user_id`, `title`, `meta`, `conversation_type` — does NOT have `initial_query` or `final_response`). `meta = Column("metadata", JSONB)` convention at line 42.
- `app/models/conversation.py` — Pydantic schemas only (not SQLAlchemy). No `initial_query`/`final_response` fields.
- `app/services/memory/procedural.py` — `create_workflow()` at ~line 49, `retrieve()` at ~line 88 (hybrid search with weighted_score), `record_usage(memory_id: str, db: AsyncSession, success: bool = True)` at ~line 237, `update()` method exists at ~line 299
- `app/services/memory/extractor.py` — `identify_workflow_patterns()` at line 382
- `app/services/memory/memory_manager.py` — `extract_and_store_memories()` at line 327
- `app/services/oauth_service.py` — Gmail scopes at line 43
- `app/services/connection_manager.py` — Token retrieval at line 321
- `app/main.py` — FastAPI lifespan context manager at line 43
- `app/services/heartbeat_service.py` — Calls `execute_tool_call()` at line 687
- `app/services/watch_registry.py` — Calls `execute_tool_call()` at line 834

## Files to Review

Read ALL of these files in order:

1. **Sprint README** (cross-ticket contracts and design decisions):
   `february-sprint/call-of-the-lobster-3/README.md`

2. **Tickets** (read each in full):
   - `february-sprint/call-of-the-lobster-3/tickets/LOBSTER3-001/README.md` — Universal Trace Emitter
   - `february-sprint/call-of-the-lobster-3/tickets/LOBSTER3-002/README.md` — Procedural Memory Pre-Check
   - `february-sprint/call-of-the-lobster-3/tickets/LOBSTER3-003/README.md` — Outcome Feedback Loop
   - `february-sprint/call-of-the-lobster-3/tickets/LOBSTER3-004/README.md` — Automatic Failure Diagnosis
   - `february-sprint/call-of-the-lobster-3/tickets/LOBSTER3-005/README.md` — Adaptive Response Router
   - `february-sprint/call-of-the-lobster-3/tickets/LOBSTER3-006/README.md` — Quality Gates
   - `february-sprint/call-of-the-lobster-3/tickets/LOBSTER3-007/README.md` — Learning Loop Integration + Daily Digest

## What to Look For

### 1. Fix Verification

Verify these round 3 fixes are properly propagated everywhere they need to be:

- **`tool_call_id` correlation**: Does 001's schema include a `tool_call_id` column? Is there anywhere else that still references `(conversation_id, iteration)` as a correlation key? Does the emission pseudocode in 001 actually pass `tool_call_id` to `register_trace_id()`?
- **`flush_traces()` return value**: Does 001's `flush_traces()` return `set[UUID | None]`? Does 007's `post_conversation_finalize` iterate over the returned set? Does the acceptance criteria in both tickets reflect this contract?
- **`get_conversation_bookends()`**: Does 007 define this helper? Does it query the messages table correctly? Is the `Message` model imported or referenced? Does every callsite in 007 that needs `user_query`/`final_response` use this helper?
- **003/007 ownership**: Does 003 still contain any text suggesting it "extends the post-conversation background task" or otherwise owns orchestration? Does 007's worker call ALL 003 functions with correct signatures including `user_query`?
- **`record_usage()` signature**: Does 003 use `record_usage(memory_id=str(id), db=db, success=success)` everywhere? Does 005's API mismatch table reflect the corrected signature?
- **Retention policy**: Do 001 and 007 agree on the 30-day safety net for unprocessed success traces? Is the Sprint README consistent?

### 2. Cross-Ticket Data Flow

Trace the complete data path and verify each handoff:

```
execute_tool_call() 
  → emit trace with tool_call_id (001)
  → buffer append
  → [conversation ends]
  → flush_traces() returns conversation_ids (001)
  → clear_correlation() (001) 
  → notify worker for each conversation_id (007)
  → worker wakes after 5s debounce (007)
  → get_conversation_bookends() for user_query/final_response (007)
  → get_traces_for_conversation() (007)
  → classify_conversation_outcome(traces, final_response, user_query) (003)
  → update_procedural_feedback(conversation_id, outcome, consulted, db) (003)
  → if failure: diagnose_failure(conversation_id, traces, user_query, final_response, db) (004)
  → if diagnosis confident: quality gates (006) → adaptation_router.process_diagnosis(diagnosis, db) (005)
  → if success + 3+ tools: maybe_create_procedural_memory(traces, outcome, user_query, consulted, db) (003)
  → mark traces diagnosed (007)
  → audit log (006)
```

At each arrow, verify the producer provides what the consumer expects.

### 3. Things Prior Rounds May Have Missed

- **001 schema vs correlation**: The trace schema has `iteration` as a column, but correlation now uses `tool_call_id`. Does the schema need a `tool_call_id` column too? If not, how does the summarizer correlation map get the `tool_call_id` back to update the right trace? Is `tool_call_id` stored anywhere persistent or is it only in-memory?
- **002's `retrieve()` call**: The actual `retrieve()` method on `ProceduralMemory` doesn't accept `min_similarity` as a parameter — it uses `filters` dict with `tags` and `min_success_rate`. How does the caller filter by similarity? Is the weighted_score ordering sufficient, or does 002 need a post-retrieval similarity filter?
- **003's `llm_classify_outcome()`**: What happens if the LLM returns an invalid classification string? Is there a fallback? What if the worker_service call times out?
- **004's `parse_json_response()`**: What happens if the LLM returns malformed JSON? Is there a retry or fallback diagnosis?
- **005's `_handle_update_procedure()`**: The code references `existing_procedure` but how is it retrieved? The consulted_procedure_ids are in request_context from 003, but how does the worker (running asynchronously) access request_context?
- **006's noise filter**: `check_noise_filter()` counts similar diagnoses by `root_cause_category` AND `failing_tool`. What if the same root cause manifests with different tools? Would the noise filter prevent learning from a systemic issue?
- **007's `get_conversation_bookends()`**: What if the conversation has no messages yet (e.g., worker races ahead of message persistence)? What if messages were pruned/summarized and the "first user message" is a summary, not the original query?
- **007's sequential processing**: The worker processes conversations in a `for conv_id in to_process` loop. If 20 conversations queue up and each diagnosis takes 5s, that's 100s of blocking. Should there be a concurrency limit or max batch size?
- **Global `_trace_buffer` thread safety**: Multiple concurrent requests could append to `_trace_buffer` simultaneously. Is `list.append()` safe in asyncio? (It is for single-threaded asyncio, but worth confirming the single-process assumption is documented.)

### 4. Missing Specifications

- Does 001 specify where `tool_call_id` comes from in the `execute_tool_call()` signature? Is it a new parameter?
- Does 003 specify what `get_consulted_procedures()` returns and where consulted_procedure_ids are stored between the pre-check (002) and the worker (007)?
- Does 004 specify max_tokens on the diagnosis LLM call to prevent cost blowout?
- Does 007 specify what happens to the `_pending_conversations` set if the worker crashes mid-processing? Are those conversations retried on restart?
- Is there a spec for how `format_traces_for_classification()` (003) differs from `format_traces_for_diagnosis()` (004)?

### 5. Acceptance Criteria Gaps

For each ticket, check whether the acceptance criteria cover:
- The happy path
- Error/fallback paths
- The specific fixes made in rounds 1-3 (e.g., 001 should test parallel tool calls with same iteration don't corrupt correlation)
- Cross-ticket integration (e.g., 007's E2E tests should validate the full flush→notify→process lifecycle)

## Output Format

Structure your response as:

### Critical Issues (blocks implementation)
Issues that would cause runtime errors, data corruption, or fundamentally broken behavior if implemented as-written.

### Important Issues (should fix before implementation)
Design gaps, missing error handling, or cross-ticket inconsistencies that would require rework during implementation.

### Minor Issues (fix during implementation)  
Naming inconsistencies, missing comments, stale references that the implementer can resolve inline.

### Observations (no action needed)
Design decisions that are reasonable as-is, or things that look correct after verification.

For each issue:
- **Location**: Ticket(s), section, and approximate line/code block
- **Problem**: What's wrong or missing
- **Impact**: What breaks or what risk it creates
- **Suggested fix**: Concrete recommendation

**Do NOT re-report issues from rounds 1-3 that have been fixed.** If you see a fix that was incompletely applied, flag it as a new finding referencing what should have been fixed.

Be specific. Reference function names, parameter names, field names, and ticket section headers. Prioritize issues that would cause runtime failures over style concerns.
