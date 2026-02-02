#!/usr/bin/env python3
"""
Initialize a new skill directory with SKILL.md and optional resource folders.

Usage:
    python scripts/init_skill.py <skill-name> [--path PATH]
        [--resources scripts,references,assets] [--force] [--no-validate]
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Optional


NAME_PATTERN = re.compile(r"^[a-z][a-z0-9-]*$")
VALID_RESOURCES = {"scripts", "references", "assets"}


def parse_resources(value: Optional[str]) -> List[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def resolve_skills_dir(path_arg: Optional[str]) -> Path:
    if path_arg:
        return Path(path_arg).expanduser()

    settings_dir: Optional[str] = None
    try:
        from app.config import settings

        settings_dir = settings.skills_dir
    except Exception:
        settings_dir = None

    if settings_dir:
        path = Path(settings_dir).expanduser()
        if not path.is_absolute():
            base_dir = Path(__file__).resolve().parent.parent
            path = base_dir / path
        return path

    return Path(__file__).resolve().parent.parent / "skills"


def load_template() -> str:
    template_path = Path(__file__).resolve().parent / "templates" / "skill" / "SKILL.md"
    if not template_path.exists():
        raise FileNotFoundError(f"Template not found: {template_path}")
    return template_path.read_text(encoding="utf-8")


def render_template(template: str, skill_name: str) -> str:
    title = " ".join(part.capitalize() for part in skill_name.split("-"))
    return template.replace("{{name}}", skill_name).replace("{{title}}", title)


def run_validation(skills_dir: Path) -> int:
    validate_script = Path(__file__).resolve().parent / "validate_skills.py"
    result = subprocess.run(
        [
            sys.executable,
            str(validate_script),
            "--skills-dir",
            str(skills_dir),
        ],
        check=False,
    )
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize a new skill")
    parser.add_argument("skill_name", help="Skill name (kebab-case)")
    parser.add_argument(
        "--path",
        dest="skills_path",
        help="Path to skills directory (defaults to settings.skills_dir)",
    )
    parser.add_argument(
        "--resources",
        help="Comma-separated list of resource folders to create",
        default="",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing SKILL.md if the skill directory exists",
    )
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="Skip validation after creation",
    )
    args = parser.parse_args()

    skill_name = args.skill_name.strip()
    if not NAME_PATTERN.match(skill_name):
        print(f"Invalid skill name '{skill_name}'. Use lowercase kebab-case.")
        return 1

    skills_dir = resolve_skills_dir(args.skills_path)
    skill_dir = skills_dir / skill_name

    if skill_dir.exists() and not skill_dir.is_dir():
        print(f"Path exists and is not a directory: {skill_dir}")
        return 1

    if skill_dir.exists() and not args.force:
        print(f"Skill directory already exists: {skill_dir}")
        print("Use --force to overwrite SKILL.md")
        return 1

    skills_dir.mkdir(parents=True, exist_ok=True)
    skill_dir.mkdir(parents=True, exist_ok=True)

    try:
        template = load_template()
    except FileNotFoundError as exc:
        print(str(exc))
        return 1

    skill_md = skill_dir / "SKILL.md"
    content = render_template(template, skill_name)
    skill_md.write_text(content, encoding="utf-8")

    resources = parse_resources(args.resources)
    invalid = [r for r in resources if r not in VALID_RESOURCES]
    if invalid:
        print(f"Invalid resources: {invalid}. Allowed: {sorted(VALID_RESOURCES)}")
        return 1

    for resource in resources:
        (skill_dir / resource).mkdir(parents=True, exist_ok=True)

    print(f"Created skill: {skill_dir}")
    if resources:
        print(f"Created resources: {', '.join(resources)}")

    if not args.no_validate:
        return_code = run_validation(skills_dir)
        if return_code != 0:
            print("Validation failed. Fix errors and re-run validate_skills.py.")
        return return_code

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
