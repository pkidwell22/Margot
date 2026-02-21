# LOBSTER3-001: Universal Trace Emitter

Time estimate (aggressive): 4-6 hours

## Problem Statement

Failure information is lost. When the coordinator calls a tool and it fails — wrong tool chosen, API error, bad arguments, summarizer strips critical data — the failure exists only as a message in the conversation history. There is no structured trace. LOBSTER2-004/005 proved that structured traces work for browser failures, but that pattern was never generalized to the coordinator's ReAct loop.

Without structured traces, no downstream system (diagnosis, adaptation, procedural memory) can operate. This ticket is the foundation of the entire learning loop.

## Scope

- Instrument `execute_tool_call()` (chat.py:1414) to emit a structured trace record after every tool dispatch.
- Traces capture both successes and failures with enough context for downstream diagnosis.
- Store traces in a new lightweight `task_traces` table.
- Expose traces to LOBSTER3-007's DiagnosisWorker pipeline (consumed by 003/004 service functions).
- Handle non-conversation callers: `execute_tool_call()` is called by heartbeat_service.py:687 and watch_registry.py:834 without a conversation context. Traces from these paths must work with `conversation_id=NULL`.

## Non-Goals

- No diagnosis logic (ticket 004).
- No procedural memory updates (ticket 003).
- No changes to tool execution behavior — traces are observational only.
- No UI exposure of traces.
- No direct summarizer field population at trace time — summarization happens ~1300 lines later in the ReAct loop (chat.py:2760), not inside `execute_tool_call()`. Summarizer effects are correlated post-hoc via trace_id (see Summarizer Tracking section).

## Dependencies

- Upstream: None. This can start immediately.
- Downstream: LOBSTER3-003, LOBSTER3-004, LOBSTER3-007.

## Technical Design

### Trace Schema

```python
# New table: task_traces
class TaskTrace(Base):
    __tablename__ = "task_traces"
    
    id = Column(UUID, primary_key=True, default=uuid4)
    
    # IMPORTANT: conversation_id is NULLABLE.
    # execute_tool_call() is shared across coordinator ReAct loop, heartbeat_service.py:687,
    # and watch_registry.py:834. Heartbeat/watch callers have no conversation context.
    # Downstream diagnosis (004) filters on conversation_id IS NOT NULL.
    conversation_id = Column(UUID, ForeignKey("conversations.id"), nullable=True, index=True)
    # IMPORTANT: ChatRequest.user_id is Optional[str] (chat.py:1150).
    # Heartbeat/watch callers also have no user context.
    # Default to "system" for non-user callers to keep NOT NULL for clean indexing.
    user_id = Column(String, nullable=False, default="system", index=True)
    iteration = Column(Integer, nullable=True)           # ReAct loop iteration number (NULL for heartbeat/watch)
    
    # Caller context
    source = Column(String, nullable=False, default="coordinator")  # "coordinator" | "heartbeat" | "watch"
    
    # What was attempted
    tool_name = Column(String, nullable=False, index=True)
    tool_arguments = Column(JSONB, nullable=False)        # Arguments as passed
    user_intent = Column(Text, nullable=True)             # The original user query (NULL for heartbeat/watch)
    
    # What happened
    outcome = Column(String, nullable=False)              # "success" | "error" | "empty" | "partial"
    result_summary = Column(Text, nullable=True)          # Compressed result (pre-summarizer)
    error_message = Column(Text, nullable=True)           # If outcome != "success"
    error_type = Column(String, nullable=True)            # Exception class name
    
    # Context for diagnosis
    duration_ms = Column(Integer, nullable=True)          # Execution time
    result_size_chars = Column(Integer, nullable=True)    # Raw result size before summarization
    
    # Summarizer tracking — populated AFTER execution via trace_id correlation.
    # Summarization happens at chat.py:2760, not inside execute_tool_call().
    # The ReAct loop must look up this trace by id after summarization and update these fields.
    was_summarized = Column(Boolean, default=False)
    summarizer_preserved_fields = Column(JSONB, nullable=True)
    
    # Diagnosis tracking — set to True by DiagnosisWorker (LOBSTER3-007)
    # after traces have been processed through the diagnosis pipeline.
    # Trace retention cleanup (007) never deletes undiagnosed failure traces.
    diagnosed = Column(Boolean, default=False, index=True)
    
    # Metadata — IMPORTANT: column named "meta" not "metadata" to avoid
    # collision with SQLAlchemy's Base.metadata attribute.
    # Follows existing codebase convention (see app/models/memory.py:42).
    created_at = Column(DateTime, default=func.now())
    meta = Column("metadata", JSONB, nullable=True)      # Extensible catch-all
```

**Alembic migration note**: The migration must target the current Alembic head. The project uses a merged branch chain — check `alembic heads` and set `down_revision` to the single current head. Do NOT create a new branch. See `alembic/versions/009_add_conversation_pin_order_and_indexes.py` and `e7f8a9b0c1d2_add_flexible_scheduling_and_lifecycle.py` for the current chain pattern.

### Emission Point

Inside `execute_tool_call()` (chat.py:1414), wrap each tool dispatch in a trace context:

```python
async def execute_tool_call(self, tool_name, arguments, ...,
                           source: str = "coordinator"):
    """
    source: "coordinator" | "heartbeat" | "watch"
    Heartbeat/watch callers pass source explicitly. conv_id, iteration,
    and user_intent will be None for non-coordinator callers.
    """
    trace = TaskTrace(
        conversation_id=conv_id,      # None for heartbeat/watch — column is nullable
        user_id=user_id or "system",  # Explicit None bypasses Column default; coalesce here
        iteration=current_iteration,   # None for heartbeat/watch
        source=source,
        tool_name=tool_name,
        tool_arguments=arguments,
        user_intent=original_user_query,  # None for heartbeat/watch
    )
    
    start_time = time.monotonic()
    try:
        result = await _dispatch_tool(tool_name, arguments, ...)  # existing dispatch
        
        trace.outcome = classify_outcome(tool_name, result)  # see below
        trace.result_summary = truncate(str(result), 2000)
        trace.duration_ms = int((time.monotonic() - start_time) * 1000)
        trace.result_size_chars = len(str(result))
        
    except Exception as e:
        trace.outcome = "error"
        trace.error_message = str(e)
        trace.error_type = type(e).__name__
        trace.duration_ms = int((time.monotonic() - start_time) * 1000)
        raise  # Don't change existing error handling
    
    finally:
        # Persist ALL traces regardless of outcome.
        # Sampling is applied as a RETENTION policy (LOBSTER3-007 cleanup),
        # not a persistence filter. This prevents outcome classification bias —
        # conversations with only successful tool calls must still be classified
        # so procedural memory success rates and quality gate pattern counts
        # remain accurate. See "Sampling as Retention" section below.
        await persist_trace(trace)  # Fire-and-forget, never blocks the ReAct loop
    
    return result
```

### Outcome Classification

Not all "successful" API calls are actually successful. A tool that returns `{"results": []}` technically succeeded but the coordinator got nothing useful. Classification:

```python
def classify_outcome(tool_name: str, result: Any) -> str:
    if result is None:
        return "empty"
    
    result_str = str(result)
    
    # Check for error patterns in "successful" responses
    if any(pattern in result_str.lower() for pattern in [
        '"success": false', '"error":', 'rate limit', 'quota exceeded',
        'permission denied', 'not found', 'unauthorized'
    ]):
        return "error"
    
    # Check for empty results
    if any(pattern in result_str for pattern in [
        '"results": []', '"messages": []', '"rows": []',
        '"items": []', '"data": []'
    ]):
        return "empty"
    
    # Check result size — suspiciously small results for data-fetch tools
    if len(result_str) < 50 and tool_name.startswith(("gcloud_", "github_", "search_")):
        return "partial"
    
    return "success"
```

### Persistence Strategy

Traces must NEVER slow down the ReAct loop. Use fire-and-forget with a bounded queue:

```python
# In-memory buffer, flushed periodically or at conversation end
_trace_buffer: list[TaskTrace] = []
_TRACE_BUFFER_MAX = 50

async def persist_trace(trace: TaskTrace):
    _trace_buffer.append(trace)
    if len(_trace_buffer) >= _TRACE_BUFFER_MAX:
        await flush_traces()

async def flush_traces() -> set[UUID | None]:
    """Batch insert all buffered traces. Called at conversation end.
    
    Returns the set of conversation_ids that were flushed (may include None
    for heartbeat/watch traces). The caller (007's post_conversation_finalize)
    uses this to notify the DiagnosisWorker for ALL flushed conversations,
    not just the one that triggered the flush.
    """
    if not _trace_buffer:
        return set()
    flushed_ids = {t.conversation_id for t in _trace_buffer}
    async with get_db_session() as db:
        db.add_all(_trace_buffer.copy())
        await db.commit()
    _trace_buffer.clear()
    return flushed_ids
```

**⚠️ Notify ordering contract (LOBSTER3-007)**: The DiagnosisWorker must be notified *after* `flush_traces()` commits, not on individual `persist_trace()` calls. If the worker is notified before the DB commit, it wakes, queries the DB, and finds no traces. The notification call belongs in the post-conversation hook that calls `flush_traces()`, not inside `persist_trace()`. See 007's "Trace → Worker Notification" section.

### Sampling as Retention (Not Persistence)

**All traces are persisted at 100%.** Sampling is applied as a *retention* policy by LOBSTER3-007's cleanup job, not as a persistence filter at emit time. This is critical because:

1. **Outcome classification correctness**: If success traces were sampled before persistence, conversations where all tool calls succeed would have a ~41% chance of zero persisted traces at 10% sampling. The worker (notified after `flush_traces()` commits) would never fire, and the conversation's outcome would never be classified. This biases the outcome distribution toward failure/partial and makes procedural memory success rates unreliable.

2. **Quality gate pattern counts**: LOBSTER3-006's noise filter requires counting repeated failure patterns. If success traces are missing, the denominator (total conversations) is wrong and thresholds fire too aggressively.

**Retention tiers** (enforced by LOBSTER3-007 cleanup):
- **Failure/error/empty/partial traces**: Retained 90 days (diagnosed) or indefinitely (undiagnosed).
- **Success traces, already processed by worker**: Retained `TRACE_SUCCESS_RETENTION_HOURS` (default: 48 hours). This is where "sampling" effectively happens — processed success traces are cleaned up quickly.
- **Success traces, not yet processed**: 30-day safety net. If the worker hasn't processed these in 30 days, something is wrong — clean up anyway (see 007 cleanup).
- **Non-coordinator traces**: 14 days.

```python
import os

# How long to keep processed success traces before cleanup removes them.
# This replaces the old TRACE_SUCCESS_SAMPLE_RATE approach.
TRACE_SUCCESS_RETENTION_HOURS = int(os.getenv("TRACE_SUCCESS_RETENTION_HOURS", "48"))
```

**This resolves the cross-ticket ambiguity**: Sprint README said "10% success sampling", ticket 001 said "trace every tool call". The answer: every tool call is persisted, processed by the worker, and then success traces are cleaned up after a short retention window. The net storage effect is similar to 10% sampling, but outcome classification sees 100% of conversations.

### Summarizer Tracking

Summarization happens at `chat.py:2760`, approximately 1300 lines after `execute_tool_call()`. The trace is emitted at execution time and **cannot** know whether summarization will occur.

**Solution**: Use a per-conversation correlation map (NOT a return signature change). Changing `execute_tool_call()` to return `(result, trace_id)` would break at least 3 callers (chat.py:2646, heartbeat_service:687, watch_registry:834). Instead, maintain a lightweight dict keyed by `tool_call_id` → `trace_id`:

```python
# In trace_emitter.py

# Maps tool_call_id → trace_id for summarizer correlation.
# Keyed by tool_call_id (NOT (conversation_id, iteration)) because a single
# ReAct iteration can execute multiple tool calls in parallel (see chat.py
# parallel tool dispatch path). Using (conversation_id, iteration) as the key
# would cause later parallel calls to overwrite earlier ones, corrupting
# was_summarized updates and downstream diagnosis signals.
# Populated by emit_trace(), consumed after summarization in the ReAct loop.
# Cleared per-conversation via clear_correlation(conversation_id).
_trace_correlation: dict[str, UUID] = {}  # tool_call_id → trace_id

# Reverse mapping: conversation_id → set of tool_call_ids.
# Needed so clear_correlation() can remove ONLY this conversation's entries
# without wiping tool_call_ids from other concurrent conversations.
_conversation_tool_calls: dict[UUID | None, set[str]] = {}  # conversation_id → {tool_call_ids}

def register_trace_id(tool_call_id: str, trace_id: UUID, conversation_id: UUID | None = None):
    """Called inside emit_trace() after creating the trace object."""
    if tool_call_id:
        _trace_correlation[tool_call_id] = trace_id
        if conversation_id not in _conversation_tool_calls:
            _conversation_tool_calls[conversation_id] = set()
        _conversation_tool_calls[conversation_id].add(tool_call_id)

def get_trace_id(tool_call_id: str) -> UUID | None:
    """Called after summarization to find the trace to update."""
    return _trace_correlation.get(tool_call_id)

def clear_correlation(conversation_id: UUID):
    """Clear correlation entries for a specific conversation only.
    
    Called at conversation end alongside flush_traces(). Uses the reverse
    mapping to find and remove ONLY this conversation's tool_call_ids,
    leaving other concurrent conversations' entries intact.
    
    ⚠️ DO NOT call with no args or clear the entire dict — that would
    corrupt active correlation mappings for concurrent conversations.
    """
    tool_call_ids = _conversation_tool_calls.pop(conversation_id, set())
    for k in tool_call_ids:
        _trace_correlation.pop(k, None)
```

```python
# In the ReAct loop, after tool_summarizer.summarize_if_needed() at chat.py:2760:
# tool_call_id is available from the model's tool_use response block.
if was_summarized:
    trace_id = get_trace_id(tool_call_id)
    if trace_id:
        await update_trace_summarizer_fields(
            trace_id=trace_id,
            was_summarized=True,
            preserved_fields=extract_preserved_fields(summary),
        )
```

**Key advantage**: No changes to `execute_tool_call()`'s return signature. Heartbeat/watch callers are completely unaffected.

**Note on `tool_call_id`**: The model's tool_use response block includes a unique `id` field (the tool_call_id). This is already available in the ReAct loop where `execute_tool_call()` is invoked. The emitter must accept `tool_call_id` as an additional parameter and use it as the correlation key. For heartbeat/watch callers that don't have a tool_call_id, generate a UUID as fallback.

## Files/Modules Likely Touched

- `margot-backend/app/models/task_trace.py` — New model. **Alembic note**: `alembic/env.py:22` only imports `from app.models import memory`. New model modules are not auto-discovered. Either add `TaskTrace` to `app/models/memory.py` or add `from app.models import task_trace  # noqa: F401` to `alembic/env.py` so autogenerate detects the table.
- `margot-backend/alembic/versions/XXX_add_task_traces_table.py` — Migration
- `margot-backend/app/routers/chat.py` — Instrument `execute_tool_call()` (~lines 1414-1700) and flush at conversation end
- `margot-backend/app/services/learning/__init__.py` — New package
- `margot-backend/app/services/learning/trace_emitter.py` — Trace classification and persistence logic
- `margot-backend/tests/test_trace_emitter.py` — Unit tests

## Acceptance Criteria (Pass/Fail)

- **Pass**: Every tool call in a ReAct loop produces a `task_traces` row with correct outcome classification.
- **Pass**: Tool call failures (exceptions) are traced with error_type and error_message at 100% capture rate.
- **Pass**: Empty/partial results from "successful" API calls are classified as "empty" or "partial", not "success".
- **Pass**: Trace emission adds <5ms overhead per tool call (fire-and-forget).
- **Pass**: Traces are batch-flushed at conversation end (not individual inserts per tool call).
- **Pass**: Heartbeat and watch callers produce traces with `conversation_id=NULL` and `source="heartbeat"|"watch"` without errors.
- **Pass**: Summarizer fields (`was_summarized`, `summarizer_preserved_fields`) are updated via correlation map lookup after summarization, not at emission time. No change to `execute_tool_call()` return signature.
- **Pass**: Parallel tool calls in the same ReAct iteration do not collide in correlation mapping (`tool_call_id` key is unique per call).
- **Pass**: ALL tool calls are persisted (no sampling at persist time). Sampling is a retention policy enforced by LOBSTER3-007 cleanup.
- **Fail**: Any trace emission failure causes the ReAct loop to error or slow down.
- **Fail**: Traces are missing for any tool dispatch path in `execute_tool_call()`.
- **Fail**: Non-coordinator callers (heartbeat/watch) fail due to NOT NULL constraint on conversation_id.

## Rollback

Drop the `task_traces` table and remove the instrumentation wrapper from `execute_tool_call()`. No other systems depend on traces until LOBSTER3-003+.
