# Ticket 03: Skill Selector Service

## Summary
Create a new skill selector service that matches skills to tasks/URLs with weighted scoring.

## Priority
**P0 - Core Logic**

## Effort
~4 hours

## ⚠️ Known Issues Addressed

1. **API mismatch**: Use `get_skill_with_content()` (returns dict with content), NOT `get_skill()` (returns SkillMetadata)
2. **Discovery not called**: Use `get_skills_manager()` singleton which calls `discover_skills()` on init
3. **Glob [abc] unsupported**: Simplified glob syntax - only `*`, `**`, `?` supported (no character classes)
4. **Debug visibility**: Added `include_zero_score` param to show ALL skills including filtered ones

---

## Files to Create

### `margot-backend/app/services/skills/types.py`

(Already covered in Ticket 01)

### `margot-backend/app/services/skills_selector.py`

```python
"""
Skill Selector - Intelligent skill matching for agent tasks.

Selects appropriate skills based on:
- Task text triggers (exact and partial matching)
- Current URL domain and path patterns
- Agent type filtering
- Token budget management
"""

import re
import logging
from typing import List, Optional, Tuple
from urllib.parse import urlparse

from app.services.skills.types import (
    AgentType,
    SkillMatch,
    SkillMatchReason,
    SelectedSkill,
    SkillSelectionResult,
    SCORING_WEIGHTS,
    DEFAULT_SKILL_TOKEN_BUDGET,
    DEFAULT_SKILL_MAX_CONTEXT,
)
# IMPORTANT: Use get_skills_manager() to ensure discover_skills() is called
from app.services.skills_manager import get_skills_manager, SkillsManager, SkillMetadata

logger = logging.getLogger(__name__)


# ============================================================================
# Token Estimation
# ============================================================================

def estimate_tokens(text: str) -> int:
    """
    Estimate token count for text.
    Uses rough heuristic: ~4 chars per token for English.
    """
    if not text:
        return 0
    return max(1, len(text) // 4)


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """
    Truncate text to approximate token limit.
    Truncates at paragraph/sentence boundaries when possible.
    """
    if not text:
        return ""
    
    estimated = estimate_tokens(text)
    if estimated <= max_tokens:
        return text
    
    # Approximate character limit
    char_limit = max_tokens * 4
    
    # Try to truncate at paragraph
    truncated = text[:char_limit]
    last_para = truncated.rfind("\n\n")
    if last_para > char_limit // 2:
        return truncated[:last_para].strip() + "\n\n[truncated]"
    
    # Try to truncate at sentence
    last_sentence = max(
        truncated.rfind(". "),
        truncated.rfind(".\n"),
        truncated.rfind("! "),
        truncated.rfind("? "),
    )
    if last_sentence > char_limit // 2:
        return truncated[:last_sentence + 1].strip() + "\n\n[truncated]"
    
    # Hard truncate
    return truncated.strip() + "... [truncated]"


# ============================================================================
# URL Matching
# ============================================================================

def extract_domain(url: str) -> Optional[str]:
    """Extract domain from URL."""
    if not url:
        return None
    try:
        parsed = urlparse(url)
        return parsed.netloc.lower() if parsed.netloc else None
    except Exception:
        return None


def matches_domain(url: str, domains: List[str]) -> Optional[str]:
    """
    Check if URL domain matches any in the list.
    Returns matched domain or None.
    """
    if not url or not domains:
        return None
    
    url_domain = extract_domain(url)
    if not url_domain:
        return None
    
    for domain in domains:
        domain_lower = domain.lower()
        # Exact match or subdomain match
        if url_domain == domain_lower or url_domain.endswith("." + domain_lower):
            return domain
    
    return None


def matches_url_pattern(url: str, patterns: List[str]) -> Optional[str]:
    """
    Check if URL path matches any glob pattern.
    Returns the matched pattern or None.
    
    Supported glob syntax:
    - * matches any characters except /
    - ** matches any characters including /
    - ? matches single character
    
    NOTE: Character classes [abc] are NOT supported to keep matching simple.
    """
    if not url or not patterns:
        return None
    
    try:
        parsed = urlparse(url)
        path = parsed.path
        if parsed.query:
            path = f"{path}?{parsed.query}"
        path = path.lower()
        
        for pattern in patterns:
            pattern_lower = pattern.lower()
            
            # Convert glob to regex:
            # 1. Use placeholder for ** before escaping
            # 2. Escape all regex special chars
            # 3. Convert ** placeholder to .* (match anything)
            # 4. Convert \* (escaped single star) to [^/]* (anything except /)
            # 5. Convert \? to . (single char)
            
            work = pattern_lower.replace("**", "\x00GLOBSTAR\x00")
            work = re.escape(work)
            work = work.replace("\x00GLOBSTAR\x00", ".*")
            work = work.replace(r"\*", "[^/]*")
            work = work.replace(r"\?", ".")
            
            regex_pattern = f"^{work}$"
            
            if re.match(regex_pattern, path):
                return pattern
        
        return None
    except Exception as e:
        logger.warning(f"URL pattern matching error: {e}")
        return None


# ============================================================================
# Trigger Matching
# ============================================================================

def find_trigger_matches(task: str, triggers: Optional[List[str]]) -> List[Tuple[str, bool]]:
    """
    Find matching triggers in task text.
    
    Returns list of (trigger, is_exact_match) tuples.
    """
    if not task or not triggers:
        return []
    
    task_lower = task.lower()
    matches = []
    
    for trigger in triggers:
        trigger_lower = trigger.lower()
        
        # Exact phrase match
        if trigger_lower in task_lower:
            # Check if it's a whole word/phrase match
            # Use word boundaries for more precise matching
            pattern = r'\b' + re.escape(trigger_lower) + r'\b'
            if re.search(pattern, task_lower):
                matches.append((trigger, True))  # Exact
            else:
                matches.append((trigger, True))  # Contains (still counts as exact)
        else:
            # Partial match - check if most words are present
            trigger_words = trigger_lower.split()
            task_words = set(task_lower.split())
            
            if len(trigger_words) > 1:
                matching_words = sum(1 for w in trigger_words if w in task_words)
                if matching_words >= len(trigger_words) * 0.6:  # 60% word match
                    matches.append((trigger, False))  # Partial
    
    return matches


def find_tag_matches(task: str, tags: Optional[List[str]]) -> List[str]:
    """
    Find tags that appear in task text.
    Tags are kebab-case, so we check both hyphenated and space-separated.
    """
    if not task or not tags:
        return []
    
    task_lower = task.lower()
    matches = []
    
    for tag in tags:
        tag_lower = tag.lower()
        # Check tag as-is (kebab-case)
        if tag_lower in task_lower:
            matches.append(tag)
        # Check tag with hyphens replaced by spaces
        tag_spaced = tag_lower.replace("-", " ")
        if tag_spaced in task_lower and tag_spaced != tag_lower:
            matches.append(tag)
    
    return matches


# ============================================================================
# Scoring
# ============================================================================

def score_skill(
    skill: SkillMetadata,
    task: str,
    url: Optional[str],
    agent_type: AgentType,
) -> SkillMatch:
    """
    Score a skill's relevance to a task/URL.
    
    Returns SkillMatch with score and reasons.
    """
    reasons: List[SkillMatchReason] = []
    total_score = 0
    
    # Check agent type (filter, not scored)
    if skill.agent_types and agent_type.value not in skill.agent_types:
        return SkillMatch(
            name=skill.name,
            description=skill.description,
            score=0,
            reasons=[SkillMatchReason(
                kind="filtered_by_agent_type",
                weight=0,
                detail=f"Skill requires {skill.agent_types}, got {agent_type.value}"
            )],
            allowed_tools=skill.allowed_tools,
            max_context_tokens=skill.max_context_tokens,
        )
    
    # Trigger matching
    trigger_matches = find_trigger_matches(task, skill.triggers)
    for trigger, is_exact in trigger_matches:
        if is_exact:
            weight = SCORING_WEIGHTS["trigger_exact"]
            reasons.append(SkillMatchReason(
                kind="trigger_exact",
                weight=weight,
                detail=f"Exact match: '{trigger}'"
            ))
        else:
            weight = SCORING_WEIGHTS["trigger_partial"]
            reasons.append(SkillMatchReason(
                kind="trigger_partial",
                weight=weight,
                detail=f"Partial match: '{trigger}'"
            ))
        total_score += weight
    
    # Domain matching
    if url and skill.domains:
        matched_domain = matches_domain(url, skill.domains)
        if matched_domain:
            weight = SCORING_WEIGHTS["domain_match"]
            reasons.append(SkillMatchReason(
                kind="domain_match",
                weight=weight,
                detail=f"Domain: {matched_domain}"
            ))
            total_score += weight
    
    # URL pattern matching
    if url and skill.url_patterns:
        matched_pattern = matches_url_pattern(url, skill.url_patterns)
        if matched_pattern:
            weight = SCORING_WEIGHTS["url_pattern"]
            reasons.append(SkillMatchReason(
                kind="url_pattern",
                weight=weight,
                detail=f"Pattern: {matched_pattern}"
            ))
            total_score += weight
    
    # Tag matching
    tag_matches = find_tag_matches(task, skill.tags)
    for tag in tag_matches:
        weight = SCORING_WEIGHTS["tag_match"]
        reasons.append(SkillMatchReason(
            kind="tag_match",
            weight=weight,
            detail=f"Tag: {tag}"
        ))
        total_score += weight
    
    return SkillMatch(
        name=skill.name,
        description=skill.description,
        score=total_score,
        reasons=reasons,
        allowed_tools=skill.allowed_tools,
        max_context_tokens=skill.max_context_tokens,
    )


# ============================================================================
# Selection
# ============================================================================

def select_skills(
    task: str,
    url: Optional[str],
    agent_type: AgentType,
    skills_manager: Optional[SkillsManager] = None,
    budget_tokens: int = DEFAULT_SKILL_TOKEN_BUDGET,
    max_skills: Optional[int] = None,
    include_content: bool = True,
    min_score: int = 1,
    include_zero_score: bool = False,
) -> SkillSelectionResult:
    """
    Select skills for a task within token budget.
    
    Args:
        task: The task description
        url: Current URL (for browser context)
        agent_type: Which agent is requesting skills
        skills_manager: SkillsManager instance (uses singleton if None)
        budget_tokens: Total token budget for all skills
        max_skills: Maximum number of skills to select
        include_content: Whether to load skill content
        min_score: Minimum score for a skill to be SELECTED (not affect candidates)
        include_zero_score: If True, include zero-score skills in candidates
                           (useful for debug endpoint to show why skills were filtered)
    
    Returns:
        SkillSelectionResult with selected skills and all candidates
    """
    logger.info(f"Selecting skills for task='{task[:50]}...' url={url} agent={agent_type}")
    
    # IMPORTANT: Use get_skills_manager() to ensure discover_skills() was called
    if skills_manager is None:
        skills_manager = get_skills_manager()
    
    # Get all skills for this agent type
    # NOTE: list_skills_for_agent returns SkillMetadata objects
    all_skills = skills_manager.list_skills_for_agent(
        agent_type.value,
        include_unspecified=True
    )
    
    # Score all skills
    candidates: List[SkillMatch] = []
    for skill_meta in all_skills:
        match = score_skill(skill_meta, task, url, agent_type)
        # Include in candidates based on score or include_zero_score flag
        if match.score > 0 or include_zero_score:
            candidates.append(match)
    
    # Sort by score descending
    candidates.sort(key=lambda m: m.score, reverse=True)
    
    # Select skills within budget (only those meeting min_score)
    selected: List[SelectedSkill] = []
    remaining_budget = budget_tokens
    
    for match in candidates:
        # Skip if below min_score for selection
        if match.score < min_score:
            continue
            
        if max_skills and len(selected) >= max_skills:
            break
        
        if not include_content:
            # Just add the match without content
            selected.append(SelectedSkill(
                name=match.name,
                score=match.score,
                reasons=match.reasons,
                allowed_tools=match.allowed_tools,
                max_context_tokens=match.max_context_tokens,
                content="",
            ))
            continue
        
        # Load skill content
        # IMPORTANT: Use get_skill_with_content() which returns dict with 'content' key
        # NOT get_skill() which returns SkillMetadata without content
        try:
            skill_data = skills_manager.get_skill_with_content(match.name)
            if not skill_data:
                continue
            
            content = skill_data.get("content", "")
            token_estimate = estimate_tokens(content)
            
            # Check budget
            skill_max = match.max_context_tokens or DEFAULT_SKILL_MAX_CONTEXT
            effective_tokens = min(token_estimate, skill_max)
            
            if effective_tokens > remaining_budget:
                # Try truncating
                if remaining_budget >= 200:  # Minimum useful content
                    content = truncate_to_tokens(content, remaining_budget)
                    effective_tokens = remaining_budget
                else:
                    continue  # Skip skill, not enough budget
            
            selected.append(SelectedSkill(
                name=match.name,
                score=match.score,
                reasons=match.reasons,
                allowed_tools=match.allowed_tools,
                max_context_tokens=match.max_context_tokens,
                content=content,
            ))
            
            remaining_budget -= effective_tokens
            
        except Exception as e:
            logger.error(f"Error loading skill {match.name}: {e}")
            continue
    
    return SkillSelectionResult(
        task=task,
        url=url,
        agent_type=agent_type,
        budget_tokens=budget_tokens,
        remaining_budget=remaining_budget,
        selected=selected,
        candidates=candidates,
    )
```

## Acceptance Criteria

- [ ] Token estimation is reasonably accurate
- [ ] URL pattern matching supports `*`, `**`, `?` (no `[abc]`)
- [ ] Trigger matching finds exact and partial matches
- [ ] Skills are scored with weighted reasons
- [ ] Selection respects token budget
- [ ] Uses `get_skills_manager()` to ensure discovery
- [ ] Uses `get_skill_with_content()` for content loading
- [ ] `include_zero_score=True` shows all skills including filtered ones

## Testing

```python
# Test URL pattern matching
assert matches_url_pattern("/jobs/123", ["/jobs/*"]) == "/jobs/*"
assert matches_url_pattern("/jobs/a/b", ["/jobs/*"]) is None  # * doesn't match /
assert matches_url_pattern("/jobs/a/b", ["/jobs/**"]) == "/jobs/**"

# Test trigger matching
matches = find_trigger_matches("apply to software jobs on linkedin", ["apply to jobs"])
assert len(matches) == 1
assert matches[0][1] == True  # exact match

# Test scoring
from app.services.skills.types import AgentType
skill = SkillMetadata(
    name="test",
    description="Test skill",
    path=Path("."),
    triggers=["apply to jobs"],
    domains=["linkedin.com"],
)
match = score_skill(skill, "apply to jobs", "https://linkedin.com/jobs", AgentType.BROWSER)
assert match.score >= 180  # trigger(100) + domain(80)

# Test selection uses get_skills_manager()
result = select_skills(
    task="apply to jobs",
    url="https://linkedin.com",
    agent_type=AgentType.BROWSER,
    # skills_manager=None means use singleton
)
# Should not raise "no skills found" - singleton auto-discovers

# Test include_zero_score for debugging
result = select_skills(
    task="random task",
    url=None,
    agent_type=AgentType.BROWSER,
    include_zero_score=True,
)
# Should include all skills even if score=0
```

## Dependencies
- Ticket 01 (Core Types)
- Ticket 02 (Extended SkillsManager with get_skill_with_content)

## Blocked By
- Ticket 01, 02

## Blocks
- Ticket 05 (Browser Integration)
- Ticket 06 (Debug Endpoint)
