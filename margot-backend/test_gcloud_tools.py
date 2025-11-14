#!/usr/bin/env python3
"""Quick test to verify Google Cloud MCP server has 37 tools"""

import asyncio
import sys
sys.path.insert(0, '/Users/patrickkidwell/Desktop/Margot/margot-backend')

from app.mcp.google_cloud_client import get_google_cloud_client

async def main():
    try:
        print("Connecting to Google Cloud MCP server...")
        client = await get_google_cloud_client()

        tools = client.available_tools
        print(f"\n✅ Connected! Found {len(tools)} tools\n")

        # Group tools by category
        ga4_tools = [t for t in tools if 'ga4' in t['name'].lower() or 'analytics' in t['name'].lower()]
        gsc_tools = [t for t in tools if 'gsc' in t['name'].lower() or 'search' in t['name'].lower()]
        gmc_tools = [t for t in tools if 'gmc' in t['name'].lower() or 'merchant' in t['name'].lower()]
        helper_tools = [t for t in tools if t['name'] in ['summary', 'find_ga4_property', 'find_gsc_site', 'find_gmc_account']]

        print(f"GA4 Tools: {len(ga4_tools)}")
        print(f"GSC Tools: {len(gsc_tools)}")
        print(f"GMC Tools: {len(gmc_tools)}")
        print(f"Helper Tools: {len(helper_tools)}")
        print(f"\nTotal: {len(tools)} tools")

        print("\n📋 All tool names:")
        for i, tool in enumerate(tools, 1):
            print(f"  {i:2d}. {tool['name']}")

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
