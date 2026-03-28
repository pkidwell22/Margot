"""Execution preset resolution for Task Executor V2.

Presets define per-slice and total execution parameters:
- short:    Quick tasks, no continuation (V1 default behavior)
- standard: Medium tasks with continuation support
- long:     Long-running tasks with generous limits
- extended: Maximum limits for very long operations
- custom:   Task-level overrides, clamped to hard caps

Resolution ownership
--------------------
resolve_preset() is called from two places by design:

1. Router (scheduled_tasks.py) — at task creation/update time, to derive
   continuation_enabled from the preset when the client doesn't send it
   explicitly.  This is a write-time default, not cached on the task row.

2. Executor (task_executor.py) — at slice execution time, to get the
   effective runtime parameters for the current slice.  This is the
   authoritative runtime call.

Both call sites use this same function, so the derivation logic is always
consistent.  The duplication is intentional: the router needs the value
for API response defaults, and the executor needs it for runtime limits.
"""

from app.config import settings

VALID_PRESETS = {"short", "standard", "long", "extended", "custom"}

# Preset definitions as multipliers of coordinator_max_tool_iterations
_PRESET_TABLE = {
    "short": {
        "timeout_multiplier": None,  # uses fixed 120s
        "timeout_fixed": 120,
        "iteration_multiplier": 1,
        "continuation_enabled": False,
        "max_total_multiplier": None,
        "max_total_fixed": 120,
    },
    "standard": {
        "timeout_multiplier": None,
        "timeout_fixed": 600,
        "iteration_multiplier": 2,
        "continuation_enabled": True,
        "max_total_multiplier": None,
        "max_total_fixed": 1800,
    },
    "long": {
        "timeout_multiplier": None,
        "timeout_fixed": 1800,
        "iteration_multiplier": 4,
        "continuation_enabled": True,
        "max_total_multiplier": None,
        "max_total_fixed": 7200,
    },
    "extended": {
        "timeout_multiplier": None,
        "timeout_fixed": 3600,
        "iteration_multiplier": 6,
        "continuation_enabled": True,
        "max_total_multiplier": None,
        "max_total_fixed": None,  # uses hard cap
    },
}


def resolve_preset(task: dict) -> dict:
    """Resolve a task's effective per-slice and total execution parameters.

    Returns dict with:
        attempt_timeout_seconds: int
        attempt_max_iterations: int
        continuation_enabled: bool
        max_total_runtime_seconds: int
    """
    preset = task.get("execution_preset") or "short"
    base_iterations = settings.coordinator_max_tool_iterations

    if preset == "custom":
        # Use task-level values, clamped to hard caps
        attempt_timeout = task.get("timeout_seconds") or 120
        attempt_iterations = task.get("max_iterations") or 10
        continuation = bool(task.get("continuation_enabled", False))
        max_total = task.get("max_total_runtime_seconds") or settings.task_executor_hard_total_runtime_seconds
    elif preset in _PRESET_TABLE:
        defn = _PRESET_TABLE[preset]
        attempt_timeout = defn["timeout_fixed"]
        attempt_iterations = base_iterations * defn["iteration_multiplier"]
        continuation = defn["continuation_enabled"]
        max_total = defn["max_total_fixed"] if defn["max_total_fixed"] is not None else settings.task_executor_hard_total_runtime_seconds
    else:
        # Unknown preset — fall back to short
        return resolve_preset({**task, "execution_preset": "short"})

    # Clamp to hard caps
    attempt_timeout = min(attempt_timeout, settings.task_executor_max_attempt_timeout_seconds)
    attempt_iterations = min(attempt_iterations, settings.task_executor_max_attempt_iterations)
    max_total = min(max_total, settings.task_executor_hard_total_runtime_seconds)

    return {
        "attempt_timeout_seconds": attempt_timeout,
        "attempt_max_iterations": attempt_iterations,
        "continuation_enabled": continuation,
        "max_total_runtime_seconds": max_total,
    }


def check_runtime_needs_upgrade(task: dict) -> bool:
    """Flag legacy misconfigured tasks, NOT intentional short-preset tasks.

    Only targets custom-preset tasks with low timeout and no continuation —
    these are V1 holdovers that were backfilled as 'custom' and never upgraded.
    Intentional 'short' preset tasks are NOT flagged.
    """
    preset = task.get("execution_preset") or "short"
    timeout = task.get("timeout_seconds") or 120
    continuation = bool(task.get("continuation_enabled", False))
    return preset == "custom" and timeout <= 120 and not continuation
