"""
Tests for GitHub MCP integration
"""

import os
import pytest
import asyncio
from app.mcp.github_client import GitHubMCPClient

pytestmark = pytest.mark.skipif(
    not os.environ.get("GITHUB_TOKEN"),
    reason="GITHUB_TOKEN not set — requires live GitHub connection"
)


@pytest.mark.asyncio
async def test_github_connection():
    """Test that GitHub MCP client initializes successfully"""
    client = GitHubMCPClient()

    success = await client.connect()
    assert success is True
    assert client.initialized is True
    assert len(client.available_tools) > 0

    print(f"GitHub MCP initialized with {len(client.available_tools)} tools")
    print(f"Available tools:")
    for tool in client.available_tools:
        print(f"  - {tool.get('name')}")

    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(test_github_connection())
