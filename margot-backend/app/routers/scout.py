"""
Scout API Router

Endpoints for PageSpeed Insights audit operations.
"""

import logging
import uuid
from datetime import datetime
from typing import Dict, Optional, Any
from enum import Enum

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field

from app.services.scout_service import (
    ScoutService, ScoutConfig, GATE_DEPOT_CONFIG
)
from app.services.scout_validator import validate_scout_config, ValidationStatus
from app.services.scout_logging import RunHistoryManager
from app.mcp.google_cloud_client import get_google_cloud_client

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
    dry_run: bool = Field(
        default=False,
        description="Skip writes to Sheets/Drive/Gmail (for testing)"
    )
    resume: bool = Field(
        default=True,
        description="Resume from last checkpoint if available"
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


# Default user ID with Google Cloud connections
DEFAULT_USER_ID = "desktop-user"


class MCPClientWrapper:
    """
    Wrapper for GoogleCloudMCPClient to provide ergonomic kwargs interface.

    Converts:
        wrapper.call_tool("tool_name", arg1=val1, arg2=val2)
    To:
        client.call_tool("tool_name", {"arg1": val1, "arg2": val2, "user_id": DEFAULT_USER_ID})
    """

    def __init__(self, client, user_id: str = DEFAULT_USER_ID):
        self._client = client
        self._user_id = user_id

    async def call_tool(self, tool_name: str, **kwargs) -> Dict[str, Any]:
        """
        Call an MCP tool with kwargs converted to arguments dict.

        Args:
            tool_name: Name of the tool to call
            **kwargs: Tool arguments as keyword arguments

        Returns:
            Tool result (parsed from JSON if needed)
        """
        import json

        # Add user_id for connection routing
        kwargs["user_id"] = self._user_id

        logger.info(f"[MCPClientWrapper] Calling tool: {tool_name}")
        result = await self._client.call_tool(tool_name, kwargs)
        logger.info(f"[MCPClientWrapper] Tool {tool_name} returned: success={result.get('success')}")

        # Extract content from MCP response format
        if isinstance(result, dict):
            # Check for success/error wrapper
            if not result.get("success"):
                error = result.get("error", "Unknown error")
                raise RuntimeError(f"MCP tool {tool_name} failed: {error}")

            content = result.get("content")

            # Content is a JSON string - parse it
            if isinstance(content, str):
                try:
                    parsed = json.loads(content)
                    # The parsed result may also have success/error wrapper
                    if isinstance(parsed, dict):
                        if not parsed.get("success", True):
                            error = parsed.get("error", "Unknown error")
                            raise RuntimeError(f"Tool {tool_name} failed: {error}")
                        # If parsed has a 'data' key, return that
                        if "data" in parsed:
                            return parsed["data"]
                    return parsed
                except json.JSONDecodeError:
                    return {"text": content}

            # Content is already a dict or list
            if content is not None:
                return content

            # No content, return raw result
            return result

        return result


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


@router.post("/validate")
async def validate_config(client_id: str) -> Dict:
    """
    Validate Scout configuration without running audit.

    Checks all required API access and permissions before starting.
    Use this to verify configuration and catch issues early.

    Args:
        client_id: Client configuration ID (e.g., 'gate_depot')

    Returns:
        Validation report with any issues found
    """
    # Validate client ID
    if client_id not in CLIENT_CONFIGS:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown client_id: {client_id}. Available: {list(CLIENT_CONFIGS.keys())}"
        )

    config = CLIENT_CONFIGS[client_id]

    try:
        # Get MCP client
        gcloud_client = await get_google_cloud_client()
        mcp_client = MCPClientWrapper(gcloud_client)

        # Run validation
        report = await validate_scout_config(config, mcp_client)

        return {
            "client_id": client_id,
            "client_name": config.client_name,
            "passed": report.passed,
            "summary": report.summary(),
            "results": [
                {
                    "check": r.check,
                    "status": r.status.value,
                    "message": r.message,
                    "details": r.details
                }
                for r in report.results
            ],
            "critical_failures": report.critical_failures,
            "warnings": report.warnings
        }

    except Exception as e:
        logger.error(f"[SCOUT] Validation error for {client_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Validation failed: {str(e)}"
        )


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

    dry_run_msg = " (DRY-RUN)" if request.dry_run else ""

    if request.async_mode:
        # Run in background
        background_tasks.add_task(
            _execute_audit,
            job_id=job_id,
            config=config,
            dry_run=request.dry_run,
            resume=request.resume
        )

        return RunAuditResponse(
            job_id=job_id,
            state=JobState.PENDING,
            message=f"Audit{dry_run_msg} started for {config.client_name}. Check status at /api/scout/status/{job_id}"
        )
    else:
        # Run synchronously (not recommended for production)
        await _execute_audit(job_id, config, dry_run=request.dry_run, resume=request.resume)

        job = _jobs[job_id]
        return RunAuditResponse(
            job_id=job_id,
            state=job.state,
            message=f"Audit{dry_run_msg} completed for {config.client_name}"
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
        "jobs": [j.model_dump() for j in jobs],
        "count": len(jobs),
        "total": len(_jobs)
    }


async def _execute_audit(
    job_id: str,
    config: ScoutConfig,
    dry_run: bool = False,
    resume: bool = True
) -> None:
    """
    Execute the Scout audit workflow.

    Updates job status as it progresses.

    Args:
        job_id: Job identifier for status tracking
        config: Scout configuration
        dry_run: Skip writes to Sheets/Drive/Gmail
        resume: Resume from last checkpoint if available
    """
    job = _jobs[job_id]

    try:
        job.state = JobState.RUNNING

        # Get MCP client
        gcloud_client = await get_google_cloud_client()
        mcp_client = MCPClientWrapper(gcloud_client)

        # Create Scout service with dry_run mode
        service = ScoutService(config=config, mcp_client=mcp_client, dry_run=dry_run)

        # Update progress
        mode_str = " (DRY-RUN)" if dry_run else ""
        job.progress = f"Discovering top pages from GA4...{mode_str}"

        # Run the audit
        result = await service.run_monthly_audit(resume=resume, skip_validation=True)

        # Update job status
        job.state = JobState.COMPLETED
        job.completed_at = datetime.utcnow()
        job.progress = f"Completed{mode_str}"
        job.result = result

        logger.info(f"[SCOUT] Job {job_id} completed successfully{mode_str}")

    except Exception as e:
        logger.error(f"[SCOUT] Job {job_id} failed: {e}")
        job.state = JobState.FAILED
        job.completed_at = datetime.utcnow()
        job.error = str(e)
        job.progress = "Failed"


# ========================================
# Run History Endpoints
# ========================================

# Shared history manager instance
_history_manager = RunHistoryManager()


@router.get("/history/{client_id}")
async def get_run_history(
    client_id: str,
    limit: int = 10
) -> Dict:
    """
    Get run history for a client.

    Args:
        client_id: Client configuration ID (e.g., 'gate_depot')
        limit: Maximum number of runs to return (default 10)

    Returns:
        List of recent run metrics
    """
    if client_id not in CLIENT_CONFIGS:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown client_id: {client_id}. Available: {list(CLIENT_CONFIGS.keys())}"
        )

    config = CLIENT_CONFIGS[client_id]
    runs = _history_manager.get_recent_runs(config.client_name, limit=limit)

    return {
        "client_id": client_id,
        "client_name": config.client_name,
        "runs": runs,
        "count": len(runs)
    }


@router.get("/history/{client_id}/stats")
async def get_run_stats(client_id: str) -> Dict:
    """
    Get aggregate statistics for a client's runs.

    Args:
        client_id: Client configuration ID

    Returns:
        Dict with aggregate statistics
    """
    if client_id not in CLIENT_CONFIGS:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown client_id: {client_id}. Available: {list(CLIENT_CONFIGS.keys())}"
        )

    config = CLIENT_CONFIGS[client_id]
    stats = _history_manager.get_stats(config.client_name)

    return {
        "client_id": client_id,
        "client_name": config.client_name,
        **stats
    }


@router.get("/history/{client_id}/failures")
async def get_failed_runs(
    client_id: str,
    limit: int = 10
) -> Dict:
    """
    Get recent failed runs for debugging.

    Args:
        client_id: Client configuration ID
        limit: Maximum number of failures to return

    Returns:
        List of failed run metrics with error details
    """
    if client_id not in CLIENT_CONFIGS:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown client_id: {client_id}. Available: {list(CLIENT_CONFIGS.keys())}"
        )

    config = CLIENT_CONFIGS[client_id]
    failures = _history_manager.get_failed_runs(config.client_name, limit=limit)

    return {
        "client_id": client_id,
        "client_name": config.client_name,
        "failures": failures,
        "count": len(failures)
    }


@router.get("/history/{client_id}/run/{run_id}")
async def get_run_by_id(client_id: str, run_id: str) -> Dict:
    """
    Get a specific run by ID.

    Args:
        client_id: Client configuration ID
        run_id: Run identifier

    Returns:
        Run metrics if found
    """
    if client_id not in CLIENT_CONFIGS:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown client_id: {client_id}. Available: {list(CLIENT_CONFIGS.keys())}"
        )

    config = CLIENT_CONFIGS[client_id]
    run = _history_manager.get_run_by_id(config.client_name, run_id)

    if not run:
        raise HTTPException(
            status_code=404,
            detail=f"Run not found: {run_id}"
        )

    return {
        "client_id": client_id,
        "client_name": config.client_name,
        "run": run
    }
