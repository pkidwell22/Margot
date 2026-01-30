"""
Skills API Router

Endpoints for managing Agent Skills from the desktop app.
"""

import logging
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.services.skills_manager import (
    get_skills_manager,
    refresh_skills,
    SkillsManager,
    SkillValidationError
)
from app.services.skills import AgentType
from app.services.skills_selector import select_skills

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/skills", tags=["skills"])


# Request/Response Models

class SkillSummary(BaseModel):
    """Summary of a skill for list responses."""
    name: str
    description: str
    path: str
    last_modified: Optional[str] = None
    has_scripts: bool = False
    has_references: bool = False
    # V2 fields
    agent_types: Optional[List[str]] = None
    triggers: Optional[List[str]] = None
    domains: Optional[List[str]] = None
    url_patterns: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    max_context_tokens: Optional[int] = None


class SkillDetail(BaseModel):
    """Full skill details including content."""
    name: str
    description: str
    path: str
    content: str
    last_modified: Optional[str] = None
    has_scripts: bool = False
    has_references: bool = False
    scripts: Dict[str, str] = Field(default_factory=dict)
    references: Dict[str, str] = Field(default_factory=dict)


class SkillUpdateRequest(BaseModel):
    """Request body for updating a skill."""
    content: str = Field(
        description="Full SKILL.md content including frontmatter"
    )


class SkillCreateRequest(BaseModel):
    """Request body for creating a new skill."""
    name: str = Field(
        description="Skill name (lowercase, hyphen-case)",
        pattern=r'^[a-z][a-z0-9-]*$'
    )
    description: str = Field(
        description="Skill description (max 1024 chars)",
        max_length=1024
    )
    content: str = Field(
        default="",
        description="Initial markdown content (body only, frontmatter generated)"
    )


class RefreshResponse(BaseModel):
    """Response from refresh endpoint."""
    success: bool
    skills_count: int
    skill_names: List[str]


# V2 Debug Select Models

class DebugSelectRequest(BaseModel):
    """Request body for debug skill selection."""
    task: str = Field(description="The task description")
    url: Optional[str] = Field(default=None, description="Optional current URL")
    agent_type: str = Field(default="coordinator", description="Agent type: browser, coordinator, desktop, research")
    budget_tokens: int = Field(default=2000, description="Token budget for skill selection")
    max_skills: int = Field(default=3, description="Maximum skills to select")
    include_content: bool = Field(default=False, description="Whether to include skill content in response")


class MatchReasonResponse(BaseModel):
    """A single match reason in debug output."""
    kind: str
    weight: int
    detail: str


class SkillCandidateResponse(BaseModel):
    """A skill candidate in debug output."""
    name: str
    description: Optional[str] = None
    score: int
    reasons: List[MatchReasonResponse]
    allowed_tools: Optional[List[str]] = None
    max_context_tokens: Optional[int] = None


class SelectedSkillResponse(BaseModel):
    """A selected skill in debug output."""
    name: str
    score: int
    reasons: List[MatchReasonResponse]
    allowed_tools: Optional[List[str]] = None
    content_length: int
    truncated: bool = False


class DebugSelectResponse(BaseModel):
    """Response from debug skill selection."""
    task: str
    url: Optional[str]
    agent_type: str
    budget_tokens: int
    remaining_budget: int
    selected: List[SelectedSkillResponse]
    candidates: List[SkillCandidateResponse]
    total_skills_discovered: int
    skills_matching_agent_type: int


# Endpoints

@router.get("", response_model=List[SkillSummary])
async def list_skills(
    agent_type: Optional[str] = Query(default=None, description="Filter by agent type")
) -> List[SkillSummary]:
    """
    List all available skills.

    Returns summary information for each discovered skill.
    Optionally filter by agent type.
    """
    logger.info(f"[SKILLS_API] Listing skills (agent_type={agent_type})")

    skills_manager = get_skills_manager()
    skills_list = skills_manager.list_skills()

    # Filter by agent type if specified
    if agent_type:
        agent_type_lower = agent_type.lower()
        skills_list = [
            s for s in skills_list
            if s.get("agent_types") is None  # Include unspecified
            or agent_type_lower in [at.lower() for at in s.get("agent_types", [])]
        ]

    return [
        SkillSummary(
            name=s["name"],
            description=s["description"],
            path=s["path"],
            last_modified=s.get("last_modified"),
            has_scripts=s.get("has_scripts", False),
            has_references=s.get("has_references", False),
            # V2 fields
            agent_types=s.get("agent_types"),
            triggers=s.get("triggers"),
            domains=s.get("domains"),
            url_patterns=s.get("url_patterns"),
            tags=s.get("tags"),
            max_context_tokens=s.get("max_context_tokens"),
        )
        for s in skills_list
    ]


@router.get("/{skill_name}", response_model=SkillDetail)
async def get_skill(
    skill_name: str,
    include_resources: bool = False
) -> SkillDetail:
    """
    Get full details for a specific skill.

    Args:
        skill_name: Name of the skill
        include_resources: Whether to include scripts and references

    Returns:
        Full skill details including content
    """
    logger.info(f"[SKILLS_API] Getting skill: {skill_name}")

    skills_manager = get_skills_manager()

    if skill_name not in skills_manager.skills:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill '{skill_name}' not found"
        )

    try:
        loaded = skills_manager.load_skill(skill_name, include_resources=include_resources)
        metadata = loaded.metadata

        return SkillDetail(
            name=metadata.name,
            description=metadata.description,
            path=str(metadata.path),
            content=loaded.content,
            last_modified=metadata.last_modified.isoformat() if metadata.last_modified else None,
            has_scripts=metadata.has_scripts,
            has_references=metadata.has_references,
            scripts=loaded.scripts if include_resources else {},
            references=loaded.references if include_resources else {}
        )

    except Exception as e:
        logger.error(f"[SKILLS_API] Error loading skill '{skill_name}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("/{skill_name}")
async def update_skill(
    skill_name: str,
    request: SkillUpdateRequest
) -> Dict[str, Any]:
    """
    Update a skill's SKILL.md content.

    The content should include full SKILL.md format with frontmatter.
    This enables surgical modifications from the desktop app.

    Args:
        skill_name: Name of the skill to update
        request: New content for SKILL.md

    Returns:
        Success status and updated metadata
    """
    logger.info(f"[SKILLS_API] Updating skill: {skill_name}")

    skills_manager = get_skills_manager()

    if skill_name not in skills_manager.skills:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill '{skill_name}' not found"
        )

    metadata = skills_manager.skills[skill_name]
    skill_md_path = metadata.path / "SKILL.md"

    try:
        # Validate the new content before writing
        frontmatter_match = re.match(
            r'^---\s*\n(.*?)\n---\s*\n',
            request.content,
            re.DOTALL
        )

        if not frontmatter_match:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Content must start with YAML frontmatter (--- delimiters)"
            )

        frontmatter = yaml.safe_load(frontmatter_match.group(1))

        if frontmatter.get("name") != skill_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Frontmatter name must match skill name: {skill_name}"
            )

        # Write the updated content
        skill_md_path.write_text(request.content, encoding="utf-8")

        # Invalidate cache and rediscover
        skills_manager.invalidate_cache(skill_name)
        skills_manager.discover_skills()

        # Return updated metadata
        updated = skills_manager.skills.get(skill_name)

        return {
            "success": True,
            "skill_name": skill_name,
            "message": "Skill updated successfully",
            "last_modified": updated.last_modified.isoformat() if updated else None
        }

    except HTTPException:
        raise
    except yaml.YAMLError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid YAML in frontmatter: {e}"
        )
    except Exception as e:
        logger.error(f"[SKILLS_API] Error updating skill '{skill_name}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_skill(request: SkillCreateRequest) -> Dict[str, Any]:
    """
    Create a new skill.

    Creates the skill directory and SKILL.md file with the provided
    name, description, and optional content.

    Args:
        request: Skill creation parameters

    Returns:
        Created skill metadata
    """
    logger.info(f"[SKILLS_API] Creating skill: {request.name}")

    skills_manager = get_skills_manager()

    # Check if skill already exists
    if request.name in skills_manager.skills:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Skill '{request.name}' already exists"
        )

    skill_dir = skills_manager.skills_dir / request.name

    try:
        # Create skill directory
        skill_dir.mkdir(parents=True, exist_ok=False)

        # Generate SKILL.md content
        skill_content = f"""---
name: {request.name}
description: {request.description}
---

# {request.name.replace('-', ' ').title()}

{request.content if request.content else "Add your skill instructions here."}
"""

        # Write SKILL.md
        skill_md_path = skill_dir / "SKILL.md"
        skill_md_path.write_text(skill_content, encoding="utf-8")

        # Create optional subdirectories
        (skill_dir / "scripts").mkdir(exist_ok=True)
        (skill_dir / "references").mkdir(exist_ok=True)

        # Rediscover skills
        skills_manager.discover_skills()

        return {
            "success": True,
            "skill_name": request.name,
            "path": str(skill_dir),
            "message": "Skill created successfully"
        }

    except FileExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Directory for skill '{request.name}' already exists"
        )
    except Exception as e:
        logger.error(f"[SKILLS_API] Error creating skill '{request.name}': {e}")
        # Clean up on failure
        if skill_dir.exists():
            shutil.rmtree(skill_dir)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.delete("/{skill_name}")
async def delete_skill(skill_name: str) -> Dict[str, Any]:
    """
    Delete a skill.

    Removes the skill directory and all its contents.

    Args:
        skill_name: Name of the skill to delete

    Returns:
        Deletion confirmation
    """
    logger.info(f"[SKILLS_API] Deleting skill: {skill_name}")

    skills_manager = get_skills_manager()

    if skill_name not in skills_manager.skills:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill '{skill_name}' not found"
        )

    try:
        metadata = skills_manager.skills[skill_name]
        skill_dir = metadata.path

        # Remove the directory
        shutil.rmtree(skill_dir)

        # Invalidate cache and rediscover
        skills_manager.invalidate_cache(skill_name)
        skills_manager.discover_skills()

        return {
            "success": True,
            "skill_name": skill_name,
            "message": "Skill deleted successfully"
        }

    except Exception as e:
        logger.error(f"[SKILLS_API] Error deleting skill '{skill_name}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("/refresh", response_model=RefreshResponse)
async def refresh_all_skills() -> RefreshResponse:
    """
    Refresh skill discovery.

    Rescans the skills directory and updates the available skills list.
    Call this after manually adding or modifying skills.

    Returns:
        Refresh status with updated skill count
    """
    logger.info("[SKILLS_API] Refreshing skills")

    try:
        skills = refresh_skills()

        return RefreshResponse(
            success=True,
            skills_count=len(skills),
            skill_names=list(skills.keys())
        )

    except Exception as e:
        logger.error(f"[SKILLS_API] Error refreshing skills: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{skill_name}/raw")
async def get_skill_raw(skill_name: str) -> Dict[str, str]:
    """
    Get raw SKILL.md content for editing.

    Returns the complete SKILL.md file content including frontmatter,
    suitable for editing in the desktop app.

    Args:
        skill_name: Name of the skill

    Returns:
        Raw file content
    """
    logger.info(f"[SKILLS_API] Getting raw content for: {skill_name}")

    skills_manager = get_skills_manager()

    if skill_name not in skills_manager.skills:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill '{skill_name}' not found"
        )

    metadata = skills_manager.skills[skill_name]
    skill_md_path = metadata.path / "SKILL.md"

    try:
        content = skill_md_path.read_text(encoding="utf-8")
        return {"content": content}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# V2 Debug Select Endpoints

@router.post("/debug-select", response_model=DebugSelectResponse)
async def debug_select_skills(request: DebugSelectRequest) -> DebugSelectResponse:
    """
    Debug skill selection for a given task and URL.

    Returns detailed scoring information for all skills, including:
    - Which skills were selected and why
    - All candidate skills with their scores
    - Match reasons for each skill

    This endpoint is useful for debugging and tuning skill selection.
    """
    logger.info(f"[SKILLS_API] Debug select: task='{request.task[:50]}...' agent={request.agent_type}")

    try:
        # Parse agent type
        agent_type = AgentType.from_string(request.agent_type)
        if not agent_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid agent_type: {request.agent_type}. Must be one of: browser, coordinator, desktop, research"
            )

        # Run skill selection
        result = select_skills(
            task=request.task,
            url=request.url,
            agent_type=agent_type,
            budget_tokens=request.budget_tokens,
            max_skills=request.max_skills,
            include_content=request.include_content,
            include_zero_score=True,  # Include all candidates for debug
        )

        # Get total counts
        skills_manager = get_skills_manager()
        total_skills = len(skills_manager.skills)
        matching_agent_type = len(skills_manager.list_skills_for_agent(request.agent_type))

        # Build response
        selected = [
            SelectedSkillResponse(
                name=s.name,
                score=s.score,
                reasons=[
                    MatchReasonResponse(kind=r.kind, weight=r.weight, detail=r.detail)
                    for r in s.reasons
                ],
                allowed_tools=s.allowed_tools,
                content_length=len(s.content) if hasattr(s, 'content') else 0,
                truncated=s.truncated,
            )
            for s in result.selected
        ]

        candidates = [
            SkillCandidateResponse(
                name=c.name,
                description=skills_manager.skills.get(c.name, {}).description if c.name in skills_manager.skills else None,
                score=c.score,
                reasons=[
                    MatchReasonResponse(kind=r.kind, weight=r.weight, detail=r.detail)
                    for r in c.reasons
                ],
                allowed_tools=c.allowed_tools,
                max_context_tokens=c.max_context_tokens,
            )
            for c in result.candidates
        ]

        return DebugSelectResponse(
            task=result.task,
            url=result.url,
            agent_type=result.agent_type.value,
            budget_tokens=result.budget_tokens,
            remaining_budget=result.remaining_budget,
            selected=selected,
            candidates=candidates,
            total_skills_discovered=total_skills,
            skills_matching_agent_type=matching_agent_type,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[SKILLS_API] Error in debug select: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/debug-select", response_model=DebugSelectResponse)
async def debug_select_skills_get(
    task: str = Query(description="The task description"),
    url: Optional[str] = Query(default=None, description="Optional current URL"),
    agent_type: str = Query(default="coordinator", description="Agent type"),
    budget_tokens: int = Query(default=2000, description="Token budget"),
    max_skills: int = Query(default=3, description="Maximum skills to select"),
) -> DebugSelectResponse:
    """
    Browser-friendly GET endpoint for debug skill selection.

    Same as POST /debug-select but accessible via query parameters.
    """
    request = DebugSelectRequest(
        task=task,
        url=url,
        agent_type=agent_type,
        budget_tokens=budget_tokens,
        max_skills=max_skills,
        include_content=False,  # GET doesn't include content by default
    )
    return await debug_select_skills(request)
