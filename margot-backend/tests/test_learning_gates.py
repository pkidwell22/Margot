"""Tests for LOBSTER3-006: Learning Quality Gates.

Covers:
- G1: Confidence gate (global + strategy-specific thresholds)
- G2: Noise filter (per-user, transient vs non-transient, cooldown)
- G3: Rate limits (per-user procedures, global skills, per-conversation)
- G4: Dedup (procedure vector similarity, skill text similarity)
- G5: Template validation
- Audit log + processed state decoupling
- Config defaults and env var overrides
- Integration: full router path through gates
"""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.learning.config import (
    LearningConfig,
    AuditAction,
    GateName,
    LEARNING_CONFIG,
)
from app.services.learning.gates import (
    check_confidence,
    check_noise_filter,
    check_rate_limits,
    check_dedup,
    validate_workflow_template,
)
from app.services.learning.adaptation import (
    adaptation_router,
    AdaptationResult,
    _audit_and_mark,
    _mark_processed,
)

# ── Patch targets ────────────────────────────────────────────────────────

_PROC_MEM_PATH = "app.services.memory.procedural.ProceduralMemory"
_SKILL_GEN_PATH = "app.services.skill_generator.SkillGenerator"
_AUDIT_PATH = "app.services.learning.adaptation.log_learning_decision"
_NOISE_PATH = "app.services.learning.gates.check_noise_filter"
_RATE_PATH = "app.services.learning.gates.check_rate_limits"
_DEDUP_PATH = "app.services.learning.gates.check_dedup"


# ── Helpers ──────────────────────────────────────────────────────────────


def _diagnosis(
    fix_strategy: str = "new_procedure",
    confidence: float = 0.8,
    diagnosis_text: str = "Used wrong tool for search",
    suggested_fix: str = "Route web queries to web_search",
    root_cause_category: str = "wrong_tool",
    failing_tool: str = "gmail_search",
    user_id: str = "user-123",
    user_message_id=None,
    conversation_id=None,
    created_at=None,
    processed: bool = False,
    meta: dict | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        fix_strategy=fix_strategy,
        confidence=confidence,
        diagnosis_text=diagnosis_text,
        suggested_fix=suggested_fix,
        root_cause_category=root_cause_category,
        failing_tool=failing_tool,
        user_id=user_id,
        user_message_id=user_message_id or uuid.uuid4(),
        conversation_id=conversation_id or uuid.uuid4(),
        created_at=created_at or datetime.now(timezone.utc),
        processed=processed,
        meta=meta or {},
    )


def _mock_db() -> SimpleNamespace:
    return SimpleNamespace(
        add=MagicMock(),
        flush=AsyncMock(),
        execute=AsyncMock(),
    )


def _config(**overrides) -> LearningConfig:
    """Build a config with defaults, optionally overridden."""
    cfg = LearningConfig()
    for k, v in overrides.items():
        setattr(cfg, k, v)
    return cfg


def _scalar_result(value):
    """Return a mock execute result whose .scalar() returns value."""
    row = MagicMock()
    row.scalar.return_value = value
    return row


# ============================================================
# G1: Confidence Gate
# ============================================================


class TestConfidenceGate:
    def test_below_global_threshold_blocked(self):
        diag = _diagnosis(confidence=0.4, fix_strategy="new_procedure")
        config = _config(min_diagnosis_confidence=0.6, min_confidence_new_procedure=0.6)
        passed, reason = check_confidence(diag, config)
        assert passed is False
        assert "0.4" in reason
        assert "0.6" in reason

    def test_above_skill_threshold_passes(self):
        diag = _diagnosis(confidence=0.8, fix_strategy="new_skill")
        config = _config(min_confidence_new_skill=0.7)
        passed, reason = check_confidence(diag, config)
        assert passed is True
        assert reason == ""

    def test_below_skill_threshold_blocked(self):
        diag = _diagnosis(confidence=0.65, fix_strategy="new_skill")
        config = _config(min_confidence_new_skill=0.7)
        passed, reason = check_confidence(diag, config)
        assert passed is False
        assert "0.7" in reason

    def test_update_procedure_uses_lower_threshold(self):
        diag = _diagnosis(confidence=0.55, fix_strategy="update_procedure")
        config = _config(min_confidence_update_procedure=0.5)
        passed, reason = check_confidence(diag, config)
        assert passed is True

    def test_unknown_strategy_uses_global_threshold(self):
        diag = _diagnosis(confidence=0.55, fix_strategy="no_action")
        config = _config(min_diagnosis_confidence=0.6)
        passed, reason = check_confidence(diag, config)
        assert passed is False

    def test_at_threshold_passes(self):
        diag = _diagnosis(confidence=0.6, fix_strategy="new_procedure")
        config = _config(min_confidence_new_procedure=0.6)
        passed, _ = check_confidence(diag, config)
        # confidence == threshold means NOT below, so passes
        assert passed is True


# ============================================================
# G2: Noise Filter
# ============================================================


class TestNoiseFilter:
    @pytest.mark.asyncio
    async def test_first_occurrence_blocked(self):
        """First api_error for user-A blocked (count=1, need 3 for transient)."""
        diag = _diagnosis(root_cause_category="api_error", user_id="user-A")
        db = _mock_db()
        db.execute.return_value = _scalar_result(1)
        config = _config(
            min_failures_before_learning=2,
            transient_categories=("api_error",),
        )

        passed, reason = await check_noise_filter(diag, db, config)
        assert passed is False
        assert "1/3" in reason  # transient requires max(2,3) = 3

    @pytest.mark.asyncio
    async def test_third_transient_passes(self):
        """Third api_error with same tool for user-A passes."""
        diag = _diagnosis(root_cause_category="api_error", user_id="user-A")
        db = _mock_db()
        db.execute.return_value = _scalar_result(3)
        config = _config(
            min_failures_before_learning=2,
            transient_categories=("api_error",),
        )

        passed, reason = await check_noise_filter(diag, db, config)
        assert passed is True

    @pytest.mark.asyncio
    async def test_non_transient_needs_two(self):
        """Second wrong_tool with same tool for same user passes (need 2)."""
        diag = _diagnosis(root_cause_category="wrong_tool", user_id="user-A")
        db = _mock_db()
        db.execute.return_value = _scalar_result(2)
        config = _config(
            min_failures_before_learning=2,
            transient_categories=("api_error",),
        )

        passed, reason = await check_noise_filter(diag, db, config)
        assert passed is True

    @pytest.mark.asyncio
    async def test_non_transient_first_blocked(self):
        """First wrong_tool blocked (need 2)."""
        diag = _diagnosis(root_cause_category="wrong_tool", user_id="user-A")
        db = _mock_db()
        db.execute.return_value = _scalar_result(1)
        config = _config(
            min_failures_before_learning=2,
            transient_categories=("api_error",),
        )

        passed, reason = await check_noise_filter(diag, db, config)
        assert passed is False
        assert "1/2" in reason


# ============================================================
# G3: Rate Limits
# ============================================================


class TestRateLimits:
    @pytest.mark.asyncio
    async def test_procedure_daily_limit_blocked(self):
        """11th created_procedure today for user-A blocked."""
        diag = _diagnosis(fix_strategy="new_procedure", user_id="user-A")
        db = _mock_db()
        # First call: conversation count (ok), second: procedure count (at limit)
        db.execute = AsyncMock(
            side_effect=[_scalar_result(0), _scalar_result(10)]
        )
        config = _config(max_procedures_per_day=10, max_adaptations_per_conversation=5)

        passed, reason = await check_rate_limits(diag, db, config)
        assert passed is False
        assert "procedure limit" in reason

    @pytest.mark.asyncio
    async def test_skill_daily_limit_blocked(self):
        """4th created_skill today blocked (global)."""
        diag = _diagnosis(fix_strategy="new_skill", user_id="user-A")
        db = _mock_db()
        db.execute = AsyncMock(
            side_effect=[_scalar_result(0), _scalar_result(3)]
        )
        config = _config(max_skills_per_day=3, max_adaptations_per_conversation=5)

        passed, reason = await check_rate_limits(diag, db, config)
        assert passed is False
        assert "skill limit" in reason

    @pytest.mark.asyncio
    async def test_conversation_cap_blocked(self):
        """3rd creation in same conversation blocked."""
        diag = _diagnosis(fix_strategy="new_procedure", user_id="user-A")
        db = _mock_db()
        db.execute = AsyncMock(return_value=_scalar_result(2))
        config = _config(max_adaptations_per_conversation=2)

        passed, reason = await check_rate_limits(diag, db, config)
        assert passed is False
        assert "conversation" in reason

    @pytest.mark.asyncio
    async def test_within_limits_passes(self):
        """All within limits passes."""
        diag = _diagnosis(fix_strategy="new_procedure", user_id="user-A")
        db = _mock_db()
        # conv count 0, proc count 5
        db.execute = AsyncMock(
            side_effect=[_scalar_result(0), _scalar_result(5)]
        )
        config = _config(
            max_procedures_per_day=10,
            max_adaptations_per_conversation=5,
        )

        passed, reason = await check_rate_limits(diag, db, config)
        assert passed is True


# ============================================================
# G4: Dedup
# ============================================================


class TestDedup:
    @pytest.mark.asyncio
    async def test_procedure_high_similarity_blocked(self):
        diag = _diagnosis(fix_strategy="new_procedure")
        db = _mock_db()
        config = _config(procedure_similarity_threshold=0.85)

        existing = [{"name": "auto_fix_wrong_tool", "similarity": 0.91}]
        with patch(
            f"{_PROC_MEM_PATH}.retrieve",
            new_callable=AsyncMock,
            return_value=existing,
        ):
            passed, reason = await check_dedup(diag, db, config)

        assert passed is False
        assert "auto_fix_wrong_tool" in reason
        assert "0.91" in reason

    @pytest.mark.asyncio
    async def test_procedure_low_similarity_passes(self):
        diag = _diagnosis(fix_strategy="new_procedure")
        db = _mock_db()
        config = _config(procedure_similarity_threshold=0.85)

        existing = [{"name": "different_proc", "similarity": 0.70}]
        with patch(
            f"{_PROC_MEM_PATH}.retrieve",
            new_callable=AsyncMock,
            return_value=existing,
        ):
            passed, reason = await check_dedup(diag, db, config)

        assert passed is True

    @pytest.mark.asyncio
    async def test_skill_dedup_blocks_similar(self):
        diag = _diagnosis(
            fix_strategy="new_skill",
            suggested_fix="Create a web scraping tool for extracting data",
        )
        db = _mock_db()
        config = _config(skill_similarity_threshold=0.80)

        with patch(_SKILL_GEN_PATH) as MockGen:
            instance = MockGen.return_value
            instance.get_all_skills.return_value = {
                "web_scraper": {
                    "description": "Create a web scraping tool for extracting data",
                }
            }
            passed, reason = _check_skill_dedup_helper(diag, config, instance)

        assert passed is False
        assert "web_scraper" in reason

    @pytest.mark.asyncio
    async def test_update_procedure_always_passes(self):
        diag = _diagnosis(fix_strategy="update_procedure")
        db = _mock_db()
        config = _config()

        passed, reason = await check_dedup(diag, db, config)
        assert passed is True


def _check_skill_dedup_helper(diag, config, gen_instance):
    """Helper to test skill dedup with a pre-mocked SkillGenerator."""
    from app.services.learning.gates import _check_skill_dedup

    with patch(
        f"{_SKILL_GEN_PATH}.get_all_skills",
        return_value=gen_instance.get_all_skills.return_value,
    ):
        with patch(f"{_SKILL_GEN_PATH}") as MockGen:
            MockGen.return_value.get_all_skills.return_value = (
                gen_instance.get_all_skills.return_value
            )
            return _check_skill_dedup(diag, config)


# ============================================================
# G5: Template Validation
# ============================================================


class TestTemplateValidation:
    def test_no_steps_rejected(self):
        template = {"source": "test"}
        config = _config()
        passed, reason = validate_workflow_template(template, config)
        assert passed is False
        assert "no steps" in reason

    def test_too_many_steps_rejected(self):
        template = {"steps": [{"action": f"step_{i}"} for i in range(21)]}
        config = _config(max_workflow_steps=20)
        passed, reason = validate_workflow_template(template, config)
        assert passed is False
        assert "21" in reason

    def test_step_missing_tool_and_action_rejected(self):
        template = {"steps": [{"description": "no tool or action key"}]}
        config = _config()
        passed, reason = validate_workflow_template(template, config)
        assert passed is False
        assert "missing" in reason

    def test_valid_template_passes(self):
        template = {
            "steps": [{"action": "apply_fix", "description": "fix it"}],
            "source": "test",
        }
        config = _config()
        passed, reason = validate_workflow_template(template, config)
        assert passed is True

    def test_not_a_dict_rejected(self):
        passed, reason = validate_workflow_template("not a dict", _config())
        assert passed is False
        assert "not a dict" in reason

    def test_steps_not_a_list_rejected(self):
        passed, reason = validate_workflow_template({"steps": "nope"}, _config())
        assert passed is False
        assert "not a list" in reason

    def test_step_not_a_dict_rejected(self):
        passed, reason = validate_workflow_template({"steps": ["bad"]}, _config())
        assert passed is False
        assert "not a dict" in reason

    def test_step_with_tool_key_passes(self):
        template = {"steps": [{"tool": "web_search", "query": "test"}]}
        passed, reason = validate_workflow_template(template, _config())
        assert passed is True


# ============================================================
# Audit + Processed Decoupling
# ============================================================


class TestAuditAndProcessed:
    @pytest.mark.asyncio
    async def test_gate_block_produces_audit_row(self):
        """Every gate block produces an audit row with correct gate_that_stopped."""
        diag = _diagnosis(confidence=0.3)
        db = _mock_db()

        with patch(_AUDIT_PATH, new_callable=AsyncMock) as mock_audit:
            # Mock gates that need DB (noise, rate, dedup) to pass
            with (
                patch(
                    "app.services.learning.adaptation.check_noise_filter",
                    new_callable=AsyncMock,
                    return_value=(True, ""),
                ),
                patch(
                    "app.services.learning.adaptation.check_rate_limits",
                    new_callable=AsyncMock,
                    return_value=(True, ""),
                ),
                patch(
                    "app.services.learning.adaptation.check_dedup",
                    new_callable=AsyncMock,
                    return_value=(True, ""),
                ),
            ):
                result = await adaptation_router(diag, db)

        assert result.gate_that_stopped == GateName.CONFIDENCE.value
        # Audit should have been called (via _audit_and_mark)
        mock_audit.assert_called_once()
        call_kwargs = mock_audit.call_args
        assert call_kwargs.kwargs["gate_that_stopped"] == GateName.CONFIDENCE

    @pytest.mark.asyncio
    async def test_successful_adaptation_produces_audit_row(self):
        """Successful adaptations produce an audit row with artifact info."""
        diag = _diagnosis(fix_strategy="new_procedure", confidence=0.9)
        db = _mock_db()
        new_id = str(uuid.uuid4())

        with (
            patch(_AUDIT_PATH, new_callable=AsyncMock) as mock_audit,
            patch(
                "app.services.learning.adaptation.check_noise_filter",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_rate_limits",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_dedup",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                f"{_PROC_MEM_PATH}.retrieve",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                f"{_PROC_MEM_PATH}.create_workflow",
                new_callable=AsyncMock,
                return_value=new_id,
            ),
        ):
            result = await adaptation_router(diag, db)

        assert result.action == "created_procedure"
        mock_audit.assert_called_once()
        call_kwargs = mock_audit.call_args
        assert call_kwargs.kwargs["artifact_type"] == "procedure"

    @pytest.mark.asyncio
    async def test_audit_failure_does_not_affect_processed_state(self):
        """If log_learning_decision raises, diagnosis is still processed."""
        diag = _diagnosis(confidence=0.8, fix_strategy="no_action")
        db = _mock_db()

        with (
            patch(
                _AUDIT_PATH,
                new_callable=AsyncMock,
                side_effect=RuntimeError("DB audit write failed"),
            ),
            patch(
                "app.services.learning.adaptation.check_noise_filter",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_rate_limits",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_dedup",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
        ):
            result = await adaptation_router(diag, db)

        # _mark_processed ran first — diagnosis IS marked processed
        assert diag.processed is True
        assert "adaptation_result" in diag.meta
        # Result is still correct
        assert result.action == "skipped"
        assert result.reason == "no_action strategy"


# ============================================================
# Config
# ============================================================


class TestConfig:
    def test_default_values(self):
        config = LearningConfig()
        assert config.min_diagnosis_confidence == 0.6
        assert config.min_confidence_new_skill == 0.7
        assert config.min_confidence_update_procedure == 0.5
        assert config.max_procedures_per_day == 10
        assert config.max_skills_per_day == 3
        assert config.max_adaptations_per_conversation == 2
        assert config.procedure_similarity_threshold == 0.85
        assert config.skill_similarity_threshold == 0.80
        assert config.max_workflow_steps == 20
        assert config.max_auto_skills_total == 18
        assert config.audit_log_enabled is True

    def test_env_var_override(self, monkeypatch):
        monkeypatch.setenv("LEARNING_MIN_DIAGNOSIS_CONFIDENCE", "0.8")
        config = LearningConfig()
        assert config.min_diagnosis_confidence == 0.8

    def test_env_var_bool_override(self, monkeypatch):
        monkeypatch.setenv("LEARNING_AUDIT_LOG_ENABLED", "false")
        config = LearningConfig()
        assert config.audit_log_enabled is False

    def test_env_var_tuple_override(self, monkeypatch):
        monkeypatch.setenv("LEARNING_TRANSIENT_CATEGORIES", "api_error,timeout")
        config = LearningConfig()
        assert config.transient_categories == ("api_error", "timeout")

    def test_singleton_exists(self):
        assert LEARNING_CONFIG is not None
        assert isinstance(LEARNING_CONFIG, LearningConfig)


# ============================================================
# Enums
# ============================================================


class TestEnums:
    def test_audit_action_values(self):
        assert AuditAction.CREATED_PROCEDURE.value == "created_procedure"
        assert AuditAction.SKIPPED.value == "skipped"
        assert AuditAction.ERROR.value == "error"

    def test_gate_name_values(self):
        assert GateName.CONFIDENCE.value == "confidence"
        assert GateName.NOISE_FILTER.value == "noise_filter"
        assert GateName.DEDUP.value == "dedup"
        assert GateName.TEMPLATE_VALIDATION.value == "template_validation"


# ============================================================
# AdaptationResult.gate_that_stopped
# ============================================================


class TestAdaptationResultGateField:
    def test_gate_that_stopped_in_to_dict(self):
        result = AdaptationResult(
            action="skipped",
            reason="low confidence",
            gate_that_stopped="confidence",
        )
        d = result.to_dict()
        assert d["gate_that_stopped"] == "confidence"

    def test_gate_that_stopped_none_excluded(self):
        result = AdaptationResult(action="created_procedure", procedure_id="abc")
        d = result.to_dict()
        assert "gate_that_stopped" not in d


# ============================================================
# Integration: full router path
# ============================================================


class TestRouterGateIntegration:
    @pytest.mark.asyncio
    async def test_high_confidence_passes_all_gates_creates_procedure(self):
        """Full path: all gates pass -> handler creates procedure -> audit logged."""
        diag = _diagnosis(fix_strategy="new_procedure", confidence=0.9)
        db = _mock_db()
        new_id = str(uuid.uuid4())

        with (
            patch(_AUDIT_PATH, new_callable=AsyncMock),
            patch(
                "app.services.learning.adaptation.check_noise_filter",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_rate_limits",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_dedup",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                f"{_PROC_MEM_PATH}.retrieve",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                f"{_PROC_MEM_PATH}.create_workflow",
                new_callable=AsyncMock,
                return_value=new_id,
            ),
        ):
            result = await adaptation_router(diag, db)

        assert result.action == "created_procedure"
        assert result.procedure_id == new_id
        assert result.gate_that_stopped is None
        assert diag.processed is True

    @pytest.mark.asyncio
    async def test_low_confidence_blocked_at_g1(self):
        """Low confidence blocked at G1 -> marked processed + audit."""
        diag = _diagnosis(fix_strategy="new_procedure", confidence=0.3)
        db = _mock_db()

        with patch(_AUDIT_PATH, new_callable=AsyncMock) as mock_audit:
            result = await adaptation_router(diag, db)

        assert result.action == "skipped"
        assert result.gate_that_stopped == GateName.CONFIDENCE.value
        assert diag.processed is True
        mock_audit.assert_called_once()

    @pytest.mark.asyncio
    async def test_noise_filter_blocked_at_g2(self):
        """Noise filter blocks at G2."""
        diag = _diagnosis(confidence=0.9)
        db = _mock_db()

        with (
            patch(_AUDIT_PATH, new_callable=AsyncMock),
            patch(
                "app.services.learning.adaptation.check_noise_filter",
                new_callable=AsyncMock,
                return_value=(False, "only 1/2 similar failures"),
            ),
        ):
            result = await adaptation_router(diag, db)

        assert result.gate_that_stopped == GateName.NOISE_FILTER.value

    @pytest.mark.asyncio
    async def test_rate_limit_blocked_at_g3(self):
        """Rate limit blocks at G3."""
        diag = _diagnosis(confidence=0.9)
        db = _mock_db()

        with (
            patch(_AUDIT_PATH, new_callable=AsyncMock),
            patch(
                "app.services.learning.adaptation.check_noise_filter",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_rate_limits",
                new_callable=AsyncMock,
                return_value=(False, "daily procedure limit reached"),
            ),
        ):
            result = await adaptation_router(diag, db)

        assert result.gate_that_stopped == GateName.RATE_LIMIT.value

    @pytest.mark.asyncio
    async def test_dedup_blocked_at_g4(self):
        """Dedup blocks at G4."""
        diag = _diagnosis(confidence=0.9)
        db = _mock_db()

        with (
            patch(_AUDIT_PATH, new_callable=AsyncMock),
            patch(
                "app.services.learning.adaptation.check_noise_filter",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_rate_limits",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_dedup",
                new_callable=AsyncMock,
                return_value=(False, "similar procedure exists: x (sim: 0.91)"),
            ),
        ):
            result = await adaptation_router(diag, db)

        assert result.gate_that_stopped == GateName.DEDUP.value

    @pytest.mark.asyncio
    async def test_handler_error_not_marked_processed(self):
        """Handler exception -> NOT processed, no audit, no gate."""
        diag = _diagnosis(fix_strategy="new_procedure", confidence=0.9, processed=False)
        db = _mock_db()

        with (
            patch(_AUDIT_PATH, new_callable=AsyncMock) as mock_audit,
            patch(
                "app.services.learning.adaptation.check_noise_filter",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_rate_limits",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                "app.services.learning.adaptation.check_dedup",
                new_callable=AsyncMock,
                return_value=(True, ""),
            ),
            patch(
                f"{_PROC_MEM_PATH}.create_workflow",
                new_callable=AsyncMock,
                side_effect=RuntimeError("DB down"),
            ),
        ):
            result = await adaptation_router(diag, db)

        assert result.action == "error"
        assert diag.processed is False
        mock_audit.assert_not_called()
