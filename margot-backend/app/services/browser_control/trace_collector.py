"""
LOBSTER2-005: Browser Trace Capture for Ralph runtime.

Collects per-iteration step/verification data, builds contract-compliant
trace documents, and persists to disk with PII redaction.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings

logger = logging.getLogger(__name__)


# ── PII redaction (inlined from browser_v2/telemetry/tracer.py) ───────────

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\b\+?\d[\d\-() ]{7,}\b")
_URL_QUERY_RE = re.compile(r"(https?://[^\s\"'>]+)\?[^\s\"'>]+")

_SENSITIVE_KEYS = frozenset({
    "token", "auth", "auth_token", "access_token", "refresh_token",
    "session", "session_id", "account_id", "user_id", "api_key",
    "password", "secret", "credential", "cookie",
})


def redact_text(text: str) -> str:
    """Redact PII patterns (email, phone, URL query strings) from text."""
    text = _EMAIL_RE.sub("<redacted-email>", text)
    text = _PHONE_RE.sub("<redacted-phone>", text)
    text = _URL_QUERY_RE.sub(r"\1?<redacted>", text)
    return text


def redact_value(value: Any, _key: str = "") -> Any:
    """Recursively redact PII from arbitrary values."""
    if isinstance(value, str):
        if _key.lower() in _SENSITIVE_KEYS:
            return "<redacted>"
        return redact_text(value)
    if isinstance(value, dict):
        return {k: redact_value(v, _key=k) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(item, _key=_key) for item in value]
    if _key.lower() in _SENSITIVE_KEYS:
        return "<redacted>"
    return value


# ── Dataclasses ──────────────────────────────────────────────────────────────

@dataclass
class TraceStep:
    """A single action step in a trace."""

    iteration: int
    loop_name: str
    cycle: int
    action: str
    params: Any
    recorded_flow_active: str
    result_success: bool
    result_detail: str
    url: str
    timestamp: str
    elapsed_ms: int


@dataclass
class TraceVerification:
    """A single verification check in a trace."""

    iteration: int
    loop_name: str
    check_type: str
    passed: bool
    detail: str
    timestamp: str


# ── Resume checkpoint hints ──────────────────────────────────────────────────

_NEXT_ACTION_HINTS: Dict[str, str] = {
    "captcha_blocked": "Wait for manual CAPTCHA resolution, then resume from checkpoint",
    "auth_required": "Re-authenticate session, then resume from checkpoint",
    "permission_blocked": "Verify account permissions, then resume from checkpoint",
    "navigation_loop": "Adjust selectors or increase iteration budget, resume from checkpoint",
    "form_validation_blocked": "Review and correct form field values, resume from checkpoint",
    "ui_not_found": "Verify page structure has not changed, resume from checkpoint",
}

_DEFAULT_HINT = "Resume from checkpoint after addressing failure"


# ── Trace Collector ──────────────────────────────────────────────────────────

class Lobster2TraceCollector:
    """Collects trace data for a single Ralph run and persists on failure."""

    def __init__(
        self,
        run_id: str,
        task_text: str,
        runtime: str = "ralph",
        artifacts_dir: Optional[str] = None,
    ):
        self.run_id = run_id
        self.task_text = task_text
        self.task_hash = hashlib.sha256(task_text.encode()).hexdigest()
        self.runtime = runtime
        self.artifacts_dir = Path(artifacts_dir or settings.lobster2_artifacts_dir) / "traces"

        self.steps: List[TraceStep] = []
        self.verifications: List[TraceVerification] = []
        self.failure: Optional[Dict[str, Any]] = None
        self.checkpoint: Optional[Dict[str, Any]] = None
        self.current_cycle: int = 0

    def set_cycle(self, cycle: int) -> None:
        """Set the current cycle number (called by orchestrator before each cycle)."""
        self.current_cycle = cycle

    def record_step(self, step: TraceStep) -> None:
        """Append a step record."""
        self.steps.append(step)

    def record_verification(self, v: TraceVerification) -> None:
        """Append a verification record."""
        self.verifications.append(v)

    def set_failure(self, envelope_dict: dict) -> None:
        """Store the failure envelope."""
        self.failure = envelope_dict

    def set_checkpoint(
        self,
        checkpoint_id: str,
        last_verified_state: dict,
        next_action_hint: str,
    ) -> None:
        """Store the resume checkpoint payload."""
        self.checkpoint = {
            "checkpoint_id": checkpoint_id,
            "last_verified_state": last_verified_state,
            "next_action_hint": next_action_hint,
        }

    def build_trace(self) -> dict:
        """Build the full trace document with PII redaction applied.

        Redaction is applied to user-data fields (task_text, steps,
        verification, failure, checkpoint) but NOT to system-generated
        fields (schema_version, run_id, runtime, task_hash, created_at,
        recovery_attempts) to avoid false-positive scrubbing of
        timestamps and identifiers.
        """
        checkpoint = self.checkpoint or {
            "checkpoint_id": "runtime:finalize",
            "last_verified_state": {
                "url": "",
                "success_criteria_met": False,
                "completed_flows": [],
                "iteration": 0,
            },
            "next_action_hint": _DEFAULT_HINT,
        }

        return {
            "schema_version": 1,
            "run_id": self.run_id,
            "runtime": self.runtime,
            "task_hash": self.task_hash,
            "task_text": redact_text(self.task_text),
            "steps": redact_value([asdict(s) for s in self.steps]),
            "verification": redact_value([asdict(v) for v in self.verifications]),
            "failure": redact_value(self.failure or {}),
            "recovery_attempts": [],
            "checkpoint": redact_value(checkpoint),
            "created_at": datetime.utcnow().isoformat() + "Z",
        }

    def write_trace(self) -> Optional[Path]:
        """Build trace, write to disk, and run retention cleanup.

        Returns the path to the written file, or None on error.
        """
        try:
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            trace = self.build_trace()
            trace_path = self.artifacts_dir / f"{self.run_id}.json"
            trace_path.write_text(json.dumps(trace, indent=2))
            self._cleanup_old_traces()
            return trace_path
        except Exception as exc:
            logger.error("[LOBSTER2] Failed to write trace artifact: %s", exc)
            return None

    def _cleanup_old_traces(self) -> None:
        """Remove trace files older than retention window."""
        retention_days = settings.browser_trace_retention_days
        if retention_days <= 0:
            return

        cutoff = time.time() - retention_days * 86400
        for file in self.artifacts_dir.glob("*.json"):
            try:
                if file.stat().st_mtime < cutoff:
                    file.unlink()
            except OSError:
                continue


# ── Standalone helpers ───────────────────────────────────────────────────────

def derive_resume_checkpoint(
    details: Optional[List[Dict[str, Any]]],
    failure_envelope: Optional[Dict[str, Any]],
    last_url: str = "",
    completed_flows: Optional[List[str]] = None,
    last_iteration: int = 0,
) -> Dict[str, Any]:
    """Derive a resume checkpoint from run details and failure info.

    Returns a dict with checkpoint_id, last_verified_state, next_action_hint.
    All three fields are always present and non-null.
    """
    from .failure_taxonomy import _derive_ralph_checkpoint

    checkpoint_id = _derive_ralph_checkpoint(details)

    last_verified_state = {
        "url": last_url,
        "success_criteria_met": False,
        "completed_flows": completed_flows or [],
        "iteration": last_iteration,
    }

    failure_code = ""
    if failure_envelope:
        failure_code = failure_envelope.get("code", "")

    next_action_hint = _NEXT_ACTION_HINTS.get(failure_code, _DEFAULT_HINT)

    return {
        "checkpoint_id": checkpoint_id,
        "last_verified_state": last_verified_state,
        "next_action_hint": next_action_hint,
    }


def emit_trace_telemetry(
    run_id: str,
    runtime: str,
    failure_code: str,
    trace_path: str,
    step_count: int,
    domain: Optional[str],
) -> None:
    """Emit a ``browser.trace.persisted`` structured log event."""
    event = {
        "event": "browser.trace.persisted",
        "run_id": run_id,
        "runtime": runtime,
        "failure_code": failure_code,
        "trace_path": trace_path,
        "step_count": step_count,
        "domain": domain or "unknown",
    }
    logger.info("[BROWSER_TRACE] %s", json.dumps(event))
