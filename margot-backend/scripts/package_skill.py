#!/usr/bin/env python3
"""
Package a skill directory into a .skill zip for sharing or backup.

Usage:
    python scripts/package_skill.py path/to/skills/my-skill --out dist
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def main() -> int:
    parser = argparse.ArgumentParser(description="Package a skill directory")
    parser.add_argument("skill_dir", help="Path to a skill directory")
    parser.add_argument(
        "--out",
        dest="out_dir",
        default=None,
        help="Output directory (default: margot-backend/dist)",
    )
    args = parser.parse_args()

    skill_dir = Path(args.skill_dir).expanduser()
    if not skill_dir.exists() or not skill_dir.is_dir():
        print(f"Skill directory not found: {skill_dir}")
        return 1

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        print(f"Missing SKILL.md in {skill_dir}")
        return 1

    default_out = Path(__file__).resolve().parent.parent / "dist"
    out_dir = Path(args.out_dir).expanduser() if args.out_dir else default_out
    out_dir.mkdir(parents=True, exist_ok=True)

    output_path = out_dir / f"{skill_dir.name}.skill"
    with ZipFile(output_path, "w", ZIP_DEFLATED) as zip_file:
        for file_path in sorted(skill_dir.rglob("*")):
            if file_path.is_dir():
                continue
            arcname = file_path.relative_to(skill_dir.parent)
            zip_file.write(file_path, arcname.as_posix())

    print(f"Created package: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
