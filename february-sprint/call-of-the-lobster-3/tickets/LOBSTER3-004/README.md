# LOBSTER3-004: Automatic Failure Diagnosis

Time estimate (aggressive): 6-8 hours

## Problem Statement

When Margot fails, the trace (LOBSTER3-001) records WHAT happened and the outcome classifier (LOBSTER3-003) records WHETHER it succeeded. But neither answers WHY it failed or WHAT WOULD HAVE WORKED. Today, Patrick is the diagnosis layer — he reads logs, figures out the root cause, writes a ticket, and Claude Code implements the fix. This ticket automates the diagnosis step so the system can reason about its own failures.

## Scope

- After a conversation is classified as FAILURE or PARTIAL (LOBSTER3-003), run an LLM-based diagnosis on the failure traces.
- Produce a structured diagnosis: root cause category, failing step, what went wrong, suggested fix strategy.
- Store diagnoses for downstream consumption by the adaptive response router (LOBSTER3-005).
- Diagnosis is triggered event-driven (not polling) via the DiagnosisWorker in LOBSTER3-007, with 5-second debounce per conversation.

## Non-Goals

- No automatic remediation (ticket 005 handles that).
- No real-time diagnosis during the conversation — this runs post-hoc via the background worker.
- No diagnosis of informational or successful conversations.
- No worker lifecycle management (LOBSTER3-007 handles startup/shutdown).

## Dependencies

- Upstream: LOBSTER3-001 (traces), LOBSTER3-003 (outcome classification triggers diagnosis).
- Downstream: LOBSTER3-005 (adaptive response router reads diagnoses).

## Technical Design

### When Diagnosis Runs

**⚠️ Illustrative only — 007's DiagnosisWorker owns this orchestration.** The code block below shows the logical chaining, but in production this sequence lives in 007's `_process_conversation()` method. Do NOT wire a separate `post_conversation_learning()` call from 004 — that would create duplicate processing alongside 007.

```python
# ILLUSTRATIVE — actual orchestration is in LOBSTER3-007's _process_conversation()
async def _process_conversation(...):
    # ... calls 003 services first (classify + feedback) ...
    outcome = await classify_conversation_outcome(...)
    
    # Only diagnose failures
    if outcome in (ConversationOutcome.FAILURE, ConversationOutcome.PARTIAL):
        await diagnose_failure(conversation_id, traces, user_query, final_response, db)
```

### Diagnosis Schema

```python
class FailureDiagnosis(Base):
    __tablename__ = "failure_diagnoses"
    
    id = Column(UUID, primary_key=True, default=uuid4)
    conversation_id = Column(UUID, ForeignKey("conversations.id"), nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    # Per-turn linkage (LOBSTER3-002 hardening): tie diagnosis to the triggering
    # user message when available so downstream adaptation can resolve consulted
    # procedures deterministically.
    user_message_id = Column(
        UUID,
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    
    # Root cause classification
    root_cause_category = Column(String, nullable=False)
    # Categories: "wrong_tool", "missing_tool", "bad_arguments", "api_error",
    #             "data_not_found", "auth_failure", "summarizer_loss",
    #             "context_overflow", "hallucination", "sequence_error"
    
    # Diagnosis detail
    failing_tool = Column(String, nullable=True)          # Which tool failed
    failing_step = Column(Integer, nullable=True)          # Which iteration
    diagnosis_text = Column(Text, nullable=False)          # LLM's explanation
    suggested_fix = Column(Text, nullable=True)            # What would have worked
    
    # Adaptation routing
    fix_strategy = Column(String, nullable=False)
    # Strategies: "new_procedure", "update_procedure", "new_skill",
    #             "prompt_update", "no_action", "needs_human"
    
    confidence = Column(Float, nullable=False)             # 0.0 - 1.0
    
    # Metadata
    processed = Column(Boolean, default=False)             # Has LOBSTER3-005 acted on this?
    created_at = Column(DateTime, default=func.now())
    # IMPORTANT: column named "meta" not "metadata" to avoid collision with
    # SQLAlchemy's Base.metadata attribute. See app/models/memory.py:42.
    meta = Column("metadata", JSONB, nullable=True)
```

### Diagnosis Prompt

```python
DIAGNOSIS_PROMPT = """You are analyzing a failed AI assistant task. Your job is to determine WHY it failed and WHAT should be done differently next time.

## User's Original Request
{user_query}

## Tool Execution Trace
{formatted_traces}

## Final Response to User
{final_response_excerpt}

## Conversation Outcome
{outcome} (classified by heuristic/LLM)

---

Analyze the failure and respond in this exact JSON format:
{{
    "root_cause_category": "<one of: wrong_tool, missing_tool, bad_arguments, api_error, data_not_found, auth_failure, summarizer_loss, context_overflow, hallucination, sequence_error>",
    "failing_tool": "<tool name or null>",
    "failing_step": <iteration number or null>,
    "diagnosis": "<2-3 sentence explanation of what went wrong>",
    "suggested_fix": "<specific description of what should have been done instead>",
    "fix_strategy": "<one of: new_procedure, update_procedure, new_skill, prompt_update, no_action, needs_human>",
    "confidence": <0.0 to 1.0>
}}

GUIDELINES:
- "wrong_tool": The coordinator chose a tool that couldn't accomplish the task.
- "missing_tool": No existing tool could accomplish this. A new skill/tool would fix it.
- "bad_arguments": Right tool, wrong parameters.
- "api_error": Tool was correct but the upstream API failed (rate limit, auth, etc).
- "data_not_found": Query was valid but the data doesn't exist.
- "summarizer_loss": Tool returned useful data but the summarizer stripped critical information.
- "context_overflow": Conversation was too long and early tool results were pruned.
- "hallucination": Coordinator fabricated information not present in tool results.
- "sequence_error": Tools were called in wrong order or missing prerequisite steps.

For fix_strategy:
- "new_procedure": Store a new workflow for this type of task.
- "update_procedure": An existing procedure needs refinement.
- "new_skill": A new tool/skill should be generated to handle this.
- "prompt_update": The coordinator prompt needs clarification for this case.
- "no_action": Transient error, not worth learning from (e.g., one-time API outage).
- "needs_human": Too complex or risky for automated resolution.

Set confidence LOW (<0.5) when the failure is ambiguous or could have multiple root causes.
Set confidence HIGH (>0.7) when the root cause is clear from the trace."""


async def diagnose_failure(
    conversation_id: UUID,
    traces: list[TaskTrace],
    user_query: str,
    final_response: str,
    db: AsyncSession,
) -> FailureDiagnosis:
    """Run LLM diagnosis on failed conversation."""
    
    formatted_traces = format_traces_for_diagnosis(traces)
    
    prompt = DIAGNOSIS_PROMPT.format(
        user_query=user_query,
        formatted_traces=formatted_traces,
        final_response_excerpt=final_response[:1000],
        outcome="FAILURE",  # or PARTIAL
    )

    # Derive identity/linkage from traces for deterministic downstream routing.
    resolved_user_id = next(
        (t.user_id for t in traces if t.user_id and t.user_id != "system"),
        "system",
    )
    resolved_user_message_id = next(
        (t.user_message_id for t in traces if t.user_message_id),
        None,
    )
    
    # Use fast worker model for cost efficiency
    llm_service = get_llm_service()
    fast_model = settings.fast_model
    if "/" not in fast_model:
        fast_model = f"openai/{fast_model}"

    response = await llm_service.get_completion(
        messages=[{"role": "user", "content": prompt}],
        model=fast_model,
        temperature=0.1,  # Low creativity for diagnosis
        max_tokens=500,
    )
    
    diagnosis_data = parse_json_response(response["content"])
    
    diagnosis = FailureDiagnosis(
        conversation_id=conversation_id,
        user_id=resolved_user_id,
        user_message_id=resolved_user_message_id,
        root_cause_category=diagnosis_data["root_cause_category"],
        failing_tool=diagnosis_data.get("failing_tool"),
        failing_step=diagnosis_data.get("failing_step"),
        diagnosis_text=diagnosis_data["diagnosis"],
        suggested_fix=diagnosis_data.get("suggested_fix"),
        fix_strategy=diagnosis_data["fix_strategy"],
        confidence=diagnosis_data["confidence"],
    )
    
    db.add(diagnosis)
    await db.commit()
    
    return diagnosis
```

### Trace Formatting for Diagnosis

The diagnosis prompt needs traces formatted for readability, not raw JSON:

```python
def format_traces_for_diagnosis(traces: list[TaskTrace]) -> str:
    lines = []
    for i, trace in enumerate(traces):
        status_emoji = {
            "success": "✅", "error": "❌", "empty": "⚠️", "partial": "🟡"
        }.get(trace.outcome, "❓")
        
        lines.append(f"Step {trace.iteration}: {status_emoji} `{trace.tool_name}`")
        lines.append(f"  Arguments: {json.dumps(trace.tool_arguments, indent=2)[:300]}")
        lines.append(f"  Outcome: {trace.outcome}")
        
        if trace.error_message:
            lines.append(f"  Error: {trace.error_message[:200]}")
        elif trace.result_summary:
            lines.append(f"  Result (truncated): {trace.result_summary[:200]}")
        
        if trace.was_summarized:
            lines.append(f"  ⚠️ Result was compressed by summarizer")
        
        lines.append(f"  Duration: {trace.duration_ms}ms")
        lines.append("")
    
    return "\n".join(lines)
```

### Cost Control

Diagnosis only runs on failures (minority of conversations). At gpt-4o-mini rates (~$0.00015/1K input tokens), a typical diagnosis with 10 traces costs ~$0.001. Even with 100 failed conversations/day, diagnosis adds ~$0.10/day.

## Files/Modules Likely Touched

- `margot-backend/app/models/failure_diagnosis.py` — New model. **Alembic note**: `alembic/env.py:22` only imports `from app.models import memory`. Add `from app.models import failure_diagnosis  # noqa: F401` to `env.py` or define the model in `memory.py`.
- `margot-backend/alembic/versions/XXX_add_failure_diagnoses_table.py` — Migration
- `margot-backend/app/services/learning/diagnosis.py` — New: diagnosis logic and prompt
- `margot-backend/app/services/learning/worker.py` (or 007 integration module) — call `diagnose_failure(...)` from DiagnosisWorker sequence
- `margot-backend/tests/test_diagnosis.py` — Unit tests with synthetic failure traces

## Acceptance Criteria (Pass/Fail)

- **Pass**: A conversation classified as FAILURE produces a `failure_diagnoses` row.
- **Pass**: Diagnosis correctly identifies `root_cause_category` for common failure modes (wrong tool, API error, empty results).
- **Pass**: `fix_strategy` matches the root cause (e.g., "missing_tool" → "new_skill").
- **Pass**: Confidence is set LOW for ambiguous failures and HIGH for clear-cut ones.
- **Pass**: Diagnosis uses gpt-4o-mini and costs <$0.002 per diagnosis.
- **Pass**: Conversations classified as SUCCESS, INFORMATIONAL, or ABANDONED are NOT diagnosed (no wasted compute).
- **Fail**: Diagnosis takes >10s per conversation.
- **Fail**: JSON parsing failures from the LLM crash the background task instead of graceful fallback.

## Rollback

Remove the `diagnose_failure(...)` step from 007's DiagnosisWorker sequence. Drop the `failure_diagnoses` table. No downstream impact until LOBSTER3-005 is implemented.
