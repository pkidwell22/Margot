# LOBSTER3-005: Adaptive Response Router

Time estimate (aggressive): 4-6 hours

## Problem Statement

LOBSTER3-004 produces structured diagnoses with a `fix_strategy` field. But a diagnosis sitting in a table doesn't fix anything. This ticket builds the router that reads diagnoses and takes the appropriate adaptive action: creating new procedural memories, updating existing ones, or triggering the skill generation pipeline from LOBSTER 1.

This is where the learning loop actually closes. Traces → diagnosis → adaptation → memory/skills → better future performance.

## Scope

- Read unprocessed failure diagnoses and route each to the appropriate adaptation handler.
- `new_procedure` → Create a procedural memory from the diagnosis's suggested fix.
- `update_procedure` → Find the matching procedure and update its workflow template.
- `new_skill` → Trigger the LOBSTER 1 skill generation pipeline with the diagnosis as input.
- `prompt_update` → Log for human review (not automated — too risky).
- `no_action` → Mark as processed, skip.
- `needs_human` → Log for human review.
- Run as a background task, chained after diagnosis.

## Non-Goals

- No changes to the skill generation pipeline itself (LOBSTER-04/05/06 already built it).
- No automatic coordinator prompt modifications (too risky without human review).
- No real-time adaptation during conversations.

## Dependencies

- Upstream: LOBSTER3-004 (diagnoses), LOBSTER 1 LOBSTER-04/05/06 (skill generation pipeline).
- Downstream: LOBSTER3-006 (quality gates wrap this), LOBSTER3-007.

## Technical Design

### Router Architecture

```python
# app/services/learning/adaptation.py

class AdaptationRouter:
    """Routes failure diagnoses to appropriate learning actions."""
    
    async def process_diagnosis(
        self,
        diagnosis: FailureDiagnosis,
        db: AsyncSession,
    ) -> AdaptationResult:
        """Route a diagnosis to its handler based on fix_strategy."""
        
        handler = self.STRATEGY_HANDLERS.get(diagnosis.fix_strategy)
        if not handler:
            logger.warning(f"Unknown fix_strategy: {diagnosis.fix_strategy}")
            return AdaptationResult(action="skipped", reason="unknown strategy")
        
        result = await handler(self, diagnosis, db)
        
        # Mark diagnosis as processed
        diagnosis.processed = True
        diagnosis.meta = {
            **(diagnosis.meta or {}),
            "adaptation_result": result.to_dict(),
            "processed_at": datetime.utcnow().isoformat(),
        }
        await db.commit()
        
        return result
    
    STRATEGY_HANDLERS = {
        "new_procedure": "_handle_new_procedure",
        "update_procedure": "_handle_update_procedure",
        "new_skill": "_handle_new_skill",
        "prompt_update": "_handle_human_review",
        "no_action": "_handle_no_action",
        "needs_human": "_handle_human_review",
    }
```

### Handler: New Procedure

When the diagnosis says "this type of task needs a workflow but none exists":

```python
async def _handle_new_procedure(
    self,
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Create a new procedural memory from diagnosis suggested fix."""
    
    # Use LLM to structure the suggested fix into a workflow template
    template = await self._extract_workflow_from_diagnosis(diagnosis)
    
    if not template:
        return AdaptationResult(action="skipped", reason="could not extract workflow")
    
    # Check for duplicates before creating
    # Actual method: procedural.retrieve() (not retrieve_by_query)
    existing = await procedural_memory.retrieve(
        query=diagnosis.diagnosis_text,
        db=db,
        top_k=1,
        # min_similarity is not a direct parameter; instead the weighted_score
        # ordering naturally surfaces the most similar. Post-filter results
        # by checking similarity >= 0.85 on returned items.
    )
    if existing and existing[0].get("similarity", 0) >= 0.85:
        return AdaptationResult(
            action="skipped",
            reason=f"similar procedure already exists: {existing[0]['name']}",
        )
    
    workflow_id = await procedural_memory.create_workflow(
        db=db,
        name=template["name"],
        description=template["description"],
        workflow_template=template["template"],
        tags=template["tags"] + ["auto-generated", "from-diagnosis"],
    )
    
    return AdaptationResult(
        action="created_procedure",
        procedure_id=workflow_id,
        confidence=diagnosis.confidence,
    )
```

### Handler: Update Procedure

When a procedure was consulted but led to failure:

```python
async def _handle_update_procedure(
    self,
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Update an existing procedure based on what the diagnosis learned."""
    
    # Find procedures consulted for the diagnosed turn.
    # Primary key: diagnosis.user_message_id -> messages.metadata.consulted_procedure_ids.
    # Fallback: resolve from trace linkage if user_message_id is missing.
    consulted_ids = await get_consulted_procedures_for_diagnosis_turn(
        user_message_id=diagnosis.user_message_id,
        conversation_id=diagnosis.conversation_id,
        db=db,
    )
    if not consulted_ids:
        return AdaptationResult(action="skipped", reason="no consulted procedure to update")

    existing_procedure = await load_procedure_by_id(str(consulted_ids[0]), db)
    if not existing_procedure:
        return AdaptationResult(action="skipped", reason="consulted procedure not found")
    
    # Use LLM to generate an updated workflow template
    updated_template = await self._revise_workflow_from_diagnosis(
        diagnosis=diagnosis,
        existing_template=existing_procedure.workflow_template,
    )
    
    if not updated_template:
        return AdaptationResult(action="skipped", reason="could not generate revision")
    
    # Version the update (procedural memory already has a version field)
    await procedural_memory.update_workflow(
        memory_id=str(existing_procedure.id),
        db=db,
        workflow_template=updated_template,
        increment_version=True,
    )
    
    return AdaptationResult(
        action="updated_procedure",
        procedure_id=existing_procedure.id,
        confidence=diagnosis.confidence,
    )
```

### Handler: New Skill

This is the connection to LOBSTER 1's skill generation pipeline. When the diagnosis says "a new tool is needed":

```python
async def _handle_new_skill(
    self,
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Trigger skill generation pipeline with diagnosis as input."""
    
    # Build a skill generation request from the diagnosis
    skill_request = {
        "name": f"auto_{diagnosis.root_cause_category}_{diagnosis.failing_tool or 'general'}",
        "description": diagnosis.suggested_fix,
        "trigger_context": diagnosis.diagnosis_text,
        "source": "failure_diagnosis",
        "diagnosis_id": str(diagnosis.id),
    }
    
    # Check skill count cap (LOBSTER 1 has 20-skill limit)
    # Note: Skills have a 24-hour grace period before auto-disable.
    # 5 failures + <40% success rate + failures spanning >24 hours = auto-disable.
    # Transient API outages (5 failures in 1 hour) do NOT trigger disable.
    current_count = await get_active_skill_count()
    if current_count >= 18:  # Leave 2 slots for manual skills
        return AdaptationResult(
            action="skipped",
            reason=f"skill registry near capacity ({current_count}/20)",
        )
    
    # Call LOBSTER 1's skill generation pipeline
    # This is the existing pipeline from LOBSTER-04/05:
    # generate code → AST validate → pytest run → hot-register
    try:
        skill_result = await skill_generator.generate_and_register(
            name=skill_request["name"],
            description=skill_request["description"],
            context=skill_request["trigger_context"],
        )
        
        return AdaptationResult(
            action="created_skill",
            skill_id=skill_result.skill_id,
            confidence=diagnosis.confidence,
        )
    except SkillValidationError as e:
        return AdaptationResult(
            action="skill_failed",
            reason=str(e),
            confidence=diagnosis.confidence,
        )
```

### Handler: Human Review

For strategies that are too risky to automate:

```python
async def _handle_human_review(
    self,
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Log for human review. Optionally send notification."""
    
    logger.info(
        f"Diagnosis {diagnosis.id} requires human review: "
        f"{diagnosis.fix_strategy} — {diagnosis.diagnosis_text}"
    )
    
    # Optionally send push notification for prompt_update recommendations
    if diagnosis.fix_strategy == "prompt_update" and diagnosis.confidence >= 0.8:
        await send_notification(
            title="Margot Learning: Prompt Update Suggested",
            body=f"Diagnosis suggests coordinator prompt change: {diagnosis.suggested_fix[:100]}",
        )
    
    return AdaptationResult(action="flagged_for_review")
```

### Chaining in DiagnosisWorker

**⚠️ Illustrative only — 007's DiagnosisWorker owns this orchestration.** The code block below shows the logical chaining, but in production this sequence lives in 007's `_process_conversation()` method. Do NOT wire a separate `post_conversation_learning()` call from 005 — that would create duplicate processing alongside 007.

```python
# ILLUSTRATIVE — actual orchestration is in LOBSTER3-007's _process_conversation()
async def _process_conversation(...):
    # ... classify outcome ...
    # ... update procedural feedback ...
    
    if outcome in (ConversationOutcome.FAILURE, ConversationOutcome.PARTIAL):
        diagnosis = await diagnose_failure(...)
        
        # LOBSTER3-005: Route diagnosis to adaptation
        if diagnosis and diagnosis.confidence >= ADAPTATION_CONFIDENCE_THRESHOLD:
            adaptation_result = await adaptation_router.process_diagnosis(diagnosis, db)
            logger.info(f"Adaptation result: {adaptation_result}")
```

### AdaptationResult

```python
@dataclass
class AdaptationResult:
    action: str           # "created_procedure", "updated_procedure", "created_skill", "skipped", etc.
    procedure_id: UUID = None
    skill_id: str = None
    confidence: float = 0.0
    reason: str = None
    
    def to_dict(self) -> dict:
        return {k: str(v) if isinstance(v, UUID) else v for k, v in asdict(self).items() if v is not None}
```

## ⚠️ API Mismatch Warning: Pseudocode vs Actual Codebase

The pseudocode in this ticket references methods that **do not exist** in the current codebase. These must be reconciled before implementation:

| Pseudocode Call | Actual State | File Reference | Resolution |
|---|---|---|---|
| `skill_generator.generate_and_register()` | **Does not exist.** Skill generation is a multi-step pipeline (generate → validate → test → register), not a single method. | `skill_generator.py:274` | Implementer must write a façade method that wraps the existing pipeline, OR call the pipeline steps directly from the handler. |
| `procedural_memory.update_workflow()` | **Exists** at `procedural.py:450`. Accepts `(memory_id, db, workflow_template=None, increment_version=True, **kwargs)` for partial updates. | `procedural.py:450` | Use as-is with `memory_id=str(id)`. Let `increment_version=True` handle versioning. |
| `procedural_memory.record_usage(db, workflow_id, success)` | **Exists but signature differs.** Actual: `record_usage(memory_id: str, db: AsyncSession, success: bool = True)` at `procedural.py:237`. | `procedural.py:237` | Use `record_usage(memory_id=str(id), db=db, success=success)`. Ticket 003 has been updated to match. |

**All pseudocode in this ticket is illustrative, not copy-pasteable.** The implementer must verify every external API call against the actual codebase before writing integration code.

## Files/Modules Likely Touched

- `margot-backend/app/services/learning/adaptation.py` — New: router + handlers
- `margot-backend/app/services/learning/worker.py` (or 007 integration module) — call adaptation router after diagnosis
- `margot-backend/app/services/skill_generator.py` — Verify skill pipeline API; may need a `generate_and_register()` façade
- `margot-backend/app/services/memory/procedural.py` — Use existing `update_workflow()`/`record_usage()` APIs with verified signatures
- `margot-backend/tests/test_adaptation_router.py` — Unit tests per handler

## Acceptance Criteria (Pass/Fail)

- **Pass**: A diagnosis with `fix_strategy="new_procedure"` creates a procedural memory tagged `auto-generated`.
- **Pass**: A diagnosis with `fix_strategy="new_skill"` triggers the LOBSTER 1 skill pipeline.
- **Pass**: A diagnosis with `fix_strategy="needs_human"` logs for review and does NOT auto-modify anything.
- **Pass**: Duplicate procedures are detected and not created (similarity > 0.85 blocks creation).
- **Pass**: Skill cap is respected (stops generating at 18/20).
- **Pass**: Each diagnosis is marked `processed=True` after routing, regardless of outcome.
- **Fail**: Adaptation router crashes and prevents the rest of the background task from completing.
- **Fail**: Low-confidence diagnoses (< threshold) trigger adaptations.

## Rollback

Remove the adaptation step from LOBSTER3-007's DiagnosisWorker sequence. Diagnoses still get created (LOBSTER3-004) but nothing acts on them. Any auto-generated procedures or skills remain but stop being created.
