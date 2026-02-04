"""
Helpers for managing deterministic recorded flows in LinkedIn skills.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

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
