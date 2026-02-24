"""
Browser recording utilities for deterministic flows.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from enum import Enum
from urllib.parse import urlparse
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .user_config import USER_PROFILE

logger = logging.getLogger(__name__)


class TabSource(Enum):
    """Source of tab list data for alignment between listing and selection."""

    BROWSER_TAB_LIST = "browser_tab_list"
    BROWSER_TABS = "browser_tabs"
    CDP = "cdp"


@dataclass
class TabListResult:
    """Result of tab list retrieval with source tracking."""

    tabs: List[Dict[str, Any]]
    source: TabSource


@dataclass
class TabSelectResult:
    """Result of tab selection attempt."""

    index: Optional[int]
    navigated: bool
    source: Optional[TabSource] = None


def _normalize_text(value: Optional[str]) -> str:
    return (value or "").strip()


def _unwrap_mcp_content(content: Any) -> Any:
    if isinstance(content, dict):
        if any(
            key in content for key in ("url", "readyState", "active", "storedActive")
        ):
            return content
        for key in ("value", "result", "text", "content"):
            if key in content:
                return _unwrap_mcp_content(content[key])
        return content
    if isinstance(content, list):
        unwrapped_items = [_unwrap_mcp_content(item) for item in content]
        for item in unwrapped_items:
            if isinstance(item, dict):
                return item
        strings = [item for item in unwrapped_items if isinstance(item, str)]
        if strings:
            return "\n".join(strings)
        return unwrapped_items[0] if unwrapped_items else None
    return content


def _parse_json_from_content(content: Any) -> Dict[str, Any]:
    unwrapped = _unwrap_mcp_content(content)
    if isinstance(unwrapped, dict):
        return unwrapped
    if isinstance(unwrapped, str):
        stripped = unwrapped.strip()
        if not stripped:
            return {}
        if "### Result" in stripped:
            after_result = stripped.split("### Result", 1)[1]
            after_result = after_result.split("###", 1)[0].strip()
            if after_result.startswith("```"):
                after_result = "\n".join(after_result.splitlines()[1:]).strip()
            if after_result.endswith("```"):
                after_result = "\n".join(after_result.splitlines()[:-1]).strip()
            stripped = after_result or stripped
        for _ in range(2):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                return parsed
            if isinstance(parsed, str):
                stripped = parsed.strip()
                continue
            break
        match = re.search(r"\{.*\}", stripped, re.DOTALL)
        if match:
            candidate = match.group(0)
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                try:
                    unescaped = json.loads(json.dumps(candidate))
                    unescaped = unescaped.replace('\\"', '"')
                    parsed = json.loads(unescaped)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    return {}
        return {}
    return {}


def _content_to_bool(content: Any) -> Optional[bool]:
    unwrapped = _unwrap_mcp_content(content)
    if isinstance(unwrapped, bool):
        return unwrapped
    if isinstance(unwrapped, str):
        lowered = unwrapped.strip().lower()
        if lowered in ("true", "false"):
            return lowered == "true"
    return None


def _is_unscriptable_url(url: str) -> bool:
    return url.startswith(
        (
            "chrome://",
            "about:",
            "edge://",
            "brave://",
            "opera://",
            "chrome-extension://",
        )
    )


def _is_modal_state_error(content: Any) -> bool:
    """Detect Playwright MCP modal-state evaluation block messages."""
    if not isinstance(content, str):
        return False
    lowered = content.lower()
    return (
        "does not handle the modal state" in lowered
        or "modal state" in lowered
        and "file chooser" in lowered
    )


async def _get_page_context(playwright: Any) -> Dict[str, Any]:
    js = "() => JSON.stringify({ url: window.location.href, title: document.title, readyState: document.readyState })"
    try:
        result = await playwright.call_tool("browser_evaluate", {"function": js})
        if isinstance(result, dict) and result.get("success"):
            return _parse_json_from_content(result.get("content", "{}"))
    except Exception as exc:
        logger.debug(f"[RECORDING] Page context lookup failed: {exc}")
    return {}


async def _verify_recorder_active(playwright: Any) -> Optional[bool]:
    """Check if the recorder is actively attached on the current page.

    Returns:
        True: recorder listeners are active in-page.
        False: recorder is not active.
        None: state cannot be determined (e.g., file chooser modal blocks evaluate).
    """
    js = """
    () => {
      const recorder = window.__margotRecorder;
      const active = !!(recorder && recorder.active);
      let storedActive = false;
      let storedEvents = 0;
      try {
        const raw = window.localStorage.getItem("__margotRecorder");
        if (raw) {
          const payload = JSON.parse(raw);
          storedActive = !!(payload && payload.active);
          storedEvents = Array.isArray(payload && payload.events) ? payload.events.length : 0;
        }
      } catch (e) {}
      return JSON.stringify({
        active,
        storedActive,
        storedEvents,
        url: window.location.href,
        readyState: document.readyState,
        title: document.title
      });
    }
    """
    try:
        result = await playwright.call_tool("browser_evaluate", {"function": js})
        if isinstance(result, dict) and result.get("success"):
            raw_content = result.get("content", "{}")
            if _is_modal_state_error(raw_content):
                logger.info(
                    "[RECORDING] Recorder verify deferred: modal state blocks evaluate"
                )
                return None
            payload = _parse_json_from_content(raw_content)
            active = payload.get("active")
            stored_active = payload.get("storedActive")
            if isinstance(active, str):
                active = active.lower() == "true"
            if isinstance(stored_active, str):
                stored_active = stored_active.lower() == "true"
            logger.info(
                "[RECORDING] Recorder verify: active=%s stored=%s events=%s url=%s ready=%s",
                active,
                stored_active,
                payload.get("storedEvents"),
                payload.get("url"),
                payload.get("readyState"),
            )
            # For recording correctness, require active in-page listeners.
            # localStorage active state alone may be stale after navigation.
            if active:
                return True
            fallback_bool = _content_to_bool(raw_content)
            if fallback_bool is True:
                logger.info("[RECORDING] Recorder verify fallback true")
                return True
            snippet = ""
            if isinstance(raw_content, str):
                snippet = raw_content[:200]
            logger.warning(
                "[RECORDING] Recorder inactive payload=%s raw=%s",
                payload,
                snippet,
            )
            return False
        if isinstance(result, dict) and _is_modal_state_error(result.get("content")):
            logger.info("[RECORDING] Recorder verify deferred by modal-state error")
            return None
    except Exception as exc:
        logger.debug(f"[RECORDING] Recorder verify failed: {exc}")
    return None


def _replace_placeholders(value: str) -> str:
    if not value:
        return value
    replacements = {
        USER_PROFILE.get("name", ""): "{{full_name}}",
        USER_PROFILE.get("email", ""): "{{email}}",
        USER_PROFILE.get("phone", ""): "{{phone}}",
        USER_PROFILE.get("location", ""): "{{location_city}}",
        USER_PROFILE.get("resume_path", ""): "{{resume_path}}",
    }
    for actual, placeholder in replacements.items():
        if actual and actual in value:
            return placeholder
    return value


def _slugify_placeholder_base(value: str) -> str:
    text = (value or "").lower().strip()
    text = re.sub(r"\.[a-z0-9]{1,6}$", "", text)
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    if not text:
        return "uploaded_file"
    if text.endswith("_path"):
        return text
    return f"{text}_path"


def _infer_file_upload_placeholder(selector: Dict[str, Any], file_name: str) -> str:
    """Infer stable placeholder key for upload actions.

    Prioritizes common document intents (resume, cover letter, portfolio),
    then falls back to a slug derived from field label or filename.
    """
    label = " ".join(
        [
            _normalize_text((selector or {}).get("label")),
            _normalize_text((selector or {}).get("ariaLabel")),
            _normalize_text((selector or {}).get("name")),
            _normalize_text((selector or {}).get("placeholder")),
        ]
    ).lower()
    file_name_l = (file_name or "").lower()
    combined = f"{label} {file_name_l}".strip()

    resume_path = str(USER_PROFILE.get("resume_path") or "")
    if resume_path and file_name_l:
        if file_name_l in resume_path.lower():
            return "{{resume_path}}"

    if any(k in combined for k in ("resume", "cv")):
        return "{{resume_path}}"
    if "cover" in combined and "letter" in combined:
        return "{{cover_letter_path}}"
    if "portfolio" in combined:
        return "{{portfolio_path}}"

    # Most hiring-form attachment controls are effectively resume uploads.
    if any(k in combined for k in ("upload", "attach", "file", "document")):
        return "{{resume_path}}"

    source = _normalize_text((selector or {}).get("label")) or file_name
    return "{{" + _slugify_placeholder_base(source) + "}}"


async def start_recording(
    playwright: Any,
    flow_name: str,
    skill_name: Optional[str] = None,
    preserve_existing: bool = False,
) -> Dict[str, Any]:
    """Inject recording listeners into the page."""
    flow_name = flow_name or "easy_apply"
    context = await _get_page_context(playwright)
    current_url = (context.get("url") or "").strip()
    if not current_url:
        current_url = await _get_current_url(playwright)
    if current_url:
        logger.info(
            "[RECORDING] Start context: url=%s ready=%s title=%s",
            current_url,
            context.get("readyState"),
            (context.get("title") or "")[:80],
        )
    if current_url and _is_unscriptable_url(current_url):
        logger.warning(f"[RECORDING] Unscriptable context detected: {current_url}")
        return {"success": False, "error": "unscriptable_context"}
    js_template = """
 () => {
  if (window.__margotRecorder && window.__margotRecorder.active) {
    return JSON.stringify({started: false, reason: "already_active"});
  }
  const storageKey = "__margotRecorder";
  const preserveExisting = __PRESERVE_EXISTING__;
  const events = [];
  const now = () => new Date().toISOString();
  let sessionId = `${Date.now()}-${Math.random().toString(16).slice(2)}`;

  if (preserveExisting) {
    try {
      const raw = window.localStorage.getItem(storageKey);
      if (raw) {
        const payload = JSON.parse(raw);
        const storedEvents = Array.isArray(payload && payload.events) ? payload.events : [];
        if (storedEvents.length) {
          events.push(...storedEvents);
        }
        const storedSessionId = payload && payload.sessionId;
        if (storedSessionId) {
          sessionId = String(storedSessionId);
        }
      }
    } catch (e) {
      // ignore restore failures
    }
  }
  const persist = () => {
    try {
      const payload = {
        active: true,
        flowName: __FLOW_NAME__,
        skillName: __SKILL_NAME__,
        sessionId,
        events
      };
      window.localStorage.setItem(storageKey, JSON.stringify(payload));
    } catch (e) {
      // ignore storage failures
    }
  };

  const getLabel = (el) => {
    if (!el) return "";
    const aria = el.getAttribute("aria-label") || "";
    const name = el.getAttribute("name") || "";
    const placeholder = el.getAttribute("placeholder") || "";
    const id = el.getAttribute("id") || "";
    if (aria) return aria;
    if (placeholder) return placeholder;
    if (name) return name;
    if (id) return id;
    // Try label for=
    const label = id ? document.querySelector(`label[for="${id}"]`) : null;
    if (label && label.innerText) return label.innerText.trim();
    return "";
  };

  const getClickMeta = (el) => {
    if (!el) return {};
    const role = el.getAttribute("role") || el.tagName.toLowerCase();
    return {
      role,
      text: (el.innerText || el.textContent || "").trim(),
      ariaLabel: el.getAttribute("aria-label") || "",
      title: el.getAttribute("title") || "",
      dataControlName: el.getAttribute("data-control-name") || "",
      dataTest: el.getAttribute("data-live-test-job-apply-button") || "",
      dataId: el.getAttribute("data-id") || ""
    };
  };

  const isVisible = (el) => {
    if (!el || !el.getBoundingClientRect) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };

  const findClickTarget = (evt) => {
    const direct = evt.target && evt.target.closest(
      "button, a, input, select, textarea, " +
      "[role='button'], [role='link'], [role='menuitem'], [role='option'], [role='tab'], " +
      "[role='gridcell'], [role='row'], [data-id], [aria-label]"
    );
    if (direct) return direct;

    // Fallback: walk composed path and pick the first visible interactive-ish element.
    const path = (evt.composedPath && evt.composedPath()) || [];
    for (const node of path) {
      if (!node || !node.getAttribute || !node.tagName) continue;
      const tag = (node.tagName || "").toLowerCase();
      const role = (node.getAttribute("role") || "").toLowerCase();
      const tabIndex = node.getAttribute("tabindex");
      const interactive = (
        tag === "button" || tag === "a" || tag === "input" || tag === "select" || tag === "textarea" ||
        role === "button" || role === "link" || role === "menuitem" || role === "option" || role === "tab" ||
        role === "gridcell" || role === "row" ||
        node.getAttribute("data-id") || node.getAttribute("aria-label") ||
        (tabIndex !== null && String(tabIndex) !== "-1")
      );
      if (interactive && isVisible(node)) return node;
    }
    return null;
  };

  let lastClickSig = "";
  let lastClickAt = 0;

  const recordClick = (target) => {
    if (!target) return;
    const selector = getClickMeta(target);
    const nowMs = Date.now();
    const signature = JSON.stringify(selector);
    if (signature === lastClickSig && nowMs - lastClickAt < 350) {
      return;
    }
    lastClickSig = signature;
    lastClickAt = nowMs;

    events.push({
      type: "click",
      timestamp: now(),
      selector
    });
    persist();
  };

  const onClick = (evt) => {
    const target = findClickTarget(evt);
    if (!target) return;
    recordClick(target);
  };

  const onPointerUp = (evt) => {
    const target = findClickTarget(evt);
    if (!target) return;
    recordClick(target);
  };

  const onChange = (evt) => {
    const target = evt.target;
    if (!target) return;
    const tag = target.tagName || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
      const type = (target.getAttribute("type") || "").toLowerCase();
      const label = (getLabel(target) || "").toLowerCase();
      if (type === "password" || label.includes("password")) {
        return;
      }

      if (type === "file") {
        const files = Array.from(target.files || []);
        if (!files.length) return;
        events.push({
          type: "file_upload",
          timestamp: now(),
          selector: {
            label: getLabel(target),
            ariaLabel: target.getAttribute("aria-label") || "",
            name: target.getAttribute("name") || "",
            placeholder: target.getAttribute("placeholder") || ""
          },
          fileName: files[0].name || "",
          fileCount: files.length
        });
        persist();
        return;
      }

      const eventType = tag === "SELECT" ? "select" : "input";
      events.push({
        type: eventType,
        timestamp: now(),
        selector: {
          label: getLabel(target),
          ariaLabel: target.getAttribute("aria-label") || "",
          name: target.getAttribute("name") || "",
          placeholder: target.getAttribute("placeholder") || ""
        },
        value: target.value || ""
      });
      persist();
    }
  };

  const onInput = (evt) => {
    const target = evt && evt.target;
    if (!target || (target.tagName || "") !== "INPUT") return;
    const type = (target.getAttribute("type") || "").toLowerCase();
    if (type === "file") {
      onChange(evt);
    }
  };

  window.__margotRecorder = {
    active: true,
    events,
    flowName: __FLOW_NAME__,
    skillName: __SKILL_NAME__,
    sessionId,
    storageKey,
    onClick,
    onPointerUp,
    onChange,
    onInput
  };

  document.addEventListener("click", onClick, true);
  document.addEventListener("pointerup", onPointerUp, true);
  document.addEventListener("change", onChange, true);
  document.addEventListener("blur", onChange, true);
  document.addEventListener("input", onInput, true);

  persist();
  return JSON.stringify({started: true});
}
"""
    js = js_template.replace("__FLOW_NAME__", json.dumps(flow_name))
    js = js.replace("__SKILL_NAME__", json.dumps(skill_name or ""))
    js = js.replace("__PRESERVE_EXISTING__", "true" if preserve_existing else "false")

    # First injection attempt
    result = await playwright.call_tool("browser_evaluate", {"function": js})
    if isinstance(result, dict) and _is_modal_state_error(result.get("content")):
        return {"success": False, "error": "modal_state_blocked"}
    if not isinstance(result, dict) or not result.get("success"):
        return {"success": False, "error": "Failed to start recording"}

    # Verify recorder is actually active
    await asyncio.sleep(0.2)
    try:
        stable = await _wait_for_page_stable(playwright, timeout_ms=2500, stable_ms=750)
        if not stable:
            logger.warning("[RECORDING] Page not stable after injection")
    except Exception:
        pass
    is_active = await _verify_recorder_active(playwright)

    if is_active is None:
        return {"success": False, "error": "modal_state_blocked"}

    if not is_active:
        logger.warning("[RECORDING] Recorder not active after injection, retrying once")
        await asyncio.sleep(0.5)
        result = await playwright.call_tool("browser_evaluate", {"function": js})
        if isinstance(result, dict) and _is_modal_state_error(result.get("content")):
            return {"success": False, "error": "modal_state_blocked"}
        if not isinstance(result, dict) or not result.get("success"):
            return {"success": False, "error": "Failed to re-inject recording"}

        await asyncio.sleep(0.2)
        try:
            stable = await _wait_for_page_stable(
                playwright, timeout_ms=2500, stable_ms=750
            )
            if not stable:
                logger.warning("[RECORDING] Page not stable after reinjection")
        except Exception:
            pass
        is_active = await _verify_recorder_active(playwright)
        if is_active is None:
            return {"success": False, "error": "modal_state_blocked"}

        if not is_active:
            return {"success": False, "error": "recorder_wiped_by_navigation"}

    return {
        "success": True,
        "flow_name": flow_name,
        "skill_name": skill_name,
        "verified": True,
    }


async def stop_recording(playwright: Any) -> Dict[str, Any]:
    """Stop recording and return events."""
    js = """
() => {
  const storageKey = "__margotRecorder";
  const recorder = window.__margotRecorder;
  if (!recorder || !recorder.active) {
    try {
      const stored = window.localStorage.getItem(storageKey);
      if (stored) {
        const payload = JSON.parse(stored);
        if (payload && payload.active && Array.isArray(payload.events)) {
          window.localStorage.removeItem(storageKey);
          return JSON.stringify({
            stopped: true,
            flowName: payload.flowName || "easy_apply",
            skillName: payload.skillName || "",
            url: window.location.href,
            title: document.title,
            events: payload.events,
            recovered: true
          });
        }
      }
    } catch (e) {}
    return JSON.stringify({stopped: false, reason: "not_active"});
  }
  document.removeEventListener("click", recorder.onClick, true);
  document.removeEventListener("pointerup", recorder.onPointerUp, true);
  document.removeEventListener("change", recorder.onChange, true);
  document.removeEventListener("blur", recorder.onChange, true);
  document.removeEventListener("input", recorder.onInput, true);
  recorder.active = false;
  const events = recorder.events || [];
  const flowName = recorder.flowName || "easy_apply";
  const skillName = recorder.skillName || "";
  window.__margotRecorder = null;
  try { window.localStorage.removeItem(storageKey); } catch (e) {}
  return JSON.stringify({
    stopped: true,
    flowName,
    skillName,
    url: window.location.href,
    title: document.title,
    events
  });
}
"""
    result = await playwright.call_tool("browser_evaluate", {"function": js})
    if not isinstance(result, dict) or not result.get("success"):
        return {"success": False, "error": "Failed to stop recording"}
    payload = _parse_json_from_content(result.get("content", ""))
    if not payload.get("stopped"):
        return {"success": False, "error": payload.get("reason", "not_active")}
    events = payload.get("events", [])
    return {
        "success": True,
        "flow_name": payload.get("flowName") or "easy_apply",
        "skill_name": payload.get("skillName") or "",
        "events": events,
        "metadata": {
            "stopped_at": datetime.utcnow().isoformat(),
            "url": payload.get("url"),
            "title": payload.get("title"),
        },
    }


async def stop_recording_any_tab(playwright: Any) -> Dict[str, Any]:
    """Stop recording, scanning other tabs if the current tab is not active."""
    result = await stop_recording(playwright)
    if result.get("success"):
        return result

    if result.get("error") != "not_active":
        return result

    list_result = await _get_tab_list(playwright)
    if list_result.source == TabSource.CDP:
        logger.info("[RECORDING] CDP source; scanning tabs by URL navigation")
        seen_origins: set[str] = set()
        for tab in list_result.tabs:
            raw_url = tab.get("url") or ""
            parsed = urlparse(raw_url)
            if not parsed.scheme or not parsed.netloc:
                continue
            if parsed.scheme not in {"http", "https"}:
                continue
            origin = f"{parsed.scheme}://{parsed.netloc}"
            if origin in seen_origins:
                continue
            seen_origins.add(origin)
            try:
                await playwright.call_tool("browser_navigate", {"url": origin})
                await asyncio.sleep(0.2)
            except Exception as exc:
                logger.warning(f"[RECORDING] CDP navigation failed for {origin}: {exc}")
                continue
            result = await stop_recording(playwright)
            if result.get("success"):
                return result
        return {"success": False, "error": "not_active"}

    for index, tab in enumerate(list_result.tabs):
        success = await _select_tab_by_index(
            playwright, index, source=list_result.source, tab_info=tab
        )
        if not success:
            continue
        result = await stop_recording(playwright)
        if result.get("success"):
            return result

    return {"success": False, "error": "not_active"}


async def _list_tabs(playwright: Any) -> Dict[str, Any]:
    try:
        return await playwright.call_tool("browser_tabs", {"action": "list"})
    except Exception as exc:
        logger.warning(f"[RECORDING] Failed to list tabs: {exc}")
        return {"success": False, "error": str(exc)}


async def _extract_tab_urls_from_result(tabs_result: Dict[str, Any]) -> List[str]:
    urls: List[str] = []
    if isinstance(tabs_result, dict):
        if isinstance(tabs_result.get("tabs"), list):
            for tab in tabs_result["tabs"]:
                url = (tab or {}).get("url")
                if url:
                    urls.append(url)
        content = tabs_result.get("content") or ""
        if content and not urls:
            for line in content.splitlines():
                match = re.search(r'https?://[^\s\'"\]>]+', line)
                if match:
                    urls.append(match.group(0))
            if not urls:
                urls = re.findall(r'https?://[^\s\'"\]>]+', content)

    if urls:
        return urls

    # Fallback to CDP /json/list
    try:
        from .connection import get_open_tabs

        cdp_tabs = await get_open_tabs()
        return [url for url in (t.get("url") for t in cdp_tabs) if url]
    except Exception as exc:
        logger.warning(f"[RECORDING] CDP tab list failed: {exc}")
        return []


def _urls_match(target_url: str, current_url: str) -> bool:
    if not target_url or not current_url:
        return False
    try:
        target = urlparse(target_url)
        current = urlparse(current_url)
        if target.netloc and current.netloc:
            if target.netloc != current.netloc:
                return False
        if target.path and current.path.startswith(target.path):
            return True
    except Exception:
        pass
    return target_url in current_url


async def open_new_tab_for_recording(playwright: Any, url: str) -> Dict[str, Any]:
    """Open a new tab to the given URL, wait for stability, and select it."""
    if not url:
        return {"success": False, "error": "missing_url"}

    logger.info("[RECORDING] Using current tab for recording; navigating to start URL")
    try:
        await playwright.call_tool("browser_navigate", {"url": url})
    except Exception as exc:
        logger.warning(f"[RECORDING] Failed to navigate current tab: {exc}")
        return {"success": False, "error": "navigate_failed"}

    stable = await _wait_for_page_stable(playwright, timeout_ms=12000, stable_ms=2000)
    if not stable:
        logger.warning("[RECORDING] Page did not stabilize, proceeding anyway")

    if "linkedin.com" in url.lower():
        await _wait_for_linkedin_ready(playwright, timeout_ms=8000)

    return {
        "success": True,
        "index": None,
        "url": url,
        "attached_to_current": True,
        "stabilized": stable,
        "source": None,
    }


async def _get_current_url(playwright: Any) -> str:
    try:
        result = await playwright.call_tool(
            "browser_evaluate", {"function": "() => window.location.href"}
        )
        if isinstance(result, dict) and result.get("success"):
            content = _unwrap_mcp_content(result.get("content"))
            if isinstance(content, str):
                return content.strip()
    except Exception:
        return ""
    return ""


def _parse_tabs_from_response(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Parse tabs from MCP response, handling structured, JSON, and raw text formats."""
    # Check for structured tabs list
    if isinstance(result.get("tabs"), list):
        return result["tabs"]

    # Check for JSON string in content
    content = result.get("content")
    if isinstance(content, str):
        # Try JSON first
        try:
            parsed = json.loads(content)
            if isinstance(parsed, list):
                return parsed
            # Handle {"tabs": [...]} format in content
            if isinstance(parsed, dict) and isinstance(parsed.get("tabs"), list):
                return parsed["tabs"]
        except json.JSONDecodeError:
            pass

        # Fallback: extract URLs via regex from raw text
        urls = re.findall(r'https?://[^\s\'"\]>]+', content)
        if urls:
            logger.debug(
                f"[RECORDING] Extracted {len(urls)} URLs from raw text content"
            )
            return [{"url": url, "title": ""} for url in urls]

    return []


async def _get_tab_list(playwright: Any) -> TabListResult:
    """Get list of open tabs with fallback for different MCP tool names."""
    # Try browser_tab_list first (standard Playwright MCP)
    try:
        result = await playwright.call_tool("browser_tab_list", {})
        tabs = _parse_tabs_from_response(result)
        if tabs:
            logger.debug(f"[RECORDING] Got {len(tabs)} tabs from browser_tab_list")
            return TabListResult(tabs=tabs, source=TabSource.BROWSER_TAB_LIST)
    except Exception as e:
        logger.debug(f"[RECORDING] browser_tab_list failed: {e}")

    # Fallback to browser_tabs with action
    try:
        result = await playwright.call_tool("browser_tabs", {"action": "list"})
        tabs = _parse_tabs_from_response(result)
        if tabs:
            logger.debug(f"[RECORDING] Got {len(tabs)} tabs from browser_tabs")
            return TabListResult(tabs=tabs, source=TabSource.BROWSER_TABS)
    except Exception as e:
        logger.debug(f"[RECORDING] browser_tabs failed: {e}")

    # CDP fallback - preserve id field
    try:
        from .connection import get_open_tabs

        cdp_tabs = await get_open_tabs()
        tabs = [
            {
                "url": t.get("url"),
                "title": t.get("title"),
                "id": t.get("id"),
                "index": i,
            }
            for i, t in enumerate(cdp_tabs)
        ]
        logger.debug(f"[RECORDING] Got {len(tabs)} tabs from CDP")
        return TabListResult(tabs=tabs, source=TabSource.CDP)
    except Exception as e:
        logger.debug(f"[RECORDING] CDP fallback failed: {e}")
        return TabListResult(tabs=[], source=TabSource.CDP)


async def _get_tab_list_with_source(
    playwright: Any, preferred_source: TabSource
) -> TabListResult:
    """Try to get tab list using a specific source tool."""
    if preferred_source == TabSource.BROWSER_TAB_LIST:
        try:
            result = await playwright.call_tool("browser_tab_list", {})
            tabs = _parse_tabs_from_response(result)
            if tabs:
                return TabListResult(tabs=tabs, source=TabSource.BROWSER_TAB_LIST)
        except Exception:
            pass
    elif preferred_source == TabSource.BROWSER_TABS:
        try:
            result = await playwright.call_tool("browser_tabs", {"action": "list"})
            tabs = _parse_tabs_from_response(result)
            if tabs:
                return TabListResult(tabs=tabs, source=TabSource.BROWSER_TABS)
        except Exception:
            pass
    # Fall through to general fetch
    return await _get_tab_list(playwright)


async def _select_tab_by_index(
    playwright: Any,
    index: int,
    source: Optional[TabSource] = None,
    tab_info: Optional[Dict[str, Any]] = None,
) -> bool:
    """Select tab by index using tool matching the list source."""
    tab_desc = ""
    if tab_info:
        tab_desc = f" ({tab_info.get('title', 'untitled')[:20]})"

    # CDP source cannot be used for index-based selection
    if source == TabSource.CDP:
        logger.info(
            f"[RECORDING] CDP source is hints-only; skipping index selection for tab {index}{tab_desc}"
        )
        return False

    # Use source-aligned tool when possible
    if source == TabSource.BROWSER_TAB_LIST:
        try:
            result = await playwright.call_tool("browser_tab_select", {"index": index})
            if isinstance(result, dict) and result.get("success", True):
                logger.info(
                    f"[RECORDING] Selected tab {index}{tab_desc} via browser_tab_select"
                )
                return True
        except Exception:
            pass

    # Fallback to browser_tabs with action (only for non-CDP sources)
    try:
        result = await playwright.call_tool(
            "browser_tabs", {"action": "select", "index": index}
        )
        if isinstance(result, dict) and result.get("success", True):
            logger.info(f"[RECORDING] Selected tab {index}{tab_desc} via browser_tabs")
            return True
    except Exception:
        pass

    logger.warning(f"[RECORDING] Failed to select tab {index}{tab_desc}")
    return False


def _find_new_tab_index(before: List[Dict], after: List[Dict]) -> Optional[int]:
    """Find index of newly created tab by comparing before/after lists."""
    if len(after) <= len(before):
        return None

    # Build set of existing tab identifiers
    def get_tab_key(tab: Dict) -> str:
        # Prefer id/targetId for stable identification
        if tab.get("id"):
            return f"id:{tab['id']}"
        if tab.get("targetId"):
            return f"targetId:{tab['targetId']}"
        # Fall back to URL+title tuple
        return f"url:{tab.get('url', '')}|title:{tab.get('title', '')}"

    before_keys = {get_tab_key(t) for t in before}

    # Find tab in after that wasn't in before
    for index, tab in enumerate(after):
        key = get_tab_key(tab)
        if key not in before_keys:
            logger.info(
                f"[RECORDING] Found new tab at index {index}: {tab.get('title', 'untitled')[:30]} ({tab.get('url', '')[:50]})"
            )
            return index

    # No new tab found by ID diff, fall back to last position
    logger.warning("[RECORDING] No new tab found by ID diff, assuming last position")
    return len(after) - 1


async def _wait_for_page_stable(
    playwright: Any, timeout_ms: int = 10000, stable_ms: int = 1500
) -> bool:
    """
    Wait for page to be stable (no navigations/reloads) before proceeding.

    Args:
        playwright: Playwright client
        timeout_ms: Max time to wait overall
        stable_ms: How long the URL must remain unchanged to be considered stable

    Returns:
        True if page stabilized, False if timeout
    """
    import time

    start = time.time()
    last_url = ""
    last_url_time = 0.0

    while (time.time() - start) * 1000 < timeout_ms:
        try:
            result = await playwright.call_tool(
                "browser_evaluate",
                {
                    "function": "() => JSON.stringify({ url: window.location.href, readyState: document.readyState })"
                },
            )
            if isinstance(result, dict) and result.get("success"):
                content = result.get("content", "{}")
                state = _parse_json_from_content(content)
                if not state and isinstance(content, str):
                    if "complete" in content:
                        state["readyState"] = "complete"
                    url_match = re.search(r'https?://[^\s\'"}\]]+', content)
                    if url_match:
                        state["url"] = url_match.group(0)

                current_url = state.get("url", "")
                ready_state = state.get("readyState", "")

                # Reset stability timer if URL changed
                if current_url != last_url:
                    last_url = current_url
                    last_url_time = time.time()
                    logger.debug(
                        f"[RECORDING] Page URL changed: {current_url}, readyState: {ready_state}"
                    )

                # Check if stable long enough AND document is complete
                if (
                    ready_state == "complete"
                    and (time.time() - last_url_time) * 1000 >= stable_ms
                ):
                    logger.info(f"[RECORDING] Page stable at {current_url}")
                    return True

        except Exception as e:
            logger.warning(f"[RECORDING] Stability check error: {e}")

        await asyncio.sleep(0.3)

    logger.warning(f"[RECORDING] Page stability timeout after {timeout_ms}ms")
    return False


async def _wait_for_linkedin_ready(playwright: Any, timeout_ms: int = 8000) -> bool:
    """
    Wait for LinkedIn-specific DOM markers indicating the page is interactive.
    """
    import time

    start = time.time()

    markers_js = """
    () => {
        const markers = [
            document.querySelector('input[aria-label*="Search"]'),
            document.querySelector('[data-tracking-control-name="homepage-basic_intent-module"]'),
            document.querySelector('.jobs-search-box'),
            document.querySelector('[data-test-modal]'),
            document.querySelector('.scaffold-layout__main')
        ];
        return markers.some(m => m !== null);
    }
    """

    while (time.time() - start) * 1000 < timeout_ms:
        try:
            result = await playwright.call_tool(
                "browser_evaluate", {"function": markers_js}
            )
            if isinstance(result, dict) and result.get("success"):
                value = _content_to_bool(result.get("content", "false"))
                if value is True:
                    logger.info("[RECORDING] LinkedIn page markers detected")
                    return True
        except Exception:
            pass
        await asyncio.sleep(0.4)

    return False


async def _select_tab_by_url(playwright: Any, url: str) -> TabSelectResult:
    """Select tab by URL matching. Returns selection result."""
    list_result = await _get_tab_list(playwright)
    if not list_result.tabs:
        return TabSelectResult(index=None, navigated=False, source=list_result.source)

    # For CDP source, use tabs as URL hints only
    if list_result.source == TabSource.CDP:
        logger.info("[RECORDING] CDP source; using URL hints for navigation")
        # Check if any tab has matching URL
        for tab in list_result.tabs:
            if _urls_match(url, tab.get("url", "")):
                # Navigate to the URL directly instead of index selection
                await playwright.call_tool("browser_navigate", {"url": url})
                return TabSelectResult(
                    index=None, navigated=True, source=list_result.source
                )
        return TabSelectResult(index=None, navigated=False, source=list_result.source)

    # For Playwright sources, use index-based selection
    for index, tab in enumerate(list_result.tabs):
        success = await _select_tab_by_index(
            playwright, index, source=list_result.source, tab_info=tab
        )
        if not success:
            continue
        current = await _get_current_url(playwright)
        if _urls_match(url, current):
            return TabSelectResult(
                index=index, navigated=False, source=list_result.source
            )

    return TabSelectResult(index=None, navigated=False, source=list_result.source)


async def _get_tab_count(playwright: Any) -> int:
    try:
        from .connection import get_open_tabs

        cdp_tabs = await get_open_tabs()
        if cdp_tabs:
            return len(cdp_tabs)
    except Exception:
        pass

    tabs_result = await _list_tabs(playwright)
    urls = await _extract_tab_urls_from_result(tabs_result)
    if urls:
        return len(urls)
    return 1


def _selector_signature(selector: Dict[str, Any]) -> Tuple[str, ...]:
    return (
        selector.get("label", ""),
        selector.get("ariaLabel", ""),
        selector.get("name", ""),
        selector.get("placeholder", ""),
    )


def build_script_from_events(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    steps: List[Dict[str, Any]] = []
    last_input_index: Dict[Tuple[str, ...], int] = {}
    for event in events:
        etype = event.get("type")
        if etype == "click":
            selector = event.get("selector", {})
            steps.append(
                {
                    "action": "click",
                    "selector": {
                        "role": _normalize_text(selector.get("role")),
                        "text": _normalize_text(selector.get("text")),
                        "ariaLabel": _normalize_text(selector.get("ariaLabel")),
                        "title": _normalize_text(selector.get("title")),
                        "dataControlName": _normalize_text(
                            selector.get("dataControlName")
                        ),
                        "dataTest": _normalize_text(selector.get("dataTest")),
                    },
                }
            )
        elif etype in ("input", "select"):
            selector = event.get("selector", {})
            value = _replace_placeholders(_normalize_text(event.get("value", "")))
            action = "select" if etype == "select" else "type"
            step = {
                "action": action,
                "selector": {
                    "label": _normalize_text(selector.get("label")),
                    "ariaLabel": _normalize_text(selector.get("ariaLabel")),
                    "name": _normalize_text(selector.get("name")),
                    "placeholder": _normalize_text(selector.get("placeholder")),
                },
                "value": value,
            }
            signature = _selector_signature(step["selector"])
            if signature in last_input_index:
                steps[last_input_index[signature]] = step
            else:
                last_input_index[signature] = len(steps)
                steps.append(step)
        elif etype == "file_upload":
            selector = event.get("selector", {})
            placeholder = _infer_file_upload_placeholder(
                selector,
                _normalize_text(event.get("fileName", "")),
            )
            steps.append(
                {
                    "action": "upload_file",
                    "selector": {
                        "label": _normalize_text(selector.get("label")),
                        "ariaLabel": _normalize_text(selector.get("ariaLabel")),
                        "name": _normalize_text(selector.get("name")),
                        "placeholder": _normalize_text(selector.get("placeholder")),
                    },
                    "value": placeholder,
                    "file_name": _normalize_text(event.get("fileName", "")),
                }
            )
    return steps


def infer_anchors(steps: List[Dict[str, Any]]) -> List[str]:
    anchors = []
    for step in steps:
        sel = step.get("selector", {})
        text = sel.get("text") or sel.get("label") or sel.get("ariaLabel")
        if text and len(text) <= 40:
            anchors.append(text)
    return list(dict.fromkeys(anchors))[:3]


# ---------------------------------------------------------------------------
# TEACH-006: Auto-checkpoint inference
# ---------------------------------------------------------------------------

# Click text patterns that typically indicate submit-type actions
_SUBMIT_PATTERNS = re.compile(
    r"\b(submit|send|apply|confirm|save|post|publish|continue|next|done|finish|complete)\b",
    re.IGNORECASE,
)


def infer_checkpoints(
    steps: List[Dict[str, Any]],
    events: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Auto-infer checkpoint locations from recorded steps.

    Conservative default: only flag submit-type clicks and page-boundary
    transitions. Users can add more in the preview modal.

    Returns a list of checkpoint dicts:
        { "after_step": int, "name": str, "reason": str }
    """
    checkpoints: List[Dict[str, Any]] = []
    seen_names: set = set()

    for i, step in enumerate(steps):
        action = step.get("action", "")
        sel = step.get("selector", {})
        if not isinstance(sel, dict):
            sel = {}

        # 1. Submit-type click detection
        if action == "click":
            text = sel.get("text", "") or ""
            role = sel.get("role", "") or ""
            aria = sel.get("ariaLabel", "") or ""
            combined = f"{text} {aria}"

            if _SUBMIT_PATTERNS.search(combined) or role == "submit":
                name = _checkpoint_name(text or aria or "submit", seen_names)
                checkpoints.append(
                    {
                        "after_step": i,
                        "name": name,
                        "reason": "submit_click",
                    }
                )

        # 1b. File upload checkpoint candidate
        if action == "upload_file":
            label = (
                sel.get("label") or sel.get("ariaLabel") or sel.get("name") or "file"
            )
            name = _checkpoint_name(f"{label}_attached", seen_names)
            checkpoints.append(
                {
                    "after_step": i,
                    "name": name,
                    "reason": "file_upload",
                }
            )

    # 2. Page-boundary transitions from events (URL changes)
    if events:
        url_change_steps = _detect_url_change_steps(steps, events)
        for step_idx, from_url, to_url in url_change_steps:
            name = _checkpoint_name("page_transition", seen_names)
            checkpoints.append(
                {
                    "after_step": step_idx,
                    "name": name,
                    "reason": "url_change",
                }
            )

    # Sort by step index and deduplicate positions
    checkpoints.sort(key=lambda c: c["after_step"])
    return checkpoints


def _checkpoint_name(base: str, seen: set) -> str:
    """Generate a unique checkpoint name from base text."""
    # Sanitize: lowercase, replace spaces/special chars with underscore
    name = re.sub(r"[^a-z0-9]+", "_", base.lower()).strip("_")
    if not name:
        name = "checkpoint"
    # Truncate
    name = name[:30]
    # Deduplicate
    if name not in seen:
        seen.add(name)
        return name
    counter = 2
    while f"{name}_{counter}" in seen:
        counter += 1
    final = f"{name}_{counter}"
    seen.add(final)
    return final


def _detect_url_change_steps(
    steps: List[Dict[str, Any]],
    events: List[Dict[str, Any]],
) -> List[Tuple[int, str, str]]:
    """Detect URL changes between events and map them to step indices.

    Returns list of (step_index, from_url, to_url).
    """
    results = []
    prev_url = None
    # Map event indices to step indices (approximate: events -> steps is
    # many-to-one due to input deduplication, so we track click counts)
    step_idx = -1
    for event in events:
        etype = event.get("type")
        if etype in ("click", "input", "select"):
            step_idx += 1

        url = event.get("url") or event.get("metadata", {}).get("url")
        if url and prev_url and url != prev_url:
            # URL changed — the step that triggered this is the current one
            if step_idx >= 0 and step_idx < len(steps):
                results.append((step_idx, prev_url, url))
        if url:
            prev_url = url

    return results
