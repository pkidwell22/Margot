#!/usr/bin/env python3
"""
Validate Skills — Check all skill files for correct YAML frontmatter and structure.

Usage:
    python scripts/validate_skills.py [--skills-dir SKILLS_DIR]

Exit codes:
    0 - All skills valid
    1 - Validation errors found
"""

import argparse
import re
import sys
from pathlib import Path
from typing import List, Tuple

import yaml


# Valid agent types
VALID_AGENT_TYPES = {"browser", "coordinator", "desktop", "research"}

# Required frontmatter fields
REQUIRED_FIELDS = {"name", "description"}

# All allowed fields (both kebab and snake case)
ALLOWED_FIELDS = {
    "name",
    "description",
    "license",
    "allowed-tools",
    "allowed_tools",
    "metadata",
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
    "force-inject",
    "force_inject",
    "available-only",
    "available_only",
    "homepage",
    "primary-env",
    "primary_env",
    "requires",
    "install",
}


def normalize_key(key: str) -> str:
    """Convert kebab-case to snake_case."""
    return key.replace("-", "_")


def validate_skill(skill_dir: Path) -> List[str]:
    """
    Validate a single skill directory.

    Args:
        skill_dir: Path to skill directory

    Returns:
        List of error messages (empty if valid)
    """
    errors = []
    skill_md = skill_dir / "SKILL.md"

    # Check SKILL.md exists
    if not skill_md.exists():
        errors.append(f"Missing SKILL.md file")
        return errors

    content = skill_md.read_text(encoding="utf-8")

    # Extract frontmatter
    frontmatter_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if not frontmatter_match:
        errors.append("SKILL.md must start with YAML frontmatter (--- delimiters)")
        return errors

    # Parse YAML
    try:
        frontmatter = yaml.safe_load(frontmatter_match.group(1))
    except yaml.YAMLError as e:
        errors.append(f"Invalid YAML in frontmatter: {e}")
        return errors

    if not isinstance(frontmatter, dict):
        errors.append("Frontmatter must be a YAML mapping")
        return errors

    # Normalize keys
    normalized = {normalize_key(k): v for k, v in frontmatter.items()}

    # Check required fields
    missing = REQUIRED_FIELDS - set(normalized.keys())
    if missing:
        errors.append(f"Missing required fields: {missing}")

    # Check for unexpected fields
    normalized_allowed = {normalize_key(f) for f in ALLOWED_FIELDS}
    unexpected = set(normalized.keys()) - normalized_allowed
    if unexpected:
        errors.append(f"Unexpected fields: {unexpected}")

    # Validate name format (kebab-case)
    name = normalized.get("name", "")
    if name:
        if not re.match(r"^[a-z][a-z0-9-]*$", name):
            errors.append(f"Name must be lowercase kebab-case: '{name}'")

        # Name should match directory
        if skill_dir.name != name:
            errors.append(
                f"Directory name '{skill_dir.name}' must match skill name '{name}'"
            )

    # Validate description length
    description = normalized.get("description", "")
    if len(description) > 1024:
        errors.append(
            f"Description exceeds 1024 character limit: {len(description)} chars"
        )

    # Validate agent_types
    agent_types = normalized.get("agent_types")
    if agent_types:
        if not isinstance(agent_types, list):
            errors.append("agent_types must be a list")
        else:
            for at in agent_types:
                if at.lower() not in VALID_AGENT_TYPES:
                    errors.append(
                        f"Invalid agent_type: '{at}'. Must be one of: {VALID_AGENT_TYPES}"
                    )

    # Validate domains (allow localhost, IPs)
    domains = normalized.get("domains")
    if domains:
        if not isinstance(domains, list):
            errors.append("domains must be a list")
        else:
            for domain in domains:
                # Basic domain validation - allow common patterns
                if not re.match(r"^[\w.-]+(\.[a-z]{2,})?$", domain, re.IGNORECASE):
                    # Allow localhost and IPs
                    if domain not in ("localhost", "127.0.0.1") and not re.match(
                        r"^\d+\.\d+\.\d+\.\d+$", domain
                    ):
                        errors.append(f"Potentially invalid domain: '{domain}'")

    # Validate url_patterns
    url_patterns = normalized.get("url_patterns")
    if url_patterns:
        if not isinstance(url_patterns, list):
            errors.append("url_patterns must be a list")
        else:
            for pattern in url_patterns:
                if not pattern.startswith("/"):
                    errors.append(f"URL pattern must start with '/': '{pattern}'")

    # Validate max_context_tokens
    max_tokens = normalized.get("max_context_tokens")
    if max_tokens is not None:
        if not isinstance(max_tokens, int):
            errors.append(f"max_context_tokens must be an integer: '{max_tokens}'")
        elif max_tokens < 100 or max_tokens > 10000:
            errors.append(f"max_context_tokens should be 100-10000: {max_tokens}")

    # Validate homepage and primary_env
    homepage = normalized.get("homepage")
    if homepage is not None and not isinstance(homepage, str):
        errors.append("homepage must be a string")

    primary_env = normalized.get("primary_env")
    if primary_env is not None and not isinstance(primary_env, str):
        errors.append("primary_env must be a string")

    # Validate requires
    requires = normalized.get("requires")
    if requires is not None:
        if not isinstance(requires, dict):
            errors.append("requires must be a mapping")
        else:
            normalized_requires = {normalize_key(k): v for k, v in requires.items()}
            allowed_requires = {
                "bins",
                "any_bins",
                "env",
                "config",
                "os",
                "connections",
            }
            unexpected = set(normalized_requires.keys()) - allowed_requires
            if unexpected:
                errors.append(f"Unexpected keys in requires: {unexpected}")
            else:
                for key, value in normalized_requires.items():
                    if isinstance(value, list) and all(
                        isinstance(v, str) for v in value
                    ):
                        continue
                    errors.append(f"requires.{key} must be a list of strings")

    # Validate install
    install = normalized.get("install")
    if install is not None:
        if not isinstance(install, list):
            errors.append("install must be a list of mappings")
        else:
            allowed_install = {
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

            for index, entry in enumerate(install):
                if not isinstance(entry, dict):
                    errors.append(f"install[{index}] must be a mapping")
                    continue

                normalized_entry = {normalize_key(k): v for k, v in entry.items()}
                unexpected = set(normalized_entry.keys()) - allowed_install
                if unexpected:
                    errors.append(f"Unexpected keys in install[{index}]: {unexpected}")
                    continue

                kind = normalized_entry.get("kind")
                if kind is not None and kind not in allowed_kinds:
                    errors.append(
                        f"install[{index}].kind must be one of: {sorted(allowed_kinds)}"
                    )

                for list_key in ("bins", "os"):
                    if list_key in normalized_entry:
                        value = normalized_entry[list_key]
                        if isinstance(value, list) and all(
                            isinstance(v, str) for v in value
                        ):
                            continue
                        errors.append(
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
                        errors.append(f"install[{index}].{str_key} must be a string")

                if "extract" in normalized_entry and not isinstance(
                    normalized_entry["extract"], bool
                ):
                    errors.append(f"install[{index}].extract must be a boolean")

                if "strip_components" in normalized_entry and not isinstance(
                    normalized_entry["strip_components"], int
                ):
                    errors.append(
                        f"install[{index}].strip_components must be an integer"
                    )

    # Validate triggers, tags are lists
    for field in ("triggers", "tags", "required_context", "allowed_tools"):
        value = normalized.get(field)
        if value is not None and not isinstance(value, list):
            errors.append(f"{field} must be a list")

    return errors


def validate_skills_directory(skills_dir: Path) -> Tuple[int, int]:
    """
    Validate all skills in a directory.

    Args:
        skills_dir: Path to skills directory

    Returns:
        Tuple of (valid_count, error_count)
    """
    if not skills_dir.exists():
        print(f"Skills directory does not exist: {skills_dir}")
        return 0, 0

    valid_count = 0
    error_count = 0

    for item in sorted(skills_dir.iterdir()):
        if not item.is_dir():
            continue

        # Skip common non-skill directories
        if item.name.startswith(".") or item.name == "__pycache__":
            continue

        skill_md = item / "SKILL.md"
        if not skill_md.exists():
            continue

        errors = validate_skill(item)

        if errors:
            error_count += 1
            print(f"\n❌ {item.name}")
            for error in errors:
                print(f"   - {error}")
        else:
            valid_count += 1
            print(f"✅ {item.name}")

    return valid_count, error_count


def main():
    parser = argparse.ArgumentParser(description="Validate skill files")
    parser.add_argument(
        "--skills-dir",
        type=Path,
        default=Path(__file__).parent.parent / "skills",
        help="Path to skills directory",
    )
    args = parser.parse_args()

    print(f"Validating skills in: {args.skills_dir}\n")

    valid_count, error_count = validate_skills_directory(args.skills_dir)

    print(f"\n{'=' * 40}")
    print(f"Results: {valid_count} valid, {error_count} errors")

    if error_count > 0:
        print("\nValidation FAILED")
        sys.exit(1)
    else:
        print("\nValidation PASSED")
        sys.exit(0)


if __name__ == "__main__":
    main()
