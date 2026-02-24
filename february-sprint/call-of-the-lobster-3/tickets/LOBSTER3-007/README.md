# LOBSTER3-007: Learning Loop Integration + Daily Digest

Time estimate (aggressive): 6-8 hours

## Problem Statement

Tickets 001–006 build six independent components: trace emitter, procedural pre-check, outcome feedback, failure diagnosis, adaptive response router, and quality gates. Each has its own entry point, its own data model, and its own test suite. But none of them are wired into a single lifecycle. There is no startup task that launches the diagnosis worker, no shutdown hook that flushes pending traces, no daily digest that tells Patrick what Margot learned, and no end-to-end test that proves a failure in conversation A improves conversation B.

This ticket is the wiring harness. It connects the six components into one autonomous learning loop and adds observability so the system can be monitored and tuned in production.

## Scope

- Wire the full learning lifecycle into the application startup/shutdown.
- Implement the event-driven diagnosis worker with 5-second debounce.
- Implement the daily digest email summarizing all learning activity.
- Add trace retention cleanup (48h processed successes, 90d diagnosed failures, indefinite undiagnosed failures).
- Write end-to-end integration tests proving the loop closes.
- Add basic monitoring counters (traces/day, diagnoses/day, adaptations/day).

## Non-Goals

- No new learning logic — all signals (TRACE, DIAGNOSE, CONSULT, FEEDBACK) are built in 001-006.
- No UI dashboard (counters are logged + emailed in digest).
- No changes to quality gate thresholds (those are tuned in Phase 5 after real data).

## Dependencies

- Upstream: ALL of LOBSTER3-001 through LOBSTER3-006.
- Downstream: None. This is the capstone ticket.

## Technical Design

### 1. Event-Driven Diagnosis Worker

Replaces the polling pattern described in early 004 drafts. Traces trigger diagnosis via `asyncio.Event` with a 5-second debounce per conversation — this naturally batches multi-failure conversations into a single diagnosis call.

```python
# app/services/learning/worker.py

class DiagnosisWorker:
    """Event-driven background worker for failure diagnosis."""
    
    def __init__(self):
        self._trigger = asyncio.Event()
        self._pending_conversations: set[UUID] = set()
        self._running = False
        self._task: asyncio.Task | None = None
    
    def notify(self, conversation_id: UUID):
        """Called from post-conversation finalize hook AFTER flush_traces() commits.
        NOT called from individual persist_trace() or trace_store.save() calls.
        See 'Trace → Worker Notification' section for ordering contract."""
        self._pending_conversations.add(conversation_id)
        self._trigger.set()
    
    async def start(self):
        """Launch the worker as a background task."""
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("DiagnosisWorker started (event-driven, 5s debounce)")
    
    async def stop(self):
        """Graceful shutdown — process remaining pending conversations."""
        self._running = False
        self._trigger.set()  # Wake up if sleeping
        if self._task:
            await asyncio.wait_for(self._task, timeout=30)
        logger.info("DiagnosisWorker stopped")
    
    async def _run_loop(self):
        while self._running:
            await self._trigger.wait()
            self._trigger.clear()
            
            # 5-second debounce: wait for conversation to finish emitting traces
            await asyncio.sleep(5)
            
            # Drain any additional triggers that arrived during debounce
            self._trigger.clear()
            
            # Grab and clear pending set atomically
            to_process = self._pending_conversations.copy()
            self._pending_conversations.clear()
            
            for conv_id in to_process:
                try:
                    await self._process_conversation(conv_id)
                except Exception as e:
                    logger.error(f"Diagnosis failed for conversation {conv_id}: {e}")
    
    async def _process_conversation(self, conversation_id: UUID):
        """Full pipeline: classify outcome → diagnose failures → route adaptations."""
        async with get_db_session() as db:
            traces = await get_traces_for_conversation(conversation_id, db)
            if not traces:
                return
            
            # Skip if already diagnosed
            undiagnosed = [t for t in traces if not t.diagnosed]
            if not undiagnosed:
                return
            
            # Fetch conversation context needed by 003/004 signatures.
            # The Conversation model does NOT have initial_query or final_response
            # fields. These must be derived from the messages table.
            # Use a helper that queries:
            #   user_query = first message with role='user' for this conversation_id
            #   final_response = last message with role='assistant' for this conversation_id
            # Fallback to trace data if messages are unavailable.
            user_query, final_response = await get_conversation_bookends(conversation_id, db)
            if not user_query:
                user_query = traces[0].user_intent or ""
            
            # 1. Classify outcome (LOBSTER3-003)
            # Signature: classify_conversation_outcome(traces, final_response, user_query)
            outcome = await classify_conversation_outcome(traces, final_response, user_query)
            
            # 2. Update procedural feedback (LOBSTER3-003)
            # Resolve consulted procedures from per-turn message metadata using
            # undiagnosed traces' user_message_id linkage.
            consulted = await get_consulted_procedures_for_traces(undiagnosed, db)
            await update_procedural_feedback(conversation_id, outcome, consulted, db)

            # Derive a real user_id for procedural creation (003 rejects blank/system).
            workflow_user_id = next(
                (t.user_id for t in undiagnosed if t.user_id and t.user_id != "system"),
                "",
            )
            
            # 3. Diagnose if failure/partial (LOBSTER3-004)
            # Signature: diagnose_failure(conversation_id, traces, user_query, final_response, db)
            if outcome in (ConversationOutcome.FAILURE, ConversationOutcome.PARTIAL):
                diagnosis = await diagnose_failure(
                    conversation_id, traces, user_query, final_response, db
                )
                
                # 4. Route through quality gates → adaptation (LOBSTER3-005 + 006)
                if diagnosis and diagnosis.confidence >= LEARNING_CONFIG.min_diagnosis_confidence:
                    await adaptation_router.process_diagnosis(diagnosis, db)
            
            # 5. Maybe extract novel workflow from success (LOBSTER3-003)
            # Signature: maybe_create_procedural_memory(
            #   traces, outcome, user_query, consulted_procedures, db, user_id
            # )
            elif outcome == ConversationOutcome.SUCCESS:
                await maybe_create_procedural_memory(
                    traces, outcome, user_query, consulted, db, user_id=workflow_user_id
                )
            
            # Mark traces as diagnosed
            for t in undiagnosed:
                t.diagnosed = True
            await db.commit()
            
            # Increment daily counters
            COUNTERS["traces_processed"] += len(undiagnosed)
            COUNTERS["diagnoses_run"] += 1 if outcome in (
                ConversationOutcome.FAILURE,
                ConversationOutcome.PARTIAL,
            ) else 0


# Singleton instance
diagnosis_worker = DiagnosisWorker()


async def get_conversation_bookends(conversation_id: UUID, db: AsyncSession) -> tuple[str, str]:
    """Fetch the first user message and last assistant message for a conversation.
    
    The Conversation model does NOT have initial_query or final_response fields.
    These must be derived from the messages table.
    
    Returns:
        (user_query, final_response) — empty strings if not found.
    """
    # First user message
    first_user = await db.execute(
        select(Message.content)
        .where(Message.conversation_id == conversation_id, Message.role == "user")
        .order_by(Message.created_at.asc())
        .limit(1)
    )
    user_query = (first_user.scalar_one_or_none() or "")
    
    # Last assistant message
    last_assistant = await db.execute(
        select(Message.content)
        .where(Message.conversation_id == conversation_id, Message.role == "assistant")
        .order_by(Message.created_at.desc())
        .limit(1)
    )
    final_response = (last_assistant.scalar_one_or_none() or "")
    
    return user_query, final_response
```


### Token Truncation for Diagnosis Prompts

```python
# When a conversation has many traces (50+), the diagnosis prompt (004) can blow
# up in token count. The worker must truncate before passing to the LLM:
#
# MAX_TRACES_PER_DIAGNOSIS = 20  # Hard cap on traces sent to diagnosis prompt
#
# Strategy:
# 1. Include ALL error/empty/partial traces (these are the signal).
# 2. If still under cap, fill remaining slots with success traces for context.
# 3. If error traces alone exceed cap, take the first 5 + last 5 + a summary
#    line: "... and {N} more error traces with similar patterns"
# 4. Always include a header: "Showing {shown}/{total} traces (truncated)"
#
# This keeps diagnosis cost bounded at ~$0.002 per call regardless of
# conversation length, while preserving the most diagnostic signal.
```

### Consulted Procedure Retrieval Contract

**(Updated by LOBSTER3-002 hardening)** Consulted IDs are stored **per-turn** on the
triggering user message's `metadata` JSONB, not on `Conversation.meta`. Each
`task_trace` row carries a `user_message_id` FK that provides a deterministic
join path — no ambiguous text matching required.

The worker groups traces by `user_message_id`, then reads the consulted set from
the linked message's metadata:

```python
async def get_consulted_procedures(
    user_message_id: UUID, db: AsyncSession
) -> list[UUID]:
    """Retrieve consulted procedure IDs from the triggering user message's metadata.

    Schema v1 (set by 002):
        messages.metadata = {
            "consulted_procedure_ids": ["uuid-1", ...],
            "consulted_at": "2026-02-21T03:00:00+00:00",
            "consulted_schema_version": 1,
        }
    """
    result = await db.execute(
        select(Message.meta).where(Message.id == user_message_id)
    )
    meta = result.scalar_one_or_none() or {}
    ids = meta.get("consulted_procedure_ids", [])
    return [UUID(pid) for pid in ids]


async def get_consulted_procedures_for_traces(
    traces: list[TaskTrace], db: AsyncSession
) -> list[UUID]:
    """Union consulted IDs across all unique user_message_id values in traces."""
    consulted: set[UUID] = set()
    for t in traces:
        if not t.user_message_id:
            continue
        consulted.update(await get_consulted_procedures(t.user_message_id, db))
    return list(consulted)
```

The worker must NOT rely on `Conversation.meta` (stale-ID risk in multi-turn)
or request-local `request_context` (unavailable in async worker).

### 2. Application Lifecycle Hooks

**IMPORTANT**: The app already uses FastAPI's `lifespan` context manager (`app/main.py:43`). Do NOT add separate `@app.on_event("startup")` / `@app.on_event("shutdown")` hooks — mixing both patterns causes ordering bugs and is deprecated in modern FastAPI. Integrate into the existing lifespan.

```python
# In app/main.py — modify the EXISTING lifespan context manager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # ... existing startup logic ...
    
    # Learning loop startup
    await diagnosis_worker.start()
    await digest_scheduler.start()
    logger.info("Learning loop started")
    
    yield
    
    # Learning loop shutdown (runs before existing shutdown logic)
    await flush_traces()  # From LOBSTER3-001's trace buffer
    await diagnosis_worker.stop()
    await digest_scheduler.stop()
    logger.info("Learning loop stopped")
    
    # ... existing shutdown logic ...
```

### 3. Trace → Worker Notification

Wire trace persistence to trigger the worker. **Critical ordering**: notify AFTER `flush_traces()` commits to DB, not on individual `persist_trace()` calls. The worker queries the DB on wake — if notified before commit, it finds no traces.

```python
# In the post-conversation hook (NOT inside persist_trace or flush_traces)

async def post_conversation_finalize(conversation_id: UUID, ...):
    """Called after conversation completes. Flushes traces, then notifies worker."""
    
    # 1. Flush buffered traces to DB (from LOBSTER3-001)
    # ⚠️ flush_traces() is GLOBAL — it flushes ALL buffered traces, not just
    # this conversation's. This means other conversations' traces may be
    # flushed as a side effect. To ensure those conversations also get
    # processed, flush_traces() returns the set of conversation_ids that
    # were actually flushed.
    flushed_conversation_ids = await flush_traces()  # Returns set[UUID | None]
    
    # 2. Clear trace correlation map for THIS conversation only (from LOBSTER3-001)
    # Uses reverse mapping (conversation_id → tool_call_ids) to remove only
    # this conversation's entries, leaving concurrent conversations intact.
    # Any other flushed conversations keep their correlation entries until
    # their own finalize hook runs.
    clear_correlation(conversation_id)
    
    # 3. THEN notify the worker for ALL flushed conversations — traces are now durable.
    # Only notify for coordinator conversations with a conversation_id.
    # Heartbeat/watch traces (conversation_id=NULL) are stored for
    # observability but don't feed the diagnosis pipeline.
    for conv_id in flushed_conversation_ids:
        if conv_id is not None:
            diagnosis_worker.notify(conv_id)
```

### 4. Daily Digest Email

Compiles learning activity from the past 24 hours and sends via email. Only sends when there's something to report.

**⚠️ Delivery Implementation Note**: There is no generic `send_email()` service in the backend. Email today flows exclusively through Gmail MCP tools, which require the coordinator's user/connection context (OAuth tokens, active session). A background worker running at midnight does NOT have this context.

**Options (choose one at implementation time)**:
1. **Stored OAuth path (RECOMMENDED)** — Use the productivity Google account's stored refresh token (from Keychain/Fernet) to make a direct Gmail API call without going through MCP. Most reliable for background tasks. The `gmail.send` scope is already configured (`oauth_service.py:43`) and encrypted refresh tokens are retrievable via `connection_manager.py:321`. Requires an explicit config key (`DIGEST_GMAIL_CONNECTION_ID`) specifying which connection to use, plus graceful handling of re-auth failures (queue the digest content and retry on next successful auth, or log a warning).
2. **Queue-and-send pattern** — Queue the digest content in the database. On Patrick's next conversation, the coordinator detects a pending digest and sends it via Gmail MCP tools as a side-effect. Simpler but delayed.
3. **SMTP fallback** — Use a lightweight SMTP relay (e.g., SendGrid, Resend) for system-generated emails only. Decouples from Google OAuth entirely.

The pseudocode below uses `send_email()` as a placeholder — the implementer must wire it to whichever delivery mechanism is chosen.

```python
# app/services/learning/digest.py

class DigestScheduler:
    """Sends daily learning digest email at midnight."""
    
    def __init__(self):
        self._task: asyncio.Task | None = None
        self._running = False
    
    async def start(self):
        self._running = True
        self._task = asyncio.create_task(self._schedule_loop())
    
    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
    
    async def _schedule_loop(self):
        while self._running:
            # Sleep until next midnight
            now = datetime.now()
            tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            await asyncio.sleep((tomorrow - now).total_seconds())
            
            if self._running:
                await self._send_digest()
    
    async def _send_digest(self):
        """Compile and send the daily learning digest."""
        since = datetime.utcnow() - timedelta(hours=24)
        
        async with get_db_session() as db:
            # Gather stats
            stats = await gather_digest_stats(since, db)
        
        # Skip if nothing happened
        if stats["total_traces"] == 0 and stats["total_adaptations"] == 0:
            return
        
        body = format_digest_email(stats)
        
        # Send via Margot's Gmail tools
        await send_email(
            to=PATRICK_EMAIL,
            subject=f"Margot Learning Digest — {datetime.now().strftime('%B %d, %Y')}",
            body=body,
        )


async def gather_digest_stats(since: datetime, db: AsyncSession) -> dict:
    """Pull all learning activity from the last 24 hours."""
    return {
        "total_traces": await count_traces_since(since, db),
        "failure_traces": await count_traces_since(since, db, outcome="error"),
        "success_traces": await count_traces_since(since, db, outcome="success"),
        "top_error_category": await top_error_category_since(since, db),
        "diagnoses_run": await count_diagnoses_since(since, db),
        "new_workflows": await get_new_workflows_since(since, db),
        "updated_workflows": await get_updated_workflows_since(since, db),
        "new_skills": await get_new_skills_since(since, db),
        "disabled_skills": await get_disabled_skills_since(since, db),
        "memory_updates": await count_memory_updates_since(since, db),
        "gates_blocked": await get_gate_blocks_since(since, db),
        "recurring_patterns": await get_recurring_failures(since, db),
        "total_adaptations": 0,  # Calculated from above
    }


def format_digest_email(stats: dict) -> str:
    """Format stats into a readable email body."""
    sections = [f"# Margot Learning Digest\n"]
    
    # Traces
    sections.append(f"## Traces Captured")
    sections.append(f"- Total: {stats['total_traces']}")
    sections.append(f"- Failures: {stats['failure_traces']}")
    sections.append(f"- Successes (processed, retained {TRACE_SUCCESS_RETENTION_HOURS}h): {stats['success_traces']}")
    if stats["top_error_category"]:
        sections.append(f"- Most common error: {stats['top_error_category']}")
    
    # Workflows
    if stats["new_workflows"]:
        sections.append(f"\n## New Workflows Stored")
        for wf in stats["new_workflows"]:
            sections.append(f"- **{wf['name']}**: {wf['description'][:100]}")
    
    if stats["updated_workflows"]:
        sections.append(f"\n## Workflows Updated")
        for wf in stats["updated_workflows"]:
            sections.append(f"- **{wf['name']}** (v{wf['version']})")
    
    # Skills
    if stats["new_skills"]:
        sections.append(f"\n## Skills Generated")
        for sk in stats["new_skills"]:
            sections.append(f"- **{sk['name']}**: {sk['description'][:100]}")
    
    if stats["disabled_skills"]:
        sections.append(f"\n## ⚠️ Skills Auto-Disabled")
        for sk in stats["disabled_skills"]:
            sections.append(f"- **{sk['name']}** — success rate: {sk['success_rate']:.0%}")
    
    # Gate activity
    if stats["gates_blocked"]:
        sections.append(f"\n## Quality Gates")
        for gate, count in stats["gates_blocked"].items():
            sections.append(f"- {gate}: blocked {count} adaptations")
    
    # Recurring patterns
    if stats["recurring_patterns"]:
        sections.append(f"\n## ⚠️ Recurring Failure Patterns")
        for pattern in stats["recurring_patterns"]:
            sections.append(f"- **{pattern['error_category']}** on `{pattern['tool']}`: {pattern['count']}x in 7 days")
    
    return "\n".join(sections)


digest_scheduler = DigestScheduler()
```

### 5. Trace Retention Cleanup

Prevent unbounded table growth.

**⚠️ Schema alignment note**: The original design doc referenced `severity` (critical/degraded/minor/info) and `diagnosed` fields that are not in the LOBSTER3-001 `task_traces` schema. The cleanup must use fields that actually exist. The current schema has `outcome` (success/error/empty/partial) and `diagnosed` (boolean, added by the worker in step 1 of this ticket).

Retention policy mapped to actual schema:
- **Success traces, already processed by worker**: `TRACE_SUCCESS_RETENTION_HOURS` (default 48h) — this is where "sampling" effectively happens. All successes are persisted for worker processing, then cleaned up quickly.
- **Success traces, not yet processed**: 30-day safety-net cleanup
- **Error/empty/partial traces, diagnosed**: 90 days
- **Error/empty/partial traces, undiagnosed**: Never deleted (indicates pipeline gap)
- **Heartbeat/watch traces** (source != "coordinator"): 14 days (observability only — these never go through the diagnosis pipeline because they have no conversation_id, so the `diagnosed` field is irrelevant for them)

```python
# app/services/learning/maintenance.py

TRACE_SUCCESS_RETENTION_HOURS = int(os.getenv("TRACE_SUCCESS_RETENTION_HOURS", "48"))

async def cleanup_old_traces():
    """Run daily after digest. Uses fields from LOBSTER3-001 schema."""
    async with get_db_session() as db:
        total_deleted = 0
        
        # Processed success traces: short retention (default 48h).
        # All successes are persisted at 100% for worker processing (see 001),
        # then cleaned up here. This replaces the old "10% sampling at persist" approach.
        result = await db.execute(
            delete(TaskTrace).where(
                TaskTrace.outcome == "success",
                TaskTrace.diagnosed == True,  # Worker has processed this conversation
                TaskTrace.created_at < datetime.utcnow() - timedelta(hours=TRACE_SUCCESS_RETENTION_HOURS),
            )
        )
        total_deleted += result.rowcount
        
        # Unprocessed success traces older than 30 days: safety net cleanup.
        # If the worker hasn't processed these in 30 days, something is wrong,
        # but we still can't keep them forever.
        result = await db.execute(
            delete(TaskTrace).where(
                TaskTrace.outcome == "success",
                TaskTrace.diagnosed == False,
                TaskTrace.created_at < datetime.utcnow() - timedelta(days=30),
            )
        )
        total_deleted += result.rowcount
        
        # Diagnosed failure traces: 90 days
        result = await db.execute(
            delete(TaskTrace).where(
                TaskTrace.outcome.in_(["error", "empty", "partial"]),
                TaskTrace.diagnosed == True,
                TaskTrace.created_at < datetime.utcnow() - timedelta(days=90),
            )
        )
        total_deleted += result.rowcount
        
        # Non-coordinator traces (heartbeat/watch): 14 days.
        # These have conversation_id=NULL and never enter the diagnosis pipeline,
        # so the diagnosed flag is irrelevant for them. Kept for observability only.
        result = await db.execute(
            delete(TaskTrace).where(
                TaskTrace.source != "coordinator",
                TaskTrace.created_at < datetime.utcnow() - timedelta(days=14),
            )
        )
        total_deleted += result.rowcount
        
        # NEVER delete undiagnosed coordinator error/empty/partial traces —
        # they indicate a pipeline gap that needs investigation.
        
        await db.commit()
        logger.info(f"Trace cleanup: deleted {total_deleted} old traces")
```

### 6. End-to-End Integration Tests

The critical test: prove that a failure in conversation A leads to better behavior in conversation B.

```python
# tests/integration/test_learning_loop_e2e.py

@pytest.mark.integration
async def test_failure_creates_procedure_used_in_next_conversation():
    """
    Scenario: Conversation A fails because tools were called in wrong order.
    The learning loop should:
    1. Emit traces (001)
    2. Classify as FAILURE (003)
    3. Diagnose root cause as "sequence_error" (004)
    4. Route to "new_procedure" (005)
    5. Pass quality gates (006)
    6. Store a procedural memory
    7. In conversation B with the same intent, CONSULT injects the procedure (002)
    """
    
    # Conversation A: simulate a failed multi-tool sequence
    conv_a_traces = [
        make_trace(tool="gcloud_sheets_get", outcome="success", iteration=1),
        make_trace(tool="search_web", outcome="error", iteration=2,
                   error_message="Expected URL from sheets, got raw data"),
        make_trace(tool="search_web", outcome="error", iteration=3,
                   error_message="Same error, retried"),
    ]
    
    # Emit traces and flush to DB (matches production lifecycle)
    for trace in conv_a_traces:
        await persist_trace(trace)
    await flush_traces()
    
    # Process through the full pipeline
    await diagnosis_worker._process_conversation(conv_a_traces[0].conversation_id)
    
    # Verify: a procedure was created
    procedures = await procedural_memory.retrieve(
        query="get data from sheets then search web",
        db=db,
        top_k=1,
    )
    assert len(procedures) > 0
    assert "auto-generated" in procedures[0].get("tags", [])
    
    # Conversation B: same intent, should get procedure injected
    context = await get_procedural_context("get data from sheets then search web", db)
    assert "Known Procedures" in context or "Relevant Procedures" in context


@pytest.mark.integration
async def test_success_trace_creates_workflow():
    """Successful conversations with 3+ tools should create procedures."""
    
    conv_traces = [
        make_trace(tool="gcloud_ga4_report", outcome="success", iteration=1),
        make_trace(tool="gcloud_sheets_update", outcome="success", iteration=2),
        make_trace(tool="gmail_send", outcome="success", iteration=3),
    ]
    
    for trace in conv_traces:
        await persist_trace(trace)
    
    # Flush traces to DB before processing (matches production lifecycle)
    await flush_traces()
    
    await diagnosis_worker._process_conversation(conv_traces[0].conversation_id)
    
    # Verify workflow extraction attempted
    procedures = await procedural_memory.retrieve(
        query="GA4 report to sheets email",
        db=db,
        top_k=1,
    )
    # May or may not be stored depending on confidence, but should be attempted


@pytest.mark.integration
async def test_skill_auto_disable_with_grace_period():
    """Skills should not be disabled from transient failures within 24 hours."""
    
    skill_id = await create_test_skill("parse_rss", success_rate=1.0)
    
    # 5 failures within 1 hour — should NOT disable (grace period)
    for _ in range(5):
        await record_skill_failure(skill_id)
    
    skill = await get_skill(skill_id)
    assert skill.enabled  # Still enabled — failures within grace period
    
    # Simulate 24+ hours passing
    await backdate_first_failure(skill_id, hours=25)
    await record_skill_failure(skill_id)  # 6th failure, now past grace period
    
    skill = await get_skill(skill_id)
    assert not skill.enabled  # NOW disabled


@pytest.mark.integration
async def test_quality_gates_block_garbage():
    """Single-tool successes and low-confidence diagnoses should not create procedures."""
    
    # Single-tool "workflow" — too trivial
    conv_traces = [
        make_trace(tool="search_web", outcome="success", iteration=1),
    ]
    
    for trace in conv_traces:
        await persist_trace(trace)
    
    await diagnosis_worker._process_conversation(conv_traces[0].conversation_id)
    
    # Verify: no procedure created for single-tool success
    audit = await get_latest_audit_entries(1)
    if audit:
        assert audit[0].action in ("skipped", "informational")


@pytest.mark.integration
async def test_episodic_memory_in_consult():
    """CONSULT should return episodic context alongside procedural context."""
    
    # Create an episodic memory about a recent GA4 report
    await episodic_memory.store(
        summary="Ran GA4 revenue report for Gate Depot, wrote to tracking sheet",
        key_topics=["GA4", "Gate Depot", "revenue"],
        importance=0.8,
    )
    
    # Query CONSULT
    proc_ctx, epis_ctx = await get_full_consult_context(
        "run the GA4 report for Gate Depot", db
    )
    
    assert "Gate Depot" in epis_ctx
    assert "Related Past Conversations" in epis_ctx


@pytest.mark.integration  
async def test_daily_digest_content():
    """Digest should include new workflows, disabled skills, and recurring patterns."""
    
    # Seed some learning activity
    await create_test_workflow("PSI Audit Flow", tags=["auto-generated"])
    await disable_test_skill("broken_parser", success_rate=0.2)
    
    stats = await gather_digest_stats(
        since=datetime.utcnow() - timedelta(hours=24),
        db=db,
    )
    
    body = format_digest_email(stats)
    assert "PSI Audit Flow" in body
    assert "broken_parser" in body
    assert "Auto-Disabled" in body
```

### 7. Monitoring Counters

Lightweight in-memory counters, included in the daily digest:

```python
# app/services/learning/monitoring.py

from collections import defaultdict
from datetime import date

DAILY_COUNTERS: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

def increment(counter_name: str, amount: int = 1):
    today = date.today().isoformat()
    DAILY_COUNTERS[today][counter_name] += amount

def get_today() -> dict[str, int]:
    return dict(DAILY_COUNTERS.get(date.today().isoformat(), {}))

# Usage throughout the pipeline:
# increment("traces_emitted")
# increment("traces_failure")
# increment("diagnoses_run")
# increment("adaptations_created")
# increment("adaptations_blocked")
# increment("skills_disabled")
# increment("digest_sent")
```

## ⚠️ Architecture Assumption: Single Process

The DiagnosisWorker uses `asyncio.Event` + in-memory `_pending_conversations` set, which only works with a single uvicorn worker process. If the backend ever runs `uvicorn --workers > 1`, each process gets its own worker instance and traces emitted by one process could be diagnosed by another (or missed entirely).

**This is fine today** — the backend runs single-process. But if multi-worker deployment is ever needed, the worker must move to a shared coordination mechanism (Redis pub/sub, PostgreSQL LISTEN/NOTIFY, or a dedicated celery task). Add a comment in worker.py noting this assumption.

## Files/Modules Likely Touched

- `margot-backend/app/services/learning/worker.py` — New: DiagnosisWorker (single-process assumption — see note above)
- `margot-backend/app/services/learning/digest.py` — New: DigestScheduler + email formatting (delivery mechanism TBD — see section 4)
- `margot-backend/app/services/learning/maintenance.py` — New: trace retention cleanup (uses 001 schema fields, not design doc severity levels)
- `margot-backend/app/services/learning/monitoring.py` — New: daily counters
- `margot-backend/app/main.py` — Integrate into EXISTING lifespan context manager (do NOT use @app.on_event)
- `margot-backend/app/routers/chat.py` (or conversation finalize hook module) — flush traces, clear correlation, then notify worker for all flushed conversation_ids
- `margot-backend/tests/integration/test_learning_loop_e2e.py` — New: end-to-end tests

## Acceptance Criteria (Pass/Fail)

- **Pass**: DiagnosisWorker starts inside the existing lifespan context manager and stops gracefully on shutdown.
- **Pass**: A coordinator trace save (conversation_id != NULL) triggers the worker within 5-10 seconds.
- **Pass**: Heartbeat/watch traces (conversation_id=NULL) are persisted but do NOT trigger the worker.
- **Pass**: Multi-failure conversations are batched into a single diagnosis call.
- **Pass**: Daily digest email is sent (or queued) at midnight with accurate stats. Empty days produce no email.
- **Pass**: Trace cleanup removes processed success traces after `TRACE_SUCCESS_RETENTION_HOURS` (default 48h), diagnosed failures >90 days, non-coordinator >14 days.
- **Pass**: Trace cleanup never deletes undiagnosed error/empty/partial traces.
- **Pass**: E2E test proves: failure → trace → diagnosis → procedure → consult injects procedure on next similar query.
- **Pass**: E2E test proves: 24-hour grace period prevents transient failures from disabling skills.
- **Pass**: Monitoring counters are accessible and included in digest.
- **Fail**: Worker crash prevents user conversations from completing.
- **Fail**: Digest email includes incorrect counts (off by >10%).
- **Fail**: Lifecycle uses `@app.on_event()` instead of the existing lifespan context manager.

## Rollback

Remove startup/shutdown hooks from main.py. The individual components (001-006) still work in isolation — they just don't run automatically. Traces still emit, they just aren't diagnosed until the worker is re-enabled.
