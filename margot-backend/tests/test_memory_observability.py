"""Tests for memory observability endpoint (Ticket 06)."""

import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime

from app.services.deep_research_v2.main_orchestrator import MainOrchestrator


class TestMemoryStatsEndpointShape:
    """Test that the memory stats response has the expected shape."""

    @pytest.mark.asyncio
    async def test_memory_stats_endpoint_shape(self):
        """Verify the endpoint returns all expected keys."""
        from fastapi.testclient import TestClient
        from app.main import app

        client = TestClient(app)
        response = client.get("/api/admin/memory-stats")

        assert response.status_code == 200
        data = response.json()

        # Check top-level keys
        assert "process" in data
        assert "registries" in data
        assert "queues" in data
        assert "caches" in data
        assert "timestamp" in data

        # Check process
        assert "current_rss_mb" in data["process"]
        assert "peak_rss_mb" in data["process"]

        # Check registries
        assert "light_research" in data["registries"]
        assert "specialized_research" in data["registries"]
        assert "deep_research_v2" in data["registries"]
        assert "uploads" in data["registries"]

        # Check deep_v2 sub-keys
        dv2 = data["registries"]["deep_research_v2"]
        assert "active_sessions" in dv2
        assert "event_buffer_sessions" in dv2
        assert "total_buffered_events" in dv2

        # Check queues
        assert "dropped_progress_events" in data["queues"]
        assert "coalesced_events" in data["queues"]
        assert "high_water_mark" in data["queues"]


class TestMemoryStatsReflectsRegistrySize:
    """Test that memory stats correctly reflects registry sizes."""

    @pytest.mark.asyncio
    async def test_memory_stats_reflects_registry_size(self):
        """Add entries to registries and verify counts match."""
        from fastapi.testclient import TestClient
        from app.main import app
        from app.routers import light_research

        # Add a test entry
        test_id = "test-observability-001"
        light_research.active_research[test_id] = {
            "id": test_id,
            "query": "test",
            "state": "planning",
            "started_at": datetime.utcnow(),
        }

        try:
            client = TestClient(app)
            response = client.get("/api/admin/memory-stats")

            assert response.status_code == 200
            data = response.json()

            # Should reflect at least 1 entry
            assert data["registries"]["light_research"]["active_count"] >= 1
        finally:
            # Clean up
            light_research.active_research.pop(test_id, None)
