"""LOBSTER2-009: Recovery Orchestrator Loop.

Deterministic pipeline:
  classify -> trace load -> candidate build -> validate -> shadow replay -> final decision

Run-state is persisted to:
  test-artifacts/lobster2/recovery/<run_id>.json
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from app.config import settings
from app.services.candidate_validation import CandidateValidationService
from app.services.skill_generator import SkillGenerator

logger = logging.getLogger(__name__)

NON_RETRIABLE_CODES = {
    "captcha_blocked",
    "auth_required",
    "permission_blocked",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class RecoveryOrchestrator:
    """Coordinates bounded recovery attempts for failed browser runs."""

    def __init__(
        self,
        *,
        skill_generator: Optional[SkillGenerator] = None,
        candidate_validation: Optional[CandidateValidationService] = None,
        artifacts_dir: Optional[str] = None,
        max_attempts: Optional[int] = None,
    ):
        self.skill_generator = skill_generator or SkillGenerator()
        self.candidate_validation = candidate_validation or CandidateValidationService()
        self.artifacts_dir = Path(artifacts_dir or settings.lobster2_artifacts_dir)
        self.max_attempts = max_attempts or settings.max_recovery_attempts

    async def run(
        self,
        *,
        run_id: str,
        goal: str,
        trace_id: str,
        failure_envelope: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Execute recovery pipeline with strict retry budget and persisted state."""
        trace = self._load_trace(trace_id)
        if trace is None:
            return {
                "status": "failed",
                "failure_code": "unknown",
                "retries_used": 0,
                "stopped_reason": "validation_failed",
                "user_message": f"Recovery could not start because trace '{trace_id}' was not found.",
            }

        envelope = failure_envelope or trace.get("failure") or {}
        failure_code = str(envelope.get("code") or "unknown")

        existing_state = self._load_run_state(run_id)
        if existing_state and existing_state.get("status") in {
            "recovered",
            "failed",
            "stopped",
        }:
            final_payload = existing_state.get("final_payload")
            if isinstance(final_payload, dict):
                return final_payload

        checkpoint = (
            trace.get("checkpoint") if isinstance(trace.get("checkpoint"), dict) else {}
        )
        self._emit_event(
            "browser.recovery.started",
            run_id=run_id,
            trace_id=trace_id,
            failure_code=failure_code,
            max_attempts=self.max_attempts,
        )

        if failure_code in NON_RETRIABLE_CODES:
            payload = {
                "status": "stopped",
                "failure_code": failure_code,
                "retries_used": 0,
                "stopped_reason": "non_retriable",
                "user_message": (
                    "Recovery stopped because this failure requires manual action "
                    "before retrying."
                ),
            }
            self._write_run_state(
                run_id=run_id,
                goal=goal,
                status="stopped",
                attempt=0,
                last_checkpoint_id=str(checkpoint.get("checkpoint_id") or ""),
                last_verified_state=checkpoint.get("last_verified_state") or {},
                next_action_hint=str(checkpoint.get("next_action_hint") or ""),
                failure_envelope=envelope,
                final_payload=payload,
            )
            self._emit_event(
                "browser.recovery.completed",
                run_id=run_id,
                trace_id=trace_id,
                status=payload["status"],
                stopped_reason=payload["stopped_reason"],
                retries_used=0,
                recovery_attempts=0,
            )
            return payload

        start_attempt = 1
        if existing_state and existing_state.get("status") == "running":
            start_attempt = int(existing_state.get("attempt", 0)) + 1

        retries_used = 0
        final_payload: Dict[str, Any] = {
            "status": "stopped",
            "failure_code": failure_code,
            "retries_used": 0,
            "stopped_reason": "max_attempts",
            "user_message": "Recovery stopped after reaching retry budget.",
        }

        for attempt in range(start_attempt, self.max_attempts + 1):
            retries_used = attempt
            self._write_run_state(
                run_id=run_id,
                goal=goal,
                status="running",
                attempt=attempt,
                last_checkpoint_id=str(checkpoint.get("checkpoint_id") or ""),
                last_verified_state=checkpoint.get("last_verified_state") or {},
                next_action_hint=str(checkpoint.get("next_action_hint") or ""),
                failure_envelope=envelope,
            )

            candidate_id: Optional[str] = None
            replay_outcome = "fail"
            validation_result: Dict[str, Any] = {}
            shadow_result: Dict[str, Any] = {}

            # Step 1: candidate build
            candidate = await self.skill_generator.create_candidate_from_trace(trace_id)
            if candidate.get("success"):
                candidate_id = candidate.get("candidate_id")
            else:
                validation_result = {
                    "success": False,
                    "status": "rejected",
                    "rationale": candidate.get("error", "Candidate build failed"),
                }

            # Step 2: validate
            if candidate_id:
                validation_result = await self.candidate_validation.validate_candidate(
                    candidate_id,
                    trace_id=trace_id,
                )

            # Step 3: shadow replay
            if candidate_id:
                shadow_result = await self.candidate_validation.shadow_replay_candidate(
                    candidate_id,
                    trace_id=trace_id,
                )
                replay_outcome = "pass" if shadow_result.get("success") else "fail"

            attempt_record = {
                "run_id": run_id,
                "attempt": attempt,
                "max_attempts": self.max_attempts,
                "failure_code": failure_code,
                "candidate_id": candidate_id,
                "replay_outcome": replay_outcome,
            }
            self._append_trace_attempt(trace_id, attempt_record)
            _candidate_status = "no_candidate"
            if candidate_id:
                v_status = validation_result.get("status")
                if v_status in ("validated", "promoted"):
                    _candidate_status = v_status
                elif v_status == "rejected":
                    _candidate_status = "rejected"
                elif v_status == "quarantined":
                    _candidate_status = "quarantined"
                else:
                    _candidate_status = "unknown"
            self._emit_event(
                "browser.recovery.attempted",
                run_id=run_id,
                trace_id=trace_id,
                attempt=attempt,
                max_attempts=self.max_attempts,
                failure_code=failure_code,
                candidate_id=candidate_id,
                replay_outcome=replay_outcome,
                recovery_attempts=attempt,
                candidate_status=_candidate_status,
            )

            validation_passed = bool(
                validation_result.get("success")
                and validation_result.get("status") in {"validated", "promoted"}
            )
            if validation_passed and replay_outcome == "pass":
                final_payload = {
                    "status": "recovered",
                    "failure_code": failure_code,
                    "retries_used": attempt,
                    "stopped_reason": "",
                    "user_message": (
                        "Recovery generated and validated a candidate fix in shadow replay."
                    ),
                }
                self._write_run_state(
                    run_id=run_id,
                    goal=goal,
                    status="recovered",
                    attempt=attempt,
                    last_checkpoint_id=str(checkpoint.get("checkpoint_id") or ""),
                    last_verified_state=checkpoint.get("last_verified_state") or {},
                    next_action_hint=str(checkpoint.get("next_action_hint") or ""),
                    failure_envelope=envelope,
                    final_payload=final_payload,
                )
                self._emit_event(
                    "browser.recovery.completed",
                    run_id=run_id,
                    trace_id=trace_id,
                    status=final_payload["status"],
                    stopped_reason=final_payload["stopped_reason"],
                    retries_used=attempt,
                    recovery_attempts=attempt,
                )
                return final_payload

        final_payload = {
            "status": "stopped",
            "failure_code": failure_code,
            "retries_used": retries_used,
            "stopped_reason": "max_attempts",
            "user_message": "Recovery stopped after reaching retry budget.",
        }
        self._write_run_state(
            run_id=run_id,
            goal=goal,
            status="stopped",
            attempt=retries_used,
            last_checkpoint_id=str(checkpoint.get("checkpoint_id") or ""),
            last_verified_state=checkpoint.get("last_verified_state") or {},
            next_action_hint=str(checkpoint.get("next_action_hint") or ""),
            failure_envelope=envelope,
            final_payload=final_payload,
        )
        self._emit_event(
            "browser.recovery.completed",
            run_id=run_id,
            trace_id=trace_id,
            status=final_payload["status"],
            stopped_reason=final_payload["stopped_reason"],
            retries_used=retries_used,
            recovery_attempts=retries_used,
        )
        return final_payload

    def _recovery_path(self, run_id: str) -> Path:
        return self.artifacts_dir / "recovery" / f"{run_id}.json"

    def _trace_path(self, trace_id: str) -> Path:
        return self.artifacts_dir / "traces" / f"{trace_id}.json"

    def _load_trace(self, trace_id: str) -> Optional[Dict[str, Any]]:
        path = self._trace_path(trace_id)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            return None

    def _load_run_state(self, run_id: str) -> Optional[Dict[str, Any]]:
        path = self._recovery_path(run_id)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            return None

    def _write_run_state(
        self,
        *,
        run_id: str,
        goal: str,
        status: str,
        attempt: int,
        last_checkpoint_id: str,
        last_verified_state: Dict[str, Any],
        next_action_hint: str,
        failure_envelope: Dict[str, Any],
        final_payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        path = self._recovery_path(run_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: Dict[str, Any] = {
            "schema_version": 1,
            "run_id": run_id,
            "goal": goal,
            "status": status,
            "attempt": attempt,
            "max_attempts": self.max_attempts,
            "last_checkpoint_id": last_checkpoint_id,
            "last_verified_state": last_verified_state,
            "next_action_hint": next_action_hint,
            "failure_envelope": failure_envelope,
            "updated_at": _utc_now_iso(),
        }
        if final_payload is not None:
            payload["final_payload"] = final_payload
        path.write_text(json.dumps(payload, indent=2))

    def _append_trace_attempt(
        self, trace_id: str, attempt_record: Dict[str, Any]
    ) -> None:
        path = self._trace_path(trace_id)
        if not path.exists():
            return
        try:
            trace = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            return

        attempts = trace.get("recovery_attempts")
        if not isinstance(attempts, list):
            attempts = []
        attempts.append(attempt_record)
        trace["recovery_attempts"] = attempts
        path.write_text(json.dumps(trace, indent=2))

    def _emit_event(self, event: str, **kwargs: Any) -> None:
        payload = {
            "event": event,
            "timestamp": _utc_now_iso(),
            **kwargs,
        }
        logger.info("[BROWSER_RECOVERY] %s", json.dumps(payload))
