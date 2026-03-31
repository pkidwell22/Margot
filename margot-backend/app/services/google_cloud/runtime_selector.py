"""Runtime selector for Google tools (DCR-002).

Singleton getter and per-call dispatch. Default: DirectGoogleRuntime.
Subprocess fallback is a safety net, not the preferred path.
Canary routing is dormant (disabled by default).
"""

import hashlib
import json
import logging
from typing import Optional

from app.config import settings
from app.services.google_cloud.compat_runtime import (
    ShadowGoogleRuntime,
    SubprocessGoogleRuntime,
)
from app.services.google_cloud.runtime import (
    MUTATING_TOOLS,
    DirectGoogleRuntime,
    GoogleRuntimeMode,
    GoogleToolRuntime,
    _strip_gcloud_prefix,
)

logger = logging.getLogger(__name__)

_runtime_instance: Optional[GoogleToolRuntime] = None
_subprocess_instance: Optional[SubprocessGoogleRuntime] = None


def _parse_csv_set(csv_string: str) -> set[str]:
    """Parse a comma-separated string into a set of stripped names."""
    if not csv_string:
        return set()
    return {s.strip() for s in csv_string.split(",") if s.strip()}


def get_google_runtime() -> GoogleToolRuntime:
    """Get the configured Google tool runtime singleton."""
    global _runtime_instance, _subprocess_instance

    if _runtime_instance is not None:
        return _runtime_instance

    mode = GoogleRuntimeMode(settings.google_tool_runtime_mode)

    if mode == GoogleRuntimeMode.SUBPROCESS:
        subprocess_rt = SubprocessGoogleRuntime()
        _subprocess_instance = subprocess_rt
        _runtime_instance = subprocess_rt
    elif mode == GoogleRuntimeMode.DIRECT:
        # No subprocess created — fallback lazily creates one if needed
        direct_rt = _build_direct_runtime()
        _runtime_instance = direct_rt
    elif mode == GoogleRuntimeMode.SHADOW:
        subprocess_rt = SubprocessGoogleRuntime()
        _subprocess_instance = subprocess_rt
        direct_rt = _build_direct_runtime()
        _runtime_instance = ShadowGoogleRuntime(subprocess_rt, direct_rt)

    logger.info("[RUNTIME] Google tool runtime initialized: mode=%s", mode.value)
    return _runtime_instance


def _should_use_subprocess_for_tool(bare_name: str) -> bool:
    """Check if a tool should be forced to subprocess via config flags.

    Returns True if the tool is in subprocess_forced list, or if
    direct_allowlist is non-empty and the tool is NOT in it.
    """
    forced = _parse_csv_set(settings.google_tool_subprocess_forced)
    if bare_name in forced:
        return True

    allowlist = _parse_csv_set(settings.google_tool_direct_allowlist)
    if allowlist and bare_name not in allowlist:
        return True

    return False


def _canary_selects_direct(tool_name: str, user_id: str) -> bool:
    """Deterministic canary: hash(tool_name + user_id) mod 100 < percentage.

    Returns True if this request should use direct mode under canary.
    """
    if not settings.google_tool_canary_enabled:
        return False
    pct = settings.google_tool_canary_percentage
    if pct <= 0:
        return False
    if pct >= 100:
        return True
    digest = hashlib.md5(f"{tool_name}:{user_id}".encode()).hexdigest()
    return (int(digest[:8], 16) % 100) < pct


def _is_auth_error(result: dict) -> bool:
    """Check if a failed result is an auth error (should NOT fallback)."""
    try:
        content = result.get("content", "")
        if isinstance(content, str):
            parsed = json.loads(content)
            error_type = parsed.get("error_type", "")
            if error_type in ("no_connection", "not_found", "refresh_failed"):
                return True
    except (json.JSONDecodeError, AttributeError):
        pass
    return False


async def execute_with_fallback(
    runtime: GoogleToolRuntime,
    tool_name: str,
    arguments: dict,
    user_id: str,
    connection_id: Optional[str] = None,
) -> dict:
    """Execute tool with optional per-tool fallback to subprocess.

    Fallback triggers on:
    1. Raised exceptions (direct handler didn't catch)
    2. {"success": false} results (API failures caught by handler)

    Fallback is blocked for:
    - Mutating tools (prevent double-writes)
    - Auth errors (need reauth UI flow, not subprocess retry)
    - Subprocess runtime (already on subprocess)
    - Fallback disabled via config
    """
    bare_name = _strip_gcloud_prefix(tool_name)

    # Per-tool routing: subprocess_forced / direct_allowlist
    if not isinstance(runtime, SubprocessGoogleRuntime) and _should_use_subprocess_for_tool(bare_name):
        logger.info(
            "[RUNTIME] Forcing %s to subprocess (config override)", tool_name,
            extra={"tool": tool_name, "override": "subprocess_forced"},
        )
        global _subprocess_instance
        if _subprocess_instance is None:
            _subprocess_instance = SubprocessGoogleRuntime()
        return await _subprocess_instance.call_tool(
            tool_name, arguments, user_id, connection_id
        )

    # Canary: percentage-based direct routing when in subprocess mode
    if isinstance(runtime, SubprocessGoogleRuntime) and _canary_selects_direct(tool_name, user_id):
        logger.info(
            "[CANARY] Routing %s to direct mode (canary_pct=%d)",
            tool_name,
            settings.google_tool_canary_percentage,
            extra={"tool": tool_name, "canary": True},
        )
        direct_rt = _build_direct_runtime()
        runtime = direct_rt

    try:
        result = await runtime.call_tool(tool_name, arguments, user_id, connection_id)
    except Exception as e:
        result = None
        error = e

    # Happy path — call succeeded and returned a success result
    if result is not None and result.get("success", True):
        return result

    # Determine if fallback is possible
    can_fallback = (
        settings.google_tool_fallback_enabled
        and not isinstance(runtime, SubprocessGoogleRuntime)
    )

    if not can_fallback:
        if result is not None:
            return result
        raise error  # noqa: F821 — set in except block above

    # Block fallback for mutating tools
    if bare_name in MUTATING_TOOLS:
        reason = "mutating_tool"
        logger.error(
            "[FALLBACK_BLOCKED] %s is mutating, will not retry via subprocess",
            tool_name,
            extra={"tool": tool_name, "fallback_blocked": True, "reason": reason},
        )
        if result is not None:
            return result
        raise error

    # Block fallback for auth errors (need reauth UI, not subprocess retry)
    if result is not None and _is_auth_error(result):
        logger.info(
            "[FALLBACK_SKIP] %s auth error, returning to trigger reauth UI",
            tool_name,
            extra={"tool": tool_name, "fallback_skip": True, "reason": "auth_error"},
        )
        return result

    # Fallback to subprocess
    failure_desc = str(error) if result is None else "success=false"
    logger.warning(
        "[FALLBACK] %s failed in direct mode (%s), retrying with subprocess",
        tool_name,
        failure_desc,
        extra={
            "tool": tool_name,
            "fallback_reason": failure_desc,
            "from_mode": "direct",
            "to_mode": "subprocess",
        },
    )

    if _subprocess_instance is None:
        _subprocess_instance = SubprocessGoogleRuntime()

    return await _subprocess_instance.call_tool(
        tool_name, arguments, user_id, connection_id
    )


def _build_direct_runtime() -> DirectGoogleRuntime:
    """Build DirectGoogleRuntime with all registered tool handlers."""
    rt = DirectGoogleRuntime()

    # DCR-003: Marketing tools (GA4, GSC, GMC)
    from app.services.google_cloud.marketing_tools import register_marketing_tools

    register_marketing_tools(rt)

    # DCR-006: Productivity tools (Gmail, Drive, Sheets, Calendar, PageSpeed)
    from app.services.google_cloud.productivity_tools import register_productivity_tools

    register_productivity_tools(rt)

    logger.info("[RUNTIME] Direct runtime: %d tools registered", len(rt.registered_tools))
    return rt


def reset_runtime():
    """Reset runtime singleton (for testing)."""
    global _runtime_instance, _subprocess_instance
    _runtime_instance = None
    _subprocess_instance = None
