#!/usr/bin/env python3
"""
Validation script for skills system.

Run before deployment to verify all components work correctly.

Usage:
    python scripts/validate_skills.py
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.services.skills_manager import get_skills_manager, SkillsManager
from app.mcp.tools.skill_tools import load_skill, list_skills


async def validate():
    """Run all validation checks."""
    print("=" * 60)
    print("Skills System Validation")
    print("=" * 60)

    errors = []
    warnings = []

    # Check 1: Skills discovery
    print("\n[1] Checking skills discovery...")
    try:
        manager = get_skills_manager()
        skills = manager.skills
        print(f"    ✓ Discovered {len(skills)} skills")
        for name in sorted(skills.keys()):
            meta = skills[name]
            badges = []
            if meta.has_scripts:
                badges.append("scripts")
            if meta.has_references:
                badges.append("references")
            badge_str = f" [{', '.join(badges)}]" if badges else ""
            print(f"      - {name}{badge_str}")
    except Exception as e:
        errors.append(f"Discovery failed: {e}")
        print(f"    ✗ Failed: {e}")
        return False

    if len(skills) == 0:
        warnings.append("No skills discovered - skills directory may be empty")
        print("    ⚠ No skills discovered")

    # Check 2: Required skills exist (optional - depends on deployment)
    print("\n[2] Checking recommended skills...")
    recommended = ["scout-audit", "audit-mappings"]
    for skill in recommended:
        if skill in skills:
            print(f"    ✓ {skill} found")
        else:
            warnings.append(f"Recommended skill missing: {skill}")
            print(f"    ⚠ {skill} not found (optional)")

    # Check 3: Skills load correctly
    print("\n[3] Checking skill loading...")
    for name in sorted(skills.keys()):
        try:
            result = await load_skill(name)
            if result["success"]:
                content_len = len(result["content"])
                print(f"    ✓ {name} loads ({content_len} chars)")
            else:
                errors.append(f"Skill load failed: {name}: {result['error']}")
                print(f"    ✗ {name} failed: {result['error']}")
        except Exception as e:
            errors.append(f"Skill load error: {name}: {e}")
            print(f"    ✗ {name} error: {e}")

    # Check 4: System prompt generation
    print("\n[4] Checking system prompt generation...")
    try:
        prompt = manager.generate_system_prompt_section()
        if "<available_skills>" in prompt:
            # Estimate tokens (rough: 4 chars per token)
            estimated_tokens = len(prompt) / 4
            print(f"    ✓ System prompt generated ({len(prompt)} chars, ~{estimated_tokens:.0f} tokens)")
        else:
            errors.append("System prompt missing skills section")
            print("    ✗ Missing skills section")
    except Exception as e:
        errors.append(f"System prompt generation failed: {e}")
        print(f"    ✗ Failed: {e}")

    # Check 5: Frontmatter validation
    print("\n[5] Validating skill frontmatter...")
    for name, meta in sorted(skills.items()):
        issues = []
        if len(meta.description) > 1024:
            issues.append("description > 1024 chars")
        if not meta.description.strip():
            issues.append("empty description")
        if len(meta.description) < 10:
            issues.append("description too short")

        if issues:
            errors.append(f"{name}: {', '.join(issues)}")
            print(f"    ✗ {name}: {', '.join(issues)}")
        else:
            print(f"    ✓ {name} valid")

    # Check 6: Skills with resources
    print("\n[6] Checking skills with resources...")
    for name, meta in sorted(skills.items()):
        if meta.has_scripts or meta.has_references:
            try:
                result = await load_skill(name, include_resources=True)
                if result["success"]:
                    script_count = len(result.get("scripts", {}))
                    ref_count = len(result.get("references", {}))
                    print(f"    ✓ {name}: {script_count} scripts, {ref_count} references")
                else:
                    errors.append(f"Resource load failed: {name}")
                    print(f"    ✗ {name} resource load failed")
            except Exception as e:
                errors.append(f"Resource load error: {name}: {e}")
                print(f"    ✗ {name} error: {e}")

    # Check 7: Performance check
    print("\n[7] Performance check...")
    import time
    start = time.time()
    manager.discover_skills()
    discovery_time = time.time() - start

    if discovery_time < 1.0:
        print(f"    ✓ Discovery completed in {discovery_time*1000:.1f}ms")
    else:
        warnings.append(f"Discovery slow: {discovery_time:.2f}s")
        print(f"    ⚠ Discovery slow: {discovery_time:.2f}s")

    # Summary
    print("\n" + "=" * 60)

    if warnings:
        print(f"WARNINGS ({len(warnings)}):")
        for warning in warnings:
            print(f"  ⚠ {warning}")

    if errors:
        print(f"\nVALIDATION FAILED - {len(errors)} errors:")
        for error in errors:
            print(f"  ✗ {error}")
        return False
    else:
        print("VALIDATION PASSED - All checks successful")
        return True


def main():
    """Entry point."""
    try:
        success = asyncio.run(validate())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\nValidation cancelled")
        sys.exit(1)
    except Exception as e:
        print(f"\nValidation error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
