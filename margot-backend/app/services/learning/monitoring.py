"""
LOBSTER3-007: Simple daily counters for learning loop monitoring.

In-memory counters keyed by date string (YYYY-MM-DD).
Not persisted across restarts — used for digest stats and log context.
"""

from collections import defaultdict
from datetime import date


# { "2026-02-21": { "traces_flushed": 12, "diagnoses_run": 3, ... } }
DAILY_COUNTERS: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))


def increment(counter_name: str, amount: int = 1) -> None:
    """Increment a named counter for today."""
    DAILY_COUNTERS[date.today().isoformat()][counter_name] += amount


def get_today() -> dict[str, int]:
    """Return all counters for today."""
    return dict(DAILY_COUNTERS.get(date.today().isoformat(), {}))


def get_date(date_str: str) -> dict[str, int]:
    """Return all counters for a specific date (YYYY-MM-DD)."""
    return dict(DAILY_COUNTERS.get(date_str, {}))
