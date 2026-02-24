"""
Generated skills API router (LOBSTER-05).

REST endpoints for listing, viewing, deleting, and testing generated skills.
"""

import logging
from fastapi import APIRouter, HTTPException
from typing import Optional

from app.services.skill_registry import list_all, get_skill, invalidate
from app.services.skill_generator import SkillGenerator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/generated-skills", tags=["Generated Skills"])


@router.get("")
async def list_generated_skills():
    """List all generated skills."""
    return {"skills": list_all()}


@router.get("/{name}")
async def get_generated_skill(name: str):
    """Get details + source for a specific skill."""
    skill = get_skill(name)
    if not skill:
        raise HTTPException(status_code=404, detail=f"Skill '{name}' not found")

    # Include source code if available
    from pathlib import Path

    skill_dir = Path(__file__).parent.parent.parent / "generated_skills" / name
    source = None
    if (skill_dir / "skill.py").exists():
        source = (skill_dir / "skill.py").read_text()

    return {"skill": skill, "source": source}


@router.delete("/{name}")
async def delete_generated_skill(name: str):
    """Delete a skill from disk and registry."""
    generator = SkillGenerator()
    deleted = generator.delete_skill(name)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Skill '{name}' not found")

    invalidate(name)
    return {"success": True, "message": f"Skill '{name}' deleted"}


@router.post("/candidates/{candidate_id}/validate")
async def validate_candidate(candidate_id: str, trace_id: Optional[str] = None):
    """Validate a quarantined candidate through the full chain."""
    from app.services.candidate_validation import CandidateValidationService

    svc = CandidateValidationService()
    result = await svc.validate_candidate(candidate_id, trace_id=trace_id)
    if result.get("error_type") == "not_found":
        raise HTTPException(status_code=404, detail=result.get("error"))
    if result.get("error_type") == "invalid_input":
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/{name}/test")
async def test_generated_skill(name: str):
    """Re-run tests for a generated skill."""
    from pathlib import Path

    skill_dir = Path(__file__).parent.parent.parent / "generated_skills" / name
    if not skill_dir.exists():
        raise HTTPException(status_code=404, detail=f"Skill '{name}' not found")

    generator = SkillGenerator()
    result = await generator._run_tests(skill_dir)
    return {
        "skill_name": name,
        "passed": result["passed"],
        "output": result["output"][:1000],
    }
