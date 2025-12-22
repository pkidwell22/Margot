# Ticket 08: Observability & Logging

## Summary

Implement structured logging with consistent format, timing metrics, and run history tracking for debugging and monitoring.

## Problem

Current logging is ad-hoc:
- Inconsistent format makes parsing difficult
- No timing information for performance analysis
- No persistent run history for debugging
- Silent failures hard to diagnose

## Solution

Implement:
1. **Structured logging** — Consistent format with context, timing, and severity
2. **Run history** — Persist metadata about each run for debugging
3. **Failure alerts** — Send notification email when audits fail
4. **Performance metrics** — Track duration of each stage

## Implementation

### New File: `app/services/scout_logging.py`

```python
"""
Scout Logging & Observability — Structured logging and metrics.

Provides consistent logging format, timing tracking, and run history.
"""

import json
import logging
import time
from contextlib import contextmanager
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
from functools import wraps

logger = logging.getLogger("scout")


@dataclass
class StageMetrics:
    """Metrics for a single workflow stage."""
    stage: str
    started_at: str
    completed_at: Optional[str] = None
    duration_seconds: float = 0.0
    success: bool = False
    error: Optional[str] = None
    items_processed: int = 0
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RunMetrics:
    """Complete metrics for a workflow run."""
    run_id: str
    client_name: str
    started_at: str
    completed_at: Optional[str] = None
    total_duration_seconds: float = 0.0
    success: bool = False
    error: Optional[str] = None
    stages: List[StageMetrics] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization."""
        return {
            **asdict(self),
            "stages": [asdict(s) for s in self.stages]
        }


class ScoutLogger:
    """
    Structured logger for Scout operations.
    
    Provides consistent formatting and context across all log messages.
    """
    
    def __init__(self, client_name: str, run_id: str):
        """
        Initialize logger with context.
        
        Args:
            client_name: Client being audited
            run_id: Unique run identifier
        """
        self.client_name = client_name
        self.run_id = run_id
        self.metrics = RunMetrics(
            run_id=run_id,
            client_name=client_name,
            started_at=datetime.now().isoformat()
        )
        self._current_stage: Optional[StageMetrics] = None
        self._stage_start_time: float = 0.0
    
    def _format_message(self, stage: str, message: str) -> str:
        """Format log message with consistent prefix."""
        return f"[Scout] [{self.client_name}] [{stage}] {message}"
    
    def info(self, stage: str, message: str, **kwargs) -> None:
        """Log info message with context."""
        logger.info(self._format_message(stage, message), extra=kwargs)
    
    def warning(self, stage: str, message: str, **kwargs) -> None:
        """Log warning message with context."""
        logger.warning(self._format_message(stage, message), extra=kwargs)
    
    def error(self, stage: str, message: str, **kwargs) -> None:
        """Log error message with context."""
        logger.error(self._format_message(stage, message), extra=kwargs)
    
    def debug(self, stage: str, message: str, **kwargs) -> None:
        """Log debug message with context."""
        logger.debug(self._format_message(stage, message), extra=kwargs)
    
    @contextmanager
    def stage(self, stage_name: str):
        """
        Context manager for tracking stage execution.
        
        Usage:
            with scout_logger.stage("PSI Analysis") as stage:
                # do work
                stage.items_processed = 10
        
        Args:
            stage_name: Name of the stage
        
        Yields:
            StageMetrics object for the stage
        """
        self._current_stage = StageMetrics(
            stage=stage_name,
            started_at=datetime.now().isoformat()
        )
        self._stage_start_time = time.time()
        
        self.info(stage_name, "Started")
        
        try:
            yield self._current_stage
            
            # Mark success
            self._current_stage.success = True
            self._current_stage.completed_at = datetime.now().isoformat()
            self._current_stage.duration_seconds = time.time() - self._stage_start_time
            
            self.info(
                stage_name,
                f"Completed in {self._current_stage.duration_seconds:.2f}s"
            )
            
        except Exception as e:
            # Mark failure
            self._current_stage.success = False
            self._current_stage.error = str(e)
            self._current_stage.completed_at = datetime.now().isoformat()
            self._current_stage.duration_seconds = time.time() - self._stage_start_time
            
            self.error(stage_name, f"Failed: {e}")
            raise
            
        finally:
            self.metrics.stages.append(self._current_stage)
            self._current_stage = None
    
    def complete(self, success: bool, summary: Dict = None, error: str = None) -> RunMetrics:
        """
        Mark run as complete and return metrics.
        
        Args:
            success: Whether run succeeded
            summary: Summary statistics
            error: Error message if failed
        
        Returns:
            RunMetrics with complete data
        """
        self.metrics.completed_at = datetime.now().isoformat()
        self.metrics.success = success
        self.metrics.error = error
        self.metrics.summary = summary or {}
        
        # Calculate total duration
        start = datetime.fromisoformat(self.metrics.started_at)
        end = datetime.fromisoformat(self.metrics.completed_at)
        self.metrics.total_duration_seconds = (end - start).total_seconds()
        
        status = "SUCCESS" if success else "FAILED"
        self.info(
            "Complete",
            f"Run {status} in {self.metrics.total_duration_seconds:.1f}s"
        )
        
        return self.metrics


class RunHistoryManager:
    """
    Manages persistent run history for debugging.
    
    Stores run metrics to JSON files for later analysis.
    """
    
    def __init__(self, history_dir: str = "data/scout/runs"):
        """
        Initialize history manager.
        
        Args:
            history_dir: Directory for run history files
        """
        self.history_dir = Path(history_dir)
        self.history_dir.mkdir(parents=True, exist_ok=True)
    
    def _get_client_path(self, client_name: str) -> Path:
        """Get path to client's run history file."""
        safe_name = client_name.lower().replace(" ", "-")
        return self.history_dir / f"{safe_name}-runs.json"
    
    def save_run(self, metrics: RunMetrics) -> None:
        """
        Save run metrics to history.
        
        Args:
            metrics: Run metrics to save
        """
        path = self._get_client_path(metrics.client_name)
        
        # Load existing history
        history = []
        if path.exists():
            try:
                with open(path) as f:
                    history = json.load(f)
            except Exception:
                history = []
        
        # Append new run
        history.append(metrics.to_dict())
        
        # Keep last 100 runs
        history = history[-100:]
        
        # Save
        with open(path, "w") as f:
            json.dump(history, f, indent=2)
        
        logger.info(f"[Scout] Saved run history: {metrics.run_id}")
    
    def get_recent_runs(
        self,
        client_name: str,
        limit: int = 10
    ) -> List[Dict]:
        """
        Get recent run history for a client.
        
        Args:
            client_name: Client name
            limit: Maximum runs to return
        
        Returns:
            List of run metrics dictionaries
        """
        path = self._get_client_path(client_name)
        
        if not path.exists():
            return []
        
        with open(path) as f:
            history = json.load(f)
        
        return history[-limit:]
    
    def get_failed_runs(
        self,
        client_name: str,
        limit: int = 10
    ) -> List[Dict]:
        """
        Get recent failed runs for debugging.
        
        Args:
            client_name: Client name
            limit: Maximum runs to return
        
        Returns:
            List of failed run metrics
        """
        history = self.get_recent_runs(client_name, limit=100)
        failed = [r for r in history if not r.get("success")]
        return failed[-limit:]


async def send_failure_alert(
    mcp_client: Any,
    client_name: str,
    run_id: str,
    error: str,
    recipient: str
) -> None:
    """
    Send email alert when audit fails.
    
    Args:
        mcp_client: MCP client for Gmail
        client_name: Client name
        run_id: Failed run ID
        error: Error message
        recipient: Alert recipient email
    """
    subject = f"⚠️ Scout Audit Failed: {client_name}"
    
    body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px;">
        <h2 style="color: #c5221f;">Scout Audit Failed</h2>
        
        <table style="border-collapse: collapse; width: 100%;">
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #ddd;"><strong>Client:</strong></td>
                <td style="padding: 8px; border-bottom: 1px solid #ddd;">{client_name}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #ddd;"><strong>Run ID:</strong></td>
                <td style="padding: 8px; border-bottom: 1px solid #ddd;">{run_id}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #ddd;"><strong>Time:</strong></td>
                <td style="padding: 8px; border-bottom: 1px solid #ddd;">{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</td>
            </tr>
        </table>
        
        <h3>Error Details</h3>
        <pre style="background: #f8f9fa; padding: 15px; border-radius: 4px; overflow-x: auto;">{error}</pre>
        
        <p style="color: #666; font-size: 12px; margin-top: 20px;">
            Check the run history for more details. The audit can be retried with resume=True.
        </p>
    </div>
    """
    
    try:
        await mcp_client.call_tool(
            "gmail_send",
            to=recipient,
            subject=subject,
            body=body,
            content_type="html"
        )
        logger.info(f"[Scout] Sent failure alert to {recipient}")
    except Exception as e:
        logger.error(f"[Scout] Failed to send alert: {e}")


def log_timing(stage: str):
    """
    Decorator to log function timing.
    
    Args:
        stage: Stage name for logging
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start = time.time()
            logger.info(f"[Scout] [{stage}] Started")
            
            try:
                result = await func(*args, **kwargs)
                duration = time.time() - start
                logger.info(f"[Scout] [{stage}] Completed in {duration:.2f}s")
                return result
            except Exception as e:
                duration = time.time() - start
                logger.error(f"[Scout] [{stage}] Failed after {duration:.2f}s: {e}")
                raise
        
        return wrapper
    return decorator
```

### Update: `app/services/scout_service.py`

```python
from app.services.scout_logging import (
    ScoutLogger, RunHistoryManager, send_failure_alert, log_timing
)


class ScoutService:
    """PageSpeed Insights audit service with observability."""
    
    def __init__(self, config: ScoutConfig, mcp_client: Any):
        self.config = config
        self.mcp_client = mcp_client
        
        # Initialize logging
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.logger = ScoutLogger(config.client_name, run_id)
        self.history_manager = RunHistoryManager()
    
    async def run_monthly_audit(self, resume: bool = True) -> Dict:
        """Run complete monthly audit workflow with observability."""
        try:
            # Pre-flight
            with self.logger.stage("Pre-flight") as stage:
                report = await self._run_preflight()
                if not report.passed:
                    raise ValueError(f"Pre-flight failed:\n{report.summary()}")
                stage.details["checks_passed"] = len(report.results)
            
            # GA4 Discovery
            with self.logger.stage("GA4 Discovery") as stage:
                pages = await self.discover_top_pages()
                stage.items_processed = len(pages)
                stage.details["pages"] = pages
            
            # PSI Analysis
            with self.logger.stage("PSI Analysis") as stage:
                result = await self.analyze_pages(pages)
                stage.items_processed = len(result.successful)
                stage.details["success_rate"] = result.success_rate
                if result.failed:
                    stage.details["failed"] = [f["item"] for f in result.failed]
            
            # Task Generation
            with self.logger.stage("Task Generation") as stage:
                tasks = self.generate_tasks()
                stage.items_processed = len(tasks)
                stage.details["by_priority"] = {
                    "high": len([t for t in tasks if t.priority.value == "High"]),
                    "medium": len([t for t in tasks if t.priority.value == "Medium"]),
                    "low": len([t for t in tasks if t.priority.value == "Low"])
                }
            
            # Sheets Update
            with self.logger.stage("Sheets Update") as stage:
                sheet_url = await self.update_spreadsheet()
                stage.details["sheet_url"] = sheet_url
            
            # Doc Creation
            with self.logger.stage("Doc Creation") as stage:
                doc_id, doc_url = await self.create_report_doc()
                stage.details["doc_url"] = doc_url
            
            # Email
            with self.logger.stage("Email") as stage:
                message_id = await self.send_summary_email(doc_id, sheet_url)
                stage.details["message_id"] = message_id
            
            # Complete successfully
            metrics = self.logger.complete(
                success=True,
                summary=self.get_summary_stats()
            )
            self.history_manager.save_run(metrics)
            
            return {
                "success": True,
                "run_id": self.logger.run_id,
                "duration_seconds": metrics.total_duration_seconds,
                **metrics.summary
            }
            
        except Exception as e:
            # Log failure
            metrics = self.logger.complete(success=False, error=str(e))
            self.history_manager.save_run(metrics)
            
            # Send alert
            await send_failure_alert(
                self.mcp_client,
                self.config.client_name,
                self.logger.run_id,
                str(e),
                self.config.email_recipient
            )
            
            raise
```

### API Endpoint for Run History

```python
# In app/routers/scout.py

@router.get("/history/{client_name}")
async def get_run_history(
    client_name: str,
    limit: int = Query(10, ge=1, le=100),
    failed_only: bool = Query(False)
):
    """
    Get run history for a client.
    
    Args:
        client_name: Client name
        limit: Maximum runs to return
        failed_only: Only return failed runs
    """
    history_manager = RunHistoryManager()
    
    if failed_only:
        runs = history_manager.get_failed_runs(client_name, limit)
    else:
        runs = history_manager.get_recent_runs(client_name, limit)
    
    return {
        "client_name": client_name,
        "total_runs": len(runs),
        "runs": runs
    }
```

## Example Log Output

```
2025-12-18 10:30:00 INFO [Scout] [Gate Depot] [Pre-flight] Started
2025-12-18 10:30:02 INFO [Scout] [Gate Depot] [Pre-flight] Completed in 2.15s
2025-12-18 10:30:02 INFO [Scout] [Gate Depot] [GA4 Discovery] Started
2025-12-18 10:30:04 INFO [Scout] [Gate Depot] [GA4 Discovery] Completed in 1.87s
2025-12-18 10:30:04 INFO [Scout] [Gate Depot] [PSI Analysis] Started
2025-12-18 10:30:45 INFO [Scout] [Gate Depot] [PSI Analysis] Completed in 41.23s
2025-12-18 10:30:45 INFO [Scout] [Gate Depot] [Task Generation] Started
2025-12-18 10:30:45 INFO [Scout] [Gate Depot] [Task Generation] Completed in 0.12s
2025-12-18 10:30:45 INFO [Scout] [Gate Depot] [Sheets Update] Started
2025-12-18 10:30:48 INFO [Scout] [Gate Depot] [Sheets Update] Completed in 2.89s
2025-12-18 10:30:48 INFO [Scout] [Gate Depot] [Doc Creation] Started
2025-12-18 10:30:52 INFO [Scout] [Gate Depot] [Doc Creation] Completed in 3.76s
2025-12-18 10:30:52 INFO [Scout] [Gate Depot] [Email] Started
2025-12-18 10:30:54 INFO [Scout] [Gate Depot] [Email] Completed in 1.95s
2025-12-18 10:30:54 INFO [Scout] [Gate Depot] [Complete] Run SUCCESS in 53.97s
```

## Testing

```python
# tests/test_scout_logging.py

import pytest
from app.services.scout_logging import (
    ScoutLogger, RunHistoryManager, StageMetrics
)


class TestScoutLogger:
    
    def test_stage_context_manager_tracks_timing(self):
        logger = ScoutLogger("Test Client", "test_run_001")
        
        with logger.stage("Test Stage") as stage:
            import time
            time.sleep(0.1)
            stage.items_processed = 5
        
        assert len(logger.metrics.stages) == 1
        assert logger.metrics.stages[0].success == True
        assert logger.metrics.stages[0].duration_seconds >= 0.1
        assert logger.metrics.stages[0].items_processed == 5
    
    def test_stage_captures_errors(self):
        logger = ScoutLogger("Test Client", "test_run_001")
        
        with pytest.raises(ValueError):
            with logger.stage("Failing Stage") as stage:
                raise ValueError("Test error")
        
        assert logger.metrics.stages[0].success == False
        assert "Test error" in logger.metrics.stages[0].error
    
    def test_complete_calculates_duration(self):
        logger = ScoutLogger("Test Client", "test_run_001")
        
        import time
        time.sleep(0.1)
        
        metrics = logger.complete(success=True, summary={"tasks": 10})
        
        assert metrics.success == True
        assert metrics.total_duration_seconds >= 0.1
        assert metrics.summary["tasks"] == 10


class TestRunHistoryManager:
    
    @pytest.fixture
    def manager(self, tmp_path):
        return RunHistoryManager(history_dir=str(tmp_path))
    
    def test_saves_and_retrieves_run(self, manager):
        from app.services.scout_logging import RunMetrics
        
        metrics = RunMetrics(
            run_id="test_001",
            client_name="Test Client",
            started_at="2025-12-18T10:00:00",
            completed_at="2025-12-18T10:01:00",
            success=True
        )
        
        manager.save_run(metrics)
        runs = manager.get_recent_runs("Test Client")
        
        assert len(runs) == 1
        assert runs[0]["run_id"] == "test_001"
    
    def test_filters_failed_runs(self, manager):
        from app.services.scout_logging import RunMetrics
        
        # Save one success, one failure
        manager.save_run(RunMetrics(
            run_id="success_001",
            client_name="Test",
            started_at="2025-12-18T10:00:00",
            success=True
        ))
        manager.save_run(RunMetrics(
            run_id="fail_001",
            client_name="Test",
            started_at="2025-12-18T11:00:00",
            success=False,
            error="Test error"
        ))
        
        failed = manager.get_failed_runs("Test")
        
        assert len(failed) == 1
        assert failed[0]["run_id"] == "fail_001"
```

## Acceptance Criteria

- [ ] All stages logged with consistent `[Scout] [Client] [Stage]` format
- [ ] Stage timing tracked and logged
- [ ] Run metrics persisted to JSON after each run
- [ ] Failed runs trigger alert email
- [ ] `/api/scout/history/{client}` endpoint works
- [ ] Last 100 runs retained per client
- [ ] Errors include full context for debugging

## Dependencies

- Ticket 02: Checkpoint-Based Execution

## Estimated Effort

2 hours
