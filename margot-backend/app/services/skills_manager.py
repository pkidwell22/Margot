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
from typing import Dict, List, Optional, Any, Union
from datetime import datetime

from app.config import settings

logger = logging.getLogger(__name__)

# Directories to scan for skills (relative to project root)
SKILLS_DIRECTORIES = [
    "skills",  # New unified skills directory
]


@dataclass
class SkillMetadata:
    """Metadata extracted from SKILL.md frontmatter."""

    name: str
    description: str
    path: Path
    allowed_tools: Optional[List[str]] = None
    license: Optional[str] = None
    metadata: Dict[str, str] = field(default_factory=dict)
    homepage: Optional[str] = None
    primary_env: Optional[str] = None
    requires: Optional[Dict[str, List[str]]] = None
    install: Optional[List[Dict[str, Any]]] = None

    # Computed fields
    last_modified: Optional[datetime] = None
    has_scripts: bool = False
    has_references: bool = False

    # V2 fields for unified skill selection
    agent_types: Optional[List[str]] = None  # e.g., ["browser", "coordinator"]
    triggers: Optional[List[str]] = None  # e.g., ["search for jobs", "find jobs"]
    domains: Optional[List[str]] = None  # e.g., ["linkedin.com", "www.linkedin.com"]
    url_patterns: Optional[List[str]] = None  # e.g., ["/jobs/*", "/jobs/search/*"]
    required_context: Optional[List[str]] = None  # Context keys required for skill
    tags: Optional[List[str]] = None  # e.g., ["job-search", "navigation"]
    max_context_tokens: Optional[int] = None  # Token limit for this skill's content
    success_criteria: Optional[str] = None  # How to determine skill execution success
    browser: Optional[Dict[str, Any]] = None  # Browser-specific fields
    archetype: Optional[str] = None  # Frontend authoring archetype
    force_inject_phrases: Optional[List[str]] = None  # Phrase-based injection
    slash_commands: Optional[List[str]] = None  # Slash-command aliases
    ui: Optional[Dict[str, str]] = None  # Frontend display metadata

    # Partitioning behavior flags
    force_inject: bool = False  # Always inject when score > 0 (bypass high threshold)
    available_only: bool = False  # Never auto-inject, only via read_skill tool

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

    # Allowed frontmatter fields per specification (supports both kebab-case and snake_case)
    ALLOWED_FIELDS = {
        # Original fields
        "name",
        "description",
        "license",
        "allowed-tools",
        "allowed_tools",
        "metadata",
        "homepage",
        "primary-env",
        "primary_env",
        "requires",
        "install",
        # V2 fields for unified skill selection
        "agent-types",
        "agent_types",
        "triggers",
        "domains",
        "url-patterns",
        "url_patterns",
        "required-context",
        "required_context",
        "tags",
        "max-context-tokens",
        "max_context_tokens",
        "success-criteria",
        "success_criteria",
        "browser",
        # Frontend authoring/runtime UX fields
        "archetype",
        "force-inject-phrases",
        "force_inject_phrases",
        "slash-commands",
        "slash_commands",
        "ui",
        # Partitioning behavior flags
        "force-inject",
        "force_inject",
        "available-only",
        "available_only",
    }

    @staticmethod
    def _normalize_key(key: str) -> str:
        """Convert kebab-case to snake_case for consistent field access."""
        return key.replace("-", "_")

    # Frontmatter regex pattern
    FRONTMATTER_PATTERN = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

    def __init__(self, skills_directory: Union[str, Path]):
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
            logger.warning(
                f"[SKILLS] Skills directory does not exist: {self.skills_dir}"
            )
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
                metadata.last_modified = datetime.fromtimestamp(
                    skill_md.stat().st_mtime
                )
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

        # Normalize keys to snake_case for consistent access
        normalized = {self._normalize_key(k): v for k, v in frontmatter.items()}

        # Check required fields (using normalized keys)
        missing = self.REQUIRED_FIELDS - set(normalized.keys())
        if missing:
            raise SkillValidationError(f"Missing required fields: {missing}")

        # Check for unexpected fields (normalize both sides for comparison)
        normalized_allowed = {self._normalize_key(f) for f in self.ALLOWED_FIELDS}
        unexpected = set(normalized.keys()) - normalized_allowed
        if unexpected:
            raise SkillValidationError(
                f"Unexpected fields in frontmatter: {unexpected}. "
                f"Allowed fields: {self.ALLOWED_FIELDS}"
            )

        # Parse allowed_tools (supports both kebab and snake case)
        allowed_tools = None
        tools_value = normalized.get("allowed_tools")
        if tools_value:
            if isinstance(tools_value, str):
                allowed_tools = [t.strip() for t in tools_value.split(",")]
            elif isinstance(tools_value, list):
                allowed_tools = tools_value

        # Parse list fields (ensure they're lists)
        def parse_list(key: str) -> Optional[List[str]]:
            val = normalized.get(key)
            if val is None:
                return None
            if isinstance(val, str):
                return [v.strip() for v in val.split(",")]
            if isinstance(val, list) and all(isinstance(v, str) for v in val):
                return val
            return None

        def parse_optional_str(key: str) -> Optional[str]:
            val = normalized.get(key)
            if val is None:
                return None
            if isinstance(val, str):
                return val
            raise SkillValidationError(f"{key} must be a string")

        def parse_ui() -> Optional[Dict[str, str]]:
            value = normalized.get("ui")
            if value is None:
                return None
            if not isinstance(value, dict):
                raise SkillValidationError("ui must be a mapping")

            allowed_keys = {"icon", "color", "summary"}
            normalized_ui = {self._normalize_key(k): v for k, v in value.items()}
            unexpected = set(normalized_ui.keys()) - allowed_keys
            if unexpected:
                raise SkillValidationError(f"Unexpected keys in ui: {unexpected}")

            parsed_ui: Dict[str, str] = {}
            for key, val in normalized_ui.items():
                if not isinstance(val, str):
                    raise SkillValidationError(f"ui.{key} must be a string")
                parsed_ui[key] = val

            return parsed_ui or None

        # Parse boolean flags
        def parse_bool(key: str, default: bool = False) -> bool:
            val = normalized.get(key)
            if val is None:
                return default
            if isinstance(val, bool):
                return val
            if isinstance(val, str):
                return val.lower() in ("true", "yes", "1")
            return default

        homepage = normalized.get("homepage")
        if homepage is not None and not isinstance(homepage, str):
            raise SkillValidationError("homepage must be a string")

        primary_env = normalized.get("primary_env")
        if primary_env is not None and not isinstance(primary_env, str):
            raise SkillValidationError("primary_env must be a string")

        def parse_requires() -> Optional[Dict[str, List[str]]]:
            value = normalized.get("requires")
            if value is None:
                return None
            if not isinstance(value, dict):
                raise SkillValidationError("requires must be a mapping")

            normalized_requires = {self._normalize_key(k): v for k, v in value.items()}
            allowed_keys = {"bins", "any_bins", "env", "config", "os", "connections"}
            unexpected = set(normalized_requires.keys()) - allowed_keys
            if unexpected:
                raise SkillValidationError(f"Unexpected keys in requires: {unexpected}")

            def ensure_string_list(key: str) -> Optional[List[str]]:
                if key not in normalized_requires:
                    return None
                val = normalized_requires[key]
                if isinstance(val, list) and all(isinstance(v, str) for v in val):
                    return val
                raise SkillValidationError(f"requires.{key} must be a list of strings")

            result: Dict[str, List[str]] = {}
            for key in sorted(allowed_keys):
                parsed = ensure_string_list(key)
                if parsed:
                    result[key] = parsed

            return result or None

        def parse_install() -> Optional[List[Dict[str, Any]]]:
            value = normalized.get("install")
            if value is None:
                return None
            if not isinstance(value, list):
                raise SkillValidationError("install must be a list of mappings")

            allowed_keys = {
                "id",
                "kind",
                "label",
                "bins",
                "os",
                "formula",
                "package",
                "module",
                "url",
                "archive",
                "extract",
                "strip_components",
                "target_dir",
            }
            allowed_kinds = {"brew", "node", "go", "uv", "download"}
            parsed_entries: List[Dict[str, Any]] = []

            for index, entry in enumerate(value):
                if not isinstance(entry, dict):
                    raise SkillValidationError(f"install[{index}] must be a mapping")

                normalized_entry = {self._normalize_key(k): v for k, v in entry.items()}
                unexpected = set(normalized_entry.keys()) - allowed_keys
                if unexpected:
                    raise SkillValidationError(
                        f"Unexpected keys in install[{index}]: {unexpected}"
                    )

                kind = normalized_entry.get("kind")
                if kind is not None and kind not in allowed_kinds:
                    raise SkillValidationError(
                        f"install[{index}].kind must be one of: {sorted(allowed_kinds)}"
                    )

                for list_key in ("bins", "os"):
                    if list_key in normalized_entry:
                        val = normalized_entry[list_key]
                        if isinstance(val, list) and all(
                            isinstance(v, str) for v in val
                        ):
                            pass
                        else:
                            raise SkillValidationError(
                                f"install[{index}].{list_key} must be a list of strings"
                            )

                for str_key in (
                    "id",
                    "label",
                    "formula",
                    "package",
                    "module",
                    "url",
                    "archive",
                    "target_dir",
                ):
                    if str_key in normalized_entry and not isinstance(
                        normalized_entry[str_key], str
                    ):
                        raise SkillValidationError(
                            f"install[{index}].{str_key} must be a string"
                        )

                if "extract" in normalized_entry and not isinstance(
                    normalized_entry["extract"], bool
                ):
                    raise SkillValidationError(
                        f"install[{index}].extract must be a boolean"
                    )

                if "strip_components" in normalized_entry and not isinstance(
                    normalized_entry["strip_components"], int
                ):
                    raise SkillValidationError(
                        f"install[{index}].strip_components must be an integer"
                    )

                parsed_entries.append(normalized_entry)

            return parsed_entries or None

        # Validate mutual exclusivity of force_inject and available_only
        force_inject = parse_bool("force_inject", False)
        available_only = parse_bool("available_only", False)
        if force_inject and available_only:
            raise SkillValidationError(
                "force_inject and available_only cannot both be true"
            )

        browser_section = normalized.get("browser")
        if browser_section is not None and not isinstance(browser_section, dict):
            raise SkillValidationError("browser field must be a mapping")

        return SkillMetadata(
            name=normalized["name"],
            description=normalized["description"],
            path=skill_md_path.parent,
            allowed_tools=allowed_tools,
            license=normalized.get("license"),
            metadata=normalized.get("metadata", {}),
            homepage=homepage,
            primary_env=primary_env,
            requires=parse_requires(),
            install=parse_install(),
            # V2 fields
            agent_types=parse_list("agent_types"),
            triggers=parse_list("triggers"),
            domains=parse_list("domains"),
            url_patterns=parse_list("url_patterns"),
            required_context=parse_list("required_context"),
            tags=parse_list("tags"),
            max_context_tokens=normalized.get("max_context_tokens"),
            success_criteria=parse_optional_str("success_criteria"),
            browser=browser_section,
            archetype=parse_optional_str("archetype"),
            force_inject_phrases=parse_list("force_inject_phrases"),
            slash_commands=parse_list("slash_commands"),
            ui=parse_ui(),
            # Partitioning behavior flags
            force_inject=force_inject,
            available_only=available_only,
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
        if not re.match(r"^[a-z][a-z0-9-]*$", metadata.name):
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
            body = full_content[match.end() :]
        else:
            body = full_content

        loaded = LoadedSkill(metadata=metadata, content=body.strip())

        # Optionally load scripts and references
        if include_resources:
            scripts_dir = metadata.path / "scripts"
            if scripts_dir.is_dir():
                for script_file in scripts_dir.iterdir():
                    if script_file.is_file():
                        loaded.scripts[script_file.name] = script_file.read_text(
                            encoding="utf-8"
                        )

            references_dir = metadata.path / "references"
            if references_dir.is_dir():
                for ref_file in references_dir.iterdir():
                    if ref_file.is_file():
                        loaded.references[ref_file.name] = ref_file.read_text(
                            encoding="utf-8"
                        )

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
            "",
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
                "last_modified": m.last_modified.isoformat()
                if m.last_modified
                else None,
                "has_scripts": m.has_scripts,
                "has_references": m.has_references,
                "allowed_tools": m.allowed_tools,
                "license": m.license,
                "homepage": m.homepage,
                "primary_env": m.primary_env,
                "requires": m.requires,
                "install": m.install,
                "required_context": m.required_context,
                "success_criteria": m.success_criteria,
                # V2 fields
                "agent_types": m.agent_types,
                "triggers": m.triggers,
                "domains": m.domains,
                "url_patterns": m.url_patterns,
                "tags": m.tags,
                "max_context_tokens": m.max_context_tokens,
                "browser": m.browser,
                "archetype": m.archetype,
                "force_inject_phrases": m.force_inject_phrases,
                "slash_commands": m.slash_commands,
                "ui": m.ui,
                # Partitioning flags
                "force_inject": m.force_inject,
                "available_only": m.available_only,
            }
            for m in self.skills.values()
        ]

    def list_skills_for_agent(
        self, agent_type: str, include_unspecified: bool = True
    ) -> List[SkillMetadata]:
        """
        Get skills available for a specific agent type.

        Args:
            agent_type: The agent type (e.g., "browser", "coordinator")
            include_unspecified: If True, include skills with no agent_types specified

        Returns:
            List of SkillMetadata objects matching the agent type
        """
        result = []
        agent_type_lower = agent_type.lower()

        for metadata in self.skills.values():
            if metadata.agent_types is None:
                # No agent_types specified
                if include_unspecified:
                    result.append(metadata)
            elif agent_type_lower in [at.lower() for at in metadata.agent_types]:
                result.append(metadata)

        return result

    def get_skill_with_content(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Get skill metadata and content together.

        Args:
            name: Skill name

        Returns:
            Dict with metadata fields and content, or None if not found
        """
        if name not in self.skills:
            return None

        metadata = self.skills[name]
        loaded = self.load_skill(name, include_resources=False)

        return {
            "name": metadata.name,
            "description": metadata.description,
            "path": str(metadata.path),
            "content": loaded.content,
            "allowed_tools": metadata.allowed_tools,
            "license": metadata.license,
            "metadata": metadata.metadata,
            "homepage": metadata.homepage,
            "primary_env": metadata.primary_env,
            "requires": metadata.requires,
            "install": metadata.install,
            "agent_types": metadata.agent_types,
            "triggers": metadata.triggers,
            "domains": metadata.domains,
            "url_patterns": metadata.url_patterns,
            "required_context": metadata.required_context,
            "tags": metadata.tags,
            "max_context_tokens": metadata.max_context_tokens,
            "success_criteria": metadata.success_criteria,
            "browser": metadata.browser,
            "archetype": metadata.archetype,
            "force_inject_phrases": metadata.force_inject_phrases,
            "slash_commands": metadata.slash_commands,
            "ui": metadata.ui,
            "force_inject": metadata.force_inject,
            "available_only": metadata.available_only,
        }


# Singleton instance
_skills_manager: Optional[SkillsManager] = None


def get_skills_manager(
    skills_directory: Optional[Union[str, Path]] = None,
) -> SkillsManager:
    """
    Get or create the global SkillsManager instance.

    Args:
        skills_directory: Path to skills directory (defaults to settings.skills_dir)

    Returns:
        SkillsManager singleton
    """
    global _skills_manager
    if _skills_manager is None:
        # Use settings.skills_dir if no directory provided
        skills_dir = skills_directory or settings.skills_dir
        _skills_manager = SkillsManager(skills_dir)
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
