"""Tests for Brave Search service — normalization, error handling, images: []."""

import pytest
import httpx
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.search.brave_service import BraveSearchService


@pytest.fixture
def brave_service():
    return BraveSearchService()


def _make_brave_response(results=None):
    """Build a mock Brave API JSON response."""
    if results is None:
        results = [
            {
                "title": "Example Result",
                "url": "https://example.com",
                "description": "A <b>bold</b> snippet with HTML",
                "age": "2 hours ago",
                "extra_snippets": ["Additional context here"],
                "language": "en",
            },
            {
                "title": "Second Result",
                "url": "https://example.org",
                "description": "Plain description",
            },
        ]
    return {"web": {"results": results}}


@pytest.mark.asyncio
async def test_search_web_normalizes_results(brave_service):
    """Brave results are normalized to the standard shape."""
    mock_response = MagicMock()
    mock_response.json.return_value = _make_brave_response()
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_response):
        result = await brave_service.search_web("test query", num_results=5)

    assert result["success"] is True
    assert result["provider"] == "brave"
    assert result["query"] == "test query"
    assert len(result["results"]) == 2

    # First result — HTML stripped, metadata populated
    r0 = result["results"][0]
    assert r0["title"] == "Example Result"
    assert r0["url"] == "https://example.com"
    assert "<b>" not in r0["snippet"]
    assert "bold" in r0["snippet"]
    assert r0["metadata"]["published_date"] == "2 hours ago"
    assert r0["metadata"]["extra_snippets"] == ["Additional context here"]

    # Second result — no age or extra_snippets
    r1 = result["results"][1]
    assert r1["title"] == "Second Result"
    assert r1["metadata"] == {}


@pytest.mark.asyncio
async def test_search_web_images_always_empty(brave_service):
    """v1 Brave search always returns empty images array."""
    mock_response = MagicMock()
    mock_response.json.return_value = _make_brave_response()
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_response):
        result = await brave_service.search_web("any query")

    assert result["images"] == []


@pytest.mark.asyncio
async def test_search_web_empty_results(brave_service):
    """Empty web results are handled gracefully."""
    mock_response = MagicMock()
    mock_response.json.return_value = {"web": {"results": []}}
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_response):
        result = await brave_service.search_web("no results query")

    assert result["success"] is True
    assert result["results"] == []
    assert result["images"] == []


@pytest.mark.asyncio
async def test_search_web_missing_web_key(brave_service):
    """Response without 'web' key is handled."""
    mock_response = MagicMock()
    mock_response.json.return_value = {}
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_response):
        result = await brave_service.search_web("odd query")

    assert result["success"] is True
    assert result["results"] == []


@pytest.mark.asyncio
async def test_search_web_http_error(brave_service):
    """HTTP errors return success=False with error message."""
    mock_request = MagicMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 429

    with patch(
        "httpx.AsyncClient.get",
        new_callable=AsyncMock,
        side_effect=httpx.HTTPStatusError(
            "Too Many Requests", request=mock_request, response=mock_resp
        ),
    ):
        result = await brave_service.search_web("rate limited query")

    assert result["success"] is False
    assert "429" in result["error"]
    assert result["provider"] == "brave"


@pytest.mark.asyncio
async def test_search_web_network_error(brave_service):
    """Network errors return success=False."""
    with patch(
        "httpx.AsyncClient.get",
        new_callable=AsyncMock,
        side_effect=httpx.ConnectError("Connection refused"),
    ):
        result = await brave_service.search_web("network fail query")

    assert result["success"] is False
    assert result["provider"] == "brave"
    assert "error" in result


@pytest.mark.asyncio
async def test_search_web_caps_num_results_at_20(brave_service):
    """num_results is capped at 20 (Brave API limit)."""
    mock_response = MagicMock()
    mock_response.json.return_value = _make_brave_response([])
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_response) as mock_get:
        await brave_service.search_web("big query", num_results=50)

    # Check the params passed to the API
    call_kwargs = mock_get.call_args
    params = call_kwargs.kwargs.get("params") or call_kwargs[1].get("params")
    assert params["count"] == 20
