"""Unit tests for Scout API Router."""

import pytest
from datetime import datetime
from unittest.mock import patch, AsyncMock, MagicMock

from fastapi.testclient import TestClient

from app.main import app
from app.routers.scout import _jobs, JobState, JobStatus


client = TestClient(app)


class TestScoutEndpoints:
    """Tests for Scout API endpoints."""

    def setup_method(self):
        """Clear jobs before each test."""
        _jobs.clear()

    def test_list_clients(self):
        """Test GET /api/scout/clients returns available clients."""
        response = client.get("/api/scout/clients")

        assert response.status_code == 200
        data = response.json()
        assert "clients" in data
        assert len(data["clients"]) > 0
        assert data["clients"][0]["id"] == "gate_depot"
        assert data["clients"][0]["name"] == "Gate Depot"
        assert "count" in data

    def test_list_clients_has_required_fields(self):
        """Test that client list includes all required fields."""
        response = client.get("/api/scout/clients")

        data = response.json()
        for c in data["clients"]:
            assert "id" in c
            assert "name" in c
            assert "base_url" in c

    def test_run_audit_invalid_client(self):
        """Test POST /api/scout/run-audit with invalid client_id."""
        response = client.post(
            "/api/scout/run-audit",
            json={"client_id": "nonexistent"}
        )

        assert response.status_code == 400
        assert "Unknown client_id" in response.json()["detail"]

    @patch('app.routers.scout._execute_audit')
    def test_run_audit_async(self, mock_execute):
        """Test POST /api/scout/run-audit starts async job."""
        response = client.post(
            "/api/scout/run-audit",
            json={"client_id": "gate_depot", "async_mode": True}
        )

        assert response.status_code == 200
        data = response.json()
        assert "job_id" in data
        assert data["state"] == "pending"
        assert "Check status" in data["message"]
        assert "Gate Depot" in data["message"]

    @patch('app.routers.scout._execute_audit')
    def test_run_audit_creates_job(self, mock_execute):
        """Test that run-audit creates a job entry."""
        response = client.post(
            "/api/scout/run-audit",
            json={"client_id": "gate_depot"}
        )

        data = response.json()
        job_id = data["job_id"]

        assert job_id in _jobs
        assert _jobs[job_id].client_name == "Gate Depot"
        assert _jobs[job_id].state == JobState.PENDING

    def test_get_job_status_not_found(self):
        """Test GET /api/scout/status/{job_id} with invalid job_id."""
        response = client.get("/api/scout/status/nonexistent-job")

        assert response.status_code == 404
        assert "Job not found" in response.json()["detail"]

    def test_get_job_status_success(self):
        """Test GET /api/scout/status/{job_id} returns job status."""
        # Create a test job
        job = JobStatus(
            job_id="test-job-123",
            state=JobState.RUNNING,
            client_name="Test Client",
            started_at=datetime.utcnow(),
            progress="Testing..."
        )
        _jobs["test-job-123"] = job

        response = client.get("/api/scout/status/test-job-123")

        assert response.status_code == 200
        data = response.json()
        assert data["job_id"] == "test-job-123"
        assert data["state"] == "running"
        assert data["client_name"] == "Test Client"
        assert data["progress"] == "Testing..."

    def test_get_job_status_completed(self):
        """Test GET /api/scout/status returns completed job with result."""
        job = JobStatus(
            job_id="completed-job",
            state=JobState.COMPLETED,
            client_name="Test Client",
            started_at=datetime.utcnow(),
            completed_at=datetime.utcnow(),
            progress="Completed",
            result={"success": True, "tasks_generated": 10}
        )
        _jobs["completed-job"] = job

        response = client.get("/api/scout/status/completed-job")

        assert response.status_code == 200
        data = response.json()
        assert data["state"] == "completed"
        assert data["result"]["success"] == True
        assert data["result"]["tasks_generated"] == 10

    def test_get_job_status_failed(self):
        """Test GET /api/scout/status returns failed job with error."""
        job = JobStatus(
            job_id="failed-job",
            state=JobState.FAILED,
            client_name="Test Client",
            started_at=datetime.utcnow(),
            completed_at=datetime.utcnow(),
            progress="Failed",
            error="Something went wrong"
        )
        _jobs["failed-job"] = job

        response = client.get("/api/scout/status/failed-job")

        assert response.status_code == 200
        data = response.json()
        assert data["state"] == "failed"
        assert data["error"] == "Something went wrong"

    def test_list_jobs_empty(self):
        """Test GET /api/scout/jobs returns empty list."""
        response = client.get("/api/scout/jobs")

        assert response.status_code == 200
        data = response.json()
        assert data["jobs"] == []
        assert data["count"] == 0
        assert data["total"] == 0

    def test_list_jobs_returns_jobs(self):
        """Test GET /api/scout/jobs returns job list."""
        _jobs["job-1"] = JobStatus(
            job_id="job-1",
            state=JobState.COMPLETED,
            client_name="Test 1",
            started_at=datetime.utcnow()
        )
        _jobs["job-2"] = JobStatus(
            job_id="job-2",
            state=JobState.RUNNING,
            client_name="Test 2",
            started_at=datetime.utcnow()
        )

        response = client.get("/api/scout/jobs")

        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 2
        assert data["total"] == 2

    def test_list_jobs_with_state_filter(self):
        """Test GET /api/scout/jobs with state filter."""
        _jobs["job-1"] = JobStatus(
            job_id="job-1",
            state=JobState.COMPLETED,
            client_name="Test 1",
            started_at=datetime.utcnow()
        )
        _jobs["job-2"] = JobStatus(
            job_id="job-2",
            state=JobState.RUNNING,
            client_name="Test 2",
            started_at=datetime.utcnow()
        )

        # Filter by completed
        response = client.get("/api/scout/jobs?state=completed")

        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 1
        assert data["jobs"][0]["job_id"] == "job-1"

    def test_list_jobs_with_limit(self):
        """Test GET /api/scout/jobs respects limit."""
        for i in range(5):
            _jobs[f"job-{i}"] = JobStatus(
                job_id=f"job-{i}",
                state=JobState.COMPLETED,
                client_name=f"Test {i}",
                started_at=datetime.utcnow()
            )

        response = client.get("/api/scout/jobs?limit=3")

        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 3
        assert data["total"] == 5

    def test_list_jobs_sorted_by_started_at(self):
        """Test GET /api/scout/jobs returns jobs sorted by started_at descending."""
        from datetime import timedelta

        base_time = datetime.utcnow()

        _jobs["job-old"] = JobStatus(
            job_id="job-old",
            state=JobState.COMPLETED,
            client_name="Old Job",
            started_at=base_time - timedelta(hours=2)
        )
        _jobs["job-new"] = JobStatus(
            job_id="job-new",
            state=JobState.COMPLETED,
            client_name="New Job",
            started_at=base_time
        )

        response = client.get("/api/scout/jobs")

        data = response.json()
        assert data["jobs"][0]["job_id"] == "job-new"  # Newest first
        assert data["jobs"][1]["job_id"] == "job-old"


class TestMCPClientWrapper:
    """Tests for MCPClientWrapper."""

    def test_wrapper_converts_kwargs_to_dict(self):
        """Test that wrapper converts kwargs to arguments dict."""
        from app.routers.scout import MCPClientWrapper

        mock_client = MagicMock()
        mock_client.call_tool = AsyncMock(return_value={"success": True})

        wrapper = MCPClientWrapper(mock_client)

        import asyncio
        asyncio.run(wrapper.call_tool("test_tool", arg1="value1", arg2="value2"))

        mock_client.call_tool.assert_called_once_with(
            "test_tool",
            {"arg1": "value1", "arg2": "value2"}
        )

    def test_wrapper_extracts_mcp_response_content(self):
        """Test that wrapper extracts content from MCP response."""
        from app.routers.scout import MCPClientWrapper

        mock_client = MagicMock()
        mock_client.call_tool = AsyncMock(return_value={
            "content": [
                {"type": "text", "text": '{"key": "value"}'}
            ]
        })

        wrapper = MCPClientWrapper(mock_client)

        import asyncio
        result = asyncio.run(wrapper.call_tool("test_tool"))

        assert result == {"key": "value"}

    def test_wrapper_handles_direct_response(self):
        """Test that wrapper handles direct dict response."""
        from app.routers.scout import MCPClientWrapper

        mock_client = MagicMock()
        mock_client.call_tool = AsyncMock(return_value={"direct": "response"})

        wrapper = MCPClientWrapper(mock_client)

        import asyncio
        result = asyncio.run(wrapper.call_tool("test_tool"))

        assert result == {"direct": "response"}
