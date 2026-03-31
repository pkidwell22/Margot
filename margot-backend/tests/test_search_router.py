"""Tests for search provider routing through _execute_tool_call_impl.

Exercises actual routing logic in chat_tools.py — kill switch, provider
selection from request_context, and web_fetch isolation.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.search.router import get_search_provider
from app.services.search.brave_service import BraveSearchService
from app.services.firecrawl_service import FirecrawlService


# ---------------------------------------------------------------------------
# Unit: router factory
# ---------------------------------------------------------------------------


def test_get_search_provider_default():
    """Default provider is FirecrawlService."""
    assert isinstance(get_search_provider("firecrawl"), FirecrawlService)


def test_get_search_provider_brave():
    assert isinstance(get_search_provider("brave"), BraveSearchService)


def test_get_search_provider_unknown_falls_back():
    assert isinstance(get_search_provider("unknown"), FirecrawlService)


# ---------------------------------------------------------------------------
# Integration: _execute_tool_call_impl routing
# ---------------------------------------------------------------------------

def _make_request_context(internet_provider: str = "firecrawl"):
    """Build a minimal ChatRequestContext for search routing tests."""
    from app.routers.chat import ChatRequestContext

    ctx = ChatRequestContext()
    ctx.internet_provider = internet_provider
    return ctx


def _brave_search_result():
    return {
        "success": True,
        "results": [{"title": "Brave hit", "url": "https://b.com", "snippet": "s", "metadata": {}}],
        "images": [],
        "query": "test",
        "provider": "brave",
    }


def _firecrawl_search_result():
    return {
        "success": True,
        "results": [{"title": "FC hit", "url": "https://f.com", "snippet": "s", "metadata": {}}],
        "images": [],
        "query": "test",
        "provider": "firecrawl",
    }


@pytest.mark.asyncio
async def test_search_web_routes_to_brave_when_context_says_brave():
    """search_web with internet_provider=brave calls BraveSearchService."""
    from app.routers.chat_tools import _execute_tool_call_impl

    mock_brave = AsyncMock(return_value=_brave_search_result())

    with patch("app.config.settings.brave_search_enabled", True), \
         patch("app.services.search.brave_service.BraveSearchService.search_web", mock_brave):
        result = await _execute_tool_call_impl(
            function_name="search_web",
            arguments={"query": "test query"},
            request_context=_make_request_context("brave"),
        )

    mock_brave.assert_awaited_once()
    assert result["success"] is True
    assert "Brave hit" in result["content"]


@pytest.mark.asyncio
async def test_search_web_routes_to_firecrawl_by_default():
    """search_web without provider (or firecrawl) calls FirecrawlService."""
    from app.routers.chat_tools import _execute_tool_call_impl

    mock_fc = AsyncMock(return_value=_firecrawl_search_result())

    with patch.object(FirecrawlService, "search_web", mock_fc):
        result = await _execute_tool_call_impl(
            function_name="search_web",
            arguments={"query": "test query"},
            request_context=_make_request_context("firecrawl"),
        )

    mock_fc.assert_awaited_once()
    assert result["success"] is True
    assert "FC hit" in result["content"]


@pytest.mark.asyncio
async def test_search_web_no_context_defaults_to_firecrawl():
    """search_web with no request_context defaults to Firecrawl."""
    from app.routers.chat_tools import _execute_tool_call_impl

    mock_fc = AsyncMock(return_value=_firecrawl_search_result())

    with patch.object(FirecrawlService, "search_web", mock_fc):
        result = await _execute_tool_call_impl(
            function_name="search_web",
            arguments={"query": "test query"},
            request_context=None,
        )

    mock_fc.assert_awaited_once()
    assert result["success"] is True


@pytest.mark.asyncio
async def test_kill_switch_falls_back_to_firecrawl():
    """When brave_search_enabled=False, brave requests fall back to Firecrawl."""
    from app.routers.chat_tools import _execute_tool_call_impl

    mock_fc = AsyncMock(return_value=_firecrawl_search_result())
    mock_brave = AsyncMock(return_value=_brave_search_result())

    with patch("app.config.settings.brave_search_enabled", False), \
         patch.object(FirecrawlService, "search_web", mock_fc), \
         patch("app.services.search.brave_service.BraveSearchService.search_web", mock_brave):
        result = await _execute_tool_call_impl(
            function_name="search_web",
            arguments={"query": "kill switch test"},
            request_context=_make_request_context("brave"),
        )

    # Firecrawl called, Brave not called
    mock_fc.assert_awaited_once()
    mock_brave.assert_not_awaited()
    assert result["success"] is True


@pytest.mark.asyncio
async def test_kill_switch_logs_warning():
    """Kill switch fallback emits a warning log."""
    from app.routers.chat_tools import _execute_tool_call_impl

    mock_fc = AsyncMock(return_value=_firecrawl_search_result())

    with patch("app.config.settings.brave_search_enabled", False), \
         patch.object(FirecrawlService, "search_web", mock_fc), \
         patch("app.routers.chat_tools.logger") as mock_logger:
        await _execute_tool_call_impl(
            function_name="search_web",
            arguments={"query": "logged fallback"},
            request_context=_make_request_context("brave"),
        )

    # Check that warning was called with the fallback message
    warning_calls = [str(c) for c in mock_logger.warning.call_args_list]
    assert any("brave_disabled_fallback" in c for c in warning_calls)


@pytest.mark.asyncio
async def test_web_fetch_routes_to_firecrawl_via_tool_router():
    """web_fetch always calls FirecrawlService.scrape_url via tool_router.py,
    regardless of any provider context. This is the actual execution path used
    by deep research and the meta-router."""
    from app.mcp.tool_router import execute_tool

    mock_scrape = AsyncMock(return_value={
        "success": True,
        "title": "Fetched Page",
        "markdown": "# Content",
        "url": "https://example.com",
    })

    with patch.object(FirecrawlService, "scrape_url", mock_scrape):
        result = await execute_tool(
            tool_name="web_fetch",
            arguments={"url": "https://example.com"},
            user_id="test-user",
        )

    mock_scrape.assert_awaited_once_with(url="https://example.com")
    assert result["success"] is True
    assert result["title"] == "Fetched Page"
