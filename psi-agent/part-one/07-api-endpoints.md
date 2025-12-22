# Ticket 07: API Endpoints & Router

## Summary

Create REST API endpoints for triggering Scout audits and checking job status.

## Problem

Scout needs to be invocable via API to:
- Trigger audits programmatically
- Check job status
- Support background execution (audits take several minutes)
- Enable future scheduling/automation

## Solution

Create `app/routers/scout.py` with endpoints for:
- `POST /api/scout/run-audit` - Start an audit
- `GET /api/scout/status/{job_id}` - Check job status
- `GET /api/scout/clients` - List available client configurations

## Dependencies

- **Ticket 03**: Scout Service Core
- **Ticket 04**: Sheets Formatter
- **Ticket 05**: Google Doc Report
- **Ticket 06**: Email Summary

## Implementation

### File: `app/routers/scout.py`

```python
"""
Scout API Router

Endpoints for PageSpeed Insights audit operations.
"""

import logging
import uuid
from datetime import datetime
from typing import Dict, Optional
from enum import Enum

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field

from app.services.scout_service import (
    ScoutService, ScoutConfig, GATE_DEPOT_CONFIG
)
from app.mcp.mcp_client import get_mcp_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/scout", tags=["scout"])


# Job tracking (in-memory for now, could be Redis/DB later)
_jobs: Dict[str, "JobStatus"] = {}


class JobState(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class JobStatus(BaseModel):
    """Status of a Scout audit job."""
    job_id: str
    state: JobState
    client_name: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    progress: Optional[str] = None
    result: Optional[Dict] = None
    error: Optional[str] = None


class RunAuditRequest(BaseModel):
    """Request to run a Scout audit."""
    client_id: str = Field(
        description="Client configuration ID (e.g., 'gate_depot')"
    )
    async_mode: bool = Field(
        default=True,
        description="Run in background (recommended for audits)"
    )


class RunAuditResponse(BaseModel):
    """Response from starting a Scout audit."""
    job_id: str
    state: JobState
    message: str


# Client configurations registry
CLIENT_CONFIGS = {
    "gate_depot": GATE_DEPOT_CONFIG,
    # Add more clients here as needed
}


@router.get("/clients")
async def list_clients() -> Dict:
    """
    List available client configurations.
    
    Returns:
        Dict with available client IDs and their names
    """
    clients = []
    for client_id, config in CLIENT_CONFIGS.items():
        clients.append({
            "id": client_id,
            "name": config.client_name,
            "base_url": config.base_url
        })
    
    return {
        "clients": clients,
        "count": len(clients)
    }


@router.post("/run-audit", response_model=RunAuditResponse)
async def run_audit(
    request: RunAuditRequest,
    background_tasks: BackgroundTasks
) -> RunAuditResponse:
    """
    Start a Scout audit for a client.
    
    By default runs in background (async_mode=True) since audits
    take several minutes. Use GET /status/{job_id} to check progress.
    
    Args:
        request: Audit request with client_id
        background_tasks: FastAPI background tasks
        
    Returns:
        Job ID and initial status
    """
    # Validate client ID
    if request.client_id not in CLIENT_CONFIGS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown client_id: {request.client_id}. Available: {list(CLIENT_CONFIGS.keys())}"
        )
    
    config = CLIENT_CONFIGS[request.client_id]
    job_id = str(uuid.uuid4())
    
    # Create job status
    job = JobStatus(
        job_id=job_id,
        state=JobState.PENDING,
        client_name=config.client_name,
        started_at=datetime.utcnow(),
        progress="Initializing..."
    )
    _jobs[job_id] = job
    
    if request.async_mode:
        # Run in background
        background_tasks.add_task(
            _execute_audit,
            job_id=job_id,
            config=config
        )
        
        return RunAuditResponse(
            job_id=job_id,
            state=JobState.PENDING,
            message=f"Audit started for {config.client_name}. Check status at /api/scout/status/{job_id}"
        )
    else:
        # Run synchronously (not recommended for production)
        await _execute_audit(job_id, config)
        
        job = _jobs[job_id]
        return RunAuditResponse(
            job_id=job_id,
            state=job.state,
            message=f"Audit completed for {config.client_name}"
        )


@router.get("/status/{job_id}", response_model=JobStatus)
async def get_job_status(job_id: str) -> JobStatus:
    """
    Get the status of a Scout audit job.
    
    Args:
        job_id: The job ID returned from run-audit
        
    Returns:
        Current job status with progress and results
    """
    if job_id not in _jobs:
        raise HTTPException(
            status_code=404,
            detail=f"Job not found: {job_id}"
        )
    
    return _jobs[job_id]


@router.get("/jobs")
async def list_jobs(
    limit: int = 10,
    state: Optional[JobState] = None
) -> Dict:
    """
    List recent Scout audit jobs.
    
    Args:
        limit: Maximum number of jobs to return
        state: Filter by job state (optional)
        
    Returns:
        List of recent jobs
    """
    jobs = list(_jobs.values())
    
    # Filter by state if specified
    if state:
        jobs = [j for j in jobs if j.state == state]
    
    # Sort by started_at descending
    jobs.sort(key=lambda j: j.started_at, reverse=True)
    
    # Apply limit
    jobs = jobs[:limit]
    
    return {
        "jobs": [j.dict() for j in jobs],
        "count": len(jobs),
        "total": len(_jobs)
    }


async def _execute_audit(job_id: str, config: ScoutConfig) -> None:
    """
    Execute the Scout audit workflow.
    
    Updates job status as it progresses.
    """
    job = _jobs[job_id]
    
    try:
        job.state = JobState.RUNNING
        
        # Get MCP client
        mcp_client = await get_mcp_client()
        
        # Create Scout service
        service = ScoutService(config=config, mcp_client=mcp_client)
        
        # Update progress
        job.progress = "Discovering top pages from GA4..."
        
        # Run the audit
        result = await service.run_monthly_audit()
        
        # Update job status
        job.state = JobState.COMPLETED
        job.completed_at = datetime.utcnow()
        job.progress = "Completed"
        job.result = result
        
        logger.info(f"[SCOUT] Job {job_id} completed successfully")
        
    except Exception as e:
        logger.error(f"[SCOUT] Job {job_id} failed: {e}")
        job.state = JobState.FAILED
        job.completed_at = datetime.utcnow()
        job.error = str(e)
        job.progress = "Failed"


# Register router in main app
# In app/main.py:
# from app.routers import scout
# app.include_router(scout.router)
```

### File: `app/main.py` (update)

```python
# Add to existing imports
from app.routers import scout

# Add to router registrations
app.include_router(scout.router)
```

## API Usage Examples

### 1. List Available Clients

```bash
curl http://localhost:8000/api/scout/clients
```

Response:
```json
{
  "clients": [
    {
      "id": "gate_depot",
      "name": "Gate Depot",
      "base_url": "https://gatedepot.com"
    }
  ],
  "count": 1
}
```

### 2. Start an Audit

```bash
curl -X POST http://localhost:8000/api/scout/run-audit \
  -H "Content-Type: application/json" \
  -d '{"client_id": "gate_depot"}'
```

Response:
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "state": "pending",
  "message": "Audit started for Gate Depot. Check status at /api/scout/status/550e8400-e29b-41d4-a716-446655440000"
}
```

### 3. Check Job Status

```bash
curl http://localhost:8000/api/scout/status/550e8400-e29b-41d4-a716-446655440000
```

Response (in progress):
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "state": "running",
  "client_name": "Gate Depot",
  "started_at": "2025-12-15T10:30:00Z",
  "progress": "Analyzing pages with PageSpeed Insights...",
  "result": null,
  "error": null
}
```

Response (completed):
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "state": "completed",
  "client_name": "Gate Depot",
  "started_at": "2025-12-15T10:30:00Z",
  "completed_at": "2025-12-15T10:35:42Z",
  "progress": "Completed",
  "result": {
    "success": true,
    "client": "Gate Depot",
    "pages_analyzed": 10,
    "tasks_generated": 23,
    "high_priority": 5,
    "medium_priority": 12,
    "low_priority": 6,
    "spreadsheet_url": "https://docs.google.com/spreadsheets/d/...",
    "report_url": "https://docs.google.com/document/d/...",
    "sheet_name": "12-2025 PSI Audit",
    "email_id": "msg123"
  },
  "error": null
}
```

### 4. List Recent Jobs

```bash
curl "http://localhost:8000/api/scout/jobs?limit=5&state=completed"
```

## Testing

### File: `tests/test_scout_router.py`

```python
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock

from app.main import app
from app.routers.scout import _jobs, JobState


client = TestClient(app)


class TestScoutEndpoints:
    
    def setup_method(self):
        """Clear jobs before each test."""
        _jobs.clear()
    
    def test_list_clients(self):
        response = client.get("/api/scout/clients")
        
        assert response.status_code == 200
        data = response.json()
        assert "clients" in data
        assert len(data["clients"]) > 0
        assert data["clients"][0]["id"] == "gate_depot"
    
    def test_run_audit_invalid_client(self):
        response = client.post(
            "/api/scout/run-audit",
            json={"client_id": "nonexistent"}
        )
        
        assert response.status_code == 400
        assert "Unknown client_id" in response.json()["detail"]
    
    @patch('app.routers.scout._execute_audit')
    def test_run_audit_async(self, mock_execute):
        response = client.post(
            "/api/scout/run-audit",
            json={"client_id": "gate_depot", "async_mode": True}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "job_id" in data
        assert data["state"] == "pending"
        assert "Check status" in data["message"]
    
    def test_get_job_status_not_found(self):
        response = client.get("/api/scout/status/nonexistent-job")
        
        assert response.status_code == 404
        assert "Job not found" in response.json()["detail"]
    
    def test_get_job_status(self):
        # Create a test job
        from app.routers.scout import JobStatus
        from datetime import datetime
        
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
    
    def test_list_jobs_empty(self):
        response = client.get("/api/scout/jobs")
        
        assert response.status_code == 200
        data = response.json()
        assert data["jobs"] == []
        assert data["count"] == 0
    
    def test_list_jobs_with_filter(self):
        from app.routers.scout import JobStatus
        from datetime import datetime
        
        # Add test jobs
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
```

## Acceptance Criteria

- [ ] `GET /api/scout/clients` returns available client configurations
- [ ] `POST /api/scout/run-audit` starts audit in background
- [ ] `GET /api/scout/status/{job_id}` returns current job status
- [ ] `GET /api/scout/jobs` lists recent jobs with filtering
- [ ] Job status tracks progress through workflow stages
- [ ] Completed jobs include full result data
- [ ] Failed jobs include error message
- [ ] Router registered in main app
- [ ] Unit tests pass with >80% coverage

## Future Enhancements

- [ ] Persist jobs to database (PostgreSQL)
- [ ] Add authentication/authorization
- [ ] Add webhook callbacks on completion
- [ ] Add scheduling endpoint (cron-like)
- [ ] Add job cancellation endpoint

## Dependencies

- **Ticket 03**: Scout Service Core
- **Ticket 04**: Sheets Formatter
- **Ticket 05**: Google Doc Report
- **Ticket 06**: Email Summary

## Estimated Effort

3 hours
