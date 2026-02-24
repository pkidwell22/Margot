"""Flow management REST endpoints (TEACH-004)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.browser_control.skills.recorded_flows import (
    list_flow_versions,
    load_all_flows_json,
    load_flows_with_precedence,
    rollback_flow,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/skills", tags=["flows"])


def _resolve_skill_path(skill_name: str) -> Optional[Path]:
    """Resolve skill file path from name."""
    try:
        from app.services.skills_manager import get_skills_manager

        manager = get_skills_manager()
        for variant in [
            skill_name,
            skill_name.replace("_", "-"),
            skill_name.replace("-", "_"),
        ]:
            metadata = manager.get_skill(variant)
            if metadata and metadata.path:
                skill_md = metadata.path / "SKILL.md"
                if skill_md.exists():
                    return skill_md
    except Exception:
        pass

    # Legacy fallback
    from app.services.browser_control.skills.recorded_flows import SKILLS_DIR

    legacy = SKILLS_DIR / f"{skill_name.replace('-', '_')}.md"
    if legacy.exists():
        return legacy
    return None


@router.get("/{skill_name}/flows")
async def list_flows(skill_name: str) -> Dict[str, Any]:
    """List all flows for a skill with version history."""
    skill_path = _resolve_skill_path(skill_name)
    if not skill_path:
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")

    flows = load_flows_with_precedence(skill_path)
    result: Dict[str, Any] = {}

    for name, data in flows.items():
        versions = list_flow_versions(skill_path, name)
        result[name] = {
            **data,
            "version": len(versions) + 1,
            "versions_available": [v["version"] for v in versions],
        }

    return {"skill_name": skill_name, "flows": result}


class RollbackRequest(BaseModel):
    user_id: str
    version: int


@router.post("/{skill_name}/flows/{flow_name}/rollback")
async def rollback(
    skill_name: str,
    flow_name: str,
    body: RollbackRequest,
) -> Dict[str, Any]:
    """Rollback a flow to a previous version."""
    skill_path = _resolve_skill_path(skill_name)
    if not skill_path:
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")

    flows = load_flows_with_precedence(skill_path)
    active_flow = flows.get(flow_name)
    if active_flow is None:
        raise HTTPException(
            status_code=404,
            detail=f"Flow '{flow_name}' not found in skill '{skill_name}'",
        )

    owner_user_id = (
        active_flow.get("owner_user_id") if isinstance(active_flow, dict) else None
    )
    if owner_user_id and owner_user_id != body.user_id:
        raise HTTPException(status_code=403, detail="session_ownership_mismatch")

    restored = rollback_flow(skill_path, flow_name, body.version)
    if restored is None:
        raise HTTPException(
            status_code=404,
            detail=f"Version {body.version} not found for flow '{flow_name}'",
        )

    versions = list_flow_versions(skill_path, flow_name)
    current_version = max((v["version"] for v in versions), default=1)

    return {
        "success": True,
        "restored_version": body.version,
        "current_version_archived_as": current_version,
    }
