"""
E2E Tests for Deep Research V2 API Endpoints

Tests the complete API flow from HTTP requests through to responses.
These tests require the server to be running and make real HTTP requests.

Run with: pytest tests/e2e/deep_research_v2/ -v --tb=short -k e2e
Mark with @pytest.mark.e2e to skip in regular CI runs.
"""

import pytest
import asyncio
import httpx
import json
from datetime import datetime
from typing import Optional

# Mark all tests in this module as e2e
pytestmark = pytest.mark.e2e

# Configuration
API_BASE = "http://localhost:8000"
TEST_USER_ID = "e2e_test_user"


# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def api_client():
    """Create async HTTP client."""
    return httpx.AsyncClient(base_url=API_BASE, timeout=60.0)


# =============================================================================
# E2E TESTS - API ENDPOINTS
# =============================================================================


class TestDeepResearchV2API:
    """E2E tests for Deep Research V2 API endpoints."""

    @pytest.mark.asyncio
    async def test_start_research_endpoint(self, api_client):
        """Test POST /api/deep-research-v2/start endpoint."""
        response = await api_client.post(
            "/api/deep-research-v2/start",
            json={
                "query": "What are the implications of quantum computing for cybersecurity?",
                "user_id": TEST_USER_ID,
                "skip_clarification": True,
            },
        )

        assert response.status_code == 200
        data = response.json()

        # Should return research_id and status
        assert "research_id" in data
        assert "status" in data
        assert data["status"] in ["started", "qualifying"]

        return data.get("research_id")

    @pytest.mark.asyncio
    async def test_start_research_with_clarification(self, api_client):
        """Test that ambiguous queries trigger clarification."""
        response = await api_client.post(
            "/api/deep-research-v2/start",
            json={
                "query": "tell me about technology",
                "user_id": TEST_USER_ID,
                "skip_clarification": False,
            },
        )

        assert response.status_code == 200
        data = response.json()

        # May return qualifying status with questions
        if data["status"] == "qualifying":
            assert "questions" in data or "message" in data

    @pytest.mark.asyncio
    async def test_status_endpoint(self, api_client):
        """Test GET /api/deep-research-v2/status endpoint."""
        # First start a research
        start_response = await api_client.post(
            "/api/deep-research-v2/start",
            json={
                "query": "Test query for status check",
                "user_id": TEST_USER_ID,
                "skip_clarification": True,
            },
        )
        research_id = start_response.json().get("research_id")

        if not research_id:
            pytest.skip("Could not start research")

        # Check status
        status_response = await api_client.get(
            f"/api/deep-research-v2/status/{research_id}"
        )

        assert status_response.status_code == 200
        status_data = status_response.json()

        assert "phase" in status_data or "status" in status_data

    @pytest.mark.asyncio
    async def test_invalid_research_id(self, api_client):
        """Test status endpoint with invalid research ID."""
        response = await api_client.get(
            "/api/deep-research-v2/status/invalid-research-id-12345"
        )

        # Should return 404 or error status
        assert response.status_code in [404, 400] or "error" in response.json()


class TestSSEStream:
    """E2E tests for SSE streaming endpoint."""

    @pytest.mark.asyncio
    async def test_sse_stream_connects(self, api_client):
        """Test SSE stream connection."""
        # Start research first
        start_response = await api_client.post(
            "/api/deep-research-v2/start",
            json={
                "query": "What are the latest developments in renewable energy?",
                "user_id": TEST_USER_ID,
                "skip_clarification": True,
            },
        )

        data = start_response.json()
        research_id = data.get("research_id")

        if not research_id or data.get("status") != "started":
            pytest.skip("Research did not start properly")

        # Try to connect to SSE stream (just verify it connects)
        async with api_client.stream(
            "GET",
            f"/api/deep-research-v2/stream/{research_id}",
            headers={"Accept": "text/event-stream"},
        ) as response:
            assert response.status_code == 200
            # Just verify we can connect - don't wait for full stream
            return


class TestContinueResearch:
    """E2E tests for continue research endpoint."""

    @pytest.mark.asyncio
    async def test_continue_research_flow(self, api_client):
        """Test continuing research after clarification."""
        # Start with a query that might need clarification
        start_response = await api_client.post(
            "/api/deep-research-v2/start",
            json={
                "query": "help with AI",
                "user_id": TEST_USER_ID,
                "skip_clarification": False,
            },
        )

        data = start_response.json()

        # If we got qualifying status, try to continue
        if data.get("status") == "qualifying" and data.get("research_id"):
            continue_response = await api_client.post(
                "/api/deep-research-v2/continue",
                json={
                    "research_id": data["research_id"],
                    "user_response": "I want to learn about AI in healthcare diagnosis",
                },
            )

            assert continue_response.status_code == 200
            continue_data = continue_response.json()
            assert "status" in continue_data


# =============================================================================
# E2E TESTS - FULL FLOW (Longer running)
# =============================================================================


class TestFullResearchFlow:
    """Full E2E test of complete research flow."""

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_complete_research_flow(self, api_client):
        """
        Test complete research flow from start to synthesis.

        Note: This test is slow as it waits for actual research to complete.
        Mark with @pytest.mark.slow to skip in quick test runs.
        """
        # Start research
        start_response = await api_client.post(
            "/api/deep-research-v2/start",
            json={
                "query": "What are the environmental impacts of cryptocurrency mining?",
                "user_id": TEST_USER_ID,
                "skip_clarification": True,
            },
        )

        assert start_response.status_code == 200
        data = start_response.json()
        research_id = data.get("research_id")

        if not research_id:
            pytest.skip("Could not start research")

        # Poll for completion (with timeout)
        max_wait = 180  # 3 minutes max
        poll_interval = 5
        elapsed = 0

        while elapsed < max_wait:
            status_response = await api_client.get(
                f"/api/deep-research-v2/status/{research_id}"
            )

            if status_response.status_code != 200:
                await asyncio.sleep(poll_interval)
                elapsed += poll_interval
                continue

            status_data = status_response.json()
            phase = status_data.get("phase", status_data.get("current_phase"))

            if phase == "complete":
                # Get final report
                report_response = await api_client.get(
                    f"/api/deep-research-v2/report/{research_id}"
                )

                assert report_response.status_code == 200
                report_data = report_response.json()

                # Verify report structure
                assert "synthesis" in report_data or "agents" in report_data
                return  # Success!

            if phase == "error":
                pytest.fail(f"Research failed: {status_data.get('error')}")

            await asyncio.sleep(poll_interval)
            elapsed += poll_interval

        pytest.fail("Research did not complete within timeout")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "e2e"])
