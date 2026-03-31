"""
Skills Selector — Intelligent skill selection based on task content and URL context.

Implements weighted scoring for skill selection using triggers, domains,
URL patterns, and tags with token budget management.
"""

import hashlib
import json
import logging
import re
from typing import List, Optional, Tuple
from urllib.parse import urlparse

from app.services.skills_manager import get_skills_manager, SkillsManager, SkillMetadata
from app.services.skills import (
    SCORING_WEIGHTS,
    DEFAULT_SKILL_TOKEN_BUDGET,
    DEFAULT_SKILL_MAX_CONTEXT,
    AgentType,
    SkillMatch,
    SelectedSkill,
    SkillSelectionResult,
    PartitionedSkills,
    get_thresholds,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Token Estimation and Truncation
# ─────────────────────────────────────────────────────────────────────────────


def estimate_tokens(text: str) -> int:
    """
    Estimate token count for text.

    Uses ~4 characters per token as a rough estimate.
    This is conservative for English text.

    Args:
        text: The text to estimate

    Returns:
        Estimated token count
    """
    if not text:
        return 0
    return len(text) // 4


def truncate_to_tokens(text: str, max_tokens: int) -> Tuple[str, bool]:
    """
    Truncate text to fit within token budget, preserving paragraph boundaries.

    Args:
        text: The text to truncate
        max_tokens: Maximum tokens allowed

    Returns:
        Tuple of (truncated text, was_truncated)
    """
    if not text:
        return "", False

    current_tokens = estimate_tokens(text)
    if current_tokens <= max_tokens:
        return text, False

    # Target character count (4 chars per token)
    target_chars = max_tokens * 4

    # Try to break at paragraph boundaries
    paragraphs = text.split("\n\n")
    result_paragraphs = []
    current_length = 0

    for para in paragraphs:
        para_length = len(para) + 2  # +2 for \n\n separator
        if current_length + para_length <= target_chars:
            result_paragraphs.append(para)
            current_length += para_length
        else:
            # Try to fit partial paragraph at sentence boundary
            remaining = target_chars - current_length
            if remaining > 50:  # Only if meaningful space left
                sentences = re.split(r"(?<=[.!?])\s+", para)
                partial = []
                partial_length = 0
                for sent in sentences:
                    if partial_length + len(sent) + 1 <= remaining:
                        partial.append(sent)
                        partial_length += len(sent) + 1
                    else:
                        break
                if partial:
                    result_paragraphs.append(" ".join(partial))
            break

    if result_paragraphs:
        return "\n\n".join(result_paragraphs), True

    # Fallback: hard truncate
    return text[:target_chars], True


# ─────────────────────────────────────────────────────────────────────────────
# URL Matching
# ─────────────────────────────────────────────────────────────────────────────


def extract_domain(url: str) -> Optional[str]:
    """
    Extract domain from URL.

    Args:
        url: The URL to parse

    Returns:
        Domain string (e.g., "linkedin.com") or None
    """
    if not url:
        return None

    try:
        # Add scheme if missing
        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        parsed = urlparse(url)
        return parsed.netloc.lower() if parsed.netloc else None
    except Exception:
        return None


def matches_domain(url: str, domains: List[str]) -> Optional[str]:
    """
    Check if URL matches any of the specified domains.

    Handles www prefix and subdomains.

    Args:
        url: The URL to check
        domains: List of domains to match against

    Returns:
        Matched domain or None
    """
    if not url or not domains:
        return None

    url_domain = extract_domain(url)
    if not url_domain:
        return None

    # Normalize: remove www. prefix for comparison
    url_domain_normalized = url_domain.lstrip("www.")

    for domain in domains:
        domain_lower = domain.lower()
        domain_normalized = domain_lower.lstrip("www.")

        # Exact match
        if url_domain_normalized == domain_normalized:
            return domain

        # Subdomain match (e.g., "jobs.linkedin.com" matches "linkedin.com")
        if url_domain_normalized.endswith("." + domain_normalized):
            return domain

    return None


def _glob_to_regex(pattern: str) -> str:
    """
    Convert glob pattern to regex.

    Supports:
    - ** → .* (match anything)
    - * → [^/]* (match anything except /)
    - ? → . (match single character)

    Does NOT support [abc] character classes.

    Args:
        pattern: Glob pattern

    Returns:
        Regex pattern string
    """
    # Escape regex special chars (except our glob chars)
    result = ""
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            # Check for **
            if i + 1 < len(pattern) and pattern[i + 1] == "*":
                result += ".*"
                i += 2
            else:
                result += "[^/]*"
                i += 1
        elif c == "?":
            result += "."
            i += 1
        elif c in ".^$+{}[]|()":
            result += "\\" + c
            i += 1
        else:
            result += c
            i += 1

    return result


def matches_url_pattern(url: str, patterns: List[str]) -> Optional[str]:
    """
    Check if URL path matches any glob pattern.

    Args:
        url: The URL to check
        patterns: List of glob patterns (e.g., ["/jobs/*", "/search/**"])

    Returns:
        Matched pattern or None
    """
    if not url or not patterns:
        return None

    try:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        parsed = urlparse(url)
        path = parsed.path or "/"
    except Exception:
        return None

    for pattern in patterns:
        regex_pattern = _glob_to_regex(pattern)
        try:
            if re.match(f"^{regex_pattern}$", path):
                return pattern
        except re.error:
            logger.warning(f"Invalid URL pattern: {pattern}")
            continue

    return None


# ─────────────────────────────────────────────────────────────────────────────
# Trigger Matching
# ─────────────────────────────────────────────────────────────────────────────


def find_trigger_matches(task: str, triggers: List[str]) -> List[Tuple[str, bool]]:
    """
    Find trigger phrases that match the task.

    Args:
        task: The task description
        triggers: List of trigger phrases

    Returns:
        List of (trigger, is_exact) tuples
    """
    if not task or not triggers:
        return []

    task_lower = task.lower()
    task_words = set(re.findall(r"\b\w+\b", task_lower))
    matches = []

    for trigger in triggers:
        trigger_lower = trigger.lower()

        # Check for exact phrase match
        if trigger_lower in task_lower:
            matches.append((trigger, True))
            continue

        # Check for partial match (60%+ words)
        trigger_words = set(re.findall(r"\b\w+\b", trigger_lower))
        if not trigger_words:
            continue

        common_words = task_words & trigger_words
        match_ratio = len(common_words) / len(trigger_words)

        if match_ratio >= 0.6:
            matches.append((trigger, False))

    return matches


# ─────────────────────────────────────────────────────────────────────────────
# Tag Matching
# ─────────────────────────────────────────────────────────────────────────────


def find_tag_matches(task: str, tags: List[str]) -> List[str]:
    """
    Find tags whose words appear in the task.

    Args:
        task: The task description
        tags: List of tags (may contain hyphens)

    Returns:
        List of matched tags
    """
    if not task or not tags:
        return []

    task_lower = task.lower()
    task_words = set(re.findall(r"\b\w+\b", task_lower))
    matches = []

    for tag in tags:
        # Split hyphenated tags into words
        tag_words = set(tag.lower().replace("-", " ").split())

        # Match if any tag word appears in task
        if tag_words & task_words:
            matches.append(tag)

    return matches


def _normalize_match_text(value: str) -> str:
    """Normalize freeform text for phrase matching."""
    return re.sub(r"\s+", " ", value.lower()).strip()


def find_force_phrase_matches(task: str, phrases: List[str]) -> List[str]:
    """Find configured force-inject phrases present in the task text."""
    if not task or not phrases:
        return []

    normalized_task = _normalize_match_text(task)
    matches: List[str] = []
    for phrase in phrases:
        normalized_phrase = _normalize_match_text(phrase)
        if normalized_phrase and normalized_phrase in normalized_task:
            matches.append(phrase)
    return matches


def find_slash_command_matches(task: str, slash_commands: List[str]) -> List[str]:
    """Find slash aliases explicitly invoked in the task text."""
    if not task or not slash_commands:
        return []

    aliases_in_task = {
        match.group(1).lower()
        for match in re.finditer(r"(?<!\S)/([a-z0-9][a-z0-9_-]*)", task.lower())
    }
    if not aliases_in_task:
        return []

    matches: List[str] = []
    for command in slash_commands:
        normalized = command.strip().lower().lstrip("/")
        if normalized and normalized in aliases_in_task:
            matches.append(command)
    return matches


# ─────────────────────────────────────────────────────────────────────────────
# Skill Scoring
# ─────────────────────────────────────────────────────────────────────────────


def score_skill(
    skill: SkillMetadata, task: str, url: Optional[str], agent_type: AgentType
) -> SkillMatch:
    """
    Score a skill against task and URL context.

    Args:
        skill: The skill metadata to score
        task: The task description
        url: Optional current URL
        agent_type: The agent type requesting skills

    Returns:
        SkillMatch with score and reasons
    """
    match = SkillMatch(
        name=skill.name,
        score=0,
        token_estimate=0,
        max_context_tokens=skill.max_context_tokens or DEFAULT_SKILL_MAX_CONTEXT,
        allowed_tools=skill.allowed_tools,
    )

    force_phrase_matches = find_force_phrase_matches(
        task, getattr(skill, "force_inject_phrases", None) or []
    )
    slash_alias_matches = find_slash_command_matches(
        task, getattr(skill, "slash_commands", None) or []
    )
    has_explicit_override = bool(force_phrase_matches or slash_alias_matches)

    # Check agent type compatibility
    if skill.agent_types:
        agent_type_lower = agent_type.value.lower()
        skill_agent_types = [at.lower() for at in skill.agent_types]
        if agent_type_lower not in skill_agent_types:
            match.add_reason(
                "agent_type_mismatch",
                0,
                f"Skill is for {skill.agent_types}, not {agent_type.value}",
            )
            if not has_explicit_override:
                # Set score to 0 explicitly (no positive scoring will apply)
                match.score = 0
                return match

    # Score trigger matches
    if skill.triggers:
        trigger_matches = find_trigger_matches(task, skill.triggers)
        for trigger, is_exact in trigger_matches:
            if is_exact:
                match.add_reason(
                    "trigger_exact",
                    SCORING_WEIGHTS["trigger_exact"],
                    f"Exact trigger: '{trigger}'",
                )
            else:
                match.add_reason(
                    "trigger_partial",
                    SCORING_WEIGHTS["trigger_partial"],
                    f"Partial trigger: '{trigger}'",
                )

    # Score domain match
    if url and skill.domains:
        matched_domain = matches_domain(url, skill.domains)
        if matched_domain:
            match.add_reason(
                "domain_match",
                SCORING_WEIGHTS["domain_match"],
                f"Domain match: {matched_domain}",
            )

    # Score URL pattern match
    if url and skill.url_patterns:
        matched_pattern = matches_url_pattern(url, skill.url_patterns)
        if matched_pattern:
            match.add_reason(
                "url_pattern",
                SCORING_WEIGHTS["url_pattern"],
                f"URL pattern: {matched_pattern}",
            )

    # Score tag matches
    if skill.tags:
        tag_matches = find_tag_matches(task, skill.tags)
        for tag in tag_matches:
            match.add_reason(
                "tag_match", SCORING_WEIGHTS["tag_match"], f"Tag match: '{tag}'"
            )

    for phrase in force_phrase_matches:
        match.add_reason(
            "force_phrase",
            1000,
            f"Force phrase: '{phrase}'",
        )

    for alias in slash_alias_matches:
        match.add_reason(
            "slash_alias",
            1000,
            f"Slash alias: '/{alias.lstrip('/')}'",
        )

    return match


# ─────────────────────────────────────────────────────────────────────────────
# Skill Selection
# ─────────────────────────────────────────────────────────────────────────────


def select_skills(
    task: str,
    url: Optional[str] = None,
    agent_type: AgentType = AgentType.COORDINATOR,
    skills_manager: Optional[SkillsManager] = None,
    budget_tokens: int = DEFAULT_SKILL_TOKEN_BUDGET,
    max_skills: int = 3,
    include_content: bool = True,
    min_score: int = 0,
    include_zero_score: bool = False,
) -> SkillSelectionResult:
    """
    Select skills for a task based on weighted scoring.

    Args:
        task: The task description
        url: Optional current URL for domain/pattern matching
        agent_type: The agent type requesting skills
        skills_manager: Optional SkillsManager instance (uses singleton if not provided)
        budget_tokens: Total token budget for selected skills
        max_skills: Maximum number of skills to select
        include_content: Whether to load skill content
        min_score: Minimum score required for selection (0 means any positive score)
        include_zero_score: Whether to include zero-score skills in candidates

    Returns:
        SkillSelectionResult with selected skills and all candidates
    """
    if skills_manager is None:
        skills_manager = get_skills_manager()

    # Get skills for this agent type
    all_skills = skills_manager.list_skills_for_agent(
        agent_type.value, include_unspecified=True
    )

    # Score all skills
    candidates: List[SkillMatch] = []
    for skill in all_skills:
        match = score_skill(skill, task, url, agent_type)
        candidates.append(match)

    # Sort deterministically: score desc, then name asc for ties
    candidates.sort(key=lambda m: (-m.score, m.name))

    # Filter candidates
    if not include_zero_score:
        scored_candidates = [c for c in candidates if c.score > 0]
    else:
        scored_candidates = candidates

    # Apply min_score filter for selection
    selectable = [
        c
        for c in scored_candidates
        if c.score > min_score or (min_score == 0 and c.score > 0)
    ]

    # Select top skills within token budget
    selected: List[SelectedSkill] = []
    remaining_budget = budget_tokens

    for candidate in selectable[:max_skills]:
        if not include_content:
            # Just add without content
            selected_skill = SelectedSkill(
                name=candidate.name,
                score=candidate.score,
                reasons=candidate.reasons,
                token_estimate=0,
                max_context_tokens=candidate.max_context_tokens,
                allowed_tools=candidate.allowed_tools,
                content="",
                description="",
            )
            selected.append(selected_skill)
            continue

        # Load skill content
        skill_data = skills_manager.get_skill_with_content(candidate.name)
        if not skill_data:
            continue

        content = skill_data.get("content", "")
        description = skill_data.get("description", "")

        # Estimate tokens
        token_estimate = estimate_tokens(content)

        # Apply skill's max_context_tokens limit
        skill_max = candidate.max_context_tokens
        if token_estimate > skill_max:
            content, _ = truncate_to_tokens(content, skill_max)
            token_estimate = estimate_tokens(content)
            candidate.truncated = True

        # Check against remaining budget
        if token_estimate > remaining_budget:
            # Try to fit with truncation
            if remaining_budget > 100:  # Only if meaningful budget left
                content, _ = truncate_to_tokens(content, remaining_budget)
                token_estimate = estimate_tokens(content)
                candidate.truncated = True
            else:
                break

        # Create selected skill
        selected_skill = SelectedSkill(
            name=candidate.name,
            score=candidate.score,
            reasons=candidate.reasons,
            token_estimate=token_estimate,
            max_context_tokens=candidate.max_context_tokens,
            allowed_tools=candidate.allowed_tools,
            truncated=candidate.truncated,
            content=content,
            description=description,
        )

        selected.append(selected_skill)
        remaining_budget -= token_estimate

        if remaining_budget <= 0:
            break

    logger.info(
        f"[SKILLS_SELECTOR] Selected {len(selected)} skills for task "
        f"(agent={agent_type.value}, budget={budget_tokens}, used={budget_tokens - remaining_budget})"
    )

    return SkillSelectionResult(
        task=task,
        url=url,
        agent_type=agent_type,
        budget_tokens=budget_tokens,
        remaining_budget=remaining_budget,
        selected=selected,
        candidates=candidates if include_zero_score else scored_candidates,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Telemetry / Logging Functions
# ─────────────────────────────────────────────────────────────────────────────


def log_skill_selection(
    selection: SkillSelectionResult, context: Optional[str] = None
) -> None:
    """Log skill selection for observability."""
    selected_names = [s.name for s in selection.selected]
    total_tokens = selection.budget_tokens - selection.remaining_budget

    logger.info(
        f"[SKILLS_TELEMETRY] Selection: task='{selection.task[:50]}...' "
        f"agent={selection.agent_type.value} "
        f"selected={selected_names} "
        f"tokens={total_tokens}/{selection.budget_tokens} "
        f"context={context or 'none'}"
    )


def log_skill_execution(
    skill_name: str, success: bool, duration_ms: int, error: Optional[str] = None
) -> None:
    """Log skill execution result for observability."""
    status = "success" if success else "failure"
    logger.info(
        f"[SKILLS_TELEMETRY] Execution: skill={skill_name} "
        f"status={status} duration_ms={duration_ms} "
        f"error={error or 'none'}"
    )


def log_skill_reeval(
    reason: str, old_skills: List[str], new_skills: List[str], url: Optional[str]
) -> None:
    """Log skill re-evaluation for observability."""
    logger.info(
        f"[SKILLS_TELEMETRY] Reeval: reason={reason} "
        f"old={old_skills} new={new_skills} url={url or 'none'}"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Skill Partitioning (Skills V2)
# ─────────────────────────────────────────────────────────────────────────────


def score_all_candidates(
    task: str,
    url: Optional[str] = None,
    agent_type: AgentType = AgentType.COORDINATOR,
    skills_manager: Optional[SkillsManager] = None,
    include_zero_score: bool = False,
) -> List[SkillMatch]:
    """
    Score ALL skills for a task without budget constraints.

    Unlike select_skills(), this returns all scored candidates without
    applying any selection or content loading.

    Args:
        task: The task description
        url: Optional current URL for domain/pattern matching
        agent_type: The agent type requesting skills
        skills_manager: Optional SkillsManager instance
        include_zero_score: Whether to include zero-score skills

    Returns:
        List of SkillMatch objects sorted by score descending
    """
    if skills_manager is None:
        skills_manager = get_skills_manager()

    # Get skills for this agent type
    all_skills = skills_manager.list_skills_for_agent(
        agent_type.value, include_unspecified=True
    )

    # Score all skills
    candidates: List[SkillMatch] = []
    for skill in all_skills:
        match = score_skill(skill, task, url, agent_type)

        # Attach metadata flags to match for partition logic
        # We'll store these in a way that partition_skills can access
        setattr(match, "_force_inject", getattr(skill, "force_inject", False))
        setattr(match, "_available_only", getattr(skill, "available_only", False))
        setattr(match, "_description", skill.description)
        setattr(
            match,
            "_matched_force_phrase",
            any(reason.kind == "force_phrase" for reason in match.reasons),
        )
        setattr(
            match,
            "_matched_slash_alias",
            any(reason.kind == "slash_alias" for reason in match.reasons),
        )

        candidates.append(match)

    # Sort deterministically: score desc, then name asc for ties
    candidates.sort(key=lambda m: (-m.score, m.name))

    # Filter out zero scores unless requested
    if not include_zero_score:
        candidates = [c for c in candidates if c.score > 0]

    return candidates


def partition_skills(
    candidates: List[SkillMatch],
    agent_type: AgentType = AgentType.COORDINATOR,
    budget_tokens: int = DEFAULT_SKILL_TOKEN_BUDGET,
    skills_manager: Optional[SkillsManager] = None,
    high_threshold: Optional[int] = None,
    low_threshold: Optional[int] = None,
) -> PartitionedSkills:
    """
    Partition scored candidates into inject/available/ignored tiers.

    Tiers:
    - inject: score >= high_threshold (or force_inject=True with score > 0)
    - available: low_threshold <= score < high_threshold (or available_only=True)
    - ignored: score < low_threshold

    Args:
        candidates: List of scored SkillMatch objects (from score_all_candidates)
        agent_type: The agent type for threshold lookup
        budget_tokens: Token budget for injected skills
        skills_manager: Optional SkillsManager for loading content
        high_threshold: Override high threshold (uses agent default if None)
        low_threshold: Override low threshold (uses agent default if None)

    Returns:
        PartitionedSkills with skills split into tiers
    """
    if skills_manager is None:
        skills_manager = get_skills_manager()

    # Get thresholds
    thresholds = get_thresholds(agent_type)
    high = high_threshold if high_threshold is not None else thresholds.high
    low = low_threshold if low_threshold is not None else thresholds.low

    inject: List[SelectedSkill] = []
    available: List[SkillMatch] = []
    ignored: List[SkillMatch] = []

    remaining_budget = budget_tokens

    for candidate in candidates:
        score = candidate.score

        # Get metadata flags (attached by score_all_candidates)
        force_inject = getattr(candidate, "_force_inject", False)
        available_only = getattr(candidate, "_available_only", False)
        description = getattr(candidate, "_description", "")

        # Determine tier
        explicit_injection = bool(
            getattr(candidate, "_matched_force_phrase", False)
            or getattr(candidate, "_matched_slash_alias", False)
        )

        if explicit_injection:
            selected = _load_skill_for_injection(
                candidate, description, skills_manager, remaining_budget
            )
            if selected:
                inject.append(selected)
                remaining_budget -= selected.token_estimate
            else:
                logger.debug(
                    f"Skill '{candidate.name}' (explicit injection) over budget, demoting to available"
                )
                available.append(candidate)

        elif available_only:
            # Never auto-inject, always goes to available tier if score > 0
            if score > 0:
                available.append(candidate)
            else:
                ignored.append(candidate)

        elif force_inject and score > 0:
            # Force inject bypasses high threshold
            selected = _load_skill_for_injection(
                candidate, description, skills_manager, remaining_budget
            )
            if selected:
                inject.append(selected)
                remaining_budget -= selected.token_estimate
            else:
                # Demote to available if can't inject (budget exceeded)
                logger.debug(
                    f"Skill '{candidate.name}' (force_inject) over budget, demoting to available"
                )
                available.append(candidate)

        elif score >= high:
            # High confidence - inject tier
            selected = _load_skill_for_injection(
                candidate, description, skills_manager, remaining_budget
            )
            if selected:
                inject.append(selected)
                remaining_budget -= selected.token_estimate
            else:
                # Demote to available if can't inject (budget exceeded)
                logger.debug(
                    f"Skill '{candidate.name}' over budget, demoting to available"
                )
                available.append(candidate)

        elif score >= low:
            # Medium confidence - available tier
            available.append(candidate)

        else:
            # Low confidence - ignored tier
            ignored.append(candidate)

    inject_tokens = budget_tokens - remaining_budget

    logger.info(
        f"[SKILLS_PARTITION] agent={agent_type.value} thresholds=({high}/{low}) "
        f"inject={len(inject)} available={len(available)} ignored={len(ignored)} "
        f"tokens={inject_tokens}/{budget_tokens}"
    )

    return PartitionedSkills(
        inject=inject,
        available=available,
        ignored=ignored,
        high_threshold=high,
        low_threshold=low,
        agent_type=agent_type,
        inject_token_total=inject_tokens,
    )


def _load_skill_for_injection(
    candidate: SkillMatch,
    description: str,
    skills_manager: SkillsManager,
    remaining_budget: int,
) -> Optional[SelectedSkill]:
    """
    Load skill content for injection, respecting budget constraints.

    Skills that exceed the remaining budget are NOT truncated to fit.
    Instead, this returns None so the caller can demote them to the
    available tier.

    Args:
        candidate: The SkillMatch to load
        description: Skill description
        skills_manager: SkillsManager instance
        remaining_budget: Remaining token budget

    Returns:
        SelectedSkill with content loaded, or None if budget exceeded
    """
    if remaining_budget <= 100:
        # Not enough budget for meaningful content
        return None

    # Load skill content
    skill_data = skills_manager.get_skill_with_content(candidate.name)
    if not skill_data:
        return None

    content = skill_data.get("content", "")

    # Estimate tokens
    token_estimate = estimate_tokens(content)

    # Apply skill's max_context_tokens limit (this is a per-skill limit, not budget)
    skill_max = candidate.max_context_tokens
    truncated = False
    if token_estimate > skill_max:
        content, _ = truncate_to_tokens(content, skill_max)
        token_estimate = estimate_tokens(content)
        truncated = True

    # Check against remaining budget - if still over, return None to demote
    if token_estimate > remaining_budget:
        logger.debug(
            f"Skill '{candidate.name}' exceeds budget ({token_estimate} > {remaining_budget}), "
            "will be demoted to available tier"
        )
        return None

    return SelectedSkill(
        name=candidate.name,
        score=candidate.score,
        reasons=candidate.reasons,
        token_estimate=token_estimate,
        max_context_tokens=candidate.max_context_tokens,
        allowed_tools=candidate.allowed_tools,
        truncated=truncated,
        content=content,
        description=description,
        force_inject=getattr(candidate, "_force_inject", False),
        available_only=getattr(candidate, "_available_only", False),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Shared Partitioned Selection (LOBSTER2-002)
# ─────────────────────────────────────────────────────────────────────────────


def _compute_task_hash(
    task: str,
    url: Optional[str],
    agent_type: AgentType,
    budget_tokens: int,
    high_threshold: int,
    low_threshold: int,
) -> str:
    """Deterministic SHA-256 over scoring-relevant inputs."""
    payload = json.dumps(
        {
            "task": task,
            "url": url,
            "agent_type": agent_type.value,
            "budget_tokens": budget_tokens,
            "high_threshold": high_threshold,
            "low_threshold": low_threshold,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _compute_selection_id(task_hash: str, ordered_candidates: List[str]) -> str:
    """Deterministic ID from task_hash + ordered candidate names."""
    payload = json.dumps(
        {
            "task_hash": task_hash,
            "candidates": ordered_candidates,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def execute_partitioned_selection(
    task: str,
    url: Optional[str] = None,
    agent_type: AgentType = AgentType.COORDINATOR,
    budget_tokens: int = DEFAULT_SKILL_TOKEN_BUDGET,
    high_threshold: Optional[int] = None,
    low_threshold: Optional[int] = None,
    skills_manager: Optional[SkillsManager] = None,
    runtime: str = "coordinator",
    runtime_variant: Optional[str] = None,
) -> PartitionedSkills:
    """
    Shared entry point for partitioned skill selection.

    All runtimes (coordinator, browser, browser_v2_loader) call this
    instead of score_all_candidates() + partition_skills() directly.

    Args:
        task: The task description
        url: Optional current URL for domain/pattern matching
        agent_type: The agent type requesting skills
        budget_tokens: Token budget for injected skills
        high_threshold: Override high threshold (uses agent default if None)
        low_threshold: Override low threshold (uses agent default if None)
        skills_manager: Optional SkillsManager instance (uses singleton if None)
        runtime: "coordinator" or "browser"
        runtime_variant: Optional finer granularity (e.g. "browser_v2_loader")

    Returns:
        PartitionedSkills with skills split into tiers
    """
    if skills_manager is None:
        skills_manager = get_skills_manager()

    # Resolve thresholds for hash computation
    thresholds = get_thresholds(agent_type)
    resolved_high = high_threshold if high_threshold is not None else thresholds.high
    resolved_low = low_threshold if low_threshold is not None else thresholds.low

    # Score and partition
    candidates = score_all_candidates(task, url, agent_type, skills_manager)
    partitioned = partition_skills(
        candidates,
        agent_type,
        budget_tokens,
        skills_manager,
        high_threshold,
        low_threshold,
    )

    # Compute deterministic identifiers
    task_hash = _compute_task_hash(
        task,
        url,
        agent_type,
        budget_tokens,
        resolved_high,
        resolved_low,
    )
    ordered_candidates = [c.name for c in candidates]
    selection_id = _compute_selection_id(task_hash, ordered_candidates)

    # Emit skills.selection.executed (INFO)
    executed_payload = {
        "event": "skills.selection.executed",
        "runtime": runtime,
        "task_hash": task_hash,
        "selected_names": partitioned.inject_names,
        "inject_token_total": partitioned.inject_token_total,
        "threshold_high": resolved_high,
        "threshold_low": resolved_low,
    }
    if runtime_variant:
        executed_payload["runtime_variant"] = runtime_variant
    logger.info("[SKILLS_SELECTION] %s", json.dumps(executed_payload))

    # Emit skills.selection.trace (DEBUG)
    trace_payload = {
        "event": "skills.selection.trace",
        "selection_id": selection_id,
        "runtime": runtime,
        "task_hash": task_hash,
        "inputs": {
            "task": task[:200],
            "url": url,
            "agent_type": agent_type.value,
            "budget_tokens": budget_tokens,
            "high_threshold": resolved_high,
            "low_threshold": resolved_low,
        },
        "ordered_candidates": ordered_candidates,
    }
    if runtime_variant:
        trace_payload["runtime_variant"] = runtime_variant
    logger.debug("[SKILLS_SELECTION] %s", json.dumps(trace_payload))

    return partitioned
