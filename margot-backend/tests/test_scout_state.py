"""
Tests for Scout State Management (Ticket 02)

Tests the ScoutStateManager class for checkpoint-based workflow execution.
"""

import pytest
import tempfile
import shutil
import json
from pathlib import Path
from datetime import datetime, timedelta
from app.services.scout_state import (
    ScoutStateManager, WorkflowState, WorkflowStage, CheckpointData, STAGE_ORDER
)


class TestWorkflowStage:
    """Tests for WorkflowStage enum."""

    def test_all_stages_defined(self):
        """Verify all expected stages are defined."""
        expected = [
            "initialized", "ga4_complete", "psi_complete", "tasks_complete",
            "sheets_complete", "doc_complete", "email_complete", "finished", "failed"
        ]
        actual = [s.value for s in WorkflowStage]
        for stage in expected:
            assert stage in actual

    def test_stage_order_excludes_failed(self):
        """FAILED should not be in STAGE_ORDER (it's a terminal state)."""
        assert WorkflowStage.FAILED not in STAGE_ORDER

    def test_stage_order_has_correct_sequence(self):
        """Verify stages are in correct execution order."""
        assert STAGE_ORDER[0] == WorkflowStage.INITIALIZED
        assert STAGE_ORDER[-1] == WorkflowStage.FINISHED

        # Verify GA4 comes before PSI
        ga4_idx = STAGE_ORDER.index(WorkflowStage.GA4_COMPLETE)
        psi_idx = STAGE_ORDER.index(WorkflowStage.PSI_COMPLETE)
        assert ga4_idx < psi_idx

        # Verify PSI comes before TASKS
        tasks_idx = STAGE_ORDER.index(WorkflowStage.TASKS_COMPLETE)
        assert psi_idx < tasks_idx


class TestCheckpointData:
    """Tests for CheckpointData dataclass."""

    def test_default_values(self):
        """Test default values for CheckpointData."""
        checkpoint = CheckpointData(timestamp="2025-01-01T00:00:00")
        assert checkpoint.data == {}
        assert checkpoint.error is None

    def test_with_data(self):
        """Test CheckpointData with data."""
        checkpoint = CheckpointData(
            timestamp="2025-01-01T00:00:00",
            data={"pages": ["/", "/products"]},
            error=None
        )
        assert checkpoint.data["pages"] == ["/", "/products"]


class TestWorkflowState:
    """Tests for WorkflowState dataclass."""

    def test_to_dict(self):
        """Test serialization to dict."""
        state = WorkflowState(
            run_id="20250101_120000",
            client_name="Test Client",
            started_at="2025-01-01T12:00:00",
            current_stage=WorkflowStage.GA4_COMPLETE,
            checkpoints={
                "ga4_complete": CheckpointData(
                    timestamp="2025-01-01T12:01:00",
                    data={"pages": ["/test"]}
                )
            }
        )

        d = state.to_dict()

        assert d["run_id"] == "20250101_120000"
        assert d["client_name"] == "Test Client"
        assert d["current_stage"] == "ga4_complete"
        assert "ga4_complete" in d["checkpoints"]

    def test_from_dict(self):
        """Test deserialization from dict."""
        data = {
            "run_id": "20250101_120000",
            "client_name": "Test Client",
            "started_at": "2025-01-01T12:00:00",
            "current_stage": "psi_complete",
            "checkpoints": {
                "ga4_complete": {
                    "timestamp": "2025-01-01T12:01:00",
                    "data": {"pages": ["/test"]},
                    "error": None
                }
            },
            "error_message": None,
            "completed_at": None
        }

        state = WorkflowState.from_dict(data)

        assert state.run_id == "20250101_120000"
        assert state.current_stage == WorkflowStage.PSI_COMPLETE
        assert "ga4_complete" in state.checkpoints

    def test_round_trip(self):
        """Test serialization round-trip."""
        original = WorkflowState(
            run_id="test123",
            client_name="Client",
            started_at="2025-01-01T00:00:00",
            current_stage=WorkflowStage.TASKS_COMPLETE,
            checkpoints={
                "ga4_complete": CheckpointData(
                    timestamp="2025-01-01T00:01:00",
                    data={"pages": ["/", "/about"]}
                ),
                "psi_complete": CheckpointData(
                    timestamp="2025-01-01T00:02:00",
                    data={"scores": {"mobile": 85}}
                )
            }
        )

        restored = WorkflowState.from_dict(original.to_dict())

        assert restored.run_id == original.run_id
        assert restored.current_stage == original.current_stage
        assert len(restored.checkpoints) == len(original.checkpoints)


class TestScoutStateManager:
    """Tests for ScoutStateManager class."""

    @pytest.fixture
    def state_manager(self):
        """Create state manager with temp directory."""
        temp_dir = tempfile.mkdtemp()
        manager = ScoutStateManager(state_dir=temp_dir)
        yield manager
        shutil.rmtree(temp_dir)

    def test_init_creates_directory(self):
        """Test that init creates the state directory."""
        temp_dir = tempfile.mkdtemp()
        shutil.rmtree(temp_dir)  # Remove so we can test creation

        manager = ScoutStateManager(state_dir=temp_dir)

        assert Path(temp_dir).exists()
        shutil.rmtree(temp_dir)

    def test_start_new_run(self, state_manager):
        """Test starting a new workflow run."""
        state = state_manager.start_new_run("Test Client")

        assert state.client_name == "Test Client"
        assert state.current_stage == WorkflowStage.INITIALIZED
        assert state.run_id is not None
        assert state.started_at is not None

    def test_start_new_run_creates_state_file(self, state_manager):
        """Test that starting a run creates a state file."""
        state_manager.start_new_run("Test Client")

        state_path = state_manager._get_state_path("Test Client")
        assert state_path.exists()

    def test_checkpoint_saves_data(self, state_manager):
        """Test that checkpoints save data correctly."""
        state_manager.start_new_run("Test Client")

        state_manager.checkpoint(
            WorkflowStage.GA4_COMPLETE,
            {"pages": ["/", "/products"]}
        )

        data = state_manager.get_checkpoint_data(WorkflowStage.GA4_COMPLETE)
        assert data["pages"] == ["/", "/products"]

    def test_checkpoint_updates_stage(self, state_manager):
        """Test that checkpoints update current stage."""
        state_manager.start_new_run("Test Client")
        assert state_manager.current_state.current_stage == WorkflowStage.INITIALIZED

        state_manager.checkpoint(WorkflowStage.GA4_COMPLETE, {})
        assert state_manager.current_state.current_stage == WorkflowStage.GA4_COMPLETE

        state_manager.checkpoint(WorkflowStage.PSI_COMPLETE, {})
        assert state_manager.current_state.current_stage == WorkflowStage.PSI_COMPLETE

    def test_checkpoint_persists_to_disk(self, state_manager):
        """Test that checkpoints persist to disk."""
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(
            WorkflowStage.GA4_COMPLETE,
            {"pages": ["/test"]}
        )

        # Read file directly
        state_path = state_manager._get_state_path("Test Client")
        with open(state_path) as f:
            data = json.load(f)

        assert data["current_stage"] == "ga4_complete"
        assert "ga4_complete" in data["checkpoints"]

    def test_should_skip_completed_stages(self, state_manager):
        """Test that completed stages are skipped."""
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.GA4_COMPLETE, {})
        state_manager.checkpoint(WorkflowStage.PSI_COMPLETE, {})

        # GA4 and PSI should be skipped
        assert state_manager.should_skip_stage(WorkflowStage.GA4_COMPLETE) == True
        assert state_manager.should_skip_stage(WorkflowStage.PSI_COMPLETE) == True

        # Tasks should not be skipped
        assert state_manager.should_skip_stage(WorkflowStage.TASKS_COMPLETE) == False

    def test_should_skip_stage_on_fresh_run(self, state_manager):
        """Test that no stages are skipped on fresh run."""
        state_manager.start_new_run("Test Client")

        assert state_manager.should_skip_stage(WorkflowStage.GA4_COMPLETE) == False
        assert state_manager.should_skip_stage(WorkflowStage.PSI_COMPLETE) == False

    def test_load_state_persists(self, state_manager):
        """Test that state can be loaded after restart."""
        # Start and checkpoint
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(
            WorkflowStage.GA4_COMPLETE,
            {"pages": ["/test"]}
        )
        run_id = state_manager.current_state.run_id

        # Create new manager and load
        new_manager = ScoutStateManager(state_dir=str(state_manager.state_dir))
        loaded = new_manager.load_state("Test Client")

        assert loaded is not None
        assert loaded.run_id == run_id
        assert loaded.current_stage == WorkflowStage.GA4_COMPLETE

    def test_load_state_returns_none_for_missing(self, state_manager):
        """Test that load_state returns None for non-existent client."""
        result = state_manager.load_state("Nonexistent Client")
        assert result is None

    def test_can_resume_returns_true_for_partial(self, state_manager):
        """Test can_resume returns True for partial run."""
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.PSI_COMPLETE, {})

        # Create new manager to simulate restart
        new_manager = ScoutStateManager(state_dir=str(state_manager.state_dir))
        assert new_manager.can_resume("Test Client") == True

    def test_can_resume_returns_false_for_finished(self, state_manager):
        """Test can_resume returns False for finished run."""
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.EMAIL_COMPLETE, {})
        state_manager.mark_complete()

        # Create new manager to simulate restart
        new_manager = ScoutStateManager(state_dir=str(state_manager.state_dir))
        assert new_manager.can_resume("Test Client") == False

    def test_can_resume_returns_false_for_old_state(self, state_manager):
        """Test can_resume returns False for state older than 24 hours."""
        state_manager.start_new_run("Test Client")

        # Manually set old timestamp
        old_time = (datetime.now() - timedelta(hours=25)).isoformat()
        state_manager.current_state.started_at = old_time
        state_manager._save_state()

        # Create new manager to simulate restart
        new_manager = ScoutStateManager(state_dir=str(state_manager.state_dir))
        assert new_manager.can_resume("Test Client") == False

    def test_mark_failed_sets_error(self, state_manager):
        """Test mark_failed sets error message and stage."""
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.PSI_COMPLETE, {})

        state_manager.mark_failed("OAuth token expired")

        assert state_manager.current_state.current_stage == WorkflowStage.FAILED
        assert "OAuth" in state_manager.current_state.error_message

    def test_mark_failed_persists(self, state_manager):
        """Test mark_failed persists to disk."""
        state_manager.start_new_run("Test Client")
        state_manager.mark_failed("Test error")

        # Load fresh
        new_manager = ScoutStateManager(state_dir=str(state_manager.state_dir))
        loaded = new_manager.load_state("Test Client")

        assert loaded.current_stage == WorkflowStage.FAILED
        assert "Test error" in loaded.error_message

    def test_mark_complete_archives_run(self, state_manager):
        """Test mark_complete archives run and clears current state."""
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.EMAIL_COMPLETE, {})
        state_manager.mark_complete()

        # Current state should be cleared
        state_path = state_manager._get_state_path("Test Client")
        assert not state_path.exists()

        # History should have the run
        history_path = state_manager._get_history_path("Test Client")
        assert history_path.exists()

    def test_history_limited_to_12_runs(self, state_manager):
        """Test that history is limited to 12 runs."""
        # Create 15 runs
        for i in range(15):
            state_manager.start_new_run("Test Client")
            state_manager.checkpoint(WorkflowStage.EMAIL_COMPLETE, {"run": i})
            state_manager.mark_complete()

        # Check history
        history_path = state_manager._get_history_path("Test Client")
        with open(history_path) as f:
            history = json.load(f)

        assert len(history) == 12

    def test_get_checkpoint_data_returns_none_for_missing(self, state_manager):
        """Test get_checkpoint_data returns None for missing checkpoint."""
        state_manager.start_new_run("Test Client")

        data = state_manager.get_checkpoint_data(WorkflowStage.GA4_COMPLETE)
        assert data is None

    def test_checkpoint_without_active_run_raises(self, state_manager):
        """Test that checkpoint without active run raises error."""
        with pytest.raises(RuntimeError, match="No active workflow run"):
            state_manager.checkpoint(WorkflowStage.GA4_COMPLETE, {})

    def test_client_name_sanitized(self, state_manager):
        """Test that client names are sanitized for file paths."""
        state_manager.start_new_run("Gate Depot LLC")

        state_path = state_manager._get_state_path("Gate Depot LLC")
        assert "gate-depot-llc" in str(state_path)
        assert " " not in str(state_path)

    def test_get_run_summary(self, state_manager):
        """Test get_run_summary returns correct data."""
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.GA4_COMPLETE, {})
        state_manager.checkpoint(WorkflowStage.PSI_COMPLETE, {})

        summary = state_manager.get_run_summary()

        assert summary["client_name"] == "Test Client"
        assert summary["current_stage"] == "psi_complete"
        assert "ga4_complete" in summary["checkpoints_completed"]
        assert "psi_complete" in summary["checkpoints_completed"]

    def test_get_run_summary_returns_none_without_run(self, state_manager):
        """Test get_run_summary returns None without active run."""
        summary = state_manager.get_run_summary()
        assert summary is None

    def test_resume_after_failure(self, state_manager):
        """Test resuming after a failed run."""
        # Start and fail at PSI stage
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.GA4_COMPLETE, {"pages": ["/test"]})
        state_manager.mark_failed("PSI API timeout")

        # Should be resumable
        new_manager = ScoutStateManager(state_dir=str(state_manager.state_dir))
        assert new_manager.can_resume("Test Client") == True

        # Load and check stage
        loaded = new_manager.load_state("Test Client")
        assert loaded.current_stage == WorkflowStage.FAILED

        # GA4 checkpoint should be preserved
        ga4_data = new_manager.get_checkpoint_data(WorkflowStage.GA4_COMPLETE)
        assert ga4_data["pages"] == ["/test"]

    def test_should_skip_stage_after_failure(self, state_manager):
        """Test should_skip_stage works correctly after failure."""
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.GA4_COMPLETE, {})
        state_manager.checkpoint(WorkflowStage.PSI_COMPLETE, {})
        state_manager.mark_failed("Sheets API error")

        # GA4 and PSI should be skipped (in checkpoints)
        assert state_manager.should_skip_stage(WorkflowStage.GA4_COMPLETE) == True
        assert state_manager.should_skip_stage(WorkflowStage.PSI_COMPLETE) == True

        # Tasks should not be skipped (not in checkpoints)
        assert state_manager.should_skip_stage(WorkflowStage.TASKS_COMPLETE) == False
