# Ticket 02: Extend SkillsManager Metadata

## Summary
Extend the existing SkillsManager to parse and store the new SKILL.md frontmatter fields.

## Priority
**P0 - Foundation**

## Effort
~2 hours

## ⚠️ Known Issues Addressed

1. **Frontmatter key mismatch**: Current manager uses `allowed-tools` (kebab), new spec uses `allowed_tools` (snake). Support both, normalize to snake_case.
2. **list_skills() returns dicts, not SkillMetadata**: `list_skills_for_agent()` must iterate `self.skills.values()` directly.

---

## Files to Modify

### `margot-backend/app/services/skills_manager.py`

#### Update `ALLOWED_FIELDS` to Support Both Formats

```python
# Support both kebab-case (legacy) and snake_case (new)
ALLOWED_FIELDS = {
    # Required
    "name", "description",
    # Legacy format (kebab-case)
    "allowed-tools", "required-context", "success-criteria",
    "agent-types", "url-patterns", "max-context-tokens",
    # New format (snake_case) - preferred
    "allowed_tools", "required_context", "success_criteria",
    "agent_types", "url_patterns", "max_context_tokens",
    # Common (no difference)
    "license", "triggers", "domains", "tags",
}

def _normalize_key(key: str) -> str:
    """Convert kebab-case to snake_case for consistency."""
    return key.replace("-", "_")
```

#### Update `SkillMetadata` dataclass

```python
from dataclasses import dataclass, field
from typing import Optional, List, Dict
from datetime import datetime
from pathlib import Path

@dataclass
class SkillMetadata:
    """Metadata extracted from SKILL.md frontmatter."""
    # REQUIRED
    name: str
    description: str
    path: Path
    
    # EXISTING FIELDS (keep for backward compatibility)
    allowed_tools: Optional[List[str]] = None
    license: Optional[str] = None
    metadata: Dict[str, str] = field(default_factory=dict)
    
    # NEW ROUTING/MATCHING FIELDS
    agent_types: Optional[List[str]] = None      # ["browser", "coordinator"]
    triggers: Optional[List[str]] = None          # ["apply to jobs", "easy apply"]
    domains: Optional[List[str]] = None           # ["linkedin.com"]
    url_patterns: Optional[List[str]] = None      # ["/jobs/*"]
    required_context: Optional[List[str]] = None  # ["user.email"]
    tags: Optional[List[str]] = None              # ["job-search", "automation"]
    
    # NEW EXECUTION FIELDS
    max_context_tokens: Optional[int] = None      # Default: 1500
    success_criteria: Optional[str] = None        # How to know skill succeeded
    
    # COMPUTED FIELDS
    last_modified: Optional[datetime] = None
    has_scripts: bool = False
    has_references: bool = False
```

#### Update `_parse_frontmatter()` method

```python
def _parse_frontmatter(self, content: str, skill_path: Path) -> Optional[SkillMetadata]:
    """Parse YAML frontmatter from SKILL.md content."""
    
    # Existing frontmatter extraction logic...
    frontmatter = self._extract_yaml_block(content)
    if not frontmatter:
        return None
    
    # Normalize all keys to snake_case
    normalized = {}
    for key, value in frontmatter.items():
        normalized_key = _normalize_key(key)
        normalized[normalized_key] = value
    
    # Validate required fields
    name = normalized.get("name")
    description = normalized.get("description")
    if not name or not description:
        logger.warning(f"Skill at {skill_path} missing required name/description")
        return None
    
    # Parse new fields with defaults
    return SkillMetadata(
        name=name,
        description=description,
        path=skill_path,
        # Existing (normalized from allowed-tools or allowed_tools)
        allowed_tools=normalized.get("allowed_tools"),
        license=normalized.get("license"),
        metadata={k: v for k, v in normalized.items() 
                  if k not in self.KNOWN_FRONTMATTER_KEYS},
        # New fields
        agent_types=normalized.get("agent_types"),
        triggers=normalized.get("triggers"),
        domains=normalized.get("domains"),
        url_patterns=normalized.get("url_patterns"),
        required_context=normalized.get("required_context"),
        tags=normalized.get("tags"),
        max_context_tokens=normalized.get("max_context_tokens"),
        success_criteria=normalized.get("success_criteria"),
        # Computed
        last_modified=self._get_file_mtime(skill_path),
        has_scripts=self._has_scripts_dir(skill_path),
        has_references=self._has_references_dir(skill_path),
    )

# Known keys after normalization (all snake_case)
KNOWN_FRONTMATTER_KEYS = {
    "name", "description", "allowed_tools", "license",
    "agent_types", "triggers", "domains", "url_patterns",
    "required_context", "tags", "max_context_tokens", "success_criteria",
}
```

#### Add helper method for filtering by agent type

```python
def list_skills_for_agent(
    self,
    agent_type: str,
    include_unspecified: bool = True,
) -> List[SkillMetadata]:
    """
    List skills available for a specific agent type.
    
    Args:
        agent_type: Agent type to filter by (browser, coordinator, etc.)
        include_unspecified: If True, include skills with no agent_types defined
    
    Returns:
        List of matching SkillMetadata
    """
    # IMPORTANT: Use self.skills.values() directly, NOT list_skills()
    # list_skills() returns dicts, we need SkillMetadata objects
    results = []
    
    for skill in self.skills.values():
        if skill.agent_types is None:
            if include_unspecified:
                results.append(skill)
        elif agent_type in skill.agent_types:
            results.append(skill)
    
    return results
```

#### Add method to get skill with content (for selector)

```python
def get_skill_with_content(self, name: str) -> Optional[Dict[str, Any]]:
    """
    Get skill metadata AND content as a dict.
    
    This is what the selector needs - combines metadata with loaded content.
    
    Args:
        name: Skill name
    
    Returns:
        Dict with all metadata fields plus 'content' key, or None
    """
    metadata = self.skills.get(name)
    if not metadata:
        return None
    
    # Load content
    content = self.get_skill_content(name)
    
    # Build dict from metadata
    result = {
        "name": metadata.name,
        "description": metadata.description,
        "path": str(metadata.path),
        "content": content or "",
        "allowed_tools": metadata.allowed_tools,
        "agent_types": metadata.agent_types,
        "triggers": metadata.triggers,
        "domains": metadata.domains,
        "url_patterns": metadata.url_patterns,
        "tags": metadata.tags,
        "max_context_tokens": metadata.max_context_tokens,
        "success_criteria": metadata.success_criteria,
    }
    
    return result
```

### `margot-backend/app/routers/skills.py`

#### Update response models

```python
from typing import Optional, List
from pydantic import BaseModel

class SkillSummary(BaseModel):
    """Summary for skill listing."""
    name: str
    description: str
    path: str
    # New optional fields
    agent_types: Optional[List[str]] = None
    triggers: Optional[List[str]] = None
    domains: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    max_context_tokens: Optional[int] = None

class SkillDetail(BaseModel):
    """Full skill details."""
    name: str
    description: str
    content: str
    path: str
    allowed_tools: Optional[List[str]] = None
    # New fields
    agent_types: Optional[List[str]] = None
    triggers: Optional[List[str]] = None
    domains: Optional[List[str]] = None
    url_patterns: Optional[List[str]] = None
    required_context: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    max_context_tokens: Optional[int] = None
    success_criteria: Optional[str] = None
    has_scripts: bool = False
    has_references: bool = False
```

### `margot-ui/src/services/skillsApi.ts`

#### Update TypeScript types

```typescript
export interface SkillSummary {
  name: string;
  description: string;
  path: string;
  // New optional fields
  agent_types?: string[];
  triggers?: string[];
  domains?: string[];
  tags?: string[];
  max_context_tokens?: number;
}

export interface SkillDetail extends SkillSummary {
  content: string;
  allowed_tools?: string[];
  url_patterns?: string[];
  required_context?: string[];
  success_criteria?: string;
  has_scripts: boolean;
  has_references: boolean;
}
```

## Acceptance Criteria

- [ ] SkillMetadata dataclass extended with all new fields
- [ ] _parse_frontmatter() normalizes kebab-case to snake_case
- [ ] Both `allowed-tools` and `allowed_tools` work in SKILL.md
- [ ] list_skills_for_agent() uses self.skills.values() (not list_skills())
- [ ] get_skill_with_content() returns dict with content for selector
- [ ] API response models include new fields
- [ ] UI types updated for TypeScript compatibility
- [ ] Existing skills without new fields still load correctly (backward compat)

## Testing

```python
# Test backward compatibility with kebab-case
skill_content_legacy = """
---
name: test-skill
description: Test skill
allowed-tools:
  - browser_click
agent-types:
  - browser
---
Content here
"""
metadata = skills_manager._parse_frontmatter(skill_content_legacy, Path("/test"))
assert metadata.allowed_tools == ["browser_click"]  # Normalized to snake_case
assert metadata.agent_types == ["browser"]

# Test new snake_case format
skill_content_new = """
---
name: test-skill
description: Test skill
allowed_tools:
  - browser_click
agent_types:
  - browser
max_context_tokens: 1000
---
Content here
"""
metadata = skills_manager._parse_frontmatter(skill_content_new, Path("/test"))
assert metadata.allowed_tools == ["browser_click"]
assert metadata.max_context_tokens == 1000

# Test agent type filtering uses SkillMetadata objects
browser_skills = skills_manager.list_skills_for_agent("browser")
assert all(isinstance(s, SkillMetadata) for s in browser_skills)

# Test get_skill_with_content returns dict with content
skill_dict = skills_manager.get_skill_with_content("test-skill")
assert "content" in skill_dict
assert skill_dict["allowed_tools"] == ["browser_click"]
```

## Dependencies
- Ticket 01 (Core Types) - for AgentType enum reference

## Blocked By
- Ticket 01

## Blocks
- Ticket 03 (Skill Selector)
- Ticket 04 (Skill Migration)
