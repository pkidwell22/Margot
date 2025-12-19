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

    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)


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
            "run_id": self.run_id,
            "client_name": self.client_name,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "total_duration_seconds": self.total_duration_seconds,
            "success": self.success,
            "error": self.error,
            "stages": [s.to_dict() for s in self.stages],
            "summary": self.summary
        }

    def get_stage_summary(self) -> Dict[str, Dict]:
        """Get summary of all stages with timing."""
        return {
            s.stage: {
                "duration_seconds": s.duration_seconds,
                "success": s.success,
                "items_processed": s.items_processed
            }
            for s in self.stages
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

    def get_current_stage(self) -> Optional[str]:
        """Get the name of the current stage, if any."""
        return self._current_stage.stage if self._current_stage else None


class RunHistoryManager:
    """
    Manages persistent run history for debugging.

    Stores run metrics to JSON files for later analysis.
    """

    MAX_RUNS_PER_CLIENT = 100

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

        # Keep last N runs
        history = history[-self.MAX_RUNS_PER_CLIENT:]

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
        history = self.get_recent_runs(client_name, limit=self.MAX_RUNS_PER_CLIENT)
        failed = [r for r in history if not r.get("success")]
        return failed[-limit:]

    def get_run_by_id(self, client_name: str, run_id: str) -> Optional[Dict]:
        """
        Get a specific run by ID.

        Args:
            client_name: Client name
            run_id: Run identifier

        Returns:
            Run metrics dict if found, None otherwise
        """
        history = self.get_recent_runs(client_name, limit=self.MAX_RUNS_PER_CLIENT)
        for run in history:
            if run.get("run_id") == run_id:
                return run
        return None

    def get_stats(self, client_name: str) -> Dict[str, Any]:
        """
        Get aggregate statistics for a client's runs.

        Args:
            client_name: Client name

        Returns:
            Dict with statistics
        """
        history = self.get_recent_runs(client_name, limit=self.MAX_RUNS_PER_CLIENT)

        if not history:
            return {
                "total_runs": 0,
                "success_rate": 0.0,
                "avg_duration_seconds": 0.0,
                "failed_runs": 0,
                "last_run": None
            }

        successful = [r for r in history if r.get("success")]
        durations = [r.get("total_duration_seconds", 0) for r in history if r.get("total_duration_seconds")]

        return {
            "total_runs": len(history),
            "success_rate": len(successful) / len(history) * 100 if history else 0,
            "avg_duration_seconds": sum(durations) / len(durations) if durations else 0,
            "failed_runs": len(history) - len(successful),
            "last_run": history[-1] if history else None
        }

    def has_history(self, client_name: str) -> bool:
        """Check if client has any run history."""
        path = self._get_client_path(client_name)
        return path.exists()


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
    subject = f"Scout Audit Failed: {client_name}"

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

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
                <td style="padding: 8px; border-bottom: 1px solid #ddd;">{timestamp}</td>
            </tr>
        </table>

        <h3>Error Details</h3>
        <pre style="background: #f8f9fa; padding: 15px; border-radius: 4px; overflow-x: auto; white-space: pre-wrap;">{error}</pre>

        <p style="color: #666; font-size: 12px; margin-top: 20px;">
            Check the run history for more details. The audit can be retried with resume=True.
        </p>
    </div>
    """

    try:
        await mcp_client.call_tool(
            "gmail_send_message",
            to=[recipient],
            subject=subject,
            body=body,
            is_html=True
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
        async def async_wrapper(*args, **kwargs):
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

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            start = time.time()
            logger.info(f"[Scout] [{stage}] Started")

            try:
                result = func(*args, **kwargs)
                duration = time.time() - start
                logger.info(f"[Scout] [{stage}] Completed in {duration:.2f}s")
                return result
            except Exception as e:
                duration = time.time() - start
                logger.error(f"[Scout] [{stage}] Failed after {duration:.2f}s: {e}")
                raise

        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def format_duration(seconds: float) -> str:
    """
    Format duration in human-readable format.

    Args:
        seconds: Duration in seconds

    Returns:
        Formatted string (e.g., "1m 23s", "45s", "2h 15m")
    """
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes}m {secs}s"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        return f"{hours}h {minutes}m"
