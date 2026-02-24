"""
Recording session store: ephemeral JSON sidecar files for Teach Margot sessions.

Sessions are stored as individual JSON files in data/recording_sessions/.
This is safe for the single-process desktop app. If the backend ever runs
multi-worker, session state should move to Redis or PostgreSQL.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Default session directory (relative to backend root)
_DEFAULT_SESSION_DIR = Path(__file__).resolve().parents[3] / "data" / "recording_sessions"

# Auto-cleanup threshold
_SESSION_MAX_AGE_SECONDS = 7 * 24 * 3600  # 7 days


class RecordingSessionStore:
    """File-based recording session store with atomic writes."""

    def __init__(self, session_dir: Optional[Path] = None):
        self._dir = session_dir or _DEFAULT_SESSION_DIR
        self._dir.mkdir(parents=True, exist_ok=True)

    def _session_path(self, session_id: str) -> Path:
        return self._dir / f"{session_id}.json"

    def _atomic_write(self, path: Path, data: dict) -> None:
        """Write to temp file then rename for atomicity."""
        fd, tmp = tempfile.mkstemp(dir=str(self._dir), suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, str(path))
        except Exception:
            # Clean up temp on failure
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def create_session(
        self,
        flow_name: str,
        skill_name: Optional[str] = None,
        user_id: Optional[str] = None,
        start_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a new recording session. Returns session dict."""
        session_id = f"rec_{uuid.uuid4().hex[:12]}"
        session = {
            "session_id": session_id,
            "flow_name": flow_name,
            "skill_name": skill_name or "",
            "user_id": user_id or "",
            "status": "recording",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "stopped_at": None,
            "start_url": start_url,
            "event_count": 0,
            "steps_built": 0,
        }
        self._atomic_write(self._session_path(session_id), session)
        logger.info(f"[SESSION] Created session {session_id} for flow '{flow_name}'")
        return session

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session by ID."""
        path = self._session_path(session_id)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text())
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning(f"[SESSION] Failed to read session {session_id}: {exc}")
            return None

    def _load_all(self) -> List[Dict[str, Any]]:
        """Load all sessions sorted by started_at descending."""
        sessions = []
        for path in self._dir.glob("rec_*.json"):
            try:
                sessions.append(json.loads(path.read_text()))
            except (json.JSONDecodeError, OSError):
                continue
        sessions.sort(key=lambda s: s.get("started_at", ""), reverse=True)
        return sessions

    def get_active_session(self) -> Optional[Dict[str, Any]]:
        """Get the currently active (recording) session, if any."""
        for s in self._load_all():
            if s.get("status") == "recording":
                return s
        return None

    def get_last_session(self) -> Optional[Dict[str, Any]]:
        """Get the most recently created session regardless of status."""
        sessions = self._load_all()
        return sessions[0] if sessions else None

    def update_session(self, session_id: str, **kwargs: Any) -> Optional[Dict[str, Any]]:
        """Update session fields. Returns updated session or None."""
        session = self.get_session(session_id)
        if not session:
            logger.warning(f"[SESSION] Cannot update non-existent session {session_id}")
            return None
        session.update(kwargs)
        self._atomic_write(self._session_path(session_id), session)
        return session

    def list_sessions(self, limit: int = 20) -> List[Dict[str, Any]]:
        """List recent sessions, newest first."""
        return self._load_all()[:limit]

    def cleanup_old_sessions(self) -> int:
        """Remove sessions older than 7 days. Returns count removed."""
        cutoff = time.time() - _SESSION_MAX_AGE_SECONDS
        removed = 0
        for path in self._dir.glob("rec_*.json"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError:
                continue
        if removed:
            logger.info(f"[SESSION] Cleaned up {removed} old session(s)")
        return removed


# Module-level singleton
_store: Optional[RecordingSessionStore] = None


def get_session_store() -> RecordingSessionStore:
    """Get the module-level session store singleton."""
    global _store
    if _store is None:
        _store = RecordingSessionStore()
    return _store
