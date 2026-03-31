"""
Recording service: shared logic for Teach Margot recording lifecycle.

Called by both the REST router (primary) and the chat-message handler (backward compat).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from urllib.parse import urlparse

# BAR-005: playwright_client.py was deleted. Recording is present but
# intentionally non-functional. Import is deferred so the server starts
# cleanly; recording endpoints will raise at call time.
_playwright_client_available = False
try:
    from app.mcp.playwright_client import get_playwright_client
    _playwright_client_available = True
except ImportError:
    async def get_playwright_client(**kwargs):  # type: ignore[misc]
        raise RuntimeError(
            "Recording is non-functional after BAR-005: playwright_client.py "
            "was removed. See documentation/architecture/browser-and-recording.md"
        )
from app.services.browser_control.recording import (
    _get_tab_list,
    _select_tab_by_index,
    build_script_from_events,
    infer_anchors,
    infer_checkpoints,
    open_new_tab_for_recording,
    start_recording,
    stop_recording_any_tab,
)
from app.services.browser_control.recording_session import (
    RecordingSessionStore,
    get_session_store,
)
from app.services.browser_control.skills.recorded_flows import (
    save_flow_json,
    list_flow_versions,
    upsert_recorded_flow,
)

logger = logging.getLogger(__name__)


async def _get_current_url(playwright: Any) -> Optional[str]:
    """Best-effort current URL probe from active browser context."""
    try:
        result = await playwright.call_tool(
            "browser_evaluate", {"function": "() => window.location.href"}
        )
    except Exception:
        return None

    if not isinstance(result, dict) or not result.get("success"):
        return None

    content = result.get("content")
    if not isinstance(content, str):
        return None

    content = content.strip()
    # Some MCP servers wrap output; extract first URL token if present.
    match = re.search(r"https?://[^\s'\"]+", content)
    if match:
        return match.group(0)
    if content.startswith("http://") or content.startswith("https://"):
        return content
    return None


def _same_origin(url_a: Optional[str], url_b: Optional[str]) -> bool:
    if not url_a or not url_b:
        return False
    try:
        a = urlparse(url_a)
        b = urlparse(url_b)
        return bool(a.netloc and b.netloc and a.netloc == b.netloc)
    except Exception:
        return False


def _parse_event_count_payload(content: Any) -> Optional[int]:
    if isinstance(content, dict):
        value = content.get("eventCount")
        return value if isinstance(value, int) else None
    if not isinstance(content, str):
        return None

    # Try direct JSON first.
    try:
        import json

        parsed = json.loads(content)
        if isinstance(parsed, dict) and isinstance(parsed.get("eventCount"), int):
            return parsed["eventCount"]
    except Exception:
        pass

    # Fallback for wrapped markdown/strings.
    match = re.search(r'"eventCount"\s*:\s*(\d+)', content)
    if match:
        return int(match.group(1))
    return None


async def _focus_session_tab(playwright: Any, start_url: Optional[str]) -> bool:
    """Best-effort tab focus to the active recording origin."""
    if not start_url:
        return False

    try:
        tab_list = await _get_tab_list(playwright)
    except Exception:
        return False

    for index, tab in enumerate(tab_list.tabs):
        tab_url = (tab or {}).get("url")
        if not _same_origin(tab_url, start_url):
            continue
        try:
            selected = await _select_tab_by_index(
                playwright,
                index,
                source=tab_list.source,
                tab_info=tab,
            )
            if selected:
                return True
        except Exception:
            continue

    return False


def _get_skill_start_url(skill_name: str) -> Optional[str]:
    """Resolve start URL from skill metadata."""
    if not skill_name:
        return None
    try:
        from app.services.skills_manager import get_skills_manager

        manager = get_skills_manager()
        for name_variant in [
            skill_name,
            skill_name.replace("_", "-"),
            skill_name.replace("-", "_"),
        ]:
            metadata = manager.get_skill(name_variant)
            if not metadata:
                continue
            browser_meta = metadata.browser or {}
            if isinstance(browser_meta, dict):
                start_url = browser_meta.get("start_url")
                if start_url:
                    return start_url
                start_urls = browser_meta.get("start_urls")
                if isinstance(start_urls, list) and start_urls:
                    return start_urls[0]
    except Exception as exc:
        logger.warning(
            f"[RECORDING_SVC] Failed to resolve start_url for {skill_name}: {exc}"
        )
    return None


def _get_skill_recording_path(skill_name: str):
    """Resolve target skill file path for recorded flow upserts."""
    from pathlib import Path

    if not skill_name:
        return None
    try:
        from app.services.skills_manager import get_skills_manager

        manager = get_skills_manager()
        for name_variant in [
            skill_name,
            skill_name.replace("_", "-"),
            skill_name.replace("-", "_"),
        ]:
            metadata = manager.get_skill(name_variant)
            if metadata and metadata.path:
                skill_md = metadata.path / "SKILL.md"
                if skill_md.exists():
                    return skill_md
    except Exception as exc:
        logger.warning(
            f"[RECORDING_SVC] Failed to resolve recording path for skill '{skill_name}': {exc}"
        )

    # Legacy fallback for browser_control skills directory
    legacy_name = skill_name.replace("-", "_")
    legacy_path = Path(__file__).resolve().parent / "skills" / f"{legacy_name}.md"
    if legacy_path.exists():
        return legacy_path
    return None


async def service_start_recording(
    flow_name: str,
    skill_name: str,
    target_url: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Start a recording session.

    Returns dict with: success, session_id, flow_name, message (or error).
    """
    store = get_session_store()

    # Check for already-active session
    active = store.get_active_session()
    if active is not None:
        return {
            "success": False,
            "error": "recording_already_active",
            "active_session": active["session_id"],
        }

    flow_name = flow_name or "easy_apply"

    try:
        client = await get_playwright_client(use_cdp=True)
    except Exception as exc:
        return {
            "success": False,
            "error": str(exc),
            "message": "Failed to connect to browser",
        }

    # Resolve start URL (explicit target takes precedence over skill default)
    start_url = target_url or (_get_skill_start_url(skill_name) if skill_name else None)
    retry_url = start_url

    open_result = None
    if start_url:
        current_url = await _get_current_url(client)
        should_navigate = not _same_origin(current_url, start_url)
        if should_navigate:
            open_result = await open_new_tab_for_recording(client, start_url)
            if not open_result.get("success"):
                return {
                    "success": False,
                    "error": open_result.get("error", "open_tab_failed"),
                    "message": f"Failed to open recording tab ({open_result.get('error', 'open_tab_failed')})",
                }
        else:
            logger.info(
                "[RECORDING_SVC] Start URL origin matches current tab; reusing current page (%s)",
                current_url,
            )

    # Inject recording listeners
    result = await start_recording(client, flow_name, skill_name=skill_name)

    # Retry on unscriptable context
    if (
        not result.get("success")
        and result.get("error") == "unscriptable_context"
        and retry_url
    ):
        logger.info(
            "[RECORDING_SVC] Unscriptable context; navigating to start URL and retrying"
        )
        try:
            await client.call_tool("browser_navigate", {"url": retry_url})
        except Exception as exc:
            logger.warning(
                f"[RECORDING_SVC] Failed to navigate after unscriptable context: {exc}"
            )
        result = await start_recording(client, flow_name, skill_name=skill_name)

    if not result.get("success"):
        error = result.get("error", "unknown")
        if error == "unscriptable_context":
            return {
                "success": False,
                "error": error,
                "message": (
                    "Failed to start recording (unscriptable_context). "
                    "Open a normal webpage first (not chrome:// or about:blank), "
                    "or provide a target_url to start on."
                ),
            }
        if error == "modal_state_blocked":
            return {
                "success": False,
                "error": error,
                "message": "Close the OS file chooser dialog, then start Teach recording again.",
            }
        return {
            "success": False,
            "error": error,
            "message": f"Failed to start recording ({error})",
        }

    # Create session record
    session = store.create_session(
        flow_name=flow_name,
        skill_name=skill_name,
        user_id=user_id,
        start_url=start_url or retry_url,
    )

    message = f"Recording started: {flow_name}"
    if open_result and start_url:
        message += f" (opened {start_url})"
        if open_result and open_result.get("attached_to_current"):
            message += " [attached to current tab]"

    return {
        "success": True,
        "session_id": session["session_id"],
        "flow_name": flow_name,
        "message": message,
    }


async def service_stop_recording(
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Stop recording and return events + built steps.

    Does NOT save to skill file — caller should use service_save_recording for that.
    """
    store = get_session_store()
    active = store.get_active_session()

    # Ownership check
    if active and user_id and active.get("user_id"):
        if active["user_id"] != user_id:
            return {"success": False, "error": "session_ownership_mismatch"}

    try:
        client = await get_playwright_client(use_cdp=True)
        if active:
            await _focus_session_tab(client, active.get("start_url"))
        result = await stop_recording_any_tab(client)
    except Exception as exc:
        return {
            "success": False,
            "error": str(exc),
            "message": "Failed to stop recording",
        }

    if not result.get("success"):
        error = result.get("error", "unknown")
        return {
            "success": False,
            "error": error,
            "message": f"Failed to stop recording ({error})",
        }

    events = result.get("events", [])
    steps = build_script_from_events(events)
    flow_name = result.get("flow_name") or "easy_apply"
    skill_name = result.get("skill_name") or ""
    anchors = infer_anchors(steps)
    auto_checkpoints = infer_checkpoints(steps, events)

    # Detect placeholders in values
    placeholders_detected = set()
    for step in steps:
        value = step.get("value", "")
        if value and value.startswith("{{") and value.endswith("}}"):
            placeholders_detected.add(value)

    # Update session
    session_id = None
    duration_seconds = None
    start_url = None
    if active:
        session_id = active["session_id"]
        start_url = active.get("start_url")
        started_at = active.get("started_at")
        if started_at:
            try:
                start_dt = datetime.fromisoformat(started_at)
                duration_seconds = (
                    datetime.now(timezone.utc) - start_dt
                ).total_seconds()
            except (ValueError, TypeError):
                pass
        store.update_session(
            session_id,
            status="stopped",
            stopped_at=datetime.now(timezone.utc).isoformat(),
            event_count=len(events),
            steps_built=len(steps),
        )

    if len(steps) == 0:
        return {
            "success": False,
            "error": "no_events_captured",
            "message": (
                "Recording stopped, but no events were captured. "
                "Keep actions in the same Upwork tab and avoid leaving native file chooser dialogs open."
            ),
            "session_id": session_id,
            "flow_name": flow_name,
            "skill_name": skill_name,
            "raw_event_count": len(events),
        }

    return {
        "success": True,
        "session_id": session_id,
        "flow_name": flow_name,
        "skill_name": skill_name,
        "raw_event_count": len(events),
        "steps": steps,
        "anchors": anchors,
        "placeholders_detected": sorted(placeholders_detected),
        "auto_checkpoints": auto_checkpoints,
        "metadata": {
            "duration_seconds": duration_seconds,
            "start_url": start_url,
            "stop_url": result.get("metadata", {}).get("url"),
        },
    }


async def service_save_recording(
    session_id: Optional[str],
    steps: list,
    anchors: list,
    flow_name: Optional[str] = None,
    skill_name: Optional[str] = None,
    checkpoints: Optional[list] = None,
    scope: str = "page",
    dry_run_before_submit: bool = False,
    priority: int = 999,
    order: int = 999,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Save recorded steps to the skill file."""
    store = get_session_store()

    # Resolve from session if available
    if session_id:
        session = store.get_session(session_id)
        if session:
            if user_id and session.get("user_id") and session["user_id"] != user_id:
                return {"success": False, "error": "session_ownership_mismatch"}
            flow_name = flow_name or session.get("flow_name")
            skill_name = skill_name or session.get("skill_name")

    if not steps:
        return {
            "success": False,
            "error": "no_steps",
            "message": "No steps to save.",
        }

    flow_name = flow_name or "easy_apply"
    skill_path = _get_skill_recording_path(skill_name) if skill_name else None

    # Build flow data with all metadata
    flow_data = {
        "anchors": anchors,
        "steps": steps,
        "scope": scope,
        "priority": priority,
        "order": order,
    }
    if user_id:
        flow_data["owner_user_id"] = user_id
    if checkpoints:
        flow_data["checkpoints"] = checkpoints
    if dry_run_before_submit:
        flow_data["dry_run_before_submit"] = True

    # Save via JSON-first path (archives previous version automatically)
    if skill_path:
        json_path, archived_version = save_flow_json(
            skill_path, flow_name, flow_data, archive_previous=True
        )
        previous_archived = archived_version is not None
        versions = list_flow_versions(skill_path, flow_name)
        current_version = (archived_version or 0) + 1
    else:
        # No skill path resolved — fall back to upsert (legacy path)
        path = upsert_recorded_flow(flow_name, anchors, steps)
        previous_archived = False
        current_version = 1
        skill_path = path

    # Update session
    if session_id:
        store.update_session(session_id, status="saved")

    return {
        "success": True,
        "flow_name": flow_name,
        "skill_path": str(skill_path),
        "version": current_version,
        "previous_version_archived": previous_archived,
    }


async def service_cancel_recording(
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Cancel active recording and discard events."""
    store = get_session_store()
    active = store.get_active_session()

    if not active:
        return {"success": False, "error": "no_active_recording"}

    # Ownership check
    if user_id and active.get("user_id") and active["user_id"] != user_id:
        return {"success": False, "error": "session_ownership_mismatch"}

    session_id = active["session_id"]

    # Try to stop the recording in the browser (cleanup listeners)
    try:
        client = await get_playwright_client(use_cdp=True)
        await stop_recording_any_tab(client)
    except Exception:
        pass  # Best-effort cleanup

    store.update_session(
        session_id,
        status="cancelled",
        stopped_at=datetime.now(timezone.utc).isoformat(),
    )

    return {
        "success": True,
        "session_id": session_id,
        "events_discarded": active.get("event_count", 0),
    }


async def service_get_status() -> Dict[str, Any]:
    """Get current recording status."""
    store = get_session_store()
    active = store.get_active_session()

    if active:
        duration_seconds = None
        started_at = active.get("started_at")
        if started_at:
            try:
                start_dt = datetime.fromisoformat(started_at)
                duration_seconds = (
                    datetime.now(timezone.utc) - start_dt
                ).total_seconds()
            except (ValueError, TypeError):
                pass

        # Try to get live event count from browser
        persisted_event_count = int(active.get("event_count") or 0)
        event_count = persisted_event_count
        current_url = None
        recorder_active = None
        recorder_rearmed = False
        try:
            client = await get_playwright_client(use_cdp=True)
            from app.services.browser_control.recording import (
                _get_page_context,
                _verify_recorder_active,
                start_recording,
            )

            await _focus_session_tab(client, active.get("start_url"))

            context = await _get_page_context(client)
            current_url = context.get("url")

            recorder_active = await _verify_recorder_active(client)
            active_start_url = active.get("start_url")
            if recorder_active is False and _same_origin(current_url, active_start_url):
                # Page navigation can wipe listeners; re-arm on the same origin.
                rearm = await start_recording(
                    client,
                    flow_name=active.get("flow_name") or "easy_apply",
                    skill_name=active.get("skill_name"),
                    preserve_existing=True,
                )
                if rearm.get("error") == "modal_state_blocked":
                    recorder_rearmed = False
                    recorder_active = None
                else:
                    recorder_rearmed = bool(rearm.get("success"))
                    recorder_active = await _verify_recorder_active(client)

            count_result = await client.call_tool(
                "browser_evaluate",
                {
                    "function": """
() => {
  const recorder = window.__margotRecorder;
  if (recorder && Array.isArray(recorder.events)) {
    return JSON.stringify({ eventCount: recorder.events.length });
  }
  try {
    const raw = window.localStorage.getItem("__margotRecorder");
    if (raw) {
      const payload = JSON.parse(raw);
      const events = Array.isArray(payload && payload.events) ? payload.events : [];
      return JSON.stringify({ eventCount: events.length });
    }
  } catch (e) {}
  return JSON.stringify({ eventCount: 0 });
}
"""
                },
            )
            if isinstance(count_result, dict) and count_result.get("success"):
                parsed_count = _parse_event_count_payload(count_result.get("content"))
                if isinstance(parsed_count, int):
                    event_count = max(persisted_event_count, parsed_count)
                    if event_count > persisted_event_count:
                        store.update_session(
                            active["session_id"], event_count=event_count
                        )
        except Exception:
            pass

        return {
            "active": True,
            "session_id": active["session_id"],
            "flow_name": active.get("flow_name"),
            "event_count": event_count,
            "duration_seconds": duration_seconds,
            "current_url": current_url,
            "recorder_active": recorder_active,
            "recorder_rearmed": recorder_rearmed,
        }

    # Check for last completed session
    last = store.get_last_session()
    if last:
        return {
            "active": False,
            "last_session": {
                "session_id": last["session_id"],
                "status": last.get("status"),
                "completed_at": last.get("stopped_at"),
            },
        }

    return {"active": False}
