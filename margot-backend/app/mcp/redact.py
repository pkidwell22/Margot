"""Redact sensitive fields from tool call arguments before logging."""

import copy
from typing import Any, Dict, Set

# Fields whose values should be masked in logs
_SENSITIVE_KEYS: Set[str] = {
    "content",  # email body, file content
    "body",
    "text_content",
    "html_content",
    "attachment_data",
    "refresh_token",
    "access_token",
    "password",
    "secret",
    "api_key",
    "connection_id",
}

# Fields that may contain long data but aren't secrets — truncate instead
_TRUNCATE_KEYS: Set[str] = {
    "query",
    "message",
    "description",
}

_TRUNCATE_LEN = 120
_MASK = "***"


def redact_tool_args(args: Dict[str, Any]) -> Dict[str, Any]:
    """Return a shallow copy of args with sensitive values masked and long values truncated."""
    redacted = {}
    for key, value in args.items():
        lower_key = key.lower()
        if lower_key in _SENSITIVE_KEYS:
            redacted[key] = _MASK
        elif lower_key in _TRUNCATE_KEYS and isinstance(value, str) and len(value) > _TRUNCATE_LEN:
            redacted[key] = value[:_TRUNCATE_LEN] + "..."
        else:
            redacted[key] = value
    return redacted
