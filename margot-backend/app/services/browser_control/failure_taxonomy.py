"""
Browser Failure Taxonomy — LOBSTER2-004.

Canonical failure codes, classification functions, and telemetry
for both Ralph and BrowserV2 runtimes.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


# ── Enums ────────────────────────────────────────────────────────────────────

class FailureCode(str, Enum):
    captcha_blocked = "captcha_blocked"
    auth_required = "auth_required"
    permission_blocked = "permission_blocked"
    ui_not_found = "ui_not_found"
    navigation_loop = "navigation_loop"
    form_validation_blocked = "form_validation_blocked"


class FailureOrigin(str, Enum):
    site_ui = "site_ui"
    browser_tool = "browser_tool"
    skill_runtime = "skill_runtime"
    transport = "transport"
    policy = "policy"


class RetryClass(str, Enum):
    no_retry = "no_retry"
    bounded_retry = "bounded_retry"
    reconnect_then_retry = "reconnect_then_retry"


# ── Deterministic messages ───────────────────────────────────────────────────

_MESSAGES: Dict[FailureCode, str] = {
    FailureCode.captcha_blocked: (
        "Captcha or bot detection blocked progress. "
        "Next action: manual intervention required."
    ),
    FailureCode.auth_required: (
        "Login or authentication required. "
        "Next action: re-authenticate and retry."
    ),
    FailureCode.permission_blocked: (
        "Access denied by site permissions. "
        "Next action: verify account permissions."
    ),
    FailureCode.navigation_loop: (
        "Execution stuck in navigation loop or reached iteration limit. "
        "Next action: adjust selectors or increase iteration budget."
    ),
    FailureCode.form_validation_blocked: (
        "Form validation prevented submission. "
        "Next action: review required fields and retry with corrected input."
    ),
    FailureCode.ui_not_found: (
        "Could not locate required UI element. "
        "Next action: verify page structure and retry."
    ),
}

_TRANSPORT_MESSAGE = (
    "Browser connection lost or timed out. "
    "Next action: reconnect browser session and retry."
)


# ── Envelope ─────────────────────────────────────────────────────────────────

@dataclass
class FailureEnvelope:
    code: FailureCode
    retriable: bool
    retry_class: RetryClass
    failure_origin: FailureOrigin
    message: str
    checkpoint: str
    raw_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code.value,
            "retriable": self.retriable,
            "retry_class": self.retry_class.value,
            "failure_origin": self.failure_origin.value,
            "message": self.message,
            "checkpoint": self.checkpoint,
            "raw_reason": self.raw_reason,
        }


# ── Form-validation detection ───────────────────────────────────────────────

_FORM_VALIDATION_PATTERNS = re.compile(
    r"this field is required|please enter a valid|required field|"
    r"validation error|must be filled|cannot be empty|"
    r"please fill out this field|invalid input|field is invalid",
    re.IGNORECASE,
)


def detect_form_validation_in_snapshot(snapshot: str) -> bool:
    """Return True when *snapshot* contains common form-validation markers."""
    if not snapshot:
        return False
    return bool(_FORM_VALIDATION_PATTERNS.search(snapshot))


# ── Ralph classification ────────────────────────────────────────────────────

_CAPTCHA_KEYWORDS = re.compile(
    r"captcha|recaptcha|bot detection|verify you are human|human verification",
    re.IGNORECASE,
)
_AUTH_KEYWORDS = re.compile(
    r"login|log in|sign.?in|authentication required|session expired",
    re.IGNORECASE,
)
_TRANSPORT_KEYWORDS = re.compile(
    r"connection|transport|timeout|timed out|mcp.*error|disconnected",
    re.IGNORECASE,
)


def classify_ralph_failure(
    exit_reason: Optional[str] = None,
    final_message: Optional[str] = None,
    details: Optional[List[Dict[str, Any]]] = None,
    failure_reason: Optional[str] = None,
) -> FailureEnvelope:
    """Classify a Ralph-loop failure into a canonical ``FailureEnvelope``."""
    combined = " ".join(
        filter(None, [exit_reason, final_message, failure_reason])
    )

    checkpoint = _derive_ralph_checkpoint(details)

    # Captcha
    if _CAPTCHA_KEYWORDS.search(combined):
        return FailureEnvelope(
            code=FailureCode.captcha_blocked,
            retriable=False,
            retry_class=RetryClass.no_retry,
            failure_origin=FailureOrigin.site_ui,
            message=_MESSAGES[FailureCode.captcha_blocked],
            checkpoint=checkpoint,
            raw_reason=failure_reason,
        )

    # Auth — non-retriable immediate stop per LOBSTER2-009 contract
    if _AUTH_KEYWORDS.search(combined):
        return FailureEnvelope(
            code=FailureCode.auth_required,
            retriable=False,
            retry_class=RetryClass.no_retry,
            failure_origin=FailureOrigin.site_ui,
            message=_MESSAGES[FailureCode.auth_required],
            checkpoint=checkpoint,
            raw_reason=failure_reason,
        )

    # Form validation
    if _FORM_VALIDATION_PATTERNS.search(combined):
        return FailureEnvelope(
            code=FailureCode.form_validation_blocked,
            retriable=True,
            retry_class=RetryClass.bounded_retry,
            failure_origin=FailureOrigin.site_ui,
            message=_MESSAGES[FailureCode.form_validation_blocked],
            checkpoint=checkpoint,
            raw_reason=failure_reason,
        )

    # Transport / connection errors with error exit
    if _TRANSPORT_KEYWORDS.search(combined) and (
        exit_reason in ("error", "cannot_complete", None)
        or "error" in (exit_reason or "").lower()
    ):
        return FailureEnvelope(
            code=FailureCode.navigation_loop,
            retriable=True,
            retry_class=RetryClass.reconnect_then_retry,
            failure_origin=FailureOrigin.transport,
            message=_TRANSPORT_MESSAGE,
            checkpoint=checkpoint,
            raw_reason=failure_reason,
        )

    # Max iterations
    if exit_reason == "max_iterations" or "max_iterations" in (failure_reason or ""):
        return FailureEnvelope(
            code=FailureCode.navigation_loop,
            retriable=True,
            retry_class=RetryClass.bounded_retry,
            failure_origin=FailureOrigin.browser_tool,
            message=_MESSAGES[FailureCode.navigation_loop],
            checkpoint=checkpoint,
            raw_reason=failure_reason,
        )

    # Default → ui_not_found
    return FailureEnvelope(
        code=FailureCode.ui_not_found,
        retriable=True,
        retry_class=RetryClass.bounded_retry,
        failure_origin=FailureOrigin.browser_tool,
        message=_MESSAGES[FailureCode.ui_not_found],
        checkpoint=checkpoint,
        raw_reason=failure_reason,
    )


# ── V2 classification ───────────────────────────────────────────────────────

# Maps FailureReason.value → (code, retriable, retry_class, origin)
_V2_MAP: Dict[str, tuple] = {
    "captcha": (
        FailureCode.captcha_blocked,
        False,
        RetryClass.no_retry,
        FailureOrigin.site_ui,
    ),
    "login_required": (
        FailureCode.auth_required,
        False,
        RetryClass.no_retry,
        FailureOrigin.site_ui,
    ),
    "permission_denied": (
        FailureCode.permission_blocked,
        False,
        RetryClass.no_retry,
        FailureOrigin.policy,
    ),
    "rate_limited": (
        FailureCode.navigation_loop,
        True,
        RetryClass.bounded_retry,
        FailureOrigin.site_ui,
    ),
    "element_not_found": (
        FailureCode.ui_not_found,
        True,
        RetryClass.bounded_retry,
        FailureOrigin.browser_tool,
    ),
    "blocked_modal": (
        FailureCode.ui_not_found,
        True,
        RetryClass.bounded_retry,
        FailureOrigin.site_ui,
    ),
    "no_state_change": (
        FailureCode.navigation_loop,
        True,
        RetryClass.bounded_retry,
        FailureOrigin.browser_tool,
    ),
    "verification_failed": (
        FailureCode.ui_not_found,
        True,
        RetryClass.bounded_retry,
        FailureOrigin.skill_runtime,
    ),
    "unknown": (
        FailureCode.ui_not_found,
        True,
        RetryClass.bounded_retry,
        FailureOrigin.browser_tool,
    ),
}


def classify_v2_failure(
    failure_reason_value: Optional[str] = None,
    details: Optional[List[Dict[str, Any]]] = None,
    message: Optional[str] = None,
) -> FailureEnvelope:
    """Classify a BrowserV2 failure into a canonical ``FailureEnvelope``."""
    key = (failure_reason_value or "unknown").lower()
    code, retriable, retry_class, origin = _V2_MAP.get(
        key,
        (
            FailureCode.ui_not_found,
            True,
            RetryClass.bounded_retry,
            FailureOrigin.browser_tool,
        ),
    )
    checkpoint = _derive_v2_checkpoint(details)

    # When the static map yields a generic code, scan message/details for
    # form-validation markers so we don't misclassify as ui_not_found.
    if code in (FailureCode.ui_not_found, FailureCode.navigation_loop):
        combined_text = message or ""
        for detail in (details or []):
            fr = detail.get("failure_reason") or ""
            combined_text = f"{combined_text} {fr}"
        if _FORM_VALIDATION_PATTERNS.search(combined_text):
            code = FailureCode.form_validation_blocked
            retriable = True
            retry_class = RetryClass.bounded_retry
            origin = FailureOrigin.site_ui

    return FailureEnvelope(
        code=code,
        retriable=retriable,
        retry_class=retry_class,
        failure_origin=origin,
        message=_MESSAGES[code],
        checkpoint=checkpoint,
        raw_reason=failure_reason_value,
    )


# ── Checkpoint helpers ───────────────────────────────────────────────────────

def _derive_ralph_checkpoint(details: Optional[List[Dict[str, Any]]]) -> str:
    """Derive checkpoint from Ralph orchestrator details."""
    if not details:
        return "runtime:finalize"
    for detail in reversed(details):
        if not detail.get("success", True):
            name = detail.get("loop") or detail.get("name") or "unknown"
            return f"loop:{name}"
    # All succeeded — use last one
    last = details[-1]
    name = last.get("loop") or last.get("name") or "unknown"
    return f"loop:{name}"


def _derive_v2_checkpoint(details: Optional[List[Dict[str, Any]]]) -> str:
    """Derive checkpoint from V2 step outcomes."""
    if not details:
        return "runtime:finalize"
    for detail in reversed(details):
        if not detail.get("success", True):
            step_id = detail.get("step_id") or "unknown"
            return f"step:{step_id}"
    # All succeeded — use last one
    last = details[-1]
    step_id = last.get("step_id") or "unknown"
    return f"step:{step_id}"


# ── Telemetry ────────────────────────────────────────────────────────────────

def emit_failure_telemetry(
    envelope: FailureEnvelope,
    runtime: str,
    domain: Optional[str],
    elapsed_seconds: float = 0.0,
) -> None:
    """Emit a ``browser.failure.classified`` structured log event."""
    event = {
        "event": "browser.failure.classified",
        "runtime": runtime,
        "domain": domain or "unknown",
        "code": envelope.code.value,
        "failure_code": envelope.code.value,
        "retriable": envelope.retriable,
        "failure_origin": envelope.failure_origin.value,
        "retry_class": envelope.retry_class.value,
        "checkpoint": envelope.checkpoint,
        "raw_reason": envelope.raw_reason,
        "elapsed_seconds": round(elapsed_seconds, 2),
    }
    logger.info("[BROWSER_FAILURE] %s", json.dumps(event))


def emit_failure_telemetry_from_dict(
    envelope_dict: Dict[str, Any],
    runtime: str,
    domain: Optional[str],
    elapsed_seconds: float = 0.0,
) -> None:
    """Emit failure telemetry from a dict envelope (avoids enum reconstruction)."""
    envelope = FailureEnvelope(
        code=FailureCode(envelope_dict["code"]),
        retriable=envelope_dict["retriable"],
        retry_class=RetryClass(envelope_dict["retry_class"]),
        failure_origin=FailureOrigin(envelope_dict["failure_origin"]),
        message=envelope_dict["message"],
        checkpoint=envelope_dict["checkpoint"],
        raw_reason=envelope_dict.get("raw_reason"),
    )
    emit_failure_telemetry(envelope, runtime, domain, elapsed_seconds)
