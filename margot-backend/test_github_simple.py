"""
Simple GitHub MCP connection test (no pytest required)
"""

import asyncio
import sys
import os

# Add parent directory to path so we can import app modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.mcp.github_client import GitHubMCPClient


async def test_connection():
    """Test GitHub MCP connection"""
    print("Testing GitHub MCP connection...")
    print()
    
    try:
        client = GitHubMCPClient()
        success = await client.connect()
        
        if success:
            print(f"GitHub MCP initialized successfully!")
            print(f"Found {len(client.available_tools)} tools")
            print()
            print("Available tools:")
            for tool in client.available_tools:
                print(f"  - {tool.get('name')}")
            
            await client.disconnect()
            print()
            print("Test passed! GitHub MCP is working!")
            return True
        else:
            print("Connection failed")
            return False

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    result = asyncio.run(test_connection())
    sys.exit(0 if result else 1)
