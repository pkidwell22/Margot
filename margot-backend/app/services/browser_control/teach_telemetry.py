"""
TEACH-010: Structured telemetry for recording and checkpoint lifecycle.

Emits JSON-formatted log events for machine-parseable observability.

Event types:
  recording.started   – session begins
  recording.stopped   – session stops, raw events captured
  recording.saved     – flow saved to canonical JSON
  recording.cancelled – session discarded
  checkpoint.verified – checkpoint expect clauses evaluated
  checkpoint.blocked  – checkpoint retries exhausted
  flow.completed      – all steps + terminal verification passed
  flow.failed         – flow halted (blocked, timeout, error)
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, Optional

logger = logging.getLogger("teach.telemetry")


def _emit(event: str, **fields: Any) -> None:
    """Emit a structured telemetry event as a JSON log line."""
    payload = {"event": event, "ts": time.time(), **fields}
    logger.info(json.dumps(payload, default=str))


# ---------------------------------------------------------------------------
# Recording lifecycle
# ---------------------------------------------------------------------------


def recording_started(
    session_id: str,
    flow_name: str,
    skill_name: Optional[str] = None,
    start_url: Optional[str] = None,
) -> None:
    _emit(
        "recording.started",
        session_id=session_id,
        flow_name=flow_name,
        skill_name=skill_name,
        start_url=start_url,
    )


def recording_stopped(
    session_id: str,
    event_count: int,
    steps_built: int,
    duration_s: float,
) -> None:
    _emit(
        "recording.stopped",
        session_id=session_id,
        event_count=event_count,
        steps_built=steps_built,
        duration_s=round(duration_s, 2),
    )


def recording_saved(
    session_id: str,
    flow_name: str,
    version: int,
    checkpoint_count: int,
) -> None:
    _emit(
        "recording.saved",
        session_id=session_id,
        flow_name=flow_name,
        version=version,
        checkpoint_count=checkpoint_count,
    )


def recording_cancelled(
    session_id: str,
    events_discarded: int,
) -> None:
    _emit(
        "recording.cancelled",
        session_id=session_id,
        events_discarded=events_discarded,
    )


# ---------------------------------------------------------------------------
# Checkpoint lifecycle
# ---------------------------------------------------------------------------


def checkpoint_verified(
    flow_name: str,
    checkpoint_name: str,
    passed: bool,
    retry_attempt: int = 0,
    clause_results: Optional[Dict[str, bool]] = None,
) -> None:
    _emit(
        "checkpoint.verified",
        flow_name=flow_name,
        checkpoint_name=checkpoint_name,
        passed=passed,
        retry_attempt=retry_attempt,
        clause_results=clause_results,
    )


def checkpoint_blocked(
    flow_name: str,
    checkpoint_name: str,
    expected: Optional[Dict[str, Any]] = None,
    actual_summary: Optional[str] = None,
    retries_exhausted: int = 0,
) -> None:
    _emit(
        "checkpoint.blocked",
        flow_name=flow_name,
        checkpoint_name=checkpoint_name,
        expected=expected,
        actual_summary=actual_summary,
        retries_exhausted=retries_exhausted,
    )


# ---------------------------------------------------------------------------
# Flow lifecycle
# ---------------------------------------------------------------------------


def flow_completed(
    flow_name: str,
    iterations: int,
    elapsed_s: float,
    checkpoints_passed: int,
) -> None:
    _emit(
        "flow.completed",
        flow_name=flow_name,
        iterations=iterations,
        elapsed_s=round(elapsed_s, 2),
        checkpoints_passed=checkpoints_passed,
    )


def flow_failed(
    flow_name: str,
    exit_reason: str,
    blocker_checkpoint: Optional[str] = None,
    iterations: int = 0,
    elapsed_s: float = 0.0,
) -> None:
    _emit(
        "flow.failed",
        flow_name=flow_name,
        exit_reason=exit_reason,
        blocker_checkpoint=blocker_checkpoint,
        iterations=iterations,
        elapsed_s=round(elapsed_s, 2),
    )
