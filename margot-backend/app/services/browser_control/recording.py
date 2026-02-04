"""
Browser recording utilities for deterministic flows.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from urllib.parse import urlparse
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .user_config import USER_PROFILE

logger = logging.getLogger(__name__)


def _normalize_text(value: Optional[str]) -> str:
    return (value or "").strip()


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


async def start_recording(playwright: Any, flow_name: str) -> Dict[str, Any]:
    """Inject recording listeners into the page."""
    flow_name = flow_name or "easy_apply"
    js_template = """
() => {
  if (window.__margotRecorder && window.__margotRecorder.active) {
    return JSON.stringify({started: false, reason: "already_active"});
  }
  const events = [];
  const now = () => new Date().toISOString();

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
      dataTest: el.getAttribute("data-live-test-job-apply-button") || ""
    };
  };

  const onClick = (evt) => {
    const target = evt.target && evt.target.closest("button, a, [role='button'], input, select, textarea");
    if (!target) return;
    events.push({
      type: "click",
      timestamp: now(),
      selector: getClickMeta(target)
    });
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
    }
  };

  window.__margotRecorder = {
    active: true,
    events,
    flowName: __FLOW_NAME__,
    onClick,
    onChange
  };

  document.addEventListener("click", onClick, true);
  document.addEventListener("change", onChange, true);
  document.addEventListener("blur", onChange, true);

  return JSON.stringify({started: true});
}
"""
    js = js_template.replace("__FLOW_NAME__", json.dumps(flow_name))
    result = await playwright.call_tool("browser_evaluate", {"function": js})
    if not isinstance(result, dict) or not result.get("success"):
        return {"success": False, "error": "Failed to start recording"}
    return {"success": True, "flow_name": flow_name}


async def stop_recording(playwright: Any) -> Dict[str, Any]:
    """Stop recording and return events."""
    js = """
() => {
  const recorder = window.__margotRecorder;
  if (!recorder || !recorder.active) {
    return JSON.stringify({stopped: false, reason: "not_active"});
  }
  document.removeEventListener("click", recorder.onClick, true);
  document.removeEventListener("change", recorder.onChange, true);
  document.removeEventListener("blur", recorder.onChange, true);
  recorder.active = false;
  const events = recorder.events || [];
  const flowName = recorder.flowName || "easy_apply";
  window.__margotRecorder = null;
  return JSON.stringify({
    stopped: true,
    flowName,
    url: window.location.href,
    title: document.title,
    events
  });
}
"""
    result = await playwright.call_tool("browser_evaluate", {"function": js})
    if not isinstance(result, dict) or not result.get("success"):
        return {"success": False, "error": "Failed to stop recording"}
    content = result.get("content", "")
    try:
        payload = json.loads(content) if isinstance(content, str) else {}
    except json.JSONDecodeError:
        payload = {}
    if not payload.get("stopped"):
        return {"success": False, "error": payload.get("reason", "not_active")}
    events = payload.get("events", [])
    return {
        "success": True,
        "flow_name": payload.get("flowName") or "easy_apply",
        "events": events,
        "metadata": {
            "stopped_at": datetime.utcnow().isoformat(),
            "url": payload.get("url"),
            "title": payload.get("title")
        }
    }


async def stop_recording_any_tab(playwright: Any) -> Dict[str, Any]:
    """Stop recording, scanning other tabs if the current tab is not active."""
    result = await stop_recording(playwright)
    if result.get("success"):
        return result

    if result.get("error") != "not_active":
        return result

    tab_count = await _get_tab_count(playwright)
    for index in range(tab_count):
        try:
            await playwright.call_tool("browser_tabs", {"action": "select", "index": index})
        except Exception:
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
        return [t.get("url") for t in cdp_tabs if t.get("url")]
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
    """Open a new tab to the given URL and select it."""
    if not url:
        return {"success": False, "error": "missing_url"}

    js = f"() => window.open({json.dumps(url)}, '_blank')"
    result = await playwright.call_tool("browser_evaluate", {"function": js})
    if not isinstance(result, dict) or not result.get("success"):
        return {"success": False, "error": "open_tab_failed"}

    await asyncio.sleep(1.0)

    current_url = await _get_current_url(playwright)
    if _urls_match(url, current_url):
        return {"success": True, "index": None, "url": url, "attached_to_current": True}

    select_index = await _select_tab_by_url(playwright, url)
    if select_index is None:
        logger.warning("[RECORDING] Could not select recording tab; falling back to current tab.")
        # Try navigating current tab as a fallback
        await playwright.call_tool("browser_navigate", {"url": url})
        return {"success": True, "index": None, "url": url, "attached_to_current": True}

    await playwright.call_tool("browser_navigate", {"url": url})
    return {"success": True, "index": select_index, "url": url, "attached_to_current": False}


async def _get_current_url(playwright: Any) -> str:
    try:
        result = await playwright.call_tool("browser_evaluate", {"function": "() => window.location.href"})
        if isinstance(result, dict) and result.get("success"):
            return (result.get("content") or "").strip()
    except Exception:
        return ""
    return ""


async def _select_tab_by_url(playwright: Any, url: str) -> Optional[int]:
    tab_count = await _get_tab_count(playwright)
    if tab_count <= 0:
        return None

    for index in range(tab_count):
        try:
            await playwright.call_tool("browser_tabs", {"action": "select", "index": index})
        except Exception:
            continue
        current = await _get_current_url(playwright)
        if _urls_match(url, current):
            return index

    return None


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
            steps.append({
                "action": "click",
                "selector": {
                    "role": _normalize_text(selector.get("role")),
                    "text": _normalize_text(selector.get("text")),
                    "ariaLabel": _normalize_text(selector.get("ariaLabel")),
                    "title": _normalize_text(selector.get("title")),
                    "dataControlName": _normalize_text(selector.get("dataControlName")),
                    "dataTest": _normalize_text(selector.get("dataTest")),
                }
            })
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
                "value": value
            }
            signature = _selector_signature(step["selector"])
            if signature in last_input_index:
                steps[last_input_index[signature]] = step
            else:
                last_input_index[signature] = len(steps)
                steps.append(step)
    return steps


def infer_anchors(steps: List[Dict[str, Any]]) -> List[str]:
    anchors = []
    for step in steps:
        sel = step.get("selector", {})
        text = sel.get("text") or sel.get("label") or sel.get("ariaLabel")
        if text and len(text) <= 40:
            anchors.append(text)
    return list(dict.fromkeys(anchors))[:3]
