# LOBSTER3-006: Learning Quality Gates

Time estimate (aggressive): 4-6 hours

## Problem Statement

The learning loop (001→003→004→005) can run autonomously, but without quality gates it will pollute memory and the skill registry with garbage. A bad diagnosis produces a bad procedure. A hallucinated "suggested fix" generates a broken skill. A noisy trace from a transient API outage creates a procedural memory that says "Gmail search always fails" when it was a one-time rate limit.

Quality gates are the immune system. They prevent the learning loop from making Margot worse instead of better.

## Scope

- Confidence thresholds at each adaptation point (configurable, not hardcoded).
- Deduplication checks before persisting any new procedure or skill.
- Noise filtering: ignore transient failures, require repeated failure patterns before learning.
- Validation of LLM-generated workflow templates and skill code before persistence.
- Rate limiting on adaptation actions (prevent runaway learning in pathological loops).
- Audit log of all learning decisions (what was created, skipped, and why).

## Non-Goals

- No human-in-the-loop approval flow. The system is fully autonomous — confidence thresholds ARE the approval mechanism. Patrick receives a daily digest email (LOBSTER3-007) for visibility but the system doesn't block on human review.
- No changes to the skill validation pipeline (LOBSTER 1's AST/pytest gates already handle skill quality).
- No UI for managing quality gates.

## Dependencies

- Upstream: LOBSTER3-005 (adaptation router is what gets gated).
- Downstream: LOBSTER3-007 (integration tests verify gates work).

## Technical Design

### Gate Configuration

```python
# app/services/learning/config.py

@dataclass
class LearningConfig:
    """Configurable thresholds for the learning quality gates."""
    
    # Minimum diagnosis confidence to trigger ANY adaptation
    min_diagnosis_confidence: float = 0.6
    
    # Minimum confidence for each adaptation type
    min_confidence_new_procedure: float = 0.6
    min_confidence_update_procedure: float = 0.5  # Lower — updating is less risky
    min_confidence_new_skill: float = 0.7          # Higher — skills are riskier
    
    # Deduplication
    procedure_similarity_threshold: float = 0.85   # Block if existing procedure this similar
    
    # Noise filtering
    min_failures_before_learning: int = 2          # Same failure pattern must occur N times
    transient_error_cooldown_hours: int = 24       # Ignore same error category for N hours after first occurrence
    
    # Rate limiting
    max_procedures_per_day: int = 10               # Cap on auto-generated procedures
    max_skills_per_day: int = 3                    # Cap on auto-generated skills
    max_adaptations_per_conversation: int = 2      # Don't over-learn from one bad conversation
    
    # Skill-specific
    max_auto_skills_total: int = 18                # Leave 2 slots for manual skills (of 20 cap)
    
    # Audit
    audit_log_enabled: bool = True

# Load from environment or use defaults
LEARNING_CONFIG = LearningConfig()
```

### Gate 1: Confidence Threshold

Applied in the adaptation router before any handler runs:

```python
async def process_diagnosis(self, diagnosis, db):
    # Gate 1: Global confidence threshold
    if diagnosis.confidence < LEARNING_CONFIG.min_diagnosis_confidence:
        return AdaptationResult(
            action="skipped",
            reason=f"confidence {diagnosis.confidence} below threshold {LEARNING_CONFIG.min_diagnosis_confidence}",
        )
    
    # Gate 1b: Strategy-specific confidence threshold
    strategy_thresholds = {
        "new_procedure": LEARNING_CONFIG.min_confidence_new_procedure,
        "update_procedure": LEARNING_CONFIG.min_confidence_update_procedure,
        "new_skill": LEARNING_CONFIG.min_confidence_new_skill,
    }
    threshold = strategy_thresholds.get(diagnosis.fix_strategy, 0.6)
    if diagnosis.confidence < threshold:
        return AdaptationResult(
            action="skipped",
            reason=f"confidence {diagnosis.confidence} below strategy threshold {threshold}",
        )
    
    # ... proceed to handler
```

### Gate 2: Noise Filter (Repeated Failure Requirement)

Don't learn from one-off failures. Require the same failure pattern to occur multiple times:

```python
async def check_noise_filter(diagnosis: FailureDiagnosis, db: AsyncSession) -> bool:
    """Returns True if this failure pattern has occurred enough times to learn from."""
    
    # Count similar diagnoses in the recent window
    recent_cutoff = datetime.utcnow() - timedelta(hours=LEARNING_CONFIG.transient_error_cooldown_hours)
    
    similar_count = await db.scalar(
        select(func.count(FailureDiagnosis.id)).where(
            FailureDiagnosis.root_cause_category == diagnosis.root_cause_category,
            FailureDiagnosis.failing_tool == diagnosis.failing_tool,
            FailureDiagnosis.created_at >= recent_cutoff,
        )
    )
    
    # For transient errors (api_error, auth_failure), require more occurrences
    transient_categories = {"api_error", "auth_failure", "data_not_found"}
    min_required = LEARNING_CONFIG.min_failures_before_learning
    if diagnosis.root_cause_category in transient_categories:
        min_required = max(min_required, 3)  # At least 3 for transient errors
    
    return similar_count >= min_required
```

### Gate 3: Rate Limiting

Prevent runaway learning:

```python
async def check_rate_limits(fix_strategy: str, db: AsyncSession) -> bool:
    """Returns True if we haven't exceeded daily creation limits."""
    
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0)
    
    if fix_strategy == "new_procedure":
        count = await count_adaptations_since(
            action="created_procedure", since=today_start, db=db
        )
        return count < LEARNING_CONFIG.max_procedures_per_day
    
    elif fix_strategy == "new_skill":
        count = await count_adaptations_since(
            action="created_skill", since=today_start, db=db
        )
        return count < LEARNING_CONFIG.max_skills_per_day
    
    return True
```

### Gate 4: Deduplication (Enhanced)

LOBSTER3-005 already has basic dedup for procedures. Enhance it:

```python
async def check_deduplication(
    diagnosis: FailureDiagnosis,
    fix_strategy: str,
    db: AsyncSession,
) -> tuple[bool, str]:
    """Returns (is_unique, reason) — False means duplicate detected."""
    
    if fix_strategy == "new_procedure":
        # Actual method: procedural.retrieve() — no min_similarity param.
        # retrieve() returns results ordered by weighted_score (similarity * success_rate).
        # Post-filter by checking the returned similarity score.
        existing = await procedural_memory.retrieve(
            query=diagnosis.suggested_fix,
            db=db,
            top_k=1,
        )
        if existing and existing[0].get("similarity", 0) >= LEARNING_CONFIG.procedure_similarity_threshold:
            return False, f"similar procedure exists: {existing[0]['name']} (sim: {existing[0]['similarity']:.2f})"
    
    elif fix_strategy == "new_skill":
        # Check if a skill with similar purpose already exists
        existing_skills = await get_all_skills()
        for skill in existing_skills:
            if skill_similarity(skill.description, diagnosis.suggested_fix) > 0.8:
                return False, f"similar skill exists: {skill.name}"
    
    return True, ""
```

### Gate 5: Workflow Template Validation

Before persisting a new procedure, validate the template structure:

```python
def validate_workflow_template(template: dict) -> tuple[bool, str]:
    """Structural validation of LLM-generated workflow templates."""
    
    if not isinstance(template, dict):
        return False, "template must be a dict"
    
    steps = template.get("steps", [])
    if not steps:
        return False, "template has no steps"
    
    if len(steps) > 20:
        return False, f"template has {len(steps)} steps (max 20)"
    
    for i, step in enumerate(steps):
        if "tool" not in step and "action" not in step:
            return False, f"step {i} missing 'tool' or 'action' field"
    
    # Check for obviously broken references
    known_tool_prefixes = ["gcloud_", "github_", "search_", "browser_", "execute_", "write_", "read_"]
    for step in steps:
        tool = step.get("tool", "")
        if tool and not any(tool.startswith(p) for p in known_tool_prefixes) and tool not in KNOWN_TOOLS:
            return False, f"step references unknown tool: {tool}"
    
    return True, ""
```

### Audit Log

Every learning decision gets logged:

```python
# app/services/learning/audit.py

class LearningAuditLog(Base):
    __tablename__ = "learning_audit_log"
    
    id = Column(UUID, primary_key=True, default=uuid4)
    diagnosis_id = Column(UUID, ForeignKey("failure_diagnoses.id"), nullable=True)
    conversation_id = Column(UUID, nullable=True)
    
    action = Column(String, nullable=False)           # "created_procedure", "skipped", "rate_limited", etc.
    gate_that_stopped = Column(String, nullable=True)  # Which gate blocked it, if any
    reason = Column(Text, nullable=True)
    
    # What was created (if anything)
    artifact_type = Column(String, nullable=True)      # "procedure", "skill", None
    artifact_id = Column(UUID, nullable=True)
    
    confidence = Column(Float, nullable=True)
    created_at = Column(DateTime, default=func.now())
    # IMPORTANT: column named "meta" not "metadata" to avoid collision with
    # SQLAlchemy's Base.metadata attribute. See app/models/memory.py:42.
    meta = Column("metadata", JSONB, nullable=True)


async def log_learning_decision(
    diagnosis_id: UUID,
    action: str,
    gate_that_stopped: str = None,
    reason: str = None,
    artifact_type: str = None,
    artifact_id: UUID = None,
    confidence: float = None,
    db: AsyncSession = None,
):
    """Record every learning decision for debugging and tuning."""
    entry = LearningAuditLog(
        diagnosis_id=diagnosis_id,
        action=action,
        gate_that_stopped=gate_that_stopped,
        reason=reason,
        artifact_type=artifact_type,
        artifact_id=artifact_id,
        confidence=confidence,
    )
    if db:
        db.add(entry)
    else:
        # Fire-and-forget if no session available
        async with get_db_session() as session:
            session.add(entry)
            await session.commit()
```

### Integration with Adaptation Router

The gates wrap the router, not replace it:

```python
# In adaptation.py, enhanced process_diagnosis:

async def process_diagnosis(self, diagnosis, db):
    # Gate 1: Confidence
    if diagnosis.confidence < get_threshold(diagnosis.fix_strategy):
        await log_learning_decision(diagnosis.id, "skipped", "confidence", ...)
        return AdaptationResult(action="skipped", reason="below confidence threshold")
    
    # Gate 2: Noise filter
    if not await check_noise_filter(diagnosis, db):
        await log_learning_decision(diagnosis.id, "skipped", "noise_filter", ...)
        return AdaptationResult(action="skipped", reason="insufficient failure pattern repetition")
    
    # Gate 3: Rate limit
    if not await check_rate_limits(diagnosis.fix_strategy, db):
        await log_learning_decision(diagnosis.id, "rate_limited", "rate_limit", ...)
        return AdaptationResult(action="skipped", reason="daily adaptation limit reached")
    
    # Gate 4: Deduplication
    is_unique, dedup_reason = await check_deduplication(diagnosis, diagnosis.fix_strategy, db)
    if not is_unique:
        await log_learning_decision(diagnosis.id, "skipped", "deduplication", dedup_reason, ...)
        return AdaptationResult(action="skipped", reason=dedup_reason)
    
    # All gates passed — proceed to handler
    result = await handler(self, diagnosis, db)
    
    # Gate 5: Validate output before persisting (for new procedures)
    if result.action == "created_procedure" and result.procedure_id:
        # Template validation happens inside the handler before create_workflow
        pass
    
    await log_learning_decision(diagnosis.id, result.action, artifact_type=..., ...)
    return result
```

## Files/Modules Likely Touched

- `margot-backend/app/services/learning/config.py` — New: learning configuration
- `margot-backend/app/services/learning/gates.py` — New: gate implementations
- `margot-backend/app/services/learning/audit.py` — New: audit log model + helpers
- `margot-backend/app/services/learning/adaptation.py` — Wrap handlers with gates
- `margot-backend/alembic/versions/XXX_add_learning_audit_log.py` — Migration. **Alembic note**: `alembic/env.py:22` only imports `from app.models import memory`. Add `from app.models import learning_audit_log  # noqa: F401` to `env.py` (or wherever the `LearningAuditLog` model lives) so autogenerate detects the table.
- `margot-backend/tests/test_learning_gates.py` — Unit tests for each gate

## Acceptance Criteria (Pass/Fail)

- **Pass**: A diagnosis with confidence 0.4 is blocked by the confidence gate.
- **Pass**: A first-time API error does NOT create a procedure (noise filter requires repetition).
- **Pass**: The 11th auto-procedure in a day is blocked by rate limiting.
- **Pass**: A procedure similar to an existing one (>0.85 similarity) is blocked by dedup.
- **Pass**: A workflow template referencing a non-existent tool is rejected by validation.
- **Pass**: Every learning decision (passed or blocked) appears in the audit log with the gate that stopped it.
- **Pass**: Gate thresholds are configurable without code changes (dataclass defaults + env overrides).
- **Fail**: A gate failure crashes the background task instead of logging and continuing.
- **Fail**: Gates add >500ms total to the adaptation path.

## Rollback

Remove gate checks from the adaptation router (revert to ungated LOBSTER3-005 behavior). Drop the `learning_audit_log` table. Configuration dataclass can remain as dead code.
