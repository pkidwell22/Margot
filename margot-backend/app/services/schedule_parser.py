"""
Schedule parser — natural language to watch schedule configuration.

LOBSTER-09: Converts human-readable schedule descriptions into
schedule_mode + schedule parameters.
"""

import re
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)


def parse_schedule(text: str) -> Dict:
    """
    Parse a natural language schedule description into a schedule config dict.

    Returns dict with:
        schedule_mode: "slot" | "interval" | "cron"
        schedule_slots: list[str]  (if slot mode)
        interval_minutes: int     (if interval mode)
        cron_expression: str      (if cron mode)

    Examples:
        "every 5 minutes" -> {schedule_mode: "interval", interval_minutes: 5}
        "hourly" -> {schedule_mode: "interval", interval_minutes: 60}
        "daily at 9am" -> {schedule_mode: "slot", schedule_slots: ["09:00"]}
        "morning and evening" -> {schedule_mode: "slot", schedule_slots: ["09:00", "18:00"]}
        "0 */2 * * *" -> {schedule_mode: "cron", cron_expression: "0 */2 * * *"}
    """
    text = text.strip().lower()

    # Try cron expression first (5 space-separated fields)
    if re.match(r"^[\d*/,-]+\s+[\d*/,-]+\s+[\d*/,-]+\s+[\d*/,-]+\s+[\d*/,-]+$", text):
        return {"schedule_mode": "cron", "cron_expression": text}

    # "every N minutes"
    m = re.search(r"every\s+(\d+)\s*min", text)
    if m:
        return {"schedule_mode": "interval", "interval_minutes": int(m.group(1))}

    # "every N hours"
    m = re.search(r"every\s+(\d+)\s*hour", text)
    if m:
        return {"schedule_mode": "interval", "interval_minutes": int(m.group(1)) * 60}

    # "hourly"
    if re.search(r"\bhourly\b", text):
        return {"schedule_mode": "interval", "interval_minutes": 60}

    # "every hour"
    if re.search(r"\bevery\s+hour\b", text):
        return {"schedule_mode": "interval", "interval_minutes": 60}

    # "daily at Xam/pm" or "at Xam/pm"
    m = re.search(r"(?:daily\s+)?at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        ampm = m.group(3)
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        slot = f"{hour:02d}:{minute:02d}"
        return {"schedule_mode": "slot", "schedule_slots": [slot]}

    # "morning and evening"
    if re.search(r"\bmorning\b.*\bevening\b", text):
        return {"schedule_mode": "slot", "schedule_slots": ["09:00", "18:00"]}

    # "morning"
    if re.search(r"\bmorning\b", text):
        return {"schedule_mode": "slot", "schedule_slots": ["09:00"]}

    # "evening"
    if re.search(r"\bevening\b", text):
        return {"schedule_mode": "slot", "schedule_slots": ["18:00"]}

    # Default: 4 evenly-spaced slots
    return {
        "schedule_mode": "slot",
        "schedule_slots": ["09:00", "12:00", "17:00", "21:00"],
    }


def describe_schedule(watch: Dict) -> str:
    """
    Return a human-readable description of a watch's schedule.

    Args:
        watch: Watch dict with schedule_mode, schedule_slots, interval_minutes, cron_expression.
    """
    mode = watch.get("schedule_mode", "slot")

    if mode == "interval":
        minutes = watch.get("interval_minutes", 60)
        if minutes >= 60 and minutes % 60 == 0:
            hours = minutes // 60
            return f"every {hours} hour{'s' if hours > 1 else ''}"
        return f"every {minutes} minute{'s' if minutes > 1 else ''}"

    if mode == "cron":
        expr = watch.get("cron_expression", "?")
        return f"cron: {expr}"

    # Slot mode
    slots = watch.get("schedule_slots", [])
    if not slots:
        return "no schedule"
    if len(slots) <= 3:
        return "daily at " + ", ".join(slots)
    return f"daily at {len(slots)} check times"
