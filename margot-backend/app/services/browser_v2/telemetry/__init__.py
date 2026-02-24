"""Telemetry module for Browser Agent v2."""

from .tracer import (
    BrowserTraceLogger,
    TraceConfig,
    TraceEntry,
    TraceSummary,
    default_trace_config,
    redact_text,
    redact_value,
)

__all__ = [
    "BrowserTraceLogger",
    "TraceConfig",
    "TraceEntry",
    "TraceSummary",
    "default_trace_config",
    "redact_text",
    "redact_value",
]
