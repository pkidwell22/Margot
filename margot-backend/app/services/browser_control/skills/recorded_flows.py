"""
Helpers for managing deterministic recorded flows in browser skills.

Storage precedence (TEACH-004):
  1. Canonical JSON: {skill_dir}/flows/{flow_name}.json
  2. Markdown fallback: ## Deterministic Flows (Recorded) in SKILL.md
  3. No flow

Writes go to JSON first, then re-render the markdown block in SKILL.md.
Version archive lives at {skill_dir}/flows/versions/{flow_name}_v{N}.json.
"""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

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
    flow_data = {"anchors": anchors, "steps": steps}

    # TEACH-004: Write to JSON first, then re-render markdown
    json_path, archived_version = save_flow_json(
        path, flow_name, flow_data, archive_previous=True
    )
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
# TEACH-004: JSON-first flow storage with versioning
# ---------------------------------------------------------------------------


def _flows_dir(skill_path: Path) -> Path:
    """Return the flows/ directory adjacent to a skill file."""
    return skill_path.parent / "flows"


def _versions_dir(skill_path: Path) -> Path:
    """Return the flows/versions/ directory."""
    return _flows_dir(skill_path) / "versions"


def _flow_json_path(skill_path: Path, flow_name: str) -> Path:
    return _flows_dir(skill_path) / f"{flow_name}.json"


def _atomic_write_json(path: Path, data: Any) -> None:
    """Write JSON atomically via temp-file + rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, str(path))
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _next_version_number(skill_path: Path, flow_name: str) -> int:
    """Determine the next version number for a flow."""
    vdir = _versions_dir(skill_path)
    if not vdir.exists():
        return 1
    existing = sorted(vdir.glob(f"{flow_name}_v*.json"))
    if not existing:
        return 1
    # Extract max version number
    max_v = 0
    for p in existing:
        stem = p.stem  # e.g. "upwork_apply_v3"
        parts = stem.rsplit("_v", 1)
        if len(parts) == 2:
            try:
                max_v = max(max_v, int(parts[1]))
            except ValueError:
                pass
    return max_v + 1


def archive_flow_version(
    skill_path: Path,
    flow_name: str,
    flow_data: Dict[str, Any],
    reason: str = "overwrite",
) -> Optional[int]:
    """Archive current flow data to versions/ before overwrite.

    Returns the archived version number, or None if nothing to archive.
    """
    version = _next_version_number(skill_path, flow_name)
    vdir = _versions_dir(skill_path)
    archive = {
        "flow_name": flow_name,
        "version": version,
        "archived_at": datetime.now(timezone.utc).isoformat(),
        "archived_reason": reason,
        "data": flow_data,
    }
    archive_path = vdir / f"{flow_name}_v{version}.json"
    _atomic_write_json(archive_path, archive)
    logger.info(f"[FLOWS] Archived {flow_name} as v{version}")
    return version


def save_flow_json(
    skill_path: Path,
    flow_name: str,
    flow_data: Dict[str, Any],
    archive_previous: bool = True,
) -> Tuple[Path, Optional[int]]:
    """Save flow to canonical JSON, optionally archiving previous version.

    Also re-renders the markdown block in the skill file.

    Returns (json_path, archived_version_or_None).
    """
    json_path = _flow_json_path(skill_path, flow_name)
    archived_version = None

    # Archive existing if present
    if archive_previous and json_path.exists():
        try:
            existing = json.loads(json_path.read_text())
            archived_version = archive_flow_version(skill_path, flow_name, existing)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning(f"[FLOWS] Failed to archive {flow_name}: {exc}")

    # Write canonical JSON
    _atomic_write_json(json_path, flow_data)

    # Re-render markdown block in skill file
    _regenerate_skill_markdown(skill_path)

    return json_path, archived_version


def load_flow_json(skill_path: Path, flow_name: str) -> Optional[Dict[str, Any]]:
    """Load a single flow from canonical JSON."""
    json_path = _flow_json_path(skill_path, flow_name)
    if not json_path.exists():
        return None
    try:
        return json.loads(json_path.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def load_all_flows_json(skill_path: Path) -> Dict[str, Any]:
    """Load all flows from the flows/ directory as a dict."""
    fdir = _flows_dir(skill_path)
    if not fdir.exists():
        return {}
    flows: Dict[str, Any] = {}
    for json_file in sorted(fdir.glob("*.json")):
        try:
            data = json.loads(json_file.read_text())
            flows[json_file.stem] = data
        except (json.JSONDecodeError, OSError):
            continue
    return flows


def load_flows_with_precedence(skill_path: Path) -> Dict[str, Any]:
    """Load flows with JSON -> markdown precedence.

    1. If flows/ directory has JSON files, use them (canonical)
    2. Else fall back to parsing markdown (one-time migration eligible)
    3. Empty dict if neither exists
    """
    # Try canonical JSON first
    json_flows = load_all_flows_json(skill_path)
    if json_flows:
        return json_flows

    # Markdown fallback
    if skill_path.exists():
        md_flows = parse_recorded_flows_from_text(skill_path.read_text())
        if md_flows:
            logger.info(
                f"[FLOWS] Loaded {len(md_flows)} flow(s) from markdown fallback "
                f"in {skill_path.name}"
            )
            return md_flows

    return {}


def migrate_markdown_to_json(skill_path: Path) -> int:
    """One-time migration: extract flows from markdown into JSON sidecars.

    Returns the number of flows migrated.
    """
    if not skill_path.exists():
        return 0

    md_flows = parse_recorded_flows_from_text(skill_path.read_text())
    if not md_flows:
        return 0

    # Skip if JSON files already exist
    fdir = _flows_dir(skill_path)
    if fdir.exists() and any(fdir.glob("*.json")):
        return 0

    migrated = 0
    for name, data in md_flows.items():
        json_path = _flow_json_path(skill_path, name)
        _atomic_write_json(json_path, data)
        migrated += 1
        logger.info(f"[FLOWS] Migrated flow '{name}' to {json_path}")

    return migrated


def list_flow_versions(skill_path: Path, flow_name: str) -> List[Dict[str, Any]]:
    """List available versions for a flow."""
    vdir = _versions_dir(skill_path)
    if not vdir.exists():
        return []

    versions = []
    for p in sorted(vdir.glob(f"{flow_name}_v*.json")):
        try:
            data = json.loads(p.read_text())
            versions.append({
                "version": data.get("version"),
                "archived_at": data.get("archived_at"),
                "archived_reason": data.get("archived_reason"),
            })
        except (json.JSONDecodeError, OSError):
            continue
    return versions


def rollback_flow(
    skill_path: Path,
    flow_name: str,
    target_version: int,
) -> Optional[Dict[str, Any]]:
    """Rollback a flow to a previous version.

    Archives current as a new version, then restores target version.
    Returns the restored flow data, or None if target version not found.
    """
    vdir = _versions_dir(skill_path)
    target_path = vdir / f"{flow_name}_v{target_version}.json"
    if not target_path.exists():
        return None

    try:
        archive_data = json.loads(target_path.read_text())
        restored_flow = archive_data.get("data")
        if not restored_flow:
            return None
    except (json.JSONDecodeError, OSError):
        return None

    # Archive current before restoring
    save_flow_json(skill_path, flow_name, restored_flow, archive_previous=True)
    return restored_flow


def _regenerate_skill_markdown(skill_path: Path) -> None:
    """Re-render the ## Deterministic Flows (Recorded) block from JSON files."""
    flows = load_all_flows_json(skill_path)
    if not flows and not skill_path.exists():
        return

    content = skill_path.read_text() if skill_path.exists() else ""
    block = _render_block(flows) if flows else ""

    section = _find_section(content)
    if section:
        start, end, _ = section
        if flows:
            updated = f"{content[:start]}{block}{content[end:]}"
        else:
            # Remove the section entirely if no flows
            updated = f"{content[:start]}{content[end:]}"
    elif flows:
        separator = "\n" if content.endswith("\n") else "\n\n"
        updated = f"{content}{separator}{block}"
    else:
        return  # Nothing to do

    skill_path.write_text(updated)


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
