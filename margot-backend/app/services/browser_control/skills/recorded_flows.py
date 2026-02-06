"""
Helpers for managing deterministic recorded flows in browser skills.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

SKILLS_DIR = Path(__file__).parent
LINKEDIN_SKILL_PATH = SKILLS_DIR / "linkedin_apply.md"

SECTION_HEADER = "## Deterministic Flows (Recorded)"
SECTION_PATTERN = re.compile(
    r"## Deterministic Flows \(Recorded\)\s*\n```json\s*\n(.*?)\n```\s*\n",
    re.DOTALL | re.IGNORECASE
)


def _render_block(flows: Dict[str, Any]) -> str:
    payload = json.dumps(flows, indent=2)
    return f"{SECTION_HEADER}\n```json\n{payload}\n```\n"


def _find_section(content: str) -> Optional[Tuple[int, int, str]]:
    match = SECTION_PATTERN.search(content)
    if not match:
        return None
    return match.start(), match.end(), match.group(1)


def parse_recorded_flows_from_text(content: str) -> Dict[str, Any]:
    section = _find_section(content)
    if not section:
        return {}
    _, _, json_text = section
    try:
        payload = json.loads(json_text)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def update_recorded_flows_content(
    content: str,
    flow_name: str,
    anchors: list[str],
    steps: list[Dict[str, Any]]
) -> str:
    flow_name = flow_name or "easy_apply"
    section = _find_section(content)
    flows: Dict[str, Any] = {}
    if section:
        _, _, json_text = section
        try:
            payload = json.loads(json_text)
            if isinstance(payload, dict):
                flows = payload
        except json.JSONDecodeError:
            flows = {}

    flows[flow_name] = {
        "anchors": anchors,
        "steps": steps
    }

    block = _render_block(flows)
    if not section:
        separator = "\n" if content.endswith("\n") else "\n\n"
        return f"{content}{separator}{block}"

    start, end, _ = section
    return f"{content[:start]}{block}{content[end:]}"


def upsert_recorded_flow(
    flow_name: str,
    anchors: list[str],
    steps: list[Dict[str, Any]],
    skill_path: Optional[Path] = None
) -> Path:
    path = skill_path or LINKEDIN_SKILL_PATH
    content = path.read_text() if path.exists() else ""
    updated = update_recorded_flows_content(content, flow_name, anchors, steps)
    path.write_text(updated)
    return path


def load_recorded_flow_from_text(content: str, flow_name: str) -> Optional[Dict[str, Any]]:
    flows = parse_recorded_flows_from_text(content)
    return flows.get(flow_name) if isinstance(flows, dict) else None


def load_recorded_flow_from_file(flow_name: str, skill_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    path = skill_path or LINKEDIN_SKILL_PATH
    if not path.exists():
        return None
    content = path.read_text()
    return load_recorded_flow_from_text(content, flow_name)


def load_all_recorded_flows_from_file(skill_path: Path) -> Dict[str, Any]:
    """Read a skill file and return all recorded flows as a dict."""
    if not skill_path.exists():
        return {}
    return parse_recorded_flows_from_text(skill_path.read_text())


# ---------------------------------------------------------------------------
# BROWSER-018: Dynamic per-iteration flow selection
# ---------------------------------------------------------------------------

_PLACEHOLDER_RE = re.compile(r"^\{\{.*\}\}$")


def _normalize(text: str) -> str:
    """Lowercase + collapse whitespace for consistent matching."""
    return " ".join(text.lower().split())


@dataclass
class SelectionInfo:
    """Telemetry payload for flow selection decisions."""
    flow_name: Optional[str]
    score: int
    matched_anchors: List[str]
    skipped_anchors: List[str]
    scope: str
    reason: str  # "selected" | "no_match" | "scope_blocked" | "all_placeholders"
    order: int = 999  # BROWSER-020: chain ordering


def select_best_flow(
    flows: Dict[str, Any],
    page_content: str,
    modal_open: bool,
    resolve_placeholder: Optional[Callable[[str], str]] = None,
) -> Tuple[Optional[Tuple[str, Dict[str, Any]]], SelectionInfo]:
    """Pick the best matching recorded flow for the current page state.

    Args:
        flows: Dict of flow_name -> flow_dict (with ``anchors``, ``steps``,
               optional ``scope`` and ``priority`` fields).
        page_content: Current page accessibility snapshot text.
        modal_open: Whether a modal/dialog is currently detected.
        resolve_placeholder: Optional callback to resolve ``{{...}}`` anchors.
            When provided, placeholder anchors are resolved and matched against
            page content instead of being skipped.

    Returns:
        A tuple of ``(result, info)`` where *result* is either
        ``(flow_name, flow_dict)`` or ``None``, and *info* is a
        :class:`SelectionInfo` with telemetry.
    """
    if not flows:
        return None, SelectionInfo(
            flow_name=None, score=0, matched_anchors=[], skipped_anchors=[],
            scope="", reason="no_match",
        )

    normalized_content = _normalize(page_content or "")

    candidates: List[Tuple[str, Dict[str, Any], int, List[str], List[str], str]] = []

    for name, flow in flows.items():
        scope = (flow.get("scope") or "modal").lower()

        # Scope gating: modal-scoped flows require modal_open
        if scope == "modal" and not modal_open:
            continue

        anchors: List[str] = flow.get("anchors") or []
        matched: List[str] = []
        skipped: List[str] = []

        for anchor in anchors:
            if _PLACEHOLDER_RE.match(anchor.strip()):
                if resolve_placeholder is not None:
                    resolved = resolve_placeholder(anchor)
                    if resolved and resolved != anchor and _normalize(resolved) in normalized_content:
                        matched.append(anchor)
                    else:
                        skipped.append(anchor)
                else:
                    skipped.append(anchor)
                continue
            if _normalize(anchor) in normalized_content:
                matched.append(anchor)

        # Must have at least 1 non-placeholder anchor match
        if not matched:
            continue

        priority = flow.get("priority", 999)
        candidates.append((name, flow, len(matched), matched, skipped, scope))

    if not candidates:
        # Build reason from what we saw
        reason = "no_match"
        # Check if all flows were scope-blocked
        all_scope_blocked = True
        all_placeholders = True
        for name, flow in flows.items():
            scope = (flow.get("scope") or "modal").lower()
            if scope != "modal" or modal_open:
                all_scope_blocked = False
            anchors = flow.get("anchors") or []
            if any(not _PLACEHOLDER_RE.match(a.strip()) for a in anchors):
                all_placeholders = False

        if all_scope_blocked and not modal_open:
            reason = "scope_blocked"
        elif all_placeholders:
            reason = "all_placeholders"

        return None, SelectionInfo(
            flow_name=None, score=0, matched_anchors=[], skipped_anchors=[],
            scope="", reason=reason,
        )

    # Disambiguate: most anchor matches wins, then order (lower=earlier in chain),
    # then priority (lower=better), then dict insertion order (stable sort)
    candidates.sort(key=lambda c: (-c[2], flows[c[0]].get("order", 999), flows[c[0]].get("priority", 999)))
    best_name, best_flow, best_score, best_matched, best_skipped, best_scope = candidates[0]

    return (best_name, best_flow), SelectionInfo(
        flow_name=best_name,
        score=best_score,
        matched_anchors=best_matched,
        skipped_anchors=best_skipped,
        scope=best_scope,
        reason="selected",
        order=best_flow.get("order", 999),
    )
