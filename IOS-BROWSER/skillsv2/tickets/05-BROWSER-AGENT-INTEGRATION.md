# Ticket 05: Browser Agent Integration

## Summary
Integrate the new skill selector into the BrowserAgent, replacing the legacy skill loading and adding re-evaluation hooks.

## Priority
**P0 - Core Integration**

## Effort
~4 hours

## ⚠️ Known Issues Addressed

1. **Non-existent methods**: Don't assume `_tool_executor.execute()` or `_get_current_url()` exist. Check actual agent.py and adapt.
2. **Re-eval granularity**: Re-evaluation should happen at LOOP BOUNDARIES (orchestrator's on_loop_end), not per-step inside BrowserAgent.
3. **Legacy function**: Don't use `get_skill_for_task()` which doesn't exist. Adapt to actual existing skill loading in agent.
4. **Config path**: Use `settings.SKILLS_DIR` or proper path resolution.

---

## Files to Modify

### `margot-backend/app/services/browser_control/agent.py`

#### Add Imports

```python
from app.core.config import settings
from app.services.skills.types import (
    AgentType,
    SkillReevalPolicy,
    SkillSelectionResult,
    SelectedSkill,
    SkillMatchReason,
    DEFAULT_SKILL_TOKEN_BUDGET,
)
from app.services.skills_selector import select_skills, extract_domain
from app.services.skills_manager import get_skills_manager
```

#### Update `__init__` Method

Add skill configuration fields to the existing __init__:

```python
class BrowserAgent:
    def __init__(
        self,
        # ... existing params ...
        # NEW: Skill configuration
        skill_reeval_policy: Optional[SkillReevalPolicy] = None,
        skill_budget_tokens: int = DEFAULT_SKILL_TOKEN_BUDGET,
    ):
        # ... existing initialization ...
        
        # Skill configuration
        self.skill_reeval_policy = skill_reeval_policy or SkillReevalPolicy()
        self.skill_budget_tokens = skill_budget_tokens
        
        # Runtime state for skills
        self._current_skill_selection: Optional[SkillSelectionResult] = None
        self._consecutive_failures: int = 0
        self._last_domain: Optional[str] = None
```

#### Add Skill Selection Method

```python
def _select_skills_for_task(
    self,
    task: str,
    url: Optional[str],
) -> SkillSelectionResult:
    """
    Select appropriate skills for the current task and URL.
    
    Uses the new skill selector when ENABLE_SKILLS_V2 is True,
    falls back to legacy loader otherwise.
    """
    if not settings.ENABLE_SKILLS_V2:
        return self._legacy_load_skill(task, url)
    
    # Use get_skills_manager() to ensure discovery is called
    skills_manager = get_skills_manager()
    
    selection = select_skills(
        task=task,
        url=url,
        agent_type=AgentType.BROWSER,
        skills_manager=skills_manager,
        budget_tokens=self.skill_budget_tokens,
    )
    
    # Log selection for telemetry
    logger.info(
        "skill_selection",
        extra={
            "task": task[:100],
            "url": url,
            "selected_skills": selection.skill_names,
            "total_candidates": len(selection.candidates),
            "budget_used": selection.budget_tokens - selection.remaining_budget,
        }
    )
    
    return selection


def _legacy_load_skill(
    self,
    task: str,
    url: Optional[str],
) -> SkillSelectionResult:
    """
    Legacy skill loading for backward compatibility.
    Wraps existing skill loading in new data structures.
    
    IMPORTANT: Adapt this to your actual existing implementation.
    Look at existing _load_skill_for_task() or similar method in agent.py.
    """
    # Try to use existing skill loading mechanism
    # This is a placeholder - adapt to actual implementation
    skill_name = None
    content = ""
    
    # Example: If there's an existing method like:
    # content = self._load_skill_for_task(task)
    # Then use it here
    
    if not skill_name or not content:
        return SkillSelectionResult(
            task=task,
            url=url,
            agent_type=AgentType.BROWSER,
            budget_tokens=self.skill_budget_tokens,
            remaining_budget=self.skill_budget_tokens,
            selected=[],
            candidates=[],
        )
    
    selected = SelectedSkill(
        name=skill_name,
        score=100,  # Legacy skills get default score
        reasons=[SkillMatchReason(
            kind="trigger_exact",
            weight=100,
            detail="legacy_match"
        )],
        content=content,
    )
    
    return SkillSelectionResult(
        task=task,
        url=url,
        agent_type=AgentType.BROWSER,
        budget_tokens=self.skill_budget_tokens,
        remaining_budget=0,
        selected=[selected],
        candidates=[],
    )
```

#### Add Skill Context Builder

```python
def _build_skill_context(self, selection: SkillSelectionResult) -> str:
    """
    Build the skill context string to inject into prompts.
    
    Concatenates selected skills with clear delimiters.
    """
    if not selection.has_skills:
        return ""
    
    parts = ["## Active Skills\n"]
    
    for skill in selection.selected:
        parts.append(f"### {skill.name}\n")
        parts.append(skill.content)
        parts.append("\n---\n")
    
    return "\n".join(parts)
```

#### Add Re-evaluation Support (called from orchestrator)

```python
def should_reeval_skills(
    self,
    current_url: Optional[str],
    loop_failed: bool,
) -> bool:
    """
    Determine if skills should be re-evaluated.
    
    Called by orchestrator at loop boundaries, NOT per-step.
    
    Args:
        current_url: URL at end of loop
        loop_failed: Whether the loop execution failed
    
    Returns:
        True if skills should be re-evaluated
    """
    policy = self.skill_reeval_policy
    
    # Check domain change
    if policy.on_domain_change and current_url:
        current_domain = extract_domain(current_url)
        if current_domain and current_domain != self._last_domain:
            logger.info(f"Domain changed: {self._last_domain} -> {current_domain}")
            self._last_domain = current_domain
            return True
    
    # Check consecutive failures
    if loop_failed:
        self._consecutive_failures += 1
        if self._consecutive_failures >= policy.on_consecutive_failures:
            logger.info(f"Consecutive failures: {self._consecutive_failures}")
            self._consecutive_failures = 0
            return True
    else:
        self._consecutive_failures = 0
    
    return False


def reeval_skills(self, task: str, url: Optional[str]) -> str:
    """
    Re-evaluate and update skill selection.
    
    Returns:
        Updated skill context string
    """
    logger.info("Re-evaluating skills", extra={"task": task[:50], "url": url})
    
    old_skills = self._current_skill_selection.skill_names if self._current_skill_selection else []
    
    self._current_skill_selection = self._select_skills_for_task(task, url)
    
    new_skills = self._current_skill_selection.skill_names
    
    # Log the re-evaluation
    logger.info(
        "skill_reeval",
        extra={
            "old_skills": old_skills,
            "new_skills": new_skills,
            "changed": old_skills != new_skills,
        }
    )
    
    return self._build_skill_context(self._current_skill_selection)
```

#### Add Tool Allowlist Check (integrate into existing tool execution)

```python
def _get_allowed_tools(self) -> Optional[set[str]]:
    """
    Get the set of allowed tools based on current skill selection.
    Returns None if no restrictions (all tools allowed).
    """
    if not self._current_skill_selection or not self._current_skill_selection.has_skills:
        return None
    
    allowed = set()
    for skill in self._current_skill_selection.selected:
        if skill.allowed_tools:
            allowed.update(skill.allowed_tools)
    
    return allowed if allowed else None


def _check_tool_allowed(self, tool_name: str) -> bool:
    """
    Check if a tool is allowed by current skill selection.
    
    Call this at the START of your existing tool execution method.
    In v1, we log warnings but don't block (permissive mode).
    
    Returns:
        True always (permissive mode) - logs warning if blocked
    """
    allowed_tools = self._get_allowed_tools()
    
    if allowed_tools and tool_name not in allowed_tools:
        logger.warning(
            f"Tool '{tool_name}' not in allowed_tools for current skills",
            extra={
                "tool": tool_name,
                "allowed": list(allowed_tools),
                "skills": self._current_skill_selection.skill_names if self._current_skill_selection else [],
            }
        )
        # v1: Permissive mode - log but allow
        # v2: Could return False to block
    
    return True
```

#### Initialize Skills at Task Start

Add this to wherever the agent's main entry point is:

```python
async def initialize_for_task(self, task: str, initial_url: Optional[str] = None) -> str:
    """
    Initialize skills at the start of a new task.
    Call this before starting the execution loop.
    
    Returns:
        Skill context string to include in prompts
    """
    self._current_skill_selection = self._select_skills_for_task(task, initial_url)
    self._last_domain = extract_domain(initial_url) if initial_url else None
    self._consecutive_failures = 0
    
    return self._build_skill_context(self._current_skill_selection)
```

### `margot-backend/app/services/browser_control/orchestrator.py`

#### Add Re-evaluation at Loop Boundaries

```python
class BrowserOrchestrator:
    async def execute_plan(
        self,
        plan: OrchestrationPlan,
        on_progress: Optional[Callable] = None,
        # ... existing callbacks ...
    ) -> OrchestrationResult:
        """Execute an orchestration plan with skill re-evaluation at loop boundaries."""
        
        # Initialize skills at start
        skill_context = await self.agent.initialize_for_task(
            plan.task,
            plan.initial_url,
        )
        
        for loop_idx, loop_task in enumerate(plan.loops):
            # Execute the loop
            result = await self._execute_loop(
                loop_task,
                skill_context=skill_context,
            )
            
            # Get current URL from result (adapt to your RalphResult structure)
            current_url = getattr(result, 'final_url', None)
            loop_failed = not result.success
            
            # Check for skill re-evaluation at loop boundary
            if self.agent.should_reeval_skills(current_url, loop_failed):
                skill_context = self.agent.reeval_skills(plan.task, current_url)
            
            # ... rest of loop handling ...
```

### `margot-backend/app/core/config.py`

#### Add Feature Flag and Skills Path

```python
class Settings(BaseSettings):
    # ... existing settings ...
    
    # Skills V2 Feature Flag
    ENABLE_SKILLS_V2: bool = Field(
        default=False,
        description="Enable unified skills framework (v2)"
    )
    
    # Skills directory path (relative to backend root or absolute)
    SKILLS_DIR: str = Field(
        default="skills",
        description="Path to skills directory"
    )
```

## Acceptance Criteria

- [ ] BrowserAgent uses skill selector when ENABLE_SKILLS_V2=True
- [ ] Legacy path works when ENABLE_SKILLS_V2=False
- [ ] Skill context is built and returned for prompt injection
- [ ] Re-evaluation happens at LOOP BOUNDARIES (orchestrator)
- [ ] Domain change triggers re-evaluation
- [ ] Consecutive failures trigger re-evaluation
- [ ] Tool allowlist is checked but permissive in v1
- [ ] Telemetry logs skill selection and re-evaluation

## Testing

```python
# Test skill selection in agent
agent = BrowserAgent()

# Mock settings
with patch('app.core.config.settings.ENABLE_SKILLS_V2', True):
    selection = agent._select_skills_for_task(
        "apply to software jobs",
        "https://linkedin.com/jobs/search"
    )
    assert selection.has_skills
    assert "linkedin-apply" in selection.skill_names

# Test re-evaluation trigger on domain change
agent._last_domain = "linkedin.com"
assert agent.should_reeval_skills("https://google.com/search", loop_failed=False)

# Test re-evaluation trigger on failures (needs 3 consecutive)
agent._consecutive_failures = 0
assert not agent.should_reeval_skills(None, loop_failed=True)  # Now 1
assert not agent.should_reeval_skills(None, loop_failed=True)  # Now 2
assert agent.should_reeval_skills(None, loop_failed=True)      # Now 3 -> triggers

# Test allowed tools
agent._current_skill_selection = SkillSelectionResult(
    task="test",
    url=None,
    agent_type=AgentType.BROWSER,
    budget_tokens=2000,
    remaining_budget=1000,
    selected=[SelectedSkill(
        name="test-skill",
        score=100,
        allowed_tools=["browser_click", "browser_type"],
        content="",
    )],
    candidates=[],
)
allowed = agent._get_allowed_tools()
assert "browser_click" in allowed
assert "browser_scroll" not in allowed
```

## Dependencies
- Ticket 01 (Core Types)
- Ticket 03 (Skill Selector)
- Ticket 04 (Migrated Skills)

## Blocked By
- Ticket 01, 03, 04

## Blocks
- Ticket 08 (E2E Testing)
