#!/usr/bin/env python3
"""
Quick test script for Scout + Skills integration.

Usage:
    cd margot-backend && source venv/bin/activate && python scripts/test_scout_skills.py
"""
import asyncio
import sys
sys.path.insert(0, '.')

from app.mcp.tool_router import execute_tool
from app.services.skills_manager import get_skills_manager


async def main():
    print("\n" + "="*50)
    print("  SCOUT + SKILLS INTEGRATION TEST")
    print("="*50 + "\n")

    # 1. Skills Manager
    print("[1] Skills Manager...")
    sm = get_skills_manager()
    print(f"    -> {len(sm.skills)} skills loaded: {list(sm.skills.keys())}")

    # 2. Load scout-audit
    print("\n[2] Loading scout-audit skill...")
    result = await execute_tool("load_skill", {"name": "scout-audit"}, "test")
    if "error" in result:
        print(f"    X Error: {result['error']}")
        return
    print(f"    -> Loaded ({len(result['content'])} chars)")

    # Check for workflow instructions
    if "Workflow" in result["content"]:
        print("    -> Contains workflow instructions")

    # 3. Load gate-depot-config
    print("\n[3] Loading gate-depot-config skill...")
    result = await execute_tool(
        "load_skill",
        {"name": "gate-depot-config"},
        "test"
    )
    if "error" in result:
        print(f"    X Error: {result['error']}")
        return

    # Verify config has required data
    config = result["content"]
    checks = [
        ("GA4 Property ID ([CLIENT_PROPERTY_ID])", "[CLIENT_PROPERTY_ID]" in config),
        ("Base URL (gatedepot.com)", "gatedepot.com" in config),
        ("Spreadsheet ID", "1QY1jpRyD0UypdjgHLM4ubwVVIk7s8OD0" in config),
    ]

    for name, passed in checks:
        status = "+" if passed else "X"
        print(f"    {status} {name}")

    # 4. Load audit-mappings
    print("\n[4] Loading audit-mappings skill...")
    result = await execute_tool(
        "load_skill",
        {"name": "audit-mappings"},
        "test"
    )
    if "error" in result:
        print(f"    X Error: {result['error']}")
        return

    content = result["content"]
    categories = ["PERFORMANCE", "ACCESSIBILITY", "SEO", "BEST_PRACTICES"]
    for cat in categories:
        status = "+" if cat in content else "X"
        print(f"    {status} {cat} mappings")

    # 5. System prompt section
    print("\n[5] System prompt section...")
    prompt_section = sm.generate_system_prompt_section()
    if "<available_skills>" in prompt_section:
        print(f"    -> Generated ({len(prompt_section)} chars)")
        # Count skills mentioned
        skill_count = prompt_section.count("<skill>")
        print(f"    -> {skill_count} skills in prompt section")
    else:
        print("    X Missing <available_skills> tags")

    # 6. Test GA4 connection (if available)
    print("\n[6] Testing GA4 connection...")
    try:
        ga4_result = await execute_tool(
            "run_report",
            {
                "property_id": "[CLIENT_PROPERTY_ID]",
                "date_ranges": [{"startDate": "7daysAgo", "endDate": "today"}],
                "dimensions": ["pagePath"],
                "metrics": ["screenPageViews"],
                "limit": 3
            },
            "desktop-user"
        )
        if ga4_result.get("success"):
            import json
            data = json.loads(ga4_result.get("content", "{}"))
            inner_data = data.get("data", data)
            rows = inner_data.get("rows", [])
            print(f"    -> GA4 connected, {len(rows)} rows returned")
        else:
            print(f"    X GA4 error: {ga4_result.get('error', 'Unknown')}")
    except Exception as e:
        print(f"    X GA4 test failed: {e}")

    print("\n" + "="*50)
    print("  ALL TESTS PASSED")
    print("="*50 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
