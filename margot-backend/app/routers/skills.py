"""
Skills API Router

Endpoints for managing Agent Skills from the desktop app.
"""

import logging
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import yaml
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator, model_validator

from app.services.skills_manager import (
    get_skills_manager,
    refresh_skills,
    SkillsManager,
    SkillValidationError,
)
from app.services.skills import AgentType, get_thresholds, AGENT_THRESHOLDS
from app.services.skills_selector import (
    select_skills,
    score_all_candidates,
    partition_skills,
)
from app.config import settings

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
    homepage: Optional[str] = None
    primary_env: Optional[str] = None
    requires: Optional[Dict[str, List[str]]] = None
    install: Optional[List[Dict[str, Any]]] = None
    required_context: Optional[List[str]] = None
    success_criteria: Optional[str] = None
    # V2 fields
    agent_types: Optional[List[str]] = None
    triggers: Optional[List[str]] = None
    domains: Optional[List[str]] = None
    url_patterns: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    max_context_tokens: Optional[int] = None
    archetype: Optional[str] = None
    force_inject_phrases: Optional[List[str]] = None
    slash_commands: Optional[List[str]] = None
    ui: Optional[Dict[str, str]] = None
    # Partitioning flags
    force_inject: bool = False
    available_only: bool = False
    # Canonical inventory fields (LOBSTER2-001)
    source: Optional[str] = None
    source_type: Optional[str] = None
    source_path: Optional[str] = None
    resolved_via: Optional[str] = None
    inventory_version: Optional[int] = None
    inventory_hash: Optional[str] = None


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
    allowed_tools: Optional[List[str]] = None
    license: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    homepage: Optional[str] = None
    primary_env: Optional[str] = None
    requires: Optional[Dict[str, List[str]]] = None
    install: Optional[List[Dict[str, Any]]] = None
    agent_types: Optional[List[str]] = None
    triggers: Optional[List[str]] = None
    domains: Optional[List[str]] = None
    url_patterns: Optional[List[str]] = None
    required_context: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    max_context_tokens: Optional[int] = None
    success_criteria: Optional[str] = None
    archetype: Optional[str] = None
    force_inject_phrases: Optional[List[str]] = None
    slash_commands: Optional[List[str]] = None
    ui: Optional[Dict[str, str]] = None
    force_inject: bool = False
    available_only: bool = False


class SkillUiConfig(BaseModel):
    """Optional UI metadata for frontend rendering."""

    icon: Optional[str] = None
    color: Optional[str] = None
    summary: Optional[str] = None


class SkillUpdateRequest(BaseModel):
    """Request body for updating a skill."""

    content: str = Field(description="Full SKILL.md content including frontmatter")


class SkillCreateRequest(BaseModel):
    """Request body for creating a new skill."""

    name: str = Field(
        description="Skill name (lowercase, hyphen-case)", pattern=r"^[a-z][a-z0-9-]*$"
    )
    description: str = Field(
        description="Skill description (max 1024 chars)", max_length=1024
    )
    content: str = Field(
        default="",
        description="Initial markdown content (body only, frontmatter generated)",
    )
    archetype: Optional[Literal["regular", "browser", "marketing", "email_labels"]] = (
        None
    )
    ui: Optional[SkillUiConfig] = None
    agent_types: Optional[List[str]] = None
    triggers: Optional[List[str]] = None
    domains: Optional[List[str]] = None
    url_patterns: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    allowed_tools: Optional[List[str]] = None
    force_inject_phrases: Optional[List[str]] = None
    slash_commands: Optional[List[str]] = None
    max_context_tokens: Optional[int] = None
    success_criteria: Optional[str] = Field(default=None, max_length=1024)
    force_inject: bool = False
    available_only: bool = False

    @model_validator(mode="after")
    def validate_injection_flags(self):
        if self.force_inject and self.available_only:
            raise ValueError("force_inject and available_only cannot both be true")
        return self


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
    agent_type: str = Field(
        default="coordinator",
        description="Agent type: browser, coordinator, desktop, research",
    )
    budget_tokens: int = Field(
        default=2000, description="Token budget for skill selection"
    )
    max_skills: int = Field(default=3, description="Maximum skills to select")
    include_content: bool = Field(
        default=False, description="Whether to include skill content in response"
    )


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


class PartitionedSkillResponse(BaseModel):
    """A skill in a partition tier."""

    name: str
    score: int
    tier: str  # "inject", "available", "ignored"
    reasons: List[MatchReasonResponse]
    force_inject: bool = False
    available_only: bool = False


class DebugPartitionResponse(BaseModel):
    """Response from debug partition endpoint."""

    task: str
    url: Optional[str]
    agent_type: str
    high_threshold: int
    low_threshold: int
    inject_budget: int
    inject_tokens_used: int
    inject_skills: List[PartitionedSkillResponse]
    available_skills: List[PartitionedSkillResponse]
    ignored_skills: List[PartitionedSkillResponse]
    total_candidates: int
    context_preview: Optional[str] = None


class SkillsConfigResponse(BaseModel):
    """Current skills configuration."""

    enable_skills_v2: bool
    skills_dir: str
    coordinator_high_threshold: int
    coordinator_low_threshold: int
    inject_budget_tokens: int
    thresholds_by_agent: Dict[str, Dict[str, int]]


class SkillsConfigUpdateRequest(BaseModel):
    """Request to update skills configuration."""

    coordinator_high_threshold: Optional[int] = None
    coordinator_low_threshold: Optional[int] = None
    inject_budget_tokens: Optional[int] = None

    @field_validator("coordinator_high_threshold", "coordinator_low_threshold")
    @classmethod
    def validate_threshold_range(cls, v):
        """Validate thresholds are in valid range (0-1000)."""
        if v is not None and (v < 0 or v > 1000):
            raise ValueError("Threshold must be between 0 and 1000")
        return v

    @field_validator("inject_budget_tokens")
    @classmethod
    def validate_budget_range(cls, v):
        """Validate budget is in valid range (100-50000 tokens)."""
        if v is not None and (v < 100 or v > 50000):
            raise ValueError("Budget must be between 100 and 50000 tokens")
        return v

    @model_validator(mode="after")
    def validate_threshold_relationship(self):
        """Ensure high_threshold > low_threshold when both are provided."""
        if (
            self.coordinator_high_threshold is not None
            and self.coordinator_low_threshold is not None
        ):
            if self.coordinator_high_threshold <= self.coordinator_low_threshold:
                raise ValueError("high_threshold must be greater than low_threshold")
        return self


# Endpoints


@router.get("", response_model=List[SkillSummary])
async def list_skills(
    agent_type: Optional[str] = Query(default=None, description="Filter by agent type"),
) -> List[SkillSummary]:
    """
    List all available skills.

    Returns summary information for each discovered skill.
    Optionally filter by agent type.
    """
    logger.info(f"[SKILLS_API] Listing skills (agent_type={agent_type})")

    # Unified runtime path (LOBSTER2-001)
    if getattr(settings, "enable_unified_skill_runtime", False):
        from app.services.skill_inventory import list_canonical_skills

        canonical = list_canonical_skills(include_legacy_aliases=True)

        # Filter by agent type if specified
        if agent_type:
            agent_type_lower = agent_type.lower()
            canonical = [
                e
                for e in canonical
                if e.get("agent_types") == []  # unspecified = include
                or agent_type_lower in [at.lower() for at in e.get("agent_types", [])]
            ]

        return [
            SkillSummary(
                name=e["name"],
                description=e["description"],
                path=e.get("source_path", ""),
                agent_types=e.get("agent_types"),
                triggers=e.get("triggers"),
                tags=e.get("tags"),
                domains=e.get("domains"),
                url_patterns=e.get("url_patterns"),
                max_context_tokens=e.get("max_context_tokens"),
                archetype=e.get("archetype"),
                force_inject_phrases=e.get("force_inject_phrases"),
                slash_commands=e.get("slash_commands"),
                ui=e.get("ui"),
                force_inject=e.get("force_inject", False),
                available_only=e.get("available_only", False),
                # Canonical inventory fields
                source=e.get("source"),
                source_type=e.get("source_type"),
                source_path=e.get("source_path"),
                resolved_via=e.get("resolved_via"),
                inventory_version=e.get("inventory_version"),
                inventory_hash=e.get("inventory_hash"),
            )
            for e in canonical
        ]

    skills_manager = get_skills_manager()
    skills_list = skills_manager.list_skills()

    # Filter by agent type if specified
    if agent_type:
        agent_type_lower = agent_type.lower()
        skills_list = [
            s
            for s in skills_list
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
            homepage=s.get("homepage"),
            primary_env=s.get("primary_env"),
            requires=s.get("requires"),
            install=s.get("install"),
            required_context=s.get("required_context"),
            success_criteria=s.get("success_criteria"),
            # V2 fields
            agent_types=s.get("agent_types"),
            triggers=s.get("triggers"),
            domains=s.get("domains"),
            url_patterns=s.get("url_patterns"),
            tags=s.get("tags"),
            max_context_tokens=s.get("max_context_tokens"),
            archetype=s.get("archetype"),
            force_inject_phrases=s.get("force_inject_phrases"),
            slash_commands=s.get("slash_commands"),
            ui=s.get("ui"),
            # Partitioning flags
            force_inject=s.get("force_inject", False),
            available_only=s.get("available_only", False),
        )
        for s in skills_list
    ]


@router.get("/{skill_name}", response_model=SkillDetail)
async def get_skill(skill_name: str, include_resources: bool = False) -> SkillDetail:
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
            detail=f"Skill '{skill_name}' not found",
        )

    try:
        loaded = skills_manager.load_skill(
            skill_name, include_resources=include_resources
        )
        metadata = loaded.metadata

        return SkillDetail(
            name=metadata.name,
            description=metadata.description,
            path=str(metadata.path),
            content=loaded.content,
            last_modified=metadata.last_modified.isoformat()
            if metadata.last_modified
            else None,
            has_scripts=metadata.has_scripts,
            has_references=metadata.has_references,
            scripts=loaded.scripts if include_resources else {},
            references=loaded.references if include_resources else {},
            allowed_tools=metadata.allowed_tools,
            license=metadata.license,
            metadata=metadata.metadata,
            homepage=metadata.homepage,
            primary_env=metadata.primary_env,
            requires=metadata.requires,
            install=metadata.install,
            agent_types=metadata.agent_types,
            triggers=metadata.triggers,
            domains=metadata.domains,
            url_patterns=metadata.url_patterns,
            required_context=metadata.required_context,
            tags=metadata.tags,
            max_context_tokens=metadata.max_context_tokens,
            success_criteria=metadata.success_criteria,
            archetype=metadata.archetype,
            force_inject_phrases=metadata.force_inject_phrases,
            slash_commands=metadata.slash_commands,
            ui=metadata.ui,
            force_inject=metadata.force_inject,
            available_only=metadata.available_only,
        )

    except Exception as e:
        logger.error(f"[SKILLS_API] Error loading skill '{skill_name}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.put("/{skill_name}")
async def update_skill(skill_name: str, request: SkillUpdateRequest) -> Dict[str, Any]:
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
            detail=f"Skill '{skill_name}' not found",
        )

    metadata = skills_manager.skills[skill_name]
    skill_md_path = metadata.path / "SKILL.md"

    try:
        # Validate the new content before writing
        frontmatter_match = re.match(
            r"^---\s*\n(.*?)\n---\s*\n", request.content, re.DOTALL
        )

        if not frontmatter_match:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Content must start with YAML frontmatter (--- delimiters)",
            )

        frontmatter = yaml.safe_load(frontmatter_match.group(1))

        if frontmatter.get("name") != skill_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Frontmatter name must match skill name: {skill_name}",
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
            "last_modified": updated.last_modified.isoformat()
            if updated and updated.last_modified
            else None,
        }

    except HTTPException:
        raise
    except yaml.YAMLError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid YAML in frontmatter: {e}",
        )
    except Exception as e:
        logger.error(f"[SKILLS_API] Error updating skill '{skill_name}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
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
            detail=f"Skill '{request.name}' already exists",
        )

    skill_dir = skills_manager.skills_dir / request.name

    try:
        # Create skill directory
        skill_dir.mkdir(parents=True, exist_ok=False)

        # Generate SKILL.md content
        frontmatter: Dict[str, Any] = {
            "name": request.name,
            "description": request.description,
        }

        optional_fields = {
            "archetype": request.archetype,
            "agent_types": request.agent_types,
            "triggers": request.triggers,
            "domains": request.domains,
            "url_patterns": request.url_patterns,
            "tags": request.tags,
            "allowed_tools": request.allowed_tools,
            "force_inject_phrases": request.force_inject_phrases,
            "slash_commands": request.slash_commands,
            "max_context_tokens": request.max_context_tokens,
            "success_criteria": request.success_criteria,
        }

        for key, value in optional_fields.items():
            if value is not None and value != []:
                frontmatter[key] = value

        if request.ui is not None:
            ui_payload = request.ui.model_dump(exclude_none=True)
            if ui_payload:
                frontmatter["ui"] = ui_payload

        if request.force_inject:
            frontmatter["force_inject"] = True
        if request.available_only:
            frontmatter["available_only"] = True

        frontmatter_yaml = yaml.safe_dump(
            frontmatter,
            sort_keys=False,
            allow_unicode=False,
        ).strip()
        skill_body = (
            request.content if request.content else "Add your skill instructions here."
        )
        skill_content = (
            f"---\n{frontmatter_yaml}\n---\n\n"
            f"# {request.name.replace('-', ' ').title()}\n\n"
            f"{skill_body}\n"
        )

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
            "message": "Skill created successfully",
        }

    except FileExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Directory for skill '{request.name}' already exists",
        )
    except Exception as e:
        logger.error(f"[SKILLS_API] Error creating skill '{request.name}': {e}")
        # Clean up on failure
        if skill_dir.exists():
            shutil.rmtree(skill_dir)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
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
            detail=f"Skill '{skill_name}' not found",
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
            "message": "Skill deleted successfully",
        }

    except Exception as e:
        logger.error(f"[SKILLS_API] Error deleting skill '{skill_name}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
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

        # Also refresh canonical inventory when unified runtime is enabled
        if getattr(settings, "enable_unified_skill_runtime", False):
            from app.services.skill_inventory import (
                refresh_canonical_inventory,
                list_canonical_skills,
            )

            result = refresh_canonical_inventory()
            canonical = list_canonical_skills(include_legacy_aliases=True)
            return RefreshResponse(
                success=True,
                skills_count=result["total"],
                skill_names=[e["name"] for e in canonical],
            )

        return RefreshResponse(
            success=True, skills_count=len(skills), skill_names=list(skills.keys())
        )

    except Exception as e:
        logger.error(f"[SKILLS_API] Error refreshing skills: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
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
            detail=f"Skill '{skill_name}' not found",
        )

    metadata = skills_manager.skills[skill_name]
    skill_md_path = metadata.path / "SKILL.md"

    try:
        content = skill_md_path.read_text(encoding="utf-8")
        return {"content": content}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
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
    logger.info(
        f"[SKILLS_API] Debug select: task='{request.task[:50]}...' agent={request.agent_type}"
    )

    try:
        # Parse agent type
        agent_type = AgentType.from_string(request.agent_type)
        if not agent_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid agent_type: {request.agent_type}. Must be one of: browser, coordinator, desktop, research",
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
        matching_agent_type = len(
            skills_manager.list_skills_for_agent(request.agent_type)
        )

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
                content_length=len(s.content) if hasattr(s, "content") else 0,
                truncated=s.truncated,
            )
            for s in result.selected
        ]

        candidates = [
            SkillCandidateResponse(
                name=c.name,
                description=skills_manager.skills[c.name].description
                if c.name in skills_manager.skills
                else None,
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
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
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


@router.post("/debug-partition", response_model=DebugPartitionResponse)
async def debug_partition_skills(
    task: str = Query(description="The task description"),
    url: Optional[str] = Query(default=None, description="Optional current URL"),
    agent_type: str = Query(default="coordinator", description="Agent type"),
    include_context_preview: bool = Query(
        default=False, description="Include context preview"
    ),
) -> DebugPartitionResponse:
    """
    Debug skill partitioning for Skills V2.

    Shows how skills would be partitioned into inject/available/ignored tiers
    based on the configured thresholds.

    This is the actual partitioning logic used by the coordinator.
    """
    logger.info(
        f"[SKILLS_API] Debug partition: task='{task[:50]}...' agent={agent_type}"
    )

    try:
        # Parse agent type
        agent_type_enum = AgentType.from_string(agent_type)
        if not agent_type_enum:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid agent_type: {agent_type}",
            )

        skills_manager = get_skills_manager()

        # Score all candidates
        candidates = score_all_candidates(
            task=task,
            url=url,
            agent_type=agent_type_enum,
            skills_manager=skills_manager,
            include_zero_score=True,
        )

        # Partition skills
        partitioned = partition_skills(
            candidates=candidates,
            agent_type=agent_type_enum,
            budget_tokens=settings.skill_inject_budget_tokens,
            skills_manager=skills_manager,
            high_threshold=settings.skill_coordinator_high_threshold
            if agent_type == "coordinator"
            else None,
            low_threshold=settings.skill_coordinator_low_threshold
            if agent_type == "coordinator"
            else None,
        )

        # Build response
        def skill_to_response(skill, tier: str) -> PartitionedSkillResponse:
            return PartitionedSkillResponse(
                name=skill.name,
                score=skill.score,
                tier=tier,
                reasons=[
                    MatchReasonResponse(kind=r.kind, weight=r.weight, detail=r.detail)
                    for r in skill.reasons
                ],
                force_inject=getattr(skill, "force_inject", False)
                or getattr(skill, "_force_inject", False),
                available_only=getattr(skill, "available_only", False)
                or getattr(skill, "_available_only", False),
            )

        inject_skills = [skill_to_response(s, "inject") for s in partitioned.inject]
        available_skills = [
            skill_to_response(s, "available") for s in partitioned.available
        ]
        ignored_skills = [skill_to_response(s, "ignored") for s in partitioned.ignored]

        # Generate context preview if requested
        context_preview = None
        if include_context_preview:
            from app.services.skills.prompt_builder import build_skill_context

            context_preview = build_skill_context(partitioned)
            if context_preview and len(context_preview) > 2000:
                context_preview = context_preview[:2000] + "\n... (truncated)"

        return DebugPartitionResponse(
            task=task,
            url=url,
            agent_type=agent_type,
            high_threshold=partitioned.high_threshold,
            low_threshold=partitioned.low_threshold,
            inject_budget=settings.skill_inject_budget_tokens,
            inject_tokens_used=partitioned.inject_token_total,
            inject_skills=inject_skills,
            available_skills=available_skills,
            ignored_skills=ignored_skills,
            total_candidates=len(candidates),
            context_preview=context_preview,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[SKILLS_API] Error in debug partition: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.get("/config", response_model=SkillsConfigResponse)
async def get_skills_config() -> SkillsConfigResponse:
    """
    Get current Skills V2 configuration.

    Returns the current threshold settings and feature flag status.
    """
    # Build thresholds by agent type
    thresholds_by_agent = {}
    for agent_type, thresholds in AGENT_THRESHOLDS.items():
        thresholds_by_agent[agent_type.value] = {
            "high": thresholds.high,
            "low": thresholds.low,
        }

    return SkillsConfigResponse(
        enable_skills_v2=settings.enable_skills_v2,
        skills_dir=settings.skills_dir,
        coordinator_high_threshold=settings.skill_coordinator_high_threshold,
        coordinator_low_threshold=settings.skill_coordinator_low_threshold,
        inject_budget_tokens=settings.skill_inject_budget_tokens,
        thresholds_by_agent=thresholds_by_agent,
    )


@router.patch("/config", response_model=SkillsConfigResponse)
async def update_skills_config(
    request: SkillsConfigUpdateRequest,
) -> SkillsConfigResponse:
    """
    Update Skills V2 configuration at runtime.

    Updates threshold settings. Changes take effect immediately but are not persisted
    across restarts. To persist, update the environment variables.

    Note: enable_skills_v2 cannot be changed at runtime - restart required.
    """
    logger.info(
        f"[SKILLS_API] Updating config: {request.model_dump(exclude_none=True)}"
    )

    # Cross-validate against current settings when only one threshold is provided
    new_high = (
        request.coordinator_high_threshold
        if request.coordinator_high_threshold is not None
        else settings.skill_coordinator_high_threshold
    )
    new_low = (
        request.coordinator_low_threshold
        if request.coordinator_low_threshold is not None
        else settings.skill_coordinator_low_threshold
    )

    if new_high <= new_low:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"high_threshold ({new_high}) must be greater than low_threshold ({new_low})",
        )

    # Update settings (these are class variables, changes persist in memory)
    if request.coordinator_high_threshold is not None:
        settings.skill_coordinator_high_threshold = request.coordinator_high_threshold

    if request.coordinator_low_threshold is not None:
        settings.skill_coordinator_low_threshold = request.coordinator_low_threshold

    if request.inject_budget_tokens is not None:
        settings.skill_inject_budget_tokens = request.inject_budget_tokens

    # Return updated config
    return await get_skills_config()
