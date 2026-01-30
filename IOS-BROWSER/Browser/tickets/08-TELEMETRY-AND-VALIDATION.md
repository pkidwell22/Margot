# Ticket 08: Telemetry and Validation

## Summary
Add structured logging for skill usage and update the skill validation script to check new frontmatter fields.

## Priority
**P2 - Observability**

## Effort
~2 hours

## Files to Modify

### `margot-backend/app/services/browser_control/agent.py`

#### Add Skill Telemetry Logging

```python
import structlog
from typing import Optional
from app.services.skills.types import SkillSelectionResult

logger = structlog.get_logger(__name__)


def log_skill_selection(
    selection: SkillSelectionResult,
    context: str = "initial",
) -> None:
    """
    Log skill selection for telemetry.
    
    Args:
        selection: The skill selection result
        context: When this selection happened (initial, reeval, domain_change)
    """
    logger.info(
        "skill_selection",
        context=context,
        task=selection.task[:100] if selection.task else None,
        url=selection.url,
        agent_type=selection.agent_type.value,
        selected_skills=[s.name for s in selection.selected],
        selected_count=len(selection.selected),
        candidate_count=len(selection.candidates),
        budget_tokens=selection.budget_tokens,
        budget_used=selection.budget_tokens - selection.remaining_budget,
        top_scores=[
            {"skill": c.name, "score": c.score}
            for c in selection.candidates[:5]
        ],
    )


def log_skill_execution(
    skill_name: str,
    success: bool,
    duration_ms: int,
    error: Optional[str] = None,
) -> None:
    """
    Log skill execution result.
    """
    logger.info(
        "skill_execution",
        skill_name=skill_name,
        success=success,
        duration_ms=duration_ms,
        error=error,
    )


def log_skill_reeval(
    reason: str,
    old_skills: list[str],
    new_skills: list[str],
    url: Optional[str] = None,
) -> None:
    """
    Log skill re-evaluation event.
    """
    logger.info(
        "skill_reeval",
        reason=reason,
        old_skills=old_skills,
        new_skills=new_skills,
        url=url,
        skills_changed=old_skills != new_skills,
    )
```

### `margot-backend/scripts/validate_skills.py`

#### Update Validation Script

```python
#!/usr/bin/env python3
"""
Validate all skills in the skills directory.

Checks:
- Required frontmatter fields (name, description)
- New optional fields have correct types
- Triggers are strings
- Domains are valid format (including localhost for testing)
- URL patterns are valid glob syntax
- Agent types are valid enum values
- Token limits are positive integers
"""

import sys
import re
from pathlib import Path
from typing import List, Tuple, Optional
import yaml

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.skills.types import AgentType


SKILLS_DIR = Path(__file__).parent.parent / "skills"
REQUIRED_FIELDS = {"name", "description"}
VALID_AGENT_TYPES = {e.value for e in AgentType}


class ValidationError:
    def __init__(self, skill_path: Path, field: str, message: str):
        self.skill_path = skill_path
        self.field = field
        self.message = message
    
    def __str__(self):
        return f"{self.skill_path.name}/{self.field}: {self.message}"


def extract_frontmatter(content: str) -> Optional[dict]:
    """Extract YAML frontmatter from SKILL.md content."""
    if not content.startswith("---"):
        return None
    
    end_idx = content.find("---", 3)
    if end_idx == -1:
        return None
    
    yaml_content = content[3:end_idx].strip()
    try:
        return yaml.safe_load(yaml_content)
    except yaml.YAMLError:
        return None


def validate_skill(skill_path: Path) -> List[ValidationError]:
    """Validate a single skill file."""
    errors = []
    
    # Read content
    skill_md = skill_path / "SKILL.md"
    if not skill_md.exists():
        errors.append(ValidationError(skill_path, "SKILL.md", "File not found"))
        return errors
    
    content = skill_md.read_text()
    frontmatter = extract_frontmatter(content)
    
    if frontmatter is None:
        errors.append(ValidationError(skill_path, "frontmatter", "Invalid or missing YAML frontmatter"))
        return errors
    
    # Check required fields
    for field in REQUIRED_FIELDS:
        if field not in frontmatter or not frontmatter[field]:
            errors.append(ValidationError(skill_path, field, f"Required field '{field}' is missing"))
    
    # Validate name format (kebab-case)
    name = frontmatter.get("name", "")
    if name and not re.match(r'^[a-z][a-z0-9-]*$', name):
        errors.append(ValidationError(
            skill_path, "name",
            f"Name '{name}' must be kebab-case (lowercase letters, numbers, hyphens)"
        ))
    
    # Validate agent_types (accept both snake_case and kebab-case)
    agent_types = frontmatter.get("agent_types") or frontmatter.get("agent-types")
    if agent_types is not None:
        if not isinstance(agent_types, list):
            errors.append(ValidationError(skill_path, "agent_types", "Must be a list"))
        else:
            for at in agent_types:
                if at not in VALID_AGENT_TYPES:
                    errors.append(ValidationError(
                        skill_path, "agent_types",
                        f"Invalid agent type '{at}'. Valid: {VALID_AGENT_TYPES}"
                    ))
    
    # Validate triggers
    triggers = frontmatter.get("triggers")
    if triggers is not None:
        if not isinstance(triggers, list):
            errors.append(ValidationError(skill_path, "triggers", "Must be a list"))
        else:
            for trigger in triggers:
                if not isinstance(trigger, str):
                    errors.append(ValidationError(skill_path, "triggers", f"Trigger must be string, got {type(trigger)}"))
                elif len(trigger) < 2:
                    errors.append(ValidationError(skill_path, "triggers", f"Trigger '{trigger}' is too short"))
    
    # Validate domains (allow localhost, IPs, and normal domains)
    domains = frontmatter.get("domains")
    if domains is not None:
        if not isinstance(domains, list):
            errors.append(ValidationError(skill_path, "domains", "Must be a list"))
        else:
            # Pattern allows: domain.tld, localhost, 127.0.0.1, any IP
            domain_pattern = r'^([a-zA-Z0-9][a-zA-Z0-9.-]*\.[a-zA-Z]{2,}|localhost|127\.0\.0\.1|\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})$'
            for domain in domains:
                if not isinstance(domain, str):
                    errors.append(ValidationError(skill_path, "domains", "Domain must be string"))
                elif not re.match(domain_pattern, domain):
                    errors.append(ValidationError(skill_path, "domains", f"Invalid domain format: '{domain}'"))
    
    # Validate url_patterns
    url_patterns = frontmatter.get("url_patterns") or frontmatter.get("url-patterns")
    if url_patterns is not None:
        if not isinstance(url_patterns, list):
            errors.append(ValidationError(skill_path, "url_patterns", "Must be a list"))
        else:
            for pattern in url_patterns:
                if not isinstance(pattern, str):
                    errors.append(ValidationError(skill_path, "url_patterns", "Pattern must be string"))
                elif not pattern.startswith("/"):
                    errors.append(ValidationError(
                        skill_path, "url_patterns",
                        f"Pattern '{pattern}' must start with '/'"
                    ))
    
    # Validate allowed_tools (accept both snake_case and kebab-case)
    allowed_tools = frontmatter.get("allowed_tools") or frontmatter.get("allowed-tools")
    if allowed_tools is not None:
        if isinstance(allowed_tools, str):
            # Allow comma-separated string (legacy format)
            pass
        elif isinstance(allowed_tools, list):
            for tool in allowed_tools:
                if not isinstance(tool, str):
                    errors.append(ValidationError(skill_path, "allowed_tools", "Tool must be string"))
        else:
            errors.append(ValidationError(skill_path, "allowed_tools", "Must be a list or comma-separated string"))
    
    # Validate max_context_tokens (accept both formats)
    max_tokens = frontmatter.get("max_context_tokens") or frontmatter.get("max-context-tokens")
    if max_tokens is not None:
        if not isinstance(max_tokens, int):
            errors.append(ValidationError(skill_path, "max_context_tokens", "Must be an integer"))
        elif max_tokens < 100:
            errors.append(ValidationError(skill_path, "max_context_tokens", "Must be at least 100"))
        elif max_tokens > 10000:
            errors.append(ValidationError(skill_path, "max_context_tokens", "Should not exceed 10000"))
    
    # Validate tags
    tags = frontmatter.get("tags")
    if tags is not None:
        if not isinstance(tags, list):
            errors.append(ValidationError(skill_path, "tags", "Must be a list"))
        else:
            for tag in tags:
                if not isinstance(tag, str):
                    errors.append(ValidationError(skill_path, "tags", "Tag must be string"))
                elif not re.match(r'^[a-z][a-z0-9-]*$', tag):
                    errors.append(ValidationError(skill_path, "tags", f"Tag '{tag}' must be kebab-case"))
    
    # Check content exists after frontmatter
    content_after_frontmatter = content.split("---", 2)
    if len(content_after_frontmatter) < 3 or not content_after_frontmatter[2].strip():
        errors.append(ValidationError(skill_path, "content", "No content after frontmatter"))
    
    return errors


def validate_all_skills() -> Tuple[int, int, List[ValidationError]]:
    """Validate all skills in the skills directory."""
    if not SKILLS_DIR.exists():
        print(f"Skills directory not found: {SKILLS_DIR}")
        return 0, 0, []
    
    all_errors = []
    total = 0
    valid = 0
    
    for skill_dir in sorted(SKILLS_DIR.iterdir()):
        if not skill_dir.is_dir() or skill_dir.name.startswith("."):
            continue
        
        total += 1
        errors = validate_skill(skill_dir)
        
        if errors:
            all_errors.extend(errors)
            print(f"❌ {skill_dir.name}")
            for error in errors:
                print(f"   - {error.field}: {error.message}")
        else:
            valid += 1
            print(f"✓ {skill_dir.name}")
    
    return total, valid, all_errors


def main():
    print("Validating skills...\n")
    
    total, valid, errors = validate_all_skills()
    
    print(f"\n{'='*50}")
    print(f"Total: {total} skills")
    print(f"Valid: {valid} skills")
    print(f"Errors: {len(errors)}")
    
    if errors:
        print(f"\n⚠️  {len(errors)} validation error(s) found")
        sys.exit(1)
    else:
        print("\n✓ All skills valid")
        sys.exit(0)


if __name__ == "__main__":
    main()
```

## Acceptance Criteria

- [ ] Skill selection logged with structured fields
- [ ] Skill execution logged with success/failure
- [ ] Skill re-evaluation logged with reason
- [ ] Validation script checks all new fields
- [ ] Validation accepts both snake_case and kebab-case keys
- [ ] Validation accepts localhost and IP addresses
- [ ] Validation script exits non-zero on errors
- [ ] CI can run validation script

## Dependencies
- Ticket 01 (Core Types - for AgentType enum)

## Blocked By
- Ticket 01

## Blocks
Nothing (parallel development path)
