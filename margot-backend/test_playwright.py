#!/usr/bin/env python3
"""Test Playwright MCP client."""

import asyncio
import logging
import sys
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    stream=sys.stdout
)

from app.mcp.playwright_client import get_playwright_client, close_playwright_client


async def main():
    print("\n" + "="*70)
    print("PLAYWRIGHT MCP TEST")
    print("="*70 + "\n")

    try:
        # Connect to Playwright MCP
        print("Connecting to Playwright MCP server (headed mode)...")
        client = await get_playwright_client(headed=True)
        print(f"Connected! Found {len(client.available_tools)} tools:")
        for tool in client.available_tools:
            print(f"  - {tool.get('name')}")

        # Test 1: Navigate to Google
        print("\n--- Test 1: Navigate to google.com ---")
        result = await client.call_tool("browser_navigate", {"url": "https://google.com"})
        print(f"Result: {result}")

        await asyncio.sleep(2)

        # Test 2: Get page snapshot
        print("\n--- Test 2: Get page snapshot ---")
        result = await client.call_tool("browser_snapshot", {})
        # Truncate long output
        content = result.get("content", "")
        if len(content) > 500:
            print(f"Snapshot (truncated): {content[:500]}...")
        else:
            print(f"Snapshot: {content}")

        # Test 3: Type in search box (use both element and ref from snapshot)
        print("\n--- Test 3: Type 'Anthropic Claude' in search box ---")
        result = await client.call_tool("browser_type", {
            "text": "Anthropic Claude",
            "element": "Search combobox",  # human-readable element description
            "ref": "e37"  # ref from snapshot accessibility tree
        })
        print(f"Result: {result}")

        await asyncio.sleep(1)

        # Test 4: Press Enter
        print("\n--- Test 4: Press Enter ---")
        result = await client.call_tool("browser_press_key", {"key": "Enter"})
        print(f"Result: {result}")

        await asyncio.sleep(2)

        # Test 5: Get results snapshot
        print("\n--- Test 5: Get search results ---")
        result = await client.call_tool("browser_snapshot", {})
        content = result.get("content", "")
        if len(content) > 500:
            print(f"Snapshot (truncated): {content[:500]}...")
        else:
            print(f"Snapshot: {content}")

        print("\n" + "="*70)
        print("TEST COMPLETE - Browser should show Google search results")
        print("="*70 + "\n")

        # Keep browser open for a moment
        print("Keeping browser open for 5 seconds...")
        await asyncio.sleep(5)

    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()

    finally:
        print("\nClosing Playwright MCP client...")
        await close_playwright_client()


if __name__ == "__main__":
    asyncio.run(main())
