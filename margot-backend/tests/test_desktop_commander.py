"""
Tests for Desktop Commander MCP integration
"""

import pytest
import asyncio
from app.mcp.desktop_commander_client import get_desktop_commander_client


@pytest.mark.asyncio
async def test_desktop_commander_initialization():
    """Test that Desktop Commander client initializes successfully"""
    client = await get_desktop_commander_client()
    assert client is not None
    assert client._initialized is True
    assert len(client.available_tools) > 0
    print(f"Desktop Commander initialized with {len(client.available_tools)} tools")


@pytest.mark.asyncio
async def test_list_directory():
    """Test listing a directory"""
    client = await get_desktop_commander_client()
    result = await client.call_tool(
        "list_directory",
        {"path": "/Users/patrickkidwell/Desktop"}
    )
    assert result["success"] is True
    assert "content" in result
    print(f"Desktop listing result: {result['content'][:200]}...")


@pytest.mark.asyncio
async def test_read_file():
    """Test reading a file"""
    client = await get_desktop_commander_client()
    result = await client.call_tool(
        "read_file",
        {"path": "/Users/patrickkidwell/Desktop/Margot/README.md"}
    )
    assert result["success"] is True
    assert "content" in result
    print(f"README content: {result['content'][:200]}...")


@pytest.mark.asyncio
async def test_search_files():
    """Test searching for files"""
    client = await get_desktop_commander_client()
    result = await client.call_tool(
        "search_files",
        {
            "path": "/Users/patrickkidwell/Desktop/Margot",
            "pattern": "*.py"
        }
    )
    assert result["success"] is True
    assert "content" in result
    print(f"Search results: {result['content'][:200]}...")


@pytest.mark.asyncio
async def test_get_tools_for_llm():
    """Test that tools are formatted correctly for LLM"""
    client = await get_desktop_commander_client()
    tools = client.get_tools_for_llm()

    assert isinstance(tools, list)
    assert len(tools) > 0

    # Check that tools are in OpenAI function calling format
    for tool in tools:
        assert "type" in tool
        assert tool["type"] == "function"
        assert "function" in tool
        assert "name" in tool["function"]
        assert "description" in tool["function"]
        assert "parameters" in tool["function"]

    print(f"Tool names: {[t['function']['name'] for t in tools]}")


if __name__ == "__main__":
    # Run tests manually
    asyncio.run(test_desktop_commander_initialization())
    asyncio.run(test_list_directory())
    asyncio.run(test_read_file())
    asyncio.run(test_search_files())
    asyncio.run(test_get_tools_for_llm())
    print("All tests passed!")
