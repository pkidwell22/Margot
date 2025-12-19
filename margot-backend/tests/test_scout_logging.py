"""
Tests for Scout Logging & Observability module.
"""

import json
import pytest
import tempfile
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.scout_logging import (
    StageMetrics,
    RunMetrics,
    ScoutLogger,
    RunHistoryManager,
    send_failure_alert,
    log_timing,
    format_duration
)


# ========================================
# StageMetrics Tests
# ========================================

class TestStageMetrics:
    """Tests for StageMetrics dataclass."""

    def test_stage_metrics_creation(self):
        """Test creating a StageMetrics instance."""
        metrics = StageMetrics(
            stage="Test Stage",
            started_at="2024-01-15T10:00:00"
        )

        assert metrics.stage == "Test Stage"
        assert metrics.started_at == "2024-01-15T10:00:00"
        assert metrics.completed_at is None
        assert metrics.duration_seconds == 0.0
        assert metrics.success is False
        assert metrics.error is None
        assert metrics.items_processed == 0
        assert metrics.details == {}

    def test_stage_metrics_to_dict(self):
        """Test converting StageMetrics to dictionary."""
        metrics = StageMetrics(
            stage="Test Stage",
            started_at="2024-01-15T10:00:00",
            completed_at="2024-01-15T10:01:00",
            duration_seconds=60.0,
            success=True,
            items_processed=10,
            details={"key": "value"}
        )

        result = metrics.to_dict()

        assert result["stage"] == "Test Stage"
        assert result["started_at"] == "2024-01-15T10:00:00"
        assert result["completed_at"] == "2024-01-15T10:01:00"
        assert result["duration_seconds"] == 60.0
        assert result["success"] is True
        assert result["items_processed"] == 10
        assert result["details"]["key"] == "value"


# ========================================
# RunMetrics Tests
# ========================================

class TestRunMetrics:
    """Tests for RunMetrics dataclass."""

    def test_run_metrics_creation(self):
        """Test creating a RunMetrics instance."""
        metrics = RunMetrics(
            run_id="abc123",
            client_name="Test Client",
            started_at="2024-01-15T10:00:00"
        )

        assert metrics.run_id == "abc123"
        assert metrics.client_name == "Test Client"
        assert metrics.started_at == "2024-01-15T10:00:00"
        assert metrics.completed_at is None
        assert metrics.total_duration_seconds == 0.0
        assert metrics.success is False
        assert metrics.error is None
        assert metrics.stages == []
        assert metrics.summary == {}

    def test_run_metrics_to_dict(self):
        """Test converting RunMetrics to dictionary."""
        stage = StageMetrics(
            stage="Stage 1",
            started_at="2024-01-15T10:00:00",
            completed_at="2024-01-15T10:00:30",
            duration_seconds=30.0,
            success=True,
            items_processed=5
        )

        metrics = RunMetrics(
            run_id="abc123",
            client_name="Test Client",
            started_at="2024-01-15T10:00:00",
            completed_at="2024-01-15T10:05:00",
            total_duration_seconds=300.0,
            success=True,
            stages=[stage],
            summary={"total": 5}
        )

        result = metrics.to_dict()

        assert result["run_id"] == "abc123"
        assert result["client_name"] == "Test Client"
        assert result["total_duration_seconds"] == 300.0
        assert result["success"] is True
        assert len(result["stages"]) == 1
        assert result["stages"][0]["stage"] == "Stage 1"
        assert result["summary"]["total"] == 5

    def test_run_metrics_get_stage_summary(self):
        """Test getting stage summary from RunMetrics."""
        stages = [
            StageMetrics(
                stage="GA4 Discovery",
                started_at="2024-01-15T10:00:00",
                duration_seconds=5.0,
                success=True,
                items_processed=10
            ),
            StageMetrics(
                stage="PSI Analysis",
                started_at="2024-01-15T10:00:05",
                duration_seconds=60.0,
                success=True,
                items_processed=20
            )
        ]

        metrics = RunMetrics(
            run_id="abc123",
            client_name="Test Client",
            started_at="2024-01-15T10:00:00",
            stages=stages
        )

        summary = metrics.get_stage_summary()

        assert "GA4 Discovery" in summary
        assert summary["GA4 Discovery"]["duration_seconds"] == 5.0
        assert summary["GA4 Discovery"]["success"] is True
        assert summary["GA4 Discovery"]["items_processed"] == 10

        assert "PSI Analysis" in summary
        assert summary["PSI Analysis"]["duration_seconds"] == 60.0
        assert summary["PSI Analysis"]["items_processed"] == 20


# ========================================
# ScoutLogger Tests
# ========================================

class TestScoutLogger:
    """Tests for ScoutLogger class."""

    def test_logger_initialization(self):
        """Test ScoutLogger initialization."""
        logger = ScoutLogger(client_name="Test Client", run_id="abc123")

        assert logger.client_name == "Test Client"
        assert logger.run_id == "abc123"
        assert logger.metrics.run_id == "abc123"
        assert logger.metrics.client_name == "Test Client"
        assert logger.metrics.started_at is not None

    def test_format_message(self):
        """Test message formatting."""
        logger = ScoutLogger(client_name="Test Client", run_id="abc123")

        msg = logger._format_message("Test Stage", "Test message")

        assert "[Scout]" in msg
        assert "[Test Client]" in msg
        assert "[Test Stage]" in msg
        assert "Test message" in msg

    def test_stage_context_manager_success(self):
        """Test stage context manager on successful execution."""
        logger = ScoutLogger(client_name="Test Client", run_id="abc123")

        with logger.stage("Test Stage") as stage:
            stage.items_processed = 5

        assert len(logger.metrics.stages) == 1
        stage_metrics = logger.metrics.stages[0]
        assert stage_metrics.stage == "Test Stage"
        assert stage_metrics.success is True
        assert stage_metrics.items_processed == 5
        assert stage_metrics.duration_seconds >= 0

    def test_stage_context_manager_failure(self):
        """Test stage context manager on failure."""
        logger = ScoutLogger(client_name="Test Client", run_id="abc123")

        with pytest.raises(ValueError, match="Test error"):
            with logger.stage("Test Stage"):
                raise ValueError("Test error")

        assert len(logger.metrics.stages) == 1
        stage_metrics = logger.metrics.stages[0]
        assert stage_metrics.stage == "Test Stage"
        assert stage_metrics.success is False
        assert stage_metrics.error == "Test error"

    def test_complete_success(self):
        """Test completing a run successfully."""
        logger = ScoutLogger(client_name="Test Client", run_id="abc123")

        with logger.stage("Stage 1") as stage:
            stage.items_processed = 10

        result = logger.complete(
            success=True,
            summary={"pages": 10, "tasks": 5}
        )

        assert result.success is True
        assert result.completed_at is not None
        assert result.total_duration_seconds >= 0
        assert result.summary["pages"] == 10
        assert result.error is None

    def test_complete_failure(self):
        """Test completing a run with failure."""
        logger = ScoutLogger(client_name="Test Client", run_id="abc123")

        result = logger.complete(
            success=False,
            error="Something went wrong"
        )

        assert result.success is False
        assert result.error == "Something went wrong"

    def test_get_current_stage(self):
        """Test getting current stage name."""
        logger = ScoutLogger(client_name="Test Client", run_id="abc123")

        assert logger.get_current_stage() is None

        with logger.stage("Active Stage"):
            assert logger.get_current_stage() == "Active Stage"

        assert logger.get_current_stage() is None


# ========================================
# RunHistoryManager Tests
# ========================================

class TestRunHistoryManager:
    """Tests for RunHistoryManager class."""

    @pytest.fixture
    def temp_history_dir(self):
        """Create a temporary directory for history files."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    def test_manager_initialization(self, temp_history_dir):
        """Test RunHistoryManager initialization."""
        manager = RunHistoryManager(history_dir=temp_history_dir)

        assert manager.history_dir == Path(temp_history_dir)
        assert manager.history_dir.exists()

    def test_get_client_path(self, temp_history_dir):
        """Test generating client-specific path."""
        manager = RunHistoryManager(history_dir=temp_history_dir)

        path = manager._get_client_path("Test Client")

        assert path.name == "test-client-runs.json"
        assert path.parent == Path(temp_history_dir)

    def test_save_and_get_run(self, temp_history_dir):
        """Test saving and retrieving a run."""
        manager = RunHistoryManager(history_dir=temp_history_dir)

        metrics = RunMetrics(
            run_id="abc123",
            client_name="Test Client",
            started_at="2024-01-15T10:00:00",
            completed_at="2024-01-15T10:05:00",
            total_duration_seconds=300.0,
            success=True,
            summary={"pages": 10}
        )

        manager.save_run(metrics)

        runs = manager.get_recent_runs("Test Client")
        assert len(runs) == 1
        assert runs[0]["run_id"] == "abc123"
        assert runs[0]["success"] is True

    def test_get_run_by_id(self, temp_history_dir):
        """Test retrieving a specific run by ID."""
        manager = RunHistoryManager(history_dir=temp_history_dir)

        metrics1 = RunMetrics(
            run_id="abc123",
            client_name="Test Client",
            started_at="2024-01-15T10:00:00",
            success=True
        )
        metrics2 = RunMetrics(
            run_id="def456",
            client_name="Test Client",
            started_at="2024-01-15T11:00:00",
            success=True
        )

        manager.save_run(metrics1)
        manager.save_run(metrics2)

        run = manager.get_run_by_id("Test Client", "abc123")
        assert run is not None
        assert run["run_id"] == "abc123"

        run = manager.get_run_by_id("Test Client", "nonexistent")
        assert run is None

    def test_get_failed_runs(self, temp_history_dir):
        """Test retrieving failed runs."""
        manager = RunHistoryManager(history_dir=temp_history_dir)

        # Save some runs
        for i, success in enumerate([True, False, True, False, False]):
            metrics = RunMetrics(
                run_id=f"run{i}",
                client_name="Test Client",
                started_at=f"2024-01-15T{10+i}:00:00",
                success=success,
                error=None if success else f"Error {i}"
            )
            manager.save_run(metrics)

        failures = manager.get_failed_runs("Test Client")

        assert len(failures) == 3
        for run in failures:
            assert run["success"] is False

    def test_get_stats(self, temp_history_dir):
        """Test getting aggregate statistics."""
        manager = RunHistoryManager(history_dir=temp_history_dir)

        # Save some runs
        for i in range(5):
            metrics = RunMetrics(
                run_id=f"run{i}",
                client_name="Test Client",
                started_at=f"2024-01-15T{10+i}:00:00",
                completed_at=f"2024-01-15T{10+i}:05:00",
                total_duration_seconds=300.0,
                success=i < 4  # 4 success, 1 failure
            )
            manager.save_run(metrics)

        stats = manager.get_stats("Test Client")

        assert stats["total_runs"] == 5
        assert stats["success_rate"] == 80.0
        assert stats["avg_duration_seconds"] == 300.0
        assert stats["failed_runs"] == 1
        assert stats["last_run"] is not None

    def test_get_stats_empty(self, temp_history_dir):
        """Test getting stats for non-existent client."""
        manager = RunHistoryManager(history_dir=temp_history_dir)

        stats = manager.get_stats("Nonexistent Client")

        assert stats["total_runs"] == 0
        assert stats["success_rate"] == 0.0
        assert stats["avg_duration_seconds"] == 0.0
        assert stats["last_run"] is None

    def test_max_runs_limit(self, temp_history_dir):
        """Test that history is trimmed to MAX_RUNS_PER_CLIENT."""
        manager = RunHistoryManager(history_dir=temp_history_dir)
        manager.MAX_RUNS_PER_CLIENT = 5  # Lower limit for testing

        # Save more runs than the limit
        for i in range(10):
            metrics = RunMetrics(
                run_id=f"run{i}",
                client_name="Test Client",
                started_at=f"2024-01-15T{10+i}:00:00",
                success=True
            )
            manager.save_run(metrics)

        runs = manager.get_recent_runs("Test Client", limit=100)

        assert len(runs) == 5
        # Should keep the most recent runs
        assert runs[-1]["run_id"] == "run9"

    def test_has_history(self, temp_history_dir):
        """Test checking if client has history."""
        manager = RunHistoryManager(history_dir=temp_history_dir)

        assert manager.has_history("Test Client") is False

        metrics = RunMetrics(
            run_id="abc123",
            client_name="Test Client",
            started_at="2024-01-15T10:00:00",
            success=True
        )
        manager.save_run(metrics)

        assert manager.has_history("Test Client") is True


# ========================================
# Helper Function Tests
# ========================================

class TestFormatDuration:
    """Tests for format_duration helper."""

    def test_seconds_only(self):
        """Test formatting seconds."""
        assert format_duration(45.5) == "45.5s"
        assert format_duration(1.2) == "1.2s"

    def test_minutes_and_seconds(self):
        """Test formatting minutes and seconds."""
        assert format_duration(90) == "1m 30s"
        assert format_duration(125) == "2m 5s"

    def test_hours_and_minutes(self):
        """Test formatting hours and minutes."""
        assert format_duration(3600) == "1h 0m"
        assert format_duration(3900) == "1h 5m"
        assert format_duration(7320) == "2h 2m"


class TestLogTiming:
    """Tests for log_timing decorator."""

    @pytest.mark.asyncio
    async def test_async_function_timing(self):
        """Test timing decorator on async function."""
        @log_timing("Test Stage")
        async def async_func():
            return "result"

        result = await async_func()
        assert result == "result"

    @pytest.mark.asyncio
    async def test_async_function_timing_error(self):
        """Test timing decorator on async function that raises."""
        @log_timing("Test Stage")
        async def async_func_error():
            raise ValueError("Test error")

        with pytest.raises(ValueError, match="Test error"):
            await async_func_error()

    def test_sync_function_timing(self):
        """Test timing decorator on sync function."""
        @log_timing("Test Stage")
        def sync_func():
            return "result"

        result = sync_func()
        assert result == "result"

    def test_sync_function_timing_error(self):
        """Test timing decorator on sync function that raises."""
        @log_timing("Test Stage")
        def sync_func_error():
            raise ValueError("Test error")

        with pytest.raises(ValueError, match="Test error"):
            sync_func_error()


# ========================================
# Send Failure Alert Tests
# ========================================

class TestSendFailureAlert:
    """Tests for send_failure_alert function."""

    @pytest.mark.asyncio
    async def test_send_failure_alert_success(self):
        """Test sending failure alert successfully."""
        mock_client = AsyncMock()
        mock_client.call_tool = AsyncMock(return_value={"id": "msg123"})

        await send_failure_alert(
            mcp_client=mock_client,
            client_name="Test Client",
            run_id="abc123",
            error="Something went wrong",
            recipient="test@example.com"
        )

        mock_client.call_tool.assert_called_once()
        call_args = mock_client.call_tool.call_args

        assert call_args[0][0] == "gmail_send_message"
        assert call_args[1]["to"] == ["test@example.com"]
        assert "Scout Audit Failed" in call_args[1]["subject"]
        assert call_args[1]["is_html"] is True

    @pytest.mark.asyncio
    async def test_send_failure_alert_error_handling(self):
        """Test that alert sending handles errors gracefully."""
        mock_client = AsyncMock()
        mock_client.call_tool = AsyncMock(side_effect=Exception("Email failed"))

        # Should not raise, just log the error
        await send_failure_alert(
            mcp_client=mock_client,
            client_name="Test Client",
            run_id="abc123",
            error="Something went wrong",
            recipient="test@example.com"
        )


# ========================================
# Integration Tests
# ========================================

class TestLoggingIntegration:
    """Integration tests for the logging system."""

    @pytest.fixture
    def temp_history_dir(self):
        """Create a temporary directory for history files."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    def test_full_workflow_logging(self, temp_history_dir):
        """Test complete workflow with logging."""
        # Create logger
        logger = ScoutLogger(client_name="Test Client", run_id="test123")

        # Simulate workflow stages
        with logger.stage("GA4 Discovery") as stage:
            stage.items_processed = 10

        with logger.stage("PSI Analysis") as stage:
            stage.items_processed = 20
            stage.details["failed_pages"] = 2

        with logger.stage("Task Generation") as stage:
            stage.items_processed = 15
            stage.details["recurring"] = 3

        # Complete run
        run_metrics = logger.complete(
            success=True,
            summary={
                "pages_analyzed": 10,
                "total_tasks": 15,
                "high_priority": 5
            }
        )

        # Save to history
        history_manager = RunHistoryManager(history_dir=temp_history_dir)
        history_manager.save_run(run_metrics)

        # Verify saved data
        runs = history_manager.get_recent_runs("Test Client")
        assert len(runs) == 1
        assert runs[0]["run_id"] == "test123"
        assert runs[0]["success"] is True
        assert len(runs[0]["stages"]) == 3

        # Check stage details
        stage_summary = run_metrics.get_stage_summary()
        assert stage_summary["GA4 Discovery"]["items_processed"] == 10
        assert stage_summary["PSI Analysis"]["items_processed"] == 20
        assert stage_summary["Task Generation"]["items_processed"] == 15

    def test_workflow_with_failure(self, temp_history_dir):
        """Test workflow that fails mid-execution."""
        logger = ScoutLogger(client_name="Test Client", run_id="fail123")

        with logger.stage("GA4 Discovery") as stage:
            stage.items_processed = 10

        # Simulate failure in PSI Analysis
        try:
            with logger.stage("PSI Analysis"):
                raise RuntimeError("PSI API timeout")
        except RuntimeError:
            pass

        # Complete with failure
        run_metrics = logger.complete(
            success=False,
            error="PSI API timeout"
        )

        # Save to history
        history_manager = RunHistoryManager(history_dir=temp_history_dir)
        history_manager.save_run(run_metrics)

        # Verify failure was recorded
        failures = history_manager.get_failed_runs("Test Client")
        assert len(failures) == 1
        assert failures[0]["run_id"] == "fail123"
        assert failures[0]["error"] == "PSI API timeout"

        # Check that failed stage was recorded
        assert len(failures[0]["stages"]) == 2
        psi_stage = failures[0]["stages"][1]
        assert psi_stage["stage"] == "PSI Analysis"
        assert psi_stage["success"] is False
        assert psi_stage["error"] == "PSI API timeout"
