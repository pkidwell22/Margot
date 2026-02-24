"""Tests for LOBSTER3-005: Adaptive Response Router.

Covers:
- Gate: unknown strategy -> skip
- Gate: low confidence -> skip
- Handler: update_procedure (resolve consulted IDs, update workflow, skip cases)
- Handler: new_procedure (create workflow, template validation, tags)
- Handler: new_skill (create skill, cap, failure handling)
- Handler: human review (prompt_update, needs_human)
- Handler: no_action (explicit skip)
- _mark_processed (sets processed=True, stores result in meta)
- Exception handling (returns error, does NOT mark processed)

Updated for 006: gates are now in config.py, inline dedup moved to G4,
router integration tests mock the new DB-querying gates.
"""

import contextlib
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.learning.adaptation import (
    adaptation_router,
    AdaptationResult,
    _handle_update_procedure,
    _handle_new_procedure,
    _handle_new_skill,
    _handle_human_review,
    _handle_no_action,
    _mark_processed,
    _resolve_consulted_procedures,
)
from app.services.learning.config import LEARNING_CONFIG

# ── Patch targets ────────────────────────────────────────────────────────

_RESOLVE_PATH = "app.services.learning.adaptation._resolve_consulted_procedures"
_LOAD_PROC_PATH = "app.services.learning.adaptation._load_procedure"
_PROC_MEM_PATH = "app.services.memory.procedural.ProceduralMemory"
_SKILL_GEN_PATH = "app.services.skill_generator.SkillGenerator"
_AUDIT_PATH = "app.services.learning.adaptation.log_learning_decision"

# Gate mocks for router-level tests
_NOISE_GATE = "app.services.learning.adaptation.check_noise_filter"
_RATE_GATE = "app.services.learning.adaptation.check_rate_limits"
_DEDUP_GATE = "app.services.learning.adaptation.check_dedup"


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
    """Lightweight FailureDiagnosis stand-in."""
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
    """Lightweight async-session mock."""
    return SimpleNamespace(
        add=MagicMock(),
        flush=AsyncMock(),
        execute=AsyncMock(),
    )


def _procedure(
    procedure_id=None,
    user_id="user-123",
    workflow_template=None,
) -> SimpleNamespace:
    """Lightweight ProceduralMemoryModel stand-in."""
    return SimpleNamespace(
        id=procedure_id or uuid.uuid4(),
        user_id=user_id,
        workflow_template=workflow_template
        or {"steps": [{"action": "search", "description": "search web"}]},
    )


@contextlib.contextmanager
def _pass_all_gates():
    """Context manager that mocks all DB-querying gates to pass."""
    with (
        patch(_NOISE_GATE, new_callable=AsyncMock, return_value=(True, "")),
        patch(_RATE_GATE, new_callable=AsyncMock, return_value=(True, "")),
        patch(_DEDUP_GATE, new_callable=AsyncMock, return_value=(True, "")),
        patch(_AUDIT_PATH, new_callable=AsyncMock),
    ):
        yield


# ============================================================
# AdaptationResult
# ============================================================


class TestAdaptationResult:
    def test_to_dict_excludes_none_values(self):
        result = AdaptationResult(action="skipped", reason="test")
        d = result.to_dict()
        assert d["action"] == "skipped"
        assert d["reason"] == "test"
        assert "procedure_id" not in d
        assert "skill_id" not in d
        assert "error" not in d

    def test_to_dict_includes_all_set_values(self):
        result = AdaptationResult(
            action="created_procedure",
            procedure_id="abc-123",
            confidence=0.9,
        )
        d = result.to_dict()
        assert d["procedure_id"] == "abc-123"
        assert d["confidence"] == 0.9

    def test_gate_that_stopped_included_when_set(self):
        result = AdaptationResult(
            action="skipped",
            reason="low",
            gate_that_stopped="confidence",
        )
        d = result.to_dict()
        assert d["gate_that_stopped"] == "confidence"


# ============================================================
# Gates (router level)
# ============================================================


class TestAdaptationRouterGates:
    @pytest.mark.asyncio
    async def test_unknown_strategy_returns_skip(self):
        diag = _diagnosis(fix_strategy="cosmic_rays")
        db = _mock_db()

        with patch(_AUDIT_PATH, new_callable=AsyncMock):
            result = await adaptation_router(diag, db)

        assert result.action == "skipped"
        assert "unknown" in result.reason
        assert result.gate_that_stopped == "unknown_strategy"
        assert diag.processed is True

    @pytest.mark.asyncio
    async def test_low_confidence_returns_skip(self):
        diag = _diagnosis(confidence=0.1)
        db = _mock_db()

        with patch(_AUDIT_PATH, new_callable=AsyncMock):
            result = await adaptation_router(diag, db)

        assert result.action == "skipped"
        assert "confidence" in result.reason
        assert diag.processed is True

    @pytest.mark.asyncio
    async def test_confidence_at_threshold_passes_gate(self):
        """Confidence exactly at threshold should NOT be skipped."""
        # update_procedure has the lowest threshold (0.5)
        diag = _diagnosis(
            fix_strategy="no_action",
            confidence=LEARNING_CONFIG.min_diagnosis_confidence,
        )
        db = _mock_db()

        with (
            patch(_NOISE_GATE, new_callable=AsyncMock, return_value=(True, "")),
            patch(_RATE_GATE, new_callable=AsyncMock, return_value=(True, "")),
            patch(_DEDUP_GATE, new_callable=AsyncMock, return_value=(True, "")),
            patch(_AUDIT_PATH, new_callable=AsyncMock),
        ):
            result = await adaptation_router(diag, db)

        assert result.action == "skipped"  # no_action handler returns skip
        assert result.reason == "no_action strategy"  # but it went through the handler


# ============================================================
# _handle_update_procedure
# ============================================================


class TestHandleUpdateProcedure:
    @pytest.mark.asyncio
    async def test_resolves_consulted_ids_and_updates(self):
        proc_id = uuid.uuid4()
        proc = _procedure(procedure_id=proc_id)
        diag = _diagnosis(fix_strategy="update_procedure")
        db = _mock_db()

        with (
            patch(_RESOLVE_PATH, new_callable=AsyncMock, return_value=[str(proc_id)]),
            patch(_LOAD_PROC_PATH, new_callable=AsyncMock, return_value=proc),
            patch(
                f"{_PROC_MEM_PATH}.update_workflow",
                new_callable=AsyncMock,
                return_value=True,
            ) as mock_update,
        ):
            result = await _handle_update_procedure(diag, db)

        assert result.action == "updated_procedure"
        assert result.procedure_id == str(proc_id)
        assert result.confidence == diag.confidence
        mock_update.assert_called_once()
        call_kwargs = mock_update.call_args
        template = call_kwargs.kwargs.get("workflow_template") or call_kwargs[1].get(
            "workflow_template"
        )
        assert any(s["action"] == "fix_from_diagnosis" for s in template["steps"])

    @pytest.mark.asyncio
    async def test_skip_when_no_consulted_ids(self):
        diag = _diagnosis(fix_strategy="update_procedure")
        db = _mock_db()

        with patch(_RESOLVE_PATH, new_callable=AsyncMock, return_value=[]):
            result = await _handle_update_procedure(diag, db)

        assert result.action == "skipped"
        assert "no consulted" in result.reason

    @pytest.mark.asyncio
    async def test_skip_when_procedure_not_found(self):
        diag = _diagnosis(fix_strategy="update_procedure")
        db = _mock_db()

        with (
            patch(
                _RESOLVE_PATH, new_callable=AsyncMock, return_value=["nonexistent-id"]
            ),
            patch(_LOAD_PROC_PATH, new_callable=AsyncMock, return_value=None),
        ):
            result = await _handle_update_procedure(diag, db)

        assert result.action == "skipped"
        assert "not found" in result.reason


# ============================================================
# _handle_new_procedure
# ============================================================


class TestHandleNewProcedure:
    @pytest.mark.asyncio
    async def test_creates_workflow(self):
        """Handler creates workflow (dedup now handled by G4 in router)."""
        diag = _diagnosis(fix_strategy="new_procedure")
        db = _mock_db()
        new_id = str(uuid.uuid4())

        with patch(
            f"{_PROC_MEM_PATH}.create_workflow",
            new_callable=AsyncMock,
            return_value=new_id,
        ) as mock_create:
            result = await _handle_new_procedure(diag, db)

        assert result.action == "created_procedure"
        assert result.procedure_id == new_id
        assert result.confidence == diag.confidence
        mock_create.assert_called_once()

        # Verify tags include auto-generated + diagnosis-based
        call_kwargs = mock_create.call_args
        tags = call_kwargs.kwargs.get("tags") or call_kwargs[1].get("tags")
        assert "auto-generated" in tags
        assert "from-diagnosis" in tags
        assert diag.root_cause_category in tags
        assert diag.failing_tool in tags

    @pytest.mark.asyncio
    async def test_name_includes_root_cause_and_tool(self):
        diag = _diagnosis(
            fix_strategy="new_procedure",
            root_cause_category="wrong_tool",
            failing_tool="gmail_search",
        )
        db = _mock_db()

        with patch(
            f"{_PROC_MEM_PATH}.create_workflow",
            new_callable=AsyncMock,
            return_value="id",
        ) as mock_create:
            await _handle_new_procedure(diag, db)

        call_kwargs = mock_create.call_args
        name = call_kwargs.kwargs.get("name") or call_kwargs[1].get("name")
        assert "wrong_tool" in name
        assert "gmail_search" in name

    @pytest.mark.asyncio
    async def test_system_user_id_skips_creation(self):
        diag = _diagnosis(fix_strategy="new_procedure", user_id="system")
        db = _mock_db()

        with patch(
            f"{_PROC_MEM_PATH}.create_workflow", new_callable=AsyncMock
        ) as mock_create:
            result = await _handle_new_procedure(diag, db)

        assert result.action == "skipped"
        assert "non-system user_id" in result.reason
        mock_create.assert_not_called()


# ============================================================
# _resolve_consulted_procedures
# ============================================================


class TestResolveConsultedProcedures:
    @pytest.mark.asyncio
    async def test_fallback_to_latest_trace_message_link(self):
        """When diagnosis.user_message_id is missing, use TaskTrace fallback."""
        message_id = uuid.uuid4()
        diag = _diagnosis(user_message_id=None)
        # Explicitly remove primary linkage for this case
        diag.user_message_id = None
        db = _mock_db()

        row_primary = MagicMock()
        row_primary.scalar_one_or_none.return_value = message_id
        row_meta = MagicMock()
        row_meta.scalar_one_or_none.return_value = {
            "consulted_procedure_ids": ["proc-1", "proc-2"]
        }
        db.execute = AsyncMock(side_effect=[row_primary, row_meta])

        ids = await _resolve_consulted_procedures(diag, db)

        assert ids == ["proc-1", "proc-2"]
        assert db.execute.call_count == 2


# ============================================================
# _handle_new_skill
# ============================================================


class TestHandleNewSkill:
    @pytest.mark.asyncio
    async def test_calls_create_skill(self):
        diag = _diagnosis(fix_strategy="new_skill")
        db = _mock_db()

        with patch(_SKILL_GEN_PATH) as MockGen:
            instance = MockGen.return_value
            instance.list_skills.return_value = [{"name": "s1"}]
            instance.create_skill = AsyncMock(
                return_value={"success": True, "skill_name": "auto_fix_skill"}
            )

            result = await _handle_new_skill(diag, db)

        assert result.action == "created_skill"
        assert result.skill_id == "auto_fix_skill"
        assert result.confidence == diag.confidence
        instance.create_skill.assert_called_once()

    @pytest.mark.asyncio
    async def test_respects_skill_cap(self):
        diag = _diagnosis(fix_strategy="new_skill")
        db = _mock_db()

        with patch(_SKILL_GEN_PATH) as MockGen:
            instance = MockGen.return_value
            instance.list_skills.return_value = [
                {"name": f"skill_{i}"} for i in range(LEARNING_CONFIG.max_auto_skills_total)
            ]

            result = await _handle_new_skill(diag, db)

        assert result.action == "skipped"
        assert "capacity" in result.reason

    @pytest.mark.asyncio
    async def test_handles_skill_generation_failure(self):
        diag = _diagnosis(fix_strategy="new_skill")
        db = _mock_db()

        with patch(_SKILL_GEN_PATH) as MockGen:
            instance = MockGen.return_value
            instance.list_skills.return_value = []
            instance.create_skill = AsyncMock(
                return_value={"success": False, "error": "AST validation failed"}
            )

            result = await _handle_new_skill(diag, db)

        assert result.action == "skill_failed"
        assert "AST validation" in result.reason

    @pytest.mark.asyncio
    async def test_uses_suggested_fix_as_description(self):
        diag = _diagnosis(
            fix_strategy="new_skill",
            suggested_fix="Create a web scraping tool",
        )
        db = _mock_db()

        with patch(_SKILL_GEN_PATH) as MockGen:
            instance = MockGen.return_value
            instance.list_skills.return_value = []
            instance.create_skill = AsyncMock(
                return_value={"success": True, "skill_name": "web_scraper"}
            )

            await _handle_new_skill(diag, db)

        call_args = instance.create_skill.call_args
        desc = call_args.kwargs.get("description") or call_args[0][0]
        assert desc == "Create a web scraping tool"


# ============================================================
# _handle_human_review
# ============================================================


class TestHandleHumanReview:
    @pytest.mark.asyncio
    async def test_prompt_update_returns_flagged(self):
        diag = _diagnosis(fix_strategy="prompt_update")
        db = _mock_db()

        result = await _handle_human_review(diag, db)

        assert result.action == "flagged_for_review"
        assert result.confidence == diag.confidence

    @pytest.mark.asyncio
    async def test_needs_human_returns_flagged(self):
        diag = _diagnosis(fix_strategy="needs_human")
        db = _mock_db()

        result = await _handle_human_review(diag, db)

        assert result.action == "flagged_for_review"
        assert result.confidence == diag.confidence

    @pytest.mark.asyncio
    async def test_reason_includes_diagnosis_text(self):
        diag = _diagnosis(
            fix_strategy="needs_human",
            diagnosis_text="Complex auth failure needs review",
        )
        db = _mock_db()

        result = await _handle_human_review(diag, db)

        assert "Complex auth failure" in result.reason


# ============================================================
# _handle_no_action
# ============================================================


class TestHandleNoAction:
    @pytest.mark.asyncio
    async def test_returns_skip_with_reason(self):
        diag = _diagnosis(fix_strategy="no_action")
        db = _mock_db()

        result = await _handle_no_action(diag, db)

        assert result.action == "skipped"
        assert "no_action" in result.reason
        assert result.confidence == diag.confidence


# ============================================================
# _mark_processed
# ============================================================


class TestMarkProcessed:
    @pytest.mark.asyncio
    async def test_sets_processed_true(self):
        diag = _diagnosis(processed=False)
        db = _mock_db()
        result = AdaptationResult(action="skipped", reason="test")

        await _mark_processed(diag, result, db)

        assert diag.processed is True
        db.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_stores_adaptation_result_in_meta(self):
        diag = _diagnosis(processed=False, meta={"existing_key": "value"})
        db = _mock_db()
        result = AdaptationResult(action="created_procedure", procedure_id="abc")

        await _mark_processed(diag, result, db)

        assert "adaptation_result" in diag.meta
        assert diag.meta["adaptation_result"]["action"] == "created_procedure"
        assert "processed_at" in diag.meta
        # Preserves existing meta keys
        assert diag.meta["existing_key"] == "value"


# ============================================================
# Exception handling
# ============================================================


class TestExceptionHandling:
    @pytest.mark.asyncio
    async def test_handler_exception_returns_error_result(self):
        diag = _diagnosis(fix_strategy="new_procedure", confidence=0.9)
        db = _mock_db()

        with _pass_all_gates():
            with patch(
                f"{_PROC_MEM_PATH}.create_workflow",
                new_callable=AsyncMock,
                side_effect=RuntimeError("DB connection lost"),
            ):
                result = await adaptation_router(diag, db)

        assert result.action == "error"
        assert "DB connection lost" in result.error

    @pytest.mark.asyncio
    async def test_handler_exception_does_not_mark_processed(self):
        diag = _diagnosis(fix_strategy="new_procedure", confidence=0.9, processed=False)
        db = _mock_db()

        with _pass_all_gates():
            with patch(
                f"{_PROC_MEM_PATH}.create_workflow",
                new_callable=AsyncMock,
                side_effect=RuntimeError("timeout"),
            ):
                await adaptation_router(diag, db)

        # Diagnosis should NOT be marked processed on transient error
        assert diag.processed is False

    @pytest.mark.asyncio
    async def test_successful_handler_marks_processed(self):
        diag = _diagnosis(fix_strategy="no_action", confidence=0.8, processed=False)
        db = _mock_db()

        with (
            patch(_NOISE_GATE, new_callable=AsyncMock, return_value=(True, "")),
            patch(_RATE_GATE, new_callable=AsyncMock, return_value=(True, "")),
            patch(_DEDUP_GATE, new_callable=AsyncMock, return_value=(True, "")),
            patch(_AUDIT_PATH, new_callable=AsyncMock),
        ):
            await adaptation_router(diag, db)

        assert diag.processed is True


# ============================================================
# Full router integration
# ============================================================


class TestRouterIntegration:
    @pytest.mark.asyncio
    async def test_new_procedure_end_to_end(self):
        """Full path: router -> gates -> handler -> mark_processed."""
        diag = _diagnosis(fix_strategy="new_procedure", confidence=0.9)
        db = _mock_db()
        new_id = str(uuid.uuid4())

        with _pass_all_gates():
            with (
                patch(
                    f"{_PROC_MEM_PATH}.create_workflow",
                    new_callable=AsyncMock,
                    return_value=new_id,
                ),
            ):
                result = await adaptation_router(diag, db)

        assert result.action == "created_procedure"
        assert result.procedure_id == new_id
        assert diag.processed is True
        assert "adaptation_result" in diag.meta

    @pytest.mark.asyncio
    async def test_update_procedure_end_to_end(self):
        proc_id = uuid.uuid4()
        proc = _procedure(procedure_id=proc_id)
        diag = _diagnosis(fix_strategy="update_procedure", confidence=0.7)
        db = _mock_db()

        with _pass_all_gates():
            with (
                patch(_RESOLVE_PATH, new_callable=AsyncMock, return_value=[str(proc_id)]),
                patch(_LOAD_PROC_PATH, new_callable=AsyncMock, return_value=proc),
                patch(
                    f"{_PROC_MEM_PATH}.update_workflow",
                    new_callable=AsyncMock,
                    return_value=True,
                ),
            ):
                result = await adaptation_router(diag, db)

        assert result.action == "updated_procedure"
        assert diag.processed is True

    @pytest.mark.asyncio
    async def test_needs_human_end_to_end(self):
        diag = _diagnosis(fix_strategy="needs_human", confidence=0.6)
        db = _mock_db()

        with (
            patch(_NOISE_GATE, new_callable=AsyncMock, return_value=(True, "")),
            patch(_RATE_GATE, new_callable=AsyncMock, return_value=(True, "")),
            patch(_DEDUP_GATE, new_callable=AsyncMock, return_value=(True, "")),
            patch(_AUDIT_PATH, new_callable=AsyncMock),
        ):
            result = await adaptation_router(diag, db)

        assert result.action == "flagged_for_review"
        assert diag.processed is True
