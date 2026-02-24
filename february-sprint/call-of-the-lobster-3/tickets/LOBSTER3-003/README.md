# LOBSTER3-003: Outcome Feedback Loop

Time estimate (aggressive): 4-6 hours

## Problem Statement

Procedural memory has a `success_rate` field with running average calculation and a `record_usage()` method. Both are fully implemented and tested. Neither has ever been called by any production code path. Every stored workflow sits at its initial success rate forever, which means the weighted scoring (`similarity * success_rate`) that LOBSTER3-002 relies on is meaningless — it's scoring against static numbers.

This ticket closes the feedback loop: after a conversation completes, classify whether the task succeeded, and update procedural memory accordingly.

## Scope

- Provide outcome-classification + procedural-feedback service functions consumed by LOBSTER3-007's DiagnosisWorker.
- When a conversation used a known procedure (via LOBSTER3-002's pre-check), update that procedure's success rate.
- When a conversation completed a novel multi-tool workflow successfully, create a new procedural memory entry.
- Use task traces from LOBSTER3-001 as the ground truth for classification.

## Non-Goals

- No failure diagnosis (ticket 004) — this ticket only classifies success/failure, not why.
- No skill generation triggers (ticket 005).
- No changes to existing procedural memory CRUD APIs.

## ⚠️ Critical Integration Warning: Existing Workflow Extraction

The codebase already creates procedural memories from conversations today via `memory_manager.py:327` → `extractor.py:382`. This ticket's "Novel Workflow Extraction" section adds a SECOND path for creating workflows from the same conversations.

**This MUST be unified.** Two independent paths creating workflows from the same conversation will produce duplicates and noise. Options:

1. **Replace the existing extractor path (RECOMMENDED)** — 003's trace-based extraction becomes the sole owner of procedural workflow creation. Disable the existing `extractor.identify_workflow_patterns()` (`extractor.py:382`) for procedural creation only — keep semantic and episodic extraction in `extract_and_store_memories()` untouched. Trace-based extraction has ground truth from tool outcomes; the existing LLM-conversation-based extraction doesn't.
2. **Gate behind the existing path** — 003 only creates workflows when the existing extractor did NOT already create one for this conversation. Requires a check against existing procedural memories before creating.
3. **Merge into existing path** — Feed trace data into the existing extractor as additional context rather than running a parallel pipeline.

**Decision: Option 1.** The implementer should disable procedural workflow creation inside `extractor.identify_workflow_patterns()` (guard it behind a feature flag or remove the call from `memory_manager.extract_and_store_memories()`) and let 003's trace-based pipeline own all procedural writes. Do not ship both paths running independently.

**⚠️ Method name note**: The existing method is `extractor.identify_workflow_patterns()` at `extractor.py:382`, NOT `extractor.extract_procedural_memories()` as referenced in earlier drafts.

## Dependencies

- Upstream: LOBSTER3-001 (traces provide classification ground truth).
- Downstream: LOBSTER3-004 (diagnosis reads outcome classification), LOBSTER3-005, LOBSTER3-007.

## Technical Design

### Outcome Classification

A conversation's outcome is determined from its task traces (LOBSTER3-001) plus the coordinator's final response:

```python
class ConversationOutcome(str, Enum):
    SUCCESS = "success"           # Task completed, user got what they asked for
    PARTIAL = "partial"           # Some tool calls succeeded, but final result incomplete
    FAILURE = "failure"           # Task could not be completed
    ABANDONED = "abandoned"       # User changed topic or gave up mid-task
    INFORMATIONAL = "informational"  # No task attempted (chat, question, etc.)

async def classify_conversation_outcome(
    traces: list[TaskTrace],
    final_response: str,
    user_query: str,
) -> ConversationOutcome:
    """
    Two-phase classification:
    1. Heuristic pass based on trace statistics (fast, free).
    2. LLM pass only when heuristics are ambiguous (cheap, gpt-4o-mini).
    """
    
    if not traces:
        return ConversationOutcome.INFORMATIONAL
    
    error_count = sum(1 for t in traces if t.outcome == "error")
    empty_count = sum(1 for t in traces if t.outcome == "empty")
    success_count = sum(1 for t in traces if t.outcome == "success")
    total = len(traces)
    
    # Clear success: most tools worked, no errors
    if error_count == 0 and success_count / total >= 0.7:
        return ConversationOutcome.SUCCESS
    
    # Clear failure: majority errors
    if error_count / total >= 0.5:
        return ConversationOutcome.FAILURE
    
    # Ambiguous: ask LLM
    return await llm_classify_outcome(traces, final_response, user_query)


async def llm_classify_outcome(traces, final_response, user_query) -> ConversationOutcome:
    """Use gpt-4o-mini to classify ambiguous outcomes. ~$0.0005 per call."""
    prompt = f"""Classify this conversation outcome.

User asked: {user_query}

Tool calls made:
{format_traces_for_classification(traces)}

Final response (first 500 chars): {final_response[:500]}

Classify as exactly one of: SUCCESS, PARTIAL, FAILURE, ABANDONED
Respond with just the classification word."""
    
    result = await worker_service.get_completion(prompt)
    return ConversationOutcome(result.strip().lower())
```

### Procedural Memory Update

After classification, update success rates for any procedures that were consulted:

```python
async def update_procedural_feedback(
    conversation_id: UUID,
    outcome: ConversationOutcome,
    consulted_procedures: list[UUID],  # IDs of procedures from pre-check
    db: AsyncSession,
):
    """Update success rates for procedures used in this conversation."""
    
    success = outcome in (ConversationOutcome.SUCCESS, ConversationOutcome.PARTIAL)
    
    for procedure_id in consulted_procedures:
        # Actual signature (procedural.py:237): record_usage(memory_id: str, db: AsyncSession, success: bool)
        await procedural_memory.record_usage(
            memory_id=str(procedure_id),
            db=db,
            success=success,
        )
        # record_usage() already implements running average:
        # new_rate = (old_rate * old_count + (1 if success else 0)) / (old_count + 1)
```

### Novel Workflow Extraction

When a conversation succeeds with 3+ tool calls and no matching procedure was found in pre-check, extract the workflow as a new procedure:

```python
async def maybe_create_procedural_memory(
    traces: list[TaskTrace],
    outcome: ConversationOutcome,
    user_query: str,
    consulted_procedures: list[UUID],
    db: AsyncSession,
):
    """Create new procedural memory from successful novel workflows."""
    
    # Only learn from success
    if outcome != ConversationOutcome.SUCCESS:
        return None
    
    # Only learn multi-step workflows (simple one-tool calls aren't worth storing)
    successful_traces = [t for t in traces if t.outcome == "success"]
    if len(successful_traces) < 3:
        return None
    
    # Don't duplicate if we already had a matching procedure
    if consulted_procedures:
        return None
    
    # Use LLM to extract a reusable workflow template
    workflow = await extract_workflow_template(successful_traces, user_query)
    
    if workflow and workflow.get("confidence", 0) >= 0.6:
        return await procedural_memory.create_workflow(
            db=db,
            name=workflow["name"],
            description=workflow["description"],
            workflow_template=workflow["template"],
            tags=workflow["tags"],
        )
    
    return None
```

### Integration with DiagnosisWorker (LOBSTER3-007)

**⚠️ Ownership: 003 provides classification and feedback as SERVICE functions. It does NOT own the orchestration.** The DiagnosisWorker (LOBSTER3-007) is the sole orchestrator that calls these functions in sequence. 003's `classify_conversation_outcome()`, `update_procedural_feedback()`, and `maybe_create_procedural_memory()` are pure service functions — they do not trigger each other and do not hook into the post-conversation background task directly.

The illustrative function below shows the call sequence. In production, this sequence lives in 007's `_process_conversation()` method:

```python
# ILLUSTRATIVE ONLY — actual orchestration is in LOBSTER3-007's DiagnosisWorker.
async def worker_learning_sequence(
    conversation_id: UUID,
    user_id: str,
    user_query: str,
    final_response: str,
    consulted_procedures: list[UUID],
    db: AsyncSession,
):
    """Run after conversation completes. Chains with existing memory extraction."""
    
    # 1. Get traces for this conversation
    traces = await get_traces_for_conversation(conversation_id, db)
    
    # 2. Classify outcome
    outcome = await classify_conversation_outcome(traces, final_response, user_query)
    
    # 3. Update procedural memory success rates
    await update_procedural_feedback(conversation_id, outcome, consulted_procedures, db)
    
    # 4. Maybe create new procedural memory from novel successful workflows
    await maybe_create_procedural_memory(traces, outcome, user_query, consulted_procedures, db)
    
    # 5. Store outcome classification for diagnosis (ticket 004)
    await store_conversation_outcome(conversation_id, outcome, db)
    
    return outcome
```

### Tracking Consulted Procedures

LOBSTER3-002 injects procedures into context, but we need to know WHICH ones were injected so we can update their success rates. The worker (007) runs asynchronously after the HTTP request ends, so `request_context` (an in-memory dict) is no longer available. **Consulted procedure IDs must be persisted durably.**

**Solution (updated by LOBSTER3-002 hardening)**: Store on the **triggering user message's** `metadata` JSONB field (the `messages` table row for the user message that initiated the turn). This is per-turn by construction — each user message is a separate DB row, so multi-turn conversations get independent consulted sets with no stale-ID or race-condition risks.

Additionally, each `task_trace` row carries a `user_message_id` FK pointing to the triggering user message. This provides a deterministic join path from traces to consulted IDs without ambiguous text matching.

```python
# 002 persists this on the user message's metadata JSONB:
{
    "consulted_procedure_ids": ["uuid-1", "uuid-2"],
    "consulted_at": "2026-02-21T03:00:00+00:00",
    "consulted_schema_version": 1
}
```

**Retrieval in 007's worker** (`get_consulted_procedures`) — joins via `task_traces.user_message_id`:

```python
async def get_consulted_procedures(
    user_message_id: UUID, db: AsyncSession
) -> list[UUID]:
    """Retrieve consulted procedure IDs from the triggering user message's metadata."""
    result = await db.execute(
        select(Message.meta).where(Message.id == user_message_id)
    )
    meta = result.scalar_one_or_none() or {}
    ids = meta.get("consulted_procedure_ids", [])
    return [UUID(pid) for pid in ids]
```

**Why per-message, not per-conversation?** Conversation-level storage (`Conversation.meta`) is overwritten each turn, causing two production bugs in multi-turn conversations: (1) stale IDs when turn N matches no procedures but turn N-1's IDs remain, and (2) race conditions when turn N+1 arrives before 007 processes turn N. Per-message storage eliminates both by construction.

## Files/Modules Likely Touched

- `margot-backend/app/services/learning/outcome.py` — New: outcome classification logic
- `margot-backend/app/services/learning/feedback.py` — New: procedural memory update + novel workflow extraction
- `margot-backend/app/services/memory/memory_manager.py` — Disable procedural writes in `extract_and_store_memories()` (guard `identify_workflow_patterns()` behind a feature flag or skip the procedural creation path). Semantic and episodic extraction remain untouched. This is required by Option 1 above — without this change, two independent paths create procedural memories from the same conversations.
- `margot-backend/app/routers/chat.py` — Consulted procedure IDs already persisted on `Message.meta` by 002; `user_message_id` already threaded to traces
- `margot-backend/app/models/task_trace.py` — `user_message_id` FK added by 002 migration; add conversation_outcome column or separate table
- `margot-backend/tests/test_outcome_classification.py` — Unit tests
- `margot-backend/tests/test_procedural_feedback.py` — Unit tests

## Acceptance Criteria (Pass/Fail)

- **Pass**: A conversation where all tool calls succeed is classified as SUCCESS.
- **Pass**: A conversation where >50% of tool calls error is classified as FAILURE.
- **Pass**: Ambiguous outcomes trigger LLM classification (gpt-4o-mini).
- **Pass**: When a consulted procedure leads to SUCCESS, its success_rate increases.
- **Pass**: When a consulted procedure leads to FAILURE, its success_rate decreases.
- **Pass**: A novel successful 3+ tool workflow creates a new procedural memory entry.
- **Pass**: Informational conversations (no tool calls) don't create procedures or update rates.
- **Fail**: Outcome classification adds >2s per worker-processed conversation.
- **Fail**: A single-tool-call conversation creates a procedural memory (too granular).

## Rollback

Remove 003 service-function calls from 007's DiagnosisWorker sequence. Procedural memory entries remain but stop receiving updates. No data corruption — success rates just freeze at their current values.
