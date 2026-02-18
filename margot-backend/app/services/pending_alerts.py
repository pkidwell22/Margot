"""
Pending alerts — inject triggered watch alerts into coordinator context.

LOBSTER-09: Queries for unacknowledged triggered watches and formats them
as a context message for the coordinator to act on proactively.
"""

import logging
from typing import Optional

from sqlalchemy import text

from app.database import get_db_session

logger = logging.getLogger(__name__)

MAX_ALERTS = 5


async def get_pending_alert_context(user_id: str) -> Optional[str]:
    """
    Build a context string of pending (triggered, unacknowledged) watch alerts.

    Returns None if no alerts are pending.
    """
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT
                    w.name,
                    w.watch_type,
                    CAST(w.id AS text),
                    s.last_reason,
                    s.last_evaluated_at
                FROM heartbeat_watches w
                JOIN heartbeat_watch_state s ON s.watch_id = w.id
                WHERE w.user_id = :user_id
                  AND w.enabled = true
                  AND s.last_status = 'triggered'
                  AND s.acknowledged_at IS NULL
                ORDER BY s.last_evaluated_at DESC
                LIMIT :limit
            """),
            {"user_id": user_id, "limit": MAX_ALERTS},
        )
        rows = result.fetchall()

    if not rows:
        return None

    lines = [f"[PROACTIVE ALERT] {len(rows)} watch alert(s) need your attention:\n"]
    for name, watch_type, watch_id, reason, evaluated_at in rows:
        ts = evaluated_at.strftime("%H:%M") if evaluated_at else "?"
        lines.append(f"- **{name}** ({watch_type}, {ts}): {reason}")

    lines.append(
        "\nMention these alerts naturally in your response. "
        "If the user asks about them, you can acknowledge with `acknowledge_watch(watch_id=...)` "
        "and later clear them with `resolve_watch(watch_id=...)`."
    )

    return "\n".join(lines)
