# Ticket 01: Skills Manager Core

## Summary

Create the `SkillsManager` class that handles skill discovery, frontmatter parsing, and skill loading following Anthropic's Agent Skills specification.

## Problem

Scout's behavior is currently hardcoded—changing audit mappings, priority thresholds, or client configurations requires code changes and redeployment. We need a way to:

1. Discover available skills from the filesystem
2. Parse YAML frontmatter for metadata (name, description)
3. Load full skill content on demand
4. Validate skill structure

## Solution

Create `app/services/skills_manager.py` implementing the Agent Skills specification:
- Skills are directories containing a `SKILL.md` file
- Frontmatter contains `name` and `description` (required), plus optional `allowed-tools`, `license`, `metadata`
- Directory name must match the `name` field in frontmatter
- Progressive disclosure: only metadata loaded at startup, full content on demand

## Implementation

### File: `app/services/skills_manager.py`

```python
"""
Skills Manager — Agent Skills Discovery & Loading

Implements Anthropic's Agent Skills specification for runtime-configurable
agent behavior. Skills are folders containing SKILL.md files with:
- YAML frontmatter (name, description, optional fields)
- Markdown body with instructions

Reference: https://github.com/anthropics/skills
"""

import logging
import re
import yaml
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class SkillMetadata:
    """Metadata extracted from SKILL.md frontmatter."""
    name: str
    description: str
    path: Path
    allowed_tools: Optional[List[str]] = None
    license: Optional[str] = None
    metadata: Dict[str, str] = field(default_factory=dict)
    
    # Computed fields
    last_modified: Optional[datetime] = None
    has_scripts: bool = False
    has_references: bool = False
    
    def to_prompt_entry(self) -> str:
        """Generate system prompt entry for this skill."""
        return f"""<skill>
<name>{self.name}</name>
<description>{self.description}</description>
<path>{self.path}/SKILL.md</path>
</skill>"""


@dataclass
class LoadedSkill:
    """A fully loaded skill with content."""
    metadata: SkillMetadata
    content: str  # Markdown body (without frontmatter)
    scripts: Dict[str, str] = field(default_factory=dict)  # filename -> content
    references: Dict[str, str] = field(default_factory=dict)  # filename -> content


class SkillValidationError(Exception):
    """Raised when skill validation fails."""
    pass


class SkillsManager:
    """
    Manages Agent Skills discovery, validation, and loading.
    
    Skills follow Anthropic's specification:
    - Each skill is a directory with a SKILL.md file
    - SKILL.md must have YAML frontmatter with name and description
    - Directory name must match the name field
    - Optional: scripts/, references/, assets/ subdirectories
    """
    
    # Required frontmatter fields
    REQUIRED_FIELDS = {"name", "description"}
    
    # Allowed frontmatter fields per specification
    ALLOWED_FIELDS = {"name", "description", "license", "allowed-tools", "metadata"}
    
    # Frontmatter regex pattern
    FRONTMATTER_PATTERN = re.compile(
        r'^---\s*\n(.*?)\n---\s*\n',
        re.DOTALL
    )
    
    def __init__(self, skills_directory: str | Path):
        """
        Initialize SkillsManager.
        
        Args:
            skills_directory: Path to directory containing skill folders
        """
        self.skills_dir = Path(skills_directory)
        self.skills: Dict[str, SkillMetadata] = {}
        self._loaded_cache: Dict[str, LoadedSkill] = {}
    
    def discover_skills(self, validate: bool = True) -> Dict[str, SkillMetadata]:
        """
        Scan skills directory and extract metadata from all valid skills.
        
        Args:
            validate: If True, validate skill structure (default True)
        
        Returns:
            Dict mapping skill name to SkillMetadata
        """
        logger.info(f"[SKILLS] Discovering skills in {self.skills_dir}")
        
        if not self.skills_dir.exists():
            logger.warning(f"[SKILLS] Skills directory does not exist: {self.skills_dir}")
            self.skills_dir.mkdir(parents=True, exist_ok=True)
            return {}
        
        self.skills = {}
        
        for item in self.skills_dir.iterdir():
            if not item.is_dir():
                continue
            
            skill_md = item / "SKILL.md"
            if not skill_md.exists():
                logger.debug(f"[SKILLS] Skipping {item.name}: no SKILL.md found")
                continue
            
            try:
                metadata = self._parse_skill_metadata(skill_md)
                
                if validate:
                    self._validate_skill(item, metadata)
                
                # Add computed fields
                metadata.last_modified = datetime.fromtimestamp(skill_md.stat().st_mtime)
                metadata.has_scripts = (item / "scripts").is_dir()
                metadata.has_references = (item / "references").is_dir()
                
                self.skills[metadata.name] = metadata
                logger.info(f"[SKILLS] Discovered skill: {metadata.name}")
                
            except SkillValidationError as e:
                logger.error(f"[SKILLS] Validation error for {item.name}: {e}")
            except Exception as e:
                logger.error(f"[SKILLS] Error parsing {item.name}: {e}")
        
        logger.info(f"[SKILLS] Discovered {len(self.skills)} skills")
        return self.skills
    
    def _parse_skill_metadata(self, skill_md_path: Path) -> SkillMetadata:
        """
        Parse SKILL.md frontmatter and extract metadata.
        
        Args:
            skill_md_path: Path to SKILL.md file
        
        Returns:
            SkillMetadata object
        
        Raises:
            SkillValidationError: If frontmatter is invalid
        """
        content = skill_md_path.read_text(encoding="utf-8")
        
        # Extract frontmatter
        match = self.FRONTMATTER_PATTERN.match(content)
        if not match:
            raise SkillValidationError(
                f"SKILL.md must start with YAML frontmatter (--- delimiters)"
            )
        
        frontmatter_str = match.group(1)
        
        try:
            frontmatter = yaml.safe_load(frontmatter_str)
        except yaml.YAMLError as e:
            raise SkillValidationError(f"Invalid YAML in frontmatter: {e}")
        
        if not isinstance(frontmatter, dict):
            raise SkillValidationError("Frontmatter must be a YAML mapping")
        
        # Check required fields
        missing = self.REQUIRED_FIELDS - set(frontmatter.keys())
        if missing:
            raise SkillValidationError(f"Missing required fields: {missing}")
        
        # Check for unexpected fields
        unexpected = set(frontmatter.keys()) - self.ALLOWED_FIELDS
        if unexpected:
            raise SkillValidationError(
                f"Unexpected fields in frontmatter: {unexpected}. "
                f"Allowed fields: {self.ALLOWED_FIELDS}"
            )
        
        # Parse allowed-tools if present
        allowed_tools = None
        if "allowed-tools" in frontmatter:
            tools_value = frontmatter["allowed-tools"]
            if isinstance(tools_value, str):
                allowed_tools = [t.strip() for t in tools_value.split(",")]
            elif isinstance(tools_value, list):
                allowed_tools = tools_value
        
        return SkillMetadata(
            name=frontmatter["name"],
            description=frontmatter["description"],
            path=skill_md_path.parent,
            allowed_tools=allowed_tools,
            license=frontmatter.get("license"),
            metadata=frontmatter.get("metadata", {})
        )
    
    def _validate_skill(self, skill_dir: Path, metadata: SkillMetadata) -> None:
        """
        Validate skill structure and naming conventions.
        
        Args:
            skill_dir: Path to skill directory
            metadata: Parsed metadata
        
        Raises:
            SkillValidationError: If validation fails
        """
        # Name must match directory name
        if skill_dir.name != metadata.name:
            raise SkillValidationError(
                f"Directory name '{skill_dir.name}' must match "
                f"skill name '{metadata.name}' in frontmatter"
            )
        
        # Name must be hyphen-case
        if not re.match(r'^[a-z][a-z0-9-]*$', metadata.name):
            raise SkillValidationError(
                f"Skill name must be lowercase hyphen-case: {metadata.name}"
            )
        
        # Description length check
        if len(metadata.description) > 1024:
            raise SkillValidationError(
                f"Description exceeds 1024 character limit: {len(metadata.description)} chars"
            )
    
    def get_skill(self, name: str) -> Optional[SkillMetadata]:
        """Get skill metadata by name."""
        return self.skills.get(name)
    
    def load_skill(self, name: str, include_resources: bool = False) -> LoadedSkill:
        """
        Load full skill content including markdown body.
        
        Args:
            name: Skill name
            include_resources: If True, also load scripts and references
        
        Returns:
            LoadedSkill object with full content
        
        Raises:
            KeyError: If skill not found
        """
        if name not in self.skills:
            raise KeyError(f"Skill not found: {name}")
        
        # Check cache
        cache_key = f"{name}:{include_resources}"
        if cache_key in self._loaded_cache:
            return self._loaded_cache[cache_key]
        
        metadata = self.skills[name]
        skill_md_path = metadata.path / "SKILL.md"
        
        # Read full content
        full_content = skill_md_path.read_text(encoding="utf-8")
        
        # Strip frontmatter to get just the body
        match = self.FRONTMATTER_PATTERN.match(full_content)
        if match:
            body = full_content[match.end():]
        else:
            body = full_content
        
        loaded = LoadedSkill(
            metadata=metadata,
            content=body.strip()
        )
        
        # Optionally load scripts and references
        if include_resources:
            scripts_dir = metadata.path / "scripts"
            if scripts_dir.is_dir():
                for script_file in scripts_dir.iterdir():
                    if script_file.is_file():
                        loaded.scripts[script_file.name] = script_file.read_text(encoding="utf-8")
            
            references_dir = metadata.path / "references"
            if references_dir.is_dir():
                for ref_file in references_dir.iterdir():
                    if ref_file.is_file():
                        loaded.references[ref_file.name] = ref_file.read_text(encoding="utf-8")
        
        # Cache for subsequent loads
        self._loaded_cache[cache_key] = loaded
        return loaded
    
    def get_skill_content(self, name: str) -> str:
        """
        Get just the markdown content (body) of a skill.
        
        This is the primary method for skill loading in the coordinator.
        
        Args:
            name: Skill name
        
        Returns:
            Markdown content string
        """
        loaded = self.load_skill(name, include_resources=False)
        return loaded.content
    
    def invalidate_cache(self, name: Optional[str] = None) -> None:
        """
        Invalidate loaded skill cache.
        
        Args:
            name: Specific skill to invalidate, or None for all
        """
        if name:
            keys_to_remove = [k for k in self._loaded_cache if k.startswith(f"{name}:")]
            for key in keys_to_remove:
                del self._loaded_cache[key]
        else:
            self._loaded_cache.clear()
    
    def generate_system_prompt_section(self) -> str:
        """
        Generate the skills section for the system prompt.
        
        Returns:
            XML-formatted string with skill metadata
        """
        if not self.skills:
            return ""
        
        lines = [
            "<available_skills>",
            "Claude has access to the following skills that can be loaded on demand.",
            "To use a skill, call the load_skill tool with the skill name.",
            ""
        ]
        
        for metadata in self.skills.values():
            lines.append(metadata.to_prompt_entry())
            lines.append("")
        
        lines.append("</available_skills>")
        return "\n".join(lines)
    
    def list_skills(self) -> List[Dict[str, Any]]:
        """
        Get list of skills for API response.
        
        Returns:
            List of skill info dicts
        """
        return [
            {
                "name": m.name,
                "description": m.description,
                "path": str(m.path),
                "last_modified": m.last_modified.isoformat() if m.last_modified else None,
                "has_scripts": m.has_scripts,
                "has_references": m.has_references,
                "allowed_tools": m.allowed_tools,
                "license": m.license
            }
            for m in self.skills.values()
        ]


# Singleton instance
_skills_manager: Optional[SkillsManager] = None


def get_skills_manager(skills_directory: str | Path = "skills") -> SkillsManager:
    """
    Get or create the global SkillsManager instance.
    
    Args:
        skills_directory: Path to skills directory
    
    Returns:
        SkillsManager singleton
    """
    global _skills_manager
    if _skills_manager is None:
        _skills_manager = SkillsManager(skills_directory)
        _skills_manager.discover_skills()
    return _skills_manager


def refresh_skills() -> Dict[str, SkillMetadata]:
    """
    Refresh skill discovery (call after skill changes).
    
    Returns:
        Updated skills dict
    """
    global _skills_manager
    if _skills_manager:
        _skills_manager.invalidate_cache()
        return _skills_manager.discover_skills()
    return {}
```

## Testing

### File: `tests/test_skills_manager.py`

```python
import pytest
import tempfile
from pathlib import Path
from app.services.skills_manager import (
    SkillsManager, SkillMetadata, SkillValidationError, LoadedSkill
)


@pytest.fixture
def temp_skills_dir():
    """Create a temporary skills directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def valid_skill(temp_skills_dir):
    """Create a valid skill for testing."""
    skill_dir = temp_skills_dir / "test-skill"
    skill_dir.mkdir()
    
    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text("""---
name: test-skill
description: A test skill for unit testing
---

# Test Skill

This is the skill body.

## Instructions

1. Do this
2. Do that
""")
    
    return skill_dir


class TestFrontmatterParsing:
    def test_valid_frontmatter(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "my-skill"
        skill_dir.mkdir()
        
        (skill_dir / "SKILL.md").write_text("""---
name: my-skill
description: This is a valid skill
---

# Content here
""")
        
        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()
        
        assert "my-skill" in skills
        assert skills["my-skill"].description == "This is a valid skill"
    
    def test_missing_frontmatter(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "bad-skill"
        skill_dir.mkdir()
        
        (skill_dir / "SKILL.md").write_text("# No frontmatter here")
        
        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()
        
        assert "bad-skill" not in skills
    
    def test_missing_required_field(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "incomplete-skill"
        skill_dir.mkdir()
        
        (skill_dir / "SKILL.md").write_text("""---
name: incomplete-skill
---

# Missing description
""")
        
        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()
        
        assert "incomplete-skill" not in skills
    
    def test_unexpected_field_rejected(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "extra-fields"
        skill_dir.mkdir()
        
        (skill_dir / "SKILL.md").write_text("""---
name: extra-fields
description: Has extra fields
version: 1.0.0
author: Test
---

# Content
""")
        
        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()
        
        # Should be rejected due to unexpected fields
        assert "extra-fields" not in skills
    
    def test_allowed_optional_fields(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "full-skill"
        skill_dir.mkdir()
        
        (skill_dir / "SKILL.md").write_text("""---
name: full-skill
description: Has all allowed fields
license: MIT
allowed-tools: Bash, Read, Write
metadata:
  category: testing
  priority: high
---

# Content
""")
        
        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()
        
        assert "full-skill" in skills
        assert skills["full-skill"].license == "MIT"
        assert skills["full-skill"].allowed_tools == ["Bash", "Read", "Write"]
        assert skills["full-skill"].metadata == {"category": "testing", "priority": "high"}


class TestNameValidation:
    def test_name_must_match_directory(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "directory-name"
        skill_dir.mkdir()
        
        (skill_dir / "SKILL.md").write_text("""---
name: different-name
description: Name doesn't match directory
---

# Content
""")
        
        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()
        
        assert "different-name" not in skills
    
    def test_name_must_be_hyphen_case(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "CamelCase"
        skill_dir.mkdir()
        
        (skill_dir / "SKILL.md").write_text("""---
name: CamelCase
description: Invalid name format
---

# Content
""")
        
        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()
        
        assert "CamelCase" not in skills
    
    def test_valid_hyphen_case_names(self, temp_skills_dir):
        valid_names = ["my-skill", "skill123", "a", "test-skill-v2"]
        
        for name in valid_names:
            skill_dir = temp_skills_dir / name
            skill_dir.mkdir()
            
            (skill_dir / "SKILL.md").write_text(f"""---
name: {name}
description: Valid skill name
---

# Content
""")
        
        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()
        
        for name in valid_names:
            assert name in skills, f"Expected {name} to be valid"


class TestSkillLoading:
    def test_load_skill_content(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()
        
        content = manager.get_skill_content("test-skill")
        
        assert "# Test Skill" in content
        assert "This is the skill body" in content
        assert "---" not in content  # Frontmatter stripped
    
    def test_load_with_resources(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "resource-skill"
        skill_dir.mkdir()
        (skill_dir / "scripts").mkdir()
        (skill_dir / "references").mkdir()
        
        (skill_dir / "SKILL.md").write_text("""---
name: resource-skill
description: Has scripts and references
---

# Content
""")
        
        (skill_dir / "scripts" / "helper.py").write_text("print('hello')")
        (skill_dir / "references" / "docs.md").write_text("# Documentation")
        
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()
        
        loaded = manager.load_skill("resource-skill", include_resources=True)
        
        assert "helper.py" in loaded.scripts
        assert "docs.md" in loaded.references
        assert loaded.scripts["helper.py"] == "print('hello')"
    
    def test_skill_not_found(self, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        
        with pytest.raises(KeyError):
            manager.get_skill_content("nonexistent")


class TestSystemPromptGeneration:
    def test_generates_xml_format(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()
        
        prompt = manager.generate_system_prompt_section()
        
        assert "<available_skills>" in prompt
        assert "</available_skills>" in prompt
        assert "<skill>" in prompt
        assert "<name>test-skill</name>" in prompt
        assert "<description>" in prompt
    
    def test_empty_when_no_skills(self, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()
        
        prompt = manager.generate_system_prompt_section()
        
        assert prompt == ""


class TestCaching:
    def test_caches_loaded_skills(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()
        
        # Load twice
        content1 = manager.get_skill_content("test-skill")
        content2 = manager.get_skill_content("test-skill")
        
        assert content1 == content2
        assert len(manager._loaded_cache) == 1
    
    def test_invalidate_specific_skill(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()
        
        manager.get_skill_content("test-skill")
        assert len(manager._loaded_cache) == 1
        
        manager.invalidate_cache("test-skill")
        assert len(manager._loaded_cache) == 0
    
    def test_invalidate_all(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()
        
        manager.get_skill_content("test-skill")
        manager.invalidate_cache()
        
        assert len(manager._loaded_cache) == 0


class TestListSkills:
    def test_returns_skill_info(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()
        
        skills_list = manager.list_skills()
        
        assert len(skills_list) == 1
        assert skills_list[0]["name"] == "test-skill"
        assert skills_list[0]["description"] == "A test skill for unit testing"
        assert "last_modified" in skills_list[0]
```

## Acceptance Criteria

- [ ] `SkillsManager` class with `discover_skills()`, `load_skill()`, `get_skill_content()`
- [ ] Proper YAML frontmatter parsing with required/allowed field validation
- [ ] Name validation: hyphen-case, matches directory name
- [ ] Description length validation (≤1024 chars)
- [ ] Optional fields supported: `license`, `allowed-tools`, `metadata`
- [ ] System prompt generation in XML format
- [ ] Caching for loaded skills with invalidation
- [ ] Singleton pattern via `get_skills_manager()`
- [ ] All unit tests pass

## Dependencies

None — this is the foundation for all other skills tickets.

## Estimated Effort

4 hours
