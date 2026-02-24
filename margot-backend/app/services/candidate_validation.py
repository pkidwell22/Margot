"""
LOBSTER2-007: Candidate Validation + Shadow Replay.

Four-stage validation chain for quarantined candidate skills:
  1. Static analysis (code + meta validation)
  2. Generated tests (subprocess pytest)
  3. Shadow replay (dynamic import + execute against trace)
  3.5. Regression fixture check (canonical scenarios)
  4. Decision record (improvement delta + promotion decision)
"""

import asyncio
import importlib.util
import json
import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.services.skill_generator import (
    CANDIDATES_DIR,
    CANDIDATE_INDEX_FILE,
    GENERATED_SKILLS_DIR,
    REGISTRY_FILE,
    _candidate_index_lock,
    extract_trace_context,
)
from app.services.skill_validator import validate_skill_code, validate_skill_meta

logger = logging.getLogger(__name__)


# ── Regression fixtures ─────────────────────────────────────────────────────

REGRESSION_FIXTURES = [
    {
        "name": "linkedin_happy_path",
        "domain": "linkedin.com",
        "kwargs": {
            "task_text": "Apply to job on LinkedIn",
            "failure_code": "ui_not_found",
            "domain": "linkedin.com",
            "checkpoint_sequence": ["main:success_criteria"],
            "fallback_selectors": ["button.submit"],
        },
        "expected_success": True,
    },
    {
        "name": "linkedin_form_fill",
        "domain": "linkedin.com",
        "kwargs": {
            "task_text": "Fill application form on LinkedIn",
            "failure_code": "form_validation_blocked",
            "domain": "linkedin.com",
            "checkpoint_sequence": ["main:pre_check", "main:success_criteria"],
            "fallback_selectors": ["input[name=email]", "button[type=submit]"],
        },
        "expected_success": True,
    },
]


# ── Module-level helpers ────────────────────────────────────────────────────


def _load_trace(trace_id: str) -> Optional[dict]:
    """Load a trace JSON file by its run_id."""
    from app.config import settings as _settings

    trace_path = (
        Path(_settings.lobster2_artifacts_dir) / "traces" / f"{trace_id}.json"
    )
    if not trace_path.exists():
        return None
    try:
        return json.loads(trace_path.read_text())
    except (json.JSONDecodeError, IOError):
        return None


# ── Service ─────────────────────────────────────────────────────────────────


class CandidateValidationService:
    """Validates quarantined candidates through a four-stage chain."""

    async def validate_candidate(
        self, candidate_id: str, trace_id: Optional[str] = None
    ) -> dict:
        """
        Main orchestrator. Stages run in fixed order, short-circuiting on failure.

        Returns dict with: success, candidate_id, trace_id, shadow_result,
        improvement_delta, promote, status, rationale.
        """
        # Load candidate
        candidate_dir = CANDIDATES_DIR / candidate_id
        record_path = candidate_dir / "candidate_record.json"
        if not candidate_dir.exists() or not record_path.exists():
            return {
                "success": False,
                "error": f"Candidate '{candidate_id}' not found",
                "error_type": "not_found",
            }

        try:
            candidate_record = json.loads(record_path.read_text())
        except (json.JSONDecodeError, IOError):
            return {
                "success": False,
                "error": f"Candidate '{candidate_id}' record is corrupt",
                "error_type": "invalid_input",
            }

        # Resolve trace_id
        if trace_id is None:
            trace_id = candidate_record.get("source_trace_id")
        if not trace_id:
            return {
                "success": False,
                "error": "No trace_id provided and candidate has no source_trace_id",
                "error_type": "not_found",
            }

        # Load trace
        from app.config import settings as _settings

        trace_path = (
            Path(_settings.lobster2_artifacts_dir) / "traces" / f"{trace_id}.json"
        )
        if not trace_path.exists():
            return {
                "success": False,
                "error": f"Trace '{trace_id}' not found",
                "error_type": "not_found",
            }

        try:
            trace = json.loads(trace_path.read_text())
        except (json.JSONDecodeError, IOError):
            return {
                "success": False,
                "error": f"Trace '{trace_id}' is corrupt or unreadable",
                "error_type": "invalid_input",
            }

        # Pre-compute a zero-delta for early rejections (contract: always full)
        failure_code = trace.get("failure", {}).get("code", "unknown")
        zero_delta = {
            "success_change": 0,
            "retry_change": 0,
            "blocker_change": f"unchanged_{failure_code}",
        }

        # Stage 1: Static validation
        static_result = self._run_static(candidate_dir)
        if not static_result["passed"]:
            self._write_decision_record(
                candidate_id, trace_id, "fail", zero_delta, False,
                f"Static validation failed: {static_result['error']}",
            )
            self._update_candidate_status(candidate_id, "rejected")
            self._emit_event(
                "skill.candidate.rejected", candidate_id, trace_id,
                stage="static", reason=static_result["error"],
            )
            return {
                "success": True,
                "candidate_id": candidate_id,
                "trace_id": trace_id,
                "shadow_result": "fail",
                "improvement_delta": zero_delta,
                "promote": False,
                "status": "rejected",
                "rationale": f"Static validation failed: {static_result['error']}",
            }

        # Stage 2: Generated tests
        test_result = await self._run_tests(candidate_dir)
        if not test_result["passed"]:
            self._write_decision_record(
                candidate_id, trace_id, "fail", zero_delta, False,
                f"Generated tests failed: {test_result['output'][:200]}",
            )
            self._update_candidate_status(candidate_id, "rejected")
            self._emit_event(
                "skill.candidate.rejected", candidate_id, trace_id,
                stage="tests", reason=test_result["output"][:200],
            )
            return {
                "success": True,
                "candidate_id": candidate_id,
                "trace_id": trace_id,
                "shadow_result": "fail",
                "improvement_delta": zero_delta,
                "promote": False,
                "status": "rejected",
                "rationale": f"Generated tests failed: {test_result['output'][:200]}",
            }

        # Stage 3: Shadow replay
        shadow = await self._shadow_replay(candidate_id, trace)
        if not shadow["success"]:
            delta = self._compute_improvement_delta(trace, shadow)
            self._write_decision_record(
                candidate_id, trace_id, "fail", delta, False,
                f"Shadow replay failed: {shadow.get('error', 'unknown')}",
            )
            self._update_candidate_status(candidate_id, "rejected")
            self._emit_event(
                "skill.candidate.rejected", candidate_id, trace_id,
                stage="shadow_replay", reason=shadow.get("error", "unknown"),
            )
            return {
                "success": True,
                "candidate_id": candidate_id,
                "trace_id": trace_id,
                "shadow_result": "fail",
                "improvement_delta": delta,
                "promote": False,
                "status": "rejected",
                "rationale": f"Shadow replay failed: {shadow.get('error', 'unknown')}",
            }

        # Stage 3.5: Regression fixture check
        regression_result = await self._check_regression_fixtures(
            candidate_id, candidate_record.get("domain", ""),
        )
        if not regression_result["passed"]:
            delta = self._compute_improvement_delta(trace, shadow)
            self._write_decision_record(
                candidate_id, trace_id, "fail", delta, False,
                regression_result["rationale"],
            )
            self._update_candidate_status(candidate_id, "rejected")
            self._emit_event(
                "skill.candidate.rejected", candidate_id, trace_id,
                stage="regression", reason=regression_result["rationale"],
            )
            return {
                "success": True,
                "candidate_id": candidate_id,
                "trace_id": trace_id,
                "shadow_result": "fail",
                "improvement_delta": delta,
                "promote": False,
                "status": "rejected",
                "rationale": regression_result["rationale"],
            }

        # Stage 4: Decision
        delta = self._compute_improvement_delta(trace, shadow)
        decision = self._make_promotion_decision(delta)
        promotion_result = self._apply_promotion(
            candidate_id, candidate_record, decision,
        )

        self._write_decision_record(
            candidate_id, trace_id, "pass", delta,
            promotion_result["promote"], promotion_result["rationale"],
        )
        self._update_candidate_status(candidate_id, promotion_result["status"])

        event_name = (
            "skill.candidate.promoted"
            if promotion_result["status"] == "promoted"
            else "skill.candidate.validated"
        )
        self._emit_event(event_name, candidate_id, trace_id)

        return {
            "success": True,
            "candidate_id": candidate_id,
            "trace_id": trace_id,
            "shadow_result": "pass",
            "improvement_delta": delta,
            "promote": promotion_result["promote"],
            "status": promotion_result["status"],
            "rationale": promotion_result["rationale"],
        }

    async def shadow_replay_candidate(
        self, candidate_id: str, trace_id: str,
    ) -> dict:
        """Standalone shadow replay for API flexibility."""
        candidate_dir = CANDIDATES_DIR / candidate_id
        if not candidate_dir.exists():
            return {"success": False, "error": f"Candidate '{candidate_id}' not found"}

        trace = _load_trace(trace_id)
        if trace is None:
            return {"success": False, "error": f"Trace '{trace_id}' not found"}

        return await self._shadow_replay(candidate_id, trace)

    def promote_candidate(self, candidate_id: str) -> dict:
        """Standalone promotion. Requires a passing decision record."""
        candidate_dir = CANDIDATES_DIR / candidate_id
        decision_path = candidate_dir / "decision_record.json"
        record_path = candidate_dir / "candidate_record.json"

        if not candidate_dir.exists() or not record_path.exists():
            return {"success": False, "error": f"Candidate '{candidate_id}' not found"}

        if not decision_path.exists():
            return {"success": False, "error": "No decision record found"}

        decision = json.loads(decision_path.read_text())
        if decision.get("shadow_result") != "pass":
            return {"success": False, "error": "Shadow result is not 'pass'"}

        candidate_record = json.loads(record_path.read_text())
        promotion_decision = self._make_promotion_decision(
            decision.get("improvement_delta", {}),
        )
        result = self._apply_promotion(candidate_id, candidate_record, promotion_decision)
        self._update_candidate_status(candidate_id, result["status"])
        return {"success": True, **result}

    # ── Private helpers ─────────────────────────────────────────────────────

    def _run_static(self, candidate_dir: Path) -> dict:
        """Stage 1: Static code + meta validation."""
        skill_path = candidate_dir / "skill.py"
        meta_path = candidate_dir / "skill_meta.json"

        if not skill_path.exists():
            return {"passed": False, "error": "skill.py not found"}
        if not meta_path.exists():
            return {"passed": False, "error": "skill_meta.json not found"}

        code = skill_path.read_text()
        code_result = validate_skill_code(code)
        if not code_result.valid:
            return {"passed": False, "error": "; ".join(code_result.errors)}

        try:
            meta = json.loads(meta_path.read_text())
        except (json.JSONDecodeError, IOError):
            return {"passed": False, "error": "skill_meta.json is invalid JSON"}

        meta_result = validate_skill_meta(meta)
        if not meta_result.valid:
            return {"passed": False, "error": "; ".join(meta_result.errors)}

        return {"passed": True}

    async def _run_tests(self, skill_dir: Path, timeout: int = 30) -> dict:
        """Stage 2: Run generated tests via subprocess pytest."""
        test_file = skill_dir / "test_skill.py"
        if not test_file.exists():
            return {"passed": False, "output": "test_skill.py not found", "returncode": -1}

        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                "python3", "-m", "pytest",
                str(test_file), "-v", "--tb=short", "--no-header",
                cwd=str(skill_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "PYTHONPATH": str(skill_dir)},
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout,
            )
            output = stdout.decode() + stderr.decode()
            return {"passed": proc.returncode == 0, "output": output, "returncode": proc.returncode}
        except asyncio.TimeoutError:
            if proc is not None:
                proc.kill()
            return {"passed": False, "output": f"Tests timed out after {timeout}s", "returncode": -1}
        except Exception as e:
            return {"passed": False, "output": str(e), "returncode": -1}

    async def _shadow_replay(self, candidate_id: str, trace: dict) -> dict:
        """Stage 3: Dynamic import and execute candidate skill against trace."""
        candidate_dir = CANDIDATES_DIR / candidate_id
        skill_path = candidate_dir / "skill.py"

        if not skill_path.exists():
            return {"success": False, "error": "skill.py not found in candidate dir"}

        kwargs = self._build_replay_kwargs(trace)

        try:
            # Dynamic import — bypasses skill_executor which rejects .candidates/
            spec = importlib.util.spec_from_file_location(
                f"candidate_{candidate_id}", str(skill_path),
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            execute_fn = getattr(module, "execute", None)
            if execute_fn is None:
                return {"success": False, "error": "No execute() function in skill.py"}

            result = await asyncio.wait_for(execute_fn(**kwargs), timeout=30)

            if isinstance(result, dict) and result.get("success") is True:
                return {"success": True, "result": result}
            return {
                "success": False,
                "error": f"execute() returned success=False: {result}",
                "result": result,
            }
        except asyncio.TimeoutError:
            return {"success": False, "error": "Shadow replay timed out after 30s"}
        except Exception as e:
            return {"success": False, "error": f"Shadow replay exception: {str(e)}"}

    def _build_replay_kwargs(self, trace: dict) -> dict:
        """Build kwargs for shadow replay from trace context."""
        ctx = extract_trace_context(trace)
        if ctx is None:
            return {"task_text": trace.get("task_text", "")}

        return {
            "task_text": trace.get("task_text", ""),
            "failure_code": ctx["failure_code"],
            "domain": ctx["domain"],
            "checkpoint_sequence": ctx["checkpoint_sequence"],
            "fallback_selectors": ctx["fallback_selectors"],
        }

    def _compute_improvement_delta(self, trace: dict, shadow_result: dict) -> dict:
        """Compute improvement metrics from shadow replay result."""
        success_change = 1 if shadow_result.get("success") else 0

        recovery_attempts = trace.get("recovery_attempts", [])
        retry_change = len(recovery_attempts) - 0  # replay is single-shot

        failure_code = trace.get("failure", {}).get("code", "unknown")
        if shadow_result.get("success"):
            blocker_change = f"resolved_{failure_code}"
        else:
            blocker_change = f"unchanged_{failure_code}"

        return {
            "success_change": success_change,
            "retry_change": retry_change,
            "blocker_change": blocker_change,
        }

    def _make_promotion_decision(self, delta: dict) -> dict:
        """Decide whether to promote based on improvement delta."""
        success_change = delta.get("success_change", 0)
        retry_change = delta.get("retry_change", 0)
        blocker_change = delta.get("blocker_change", "")

        eligible = (
            success_change > 0
            or retry_change > 0
            or blocker_change.startswith("resolved_")
        )
        # Non-negative numeric metrics check
        if success_change < 0 or retry_change < 0:
            eligible = False

        if eligible:
            rationale = "Positive improvement on at least one metric"
        else:
            rationale = "No improvement on any metric"

        return {"eligible": eligible, "rationale": rationale}

    def _apply_promotion(
        self, candidate_id: str, candidate_record: dict, decision: dict,
    ) -> dict:
        """Apply promotion if eligible and flag is on."""
        from app.config import settings as _settings

        if not decision["eligible"]:
            return {
                "promote": False,
                "status": "validated",
                "rationale": decision["rationale"],
            }

        if not _settings.enable_candidate_skill_promotion:
            return {
                "promote": False,
                "status": "validated",
                "rationale": "Promotion flag is off; validated but not promoted",
            }

        skill_name = candidate_record.get("skill_name", candidate_id)

        # Collision guard
        live_dir = GENERATED_SKILLS_DIR / skill_name
        if live_dir.exists():
            return {
                "promote": False,
                "status": "validated",
                "rationale": f"Live skill '{skill_name}' already exists; refusing to overwrite",
            }

        # Copy files to live directory
        candidate_dir = CANDIDATES_DIR / candidate_id
        live_dir.mkdir(parents=True, exist_ok=True)

        for filename in ("skill.py", "skill_meta.json", "test_skill.py"):
            src = candidate_dir / filename
            if src.exists():
                shutil.copy2(str(src), str(live_dir / filename))

        # Update registry
        meta_path = live_dir / "skill_meta.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())
        else:
            meta = {"name": skill_name, "description": "Promoted candidate skill"}

        meta["test_status"] = "passed"
        meta["created_at"] = datetime.now(timezone.utc).isoformat()
        meta["usage_count"] = 0
        meta["last_used"] = None
        meta["promoted_from_candidate"] = candidate_id

        if REGISTRY_FILE.exists():
            registry = json.loads(REGISTRY_FILE.read_text())
        else:
            registry = {"skills": {}, "version": 1}

        registry["skills"][skill_name] = meta
        REGISTRY_FILE.write_text(json.dumps(registry, indent=2, default=str))

        return {
            "promote": True,
            "status": "promoted",
            "rationale": decision["rationale"],
        }

    def _update_candidate_status(self, candidate_id: str, status: str) -> None:
        """Update status in both candidate_record.json and index.json."""
        # Update candidate_record.json
        candidate_dir = CANDIDATES_DIR / candidate_id
        record_path = candidate_dir / "candidate_record.json"
        if record_path.exists():
            record = json.loads(record_path.read_text())
            record["status"] = status
            record["updated_at"] = datetime.now(timezone.utc).isoformat()
            record_path.write_text(json.dumps(record, indent=2))

        # Update index.json
        with _candidate_index_lock():
            if CANDIDATE_INDEX_FILE.exists():
                try:
                    index = json.loads(CANDIDATE_INDEX_FILE.read_text())
                except (json.JSONDecodeError, IOError):
                    return
            else:
                return

            if candidate_id in index.get("candidates", {}):
                index["candidates"][candidate_id]["status"] = status
                index["candidates"][candidate_id]["updated_at"] = (
                    datetime.now(timezone.utc).isoformat()
                )
                CANDIDATE_INDEX_FILE.write_text(json.dumps(index, indent=2))

    def _write_decision_record(
        self,
        candidate_id: str,
        trace_id: str,
        shadow_result: str,
        improvement_delta: dict,
        promote: bool,
        rationale: str,
    ) -> None:
        """Write decision_record.json to candidate directory."""
        candidate_dir = CANDIDATES_DIR / candidate_id
        candidate_dir.mkdir(parents=True, exist_ok=True)

        record = {
            "candidate_id": candidate_id,
            "trace_id": trace_id,
            "shadow_result": shadow_result,
            "improvement_delta": improvement_delta,
            "promote": promote,
            "rationale": rationale,
            "decided_at": datetime.now(timezone.utc).isoformat(),
        }
        (candidate_dir / "decision_record.json").write_text(
            json.dumps(record, indent=2),
        )

    async def _check_regression_fixtures(
        self, candidate_id: str, candidate_domain: str,
    ) -> dict:
        """Run candidate against canonical regression fixtures for its domain."""
        candidate_dir = CANDIDATES_DIR / candidate_id
        skill_path = candidate_dir / "skill.py"

        if not skill_path.exists():
            return {"passed": False, "rationale": "skill.py not found for regression check"}

        # Filter fixtures by domain
        domain_fixtures = [
            f for f in REGRESSION_FIXTURES if f["domain"] == candidate_domain
        ]
        if not domain_fixtures:
            # No fixtures for this domain — pass by default
            return {"passed": True}

        try:
            spec = importlib.util.spec_from_file_location(
                f"regression_{candidate_id}", str(skill_path),
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            execute_fn = getattr(module, "execute", None)
            if execute_fn is None:
                return {"passed": False, "rationale": "No execute() function for regression check"}
        except Exception as e:
            return {"passed": False, "rationale": f"Failed to import candidate: {str(e)}"}

        for fixture in domain_fixtures:
            try:
                result = await asyncio.wait_for(
                    execute_fn(**fixture["kwargs"]), timeout=10,
                )
            except Exception:
                # If the candidate crashes on a fixture, that's a regression
                if fixture["expected_success"]:
                    return {
                        "passed": False,
                        "rationale": f"Regression fixture '{fixture['name']}' crashed",
                    }
                continue

            actual_success = isinstance(result, dict) and result.get("success") is True
            if fixture["expected_success"] and not actual_success:
                return {
                    "passed": False,
                    "rationale": (
                        f"Regression fixture '{fixture['name']}' expected success "
                        f"but got failure"
                    ),
                }

        return {"passed": True}

    def _emit_event(
        self, event_name: str, candidate_id: str, trace_id: str, **extra,
    ) -> None:
        """Emit a structured log event."""
        event = {
            "event": event_name,
            "candidate_id": candidate_id,
            "trace_id": trace_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **extra,
        }
        logger.info("[SKILL_CANDIDATE] %s", json.dumps(event))
