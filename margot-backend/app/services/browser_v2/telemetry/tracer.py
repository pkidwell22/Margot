"""
Telemetry and trace logging for Browser Agent v2.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_RETENTION_DAYS = 7

# ── Shared redaction (used by both BrowserTraceLogger and LOBSTER2 trace) ──

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\b\+?\d[\d\-() ]{7,}\b")
_URL_QUERY_RE = re.compile(r"(https?://[^\s\"'>]+)\?[^\s\"'>]+")

# Key-based redaction: dict keys whose values should be fully redacted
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
    """Recursively redact PII from arbitrary values.

    Applies key-based redaction for sensitive dict keys (token, auth, etc.)
    and regex-based redaction for string values.
    """
    if isinstance(value, str):
        if _key.lower() in _SENSITIVE_KEYS:
            return "<redacted>"
        return redact_text(value)
    if isinstance(value, dict):
        return {k: redact_value(v, _key=k) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(item, _key=_key) for item in value]
    # Redact numeric values for sensitive keys too (e.g., account_id=12345)
    if _key.lower() in _SENSITIVE_KEYS:
        return "<redacted>"
    return value


@dataclass
class TraceConfig:
    output_dir: Path
    redact_pii: bool = True
    retention_days: int = DEFAULT_RETENTION_DAYS
    allow_full_snapshot: bool = False


@dataclass
class TraceEntry:
    step_id: str
    action: str
    params: Dict[str, Any]
    before_state: Dict[str, Any]
    after_state: Dict[str, Any]
    verification: Dict[str, Any]
    duration_ms: int
    timestamp_ms: int


@dataclass
class TraceSummary:
    run_id: str
    total_steps: int
    completed_steps: int
    failures: List[str]
    duration_ms: int
    trace_path: str


class BrowserTraceLogger:
    """Collects and writes per-step trace logs with redaction."""

    def __init__(self, config: TraceConfig):
        self.config = config
        self.run_id = uuid.uuid4().hex[:12]
        self.entries: List[TraceEntry] = []
        self.start_time = time.time()
        self.planner_debug: Optional[Dict[str, Any]] = None

        self.config.output_dir.mkdir(parents=True, exist_ok=True)

    def add_entry(self, entry: TraceEntry) -> None:
        if self.config.redact_pii:
            entry = self._redact_entry(entry)
        self.entries.append(entry)

    def finalize(self, completed_steps: int, failures: List[str]) -> TraceSummary:
        duration_ms = int((time.time() - self.start_time) * 1000)
        trace_path = self._write_trace_file()
        self._cleanup_old_traces()
        return TraceSummary(
            run_id=self.run_id,
            total_steps=len(self.entries),
            completed_steps=completed_steps,
            failures=failures,
            duration_ms=duration_ms,
            trace_path=str(trace_path),
        )

    def _write_trace_file(self) -> Path:
        trace_data = {
            "run_id": self.run_id,
            "created_at": int(time.time() * 1000),
            "entries": [entry.__dict__ for entry in self.entries],
        }
        if self.planner_debug is not None:
            trace_data["planner_debug"] = self.planner_debug
        trace_path = self.config.output_dir / f"browser-trace-{self.run_id}.json"
        trace_path.write_text(json.dumps(trace_data, indent=2))
        return trace_path

    def _cleanup_old_traces(self) -> None:
        if self.config.retention_days <= 0:
            return

        cutoff = time.time() - self.config.retention_days * 86400
        for file in self.config.output_dir.glob("browser-trace-*.json"):
            try:
                if file.stat().st_mtime < cutoff:
                    file.unlink()
            except OSError:
                continue

    def _redact_entry(self, entry: TraceEntry) -> TraceEntry:
        return TraceEntry(
            step_id=entry.step_id,
            action=entry.action,
            params=self._redact_dict(entry.params),
            before_state=self._redact_dict(entry.before_state),
            after_state=self._redact_dict(entry.after_state),
            verification=self._redact_dict(entry.verification),
            duration_ms=entry.duration_ms,
            timestamp_ms=entry.timestamp_ms,
        )

    def set_planner_debug(self, debug: Dict[str, Any]) -> None:
        payload = self._redact_dict(debug)
        raw_output = payload.get("raw_output", "")
        if not isinstance(raw_output, str):
            raw_output = str(raw_output)
        payload["raw_output_length"] = len(raw_output)
        tail_len = 2000
        payload["raw_output_tail"] = raw_output[-tail_len:] if raw_output else ""
        payload = self._truncate_debug(payload, max_chars=20000)
        self.planner_debug = payload

    @staticmethod
    def _truncate_debug(payload: Dict[str, Any], max_chars: int = 20000) -> Dict[str, Any]:
        truncated = {}
        for key, value in payload.items():
            if isinstance(value, str) and len(value) > max_chars:
                truncated[key] = value[:max_chars]
            else:
                truncated[key] = value
        return truncated

    @staticmethod
    def _redact_text(text: str) -> str:
        return redact_text(text)

    def _redact_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return {key: redact_value(value, _key=key) for key, value in data.items()}

    def _redact_value(self, value: Any) -> Any:
        return redact_value(value)


def default_trace_config() -> TraceConfig:
    base_dir = Path(os.environ.get("MARGOT_BROWSER_TRACE_DIR", "./browser_traces"))
    return TraceConfig(output_dir=base_dir)
