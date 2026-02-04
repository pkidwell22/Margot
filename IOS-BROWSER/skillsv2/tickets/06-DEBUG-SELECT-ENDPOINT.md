# Ticket 06: Debug Select Endpoint

## Summary
Add a debug endpoint to test skill selection logic without running the agent.

## Priority
**P1 - Developer Tooling**

## Effort
~1.5 hours

## ⚠️ Known Issues Addressed

1. **SkillsManager without discovery**: Use `get_skills_manager()` singleton which auto-discovers
2. **Filtered skills not shown**: Use `include_zero_score=True` to show ALL skills including filtered ones
3. **Config path**: Use `settings.SKILLS_DIR` for proper path resolution

---

## Files to Modify

### `margot-backend/app/routers/skills.py`

#### Add Debug Endpoint

```python
from typing import Optional, List
from pydantic import BaseModel, Field
from fastapi import APIRouter

from app.services.skills.types import (
    AgentType,
    SkillMatchReason,
    DEFAULT_SKILL_TOKEN_BUDGET,
)
from app.services.skills_selector import select_skills
# IMPORTANT: Use get_skills_manager() to ensure discovery is called
from app.services.skills_manager import get_skills_manager


class DebugSelectRequest(BaseModel):
    """Request for debug skill selection."""
    task: str = Field(..., description="Task description to match against")
    url: Optional[str] = Field(None, description="Current URL for context")
    agent_type: AgentType = Field(AgentType.BROWSER, description="Agent type requesting skills")
    budget_tokens: int = Field(DEFAULT_SKILL_TOKEN_BUDGET, description="Token budget for skills")
    max_skills: Optional[int] = Field(None, description="Max skills to select")
    include_content: bool = Field(False, description="Include full skill content in response")


class MatchReasonResponse(BaseModel):
    """A single match reason."""
    kind: str
    weight: int
    detail: str


class SkillCandidateResponse(BaseModel):
    """A skill candidate with score and reasons."""
    name: str
    description: str
    score: int
    reasons: List[MatchReasonResponse]
    allowed_tools: Optional[List[str]] = None
    max_context_tokens: Optional[int] = None


class SelectedSkillResponse(BaseModel):
    """A selected skill."""
    name: str
    score: int
    reasons: List[MatchReasonResponse]
    allowed_tools: Optional[List[str]] = None
    content_length: int = 0  # Content length instead of full content


class DebugSelectResponse(BaseModel):
    """Response from debug skill selection."""
    task: str
    url: Optional[str]
    agent_type: str
    budget_tokens: int
    remaining_budget: int
    selected: List[SelectedSkillResponse]
    candidates: List[SkillCandidateResponse]
    # Debug info
    total_skills_discovered: int
    skills_matching_agent_type: int


@router.post(
    "/debug-select",
    response_model=DebugSelectResponse,
    summary="Debug skill selection",
    description="Test skill selection logic without running the agent. "
                "Returns scored matches and selection details for debugging. "
                "Includes ALL skills (even zero-score) to show why skills were filtered.",
)
async def debug_select_skills(request: DebugSelectRequest) -> DebugSelectResponse:
    """
    Debug endpoint for skill selection.
    
    Use this to test how skills are matched and ranked for a given task/URL.
    Does not execute any skills—just shows what would be selected.
    
    NOTE: This endpoint uses include_zero_score=True so you can see ALL
    skills including those filtered by agent_type or with zero matches.
    This helps debug why a skill isn't being selected.
    """
    # IMPORTANT: Use get_skills_manager() to get properly initialized instance
    # This ensures discover_skills() has been called
    skills_manager = get_skills_manager()
    
    # Get total skill count before filtering
    total_skills = len(skills_manager.skills)
    
    # Get skills matching agent type (for debug info)
    matching_agent_skills = skills_manager.list_skills_for_agent(
        request.agent_type.value,
        include_unspecified=True
    )
    
    # Run selection with include_zero_score=True to show ALL skills
    result = select_skills(
        task=request.task,
        url=request.url,
        agent_type=request.agent_type,
        skills_manager=skills_manager,
        budget_tokens=request.budget_tokens,
        max_skills=request.max_skills,
        include_content=request.include_content,
        include_zero_score=True,  # Show ALL skills for debugging
    )
    
    # Build response
    selected_response = [
        SelectedSkillResponse(
            name=s.name,
            score=s.score,
            reasons=[MatchReasonResponse(
                kind=r.kind,
                weight=r.weight,
                detail=r.detail,
            ) for r in s.reasons],
            allowed_tools=s.allowed_tools,
            content_length=len(s.content) if s.content else 0,
        )
        for s in result.selected
    ]
    
    candidates_response = [
        SkillCandidateResponse(
            name=c.name,
            description=c.description,
            score=c.score,
            reasons=[MatchReasonResponse(
                kind=r.kind,
                weight=r.weight,
                detail=r.detail,
            ) for r in c.reasons],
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
        selected=selected_response,
        candidates=candidates_response,
        # Debug info
        total_skills_discovered=total_skills,
        skills_matching_agent_type=len(matching_agent_skills),
    )


@router.get(
    "/debug-select",
    response_model=DebugSelectResponse,
    summary="Debug skill selection (GET)",
    description="GET version for easy browser testing.",
)
async def debug_select_skills_get(
    task: str,
    url: Optional[str] = None,
    agent_type: AgentType = AgentType.BROWSER,
    budget_tokens: int = DEFAULT_SKILL_TOKEN_BUDGET,
    max_skills: Optional[int] = None,
) -> DebugSelectResponse:
    """GET version for browser testing."""
    request = DebugSelectRequest(
        task=task,
        url=url,
        agent_type=agent_type,
        budget_tokens=budget_tokens,
        max_skills=max_skills,
        include_content=False,
    )
    return await debug_select_skills(request)
```

## Usage Examples

```bash
# Test skill selection for LinkedIn job application
curl -X POST http://localhost:8000/api/skills/debug-select \
  -H "Content-Type: application/json" \
  -d '{
    "task": "apply to software engineering jobs on linkedin",
    "url": "https://linkedin.com/jobs/search",
    "agent_type": "browser"
  }'

# Response shows ALL skills with reasons:
{
  "task": "apply to software engineering jobs on linkedin",
  "url": "https://linkedin.com/jobs/search",
  "agent_type": "browser",
  "budget_tokens": 2000,
  "remaining_budget": 500,
  "selected": [
    {
      "name": "linkedin-apply",
      "score": 260,
      "reasons": [
        {"kind": "trigger_exact", "weight": 100, "detail": "Exact match: 'apply to jobs'"},
        {"kind": "domain_match", "weight": 80, "detail": "Domain: linkedin.com"},
        {"kind": "url_pattern", "weight": 60, "detail": "Pattern: /jobs/*"},
        {"kind": "tag_match", "weight": 20, "detail": "Tag: job-search"}
      ],
      "allowed_tools": ["browser_click", "browser_type"],
      "content_length": 1500
    }
  ],
  "candidates": [
    {
      "name": "linkedin-apply",
      "description": "Apply to LinkedIn jobs",
      "score": 260,
      "reasons": [...]
    },
    {
      "name": "google-search",
      "description": "Search Google",
      "score": 0,
      "reasons": [
        {"kind": "filtered_by_agent_type", "weight": 0, "detail": "No matching triggers or domain"}
      ]
    }
  ],
  "total_skills_discovered": 5,
  "skills_matching_agent_type": 3
}

# GET version for browser testing
curl "http://localhost:8000/api/skills/debug-select?task=search+for+jobs&url=https://linkedin.com"
```

## Acceptance Criteria

- [ ] POST /api/skills/debug-select returns selection results
- [ ] GET /api/skills/debug-select works for browser testing
- [ ] Uses get_skills_manager() singleton (ensures discovery)
- [ ] include_zero_score=True shows ALL skills including filtered
- [ ] Response includes debug info: total_skills_discovered, skills_matching_agent_type
- [ ] Candidates include filter reasons (e.g., "filtered_by_agent_type")
- [ ] Selected skills show content_length (not full content by default)
- [ ] include_content=True option for full content when needed

## Testing

```python
from fastapi.testclient import TestClient

def test_debug_select_endpoint():
    client = TestClient(app)
    
    response = client.post("/api/skills/debug-select", json={
        "task": "apply to jobs on linkedin",
        "url": "https://linkedin.com/jobs",
        "agent_type": "browser",
    })
    
    assert response.status_code == 200
    data = response.json()
    
    # Should have selected skills
    assert len(data["selected"]) >= 1
    
    # Should show ALL candidates (including zero-score)
    assert data["total_skills_discovered"] >= len(data["candidates"])
    
    # First selected should have highest score
    assert data["selected"][0]["score"] >= data["candidates"][1]["score"]
    
    # Filtered skills should have reason
    zero_score = [c for c in data["candidates"] if c["score"] == 0]
    for skill in zero_score:
        assert len(skill["reasons"]) >= 1


def test_debug_select_get():
    client = TestClient(app)
    
    response = client.get(
        "/api/skills/debug-select",
        params={"task": "search google", "agent_type": "browser"}
    )
    
    assert response.status_code == 200
```

## Dependencies
- Ticket 01 (Core Types)
- Ticket 02 (Extended SkillsManager)
- Ticket 03 (Skill Selector)

## Blocked By
- Ticket 01, 02, 03

## Blocks
Nothing (standalone debugging tool)
