"""
Scout State Management — Checkpoint-based workflow execution.

Enables resumable audit runs by persisting state at each stage.
"""

import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
from enum import Enum

logger = logging.getLogger(__name__)


class WorkflowStage(Enum):
    """Workflow stages in execution order."""
    INITIALIZED = "initialized"
    GA4_COMPLETE = "ga4_complete"
    PSI_COMPLETE = "psi_complete"
    TASKS_COMPLETE = "tasks_complete"
    SHEETS_COMPLETE = "sheets_complete"
    DOC_COMPLETE = "doc_complete"
    EMAIL_COMPLETE = "email_complete"
    FINISHED = "finished"
    FAILED = "failed"


# Define stage order for comparison
STAGE_ORDER = [
    WorkflowStage.INITIALIZED,
    WorkflowStage.GA4_COMPLETE,
    WorkflowStage.PSI_COMPLETE,
    WorkflowStage.TASKS_COMPLETE,
    WorkflowStage.SHEETS_COMPLETE,
    WorkflowStage.DOC_COMPLETE,
    WorkflowStage.EMAIL_COMPLETE,
    WorkflowStage.FINISHED,
]


@dataclass
class CheckpointData:
    """Data stored at a checkpoint."""
    timestamp: str
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


@dataclass
class WorkflowState:
    """Complete state of a Scout workflow run."""
    run_id: str
    client_name: str
    started_at: str
    current_stage: WorkflowStage
    checkpoints: Dict[str, CheckpointData] = field(default_factory=dict)
    error_message: Optional[str] = None
    completed_at: Optional[str] = None

    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "run_id": self.run_id,
            "client_name": self.client_name,
            "started_at": self.started_at,
            "current_stage": self.current_stage.value,
            "checkpoints": {
                k: asdict(v) for k, v in self.checkpoints.items()
            },
            "error_message": self.error_message,
            "completed_at": self.completed_at
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "WorkflowState":
        """Create from dictionary."""
        return cls(
            run_id=data["run_id"],
            client_name=data["client_name"],
            started_at=data["started_at"],
            current_stage=WorkflowStage(data["current_stage"]),
            checkpoints={
                k: CheckpointData(**v) for k, v in data.get("checkpoints", {}).items()
            },
            error_message=data.get("error_message"),
            completed_at=data.get("completed_at")
        )


class ScoutStateManager:
    """
    Manages workflow state persistence and checkpoint operations.

    State is stored in JSON files per client, allowing resume on failure.
    """

    def __init__(self, state_dir: str = "data/scout/state"):
        """
        Initialize state manager.

        Args:
            state_dir: Directory for state files
        """
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.current_state: Optional[WorkflowState] = None

    def _get_state_path(self, client_name: str) -> Path:
        """Get path to state file for a client."""
        safe_name = client_name.lower().replace(" ", "-")
        return self.state_dir / f"{safe_name}-current.json"

    def _get_history_path(self, client_name: str) -> Path:
        """Get path to history file for a client."""
        safe_name = client_name.lower().replace(" ", "-")
        return self.state_dir / f"{safe_name}-history.json"

    def start_new_run(self, client_name: str) -> WorkflowState:
        """
        Start a new workflow run.

        Args:
            client_name: Client identifier

        Returns:
            New WorkflowState
        """
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        self.current_state = WorkflowState(
            run_id=run_id,
            client_name=client_name,
            started_at=datetime.now().isoformat(),
            current_stage=WorkflowStage.INITIALIZED
        )

        self._save_state()
        logger.info(f"[SCOUT] Started new run {run_id} for {client_name}")

        return self.current_state

    def load_state(self, client_name: str) -> Optional[WorkflowState]:
        """
        Load existing state for a client.

        Args:
            client_name: Client identifier

        Returns:
            WorkflowState if exists, None otherwise
        """
        state_path = self._get_state_path(client_name)

        if not state_path.exists():
            logger.info(f"[SCOUT] No existing state for {client_name}")
            return None

        try:
            with open(state_path) as f:
                data = json.load(f)

            self.current_state = WorkflowState.from_dict(data)
            logger.info(
                f"[SCOUT] Loaded state for {client_name}: "
                f"stage={self.current_state.current_stage.value}, "
                f"run_id={self.current_state.run_id}"
            )
            return self.current_state

        except Exception as e:
            logger.error(f"[SCOUT] Error loading state for {client_name}: {e}")
            return None

    def checkpoint(
        self,
        stage: WorkflowStage,
        data: Dict[str, Any] = None
    ) -> None:
        """
        Save a checkpoint at the given stage.

        Args:
            stage: Workflow stage completed
            data: Data to persist at this checkpoint
        """
        if not self.current_state:
            raise RuntimeError("No active workflow run")

        checkpoint = CheckpointData(
            timestamp=datetime.now().isoformat(),
            data=data or {}
        )

        self.current_state.checkpoints[stage.value] = checkpoint
        self.current_state.current_stage = stage

        self._save_state()
        logger.info(f"[SCOUT] Checkpoint saved: {stage.value}")

    def get_checkpoint_data(self, stage: WorkflowStage) -> Optional[Dict]:
        """
        Get data from a specific checkpoint.

        Args:
            stage: Stage to retrieve data for

        Returns:
            Checkpoint data if exists, None otherwise
        """
        if not self.current_state:
            return None

        checkpoint = self.current_state.checkpoints.get(stage.value)
        return checkpoint.data if checkpoint else None

    def should_skip_stage(self, stage: WorkflowStage) -> bool:
        """
        Check if a stage should be skipped (already completed).

        Args:
            stage: Stage to check

        Returns:
            True if stage already completed
        """
        if not self.current_state:
            return False

        # Handle FAILED stage - it's not in STAGE_ORDER
        if self.current_state.current_stage == WorkflowStage.FAILED:
            # Check if this stage is in checkpoints
            return stage.value in self.current_state.checkpoints

        current_idx = STAGE_ORDER.index(self.current_state.current_stage)
        stage_idx = STAGE_ORDER.index(stage)

        return stage_idx <= current_idx

    def mark_failed(self, error_message: str) -> None:
        """
        Mark the current run as failed.

        Args:
            error_message: Description of the failure
        """
        if not self.current_state:
            return

        self.current_state.error_message = error_message
        self.current_state.current_stage = WorkflowStage.FAILED

        self._save_state()
        logger.error(f"[SCOUT] Run marked as failed: {error_message}")

    def mark_complete(self) -> None:
        """Mark the current run as successfully completed."""
        if not self.current_state:
            return

        self.current_state.current_stage = WorkflowStage.FINISHED
        self.current_state.completed_at = datetime.now().isoformat()

        # Archive to history
        self._archive_run()

        # Clear current state
        state_path = self._get_state_path(self.current_state.client_name)
        if state_path.exists():
            state_path.unlink()

        logger.info(f"[SCOUT] Run completed successfully")

    def _save_state(self) -> None:
        """Persist current state to disk."""
        if not self.current_state:
            return

        state_path = self._get_state_path(self.current_state.client_name)

        with open(state_path, "w") as f:
            json.dump(self.current_state.to_dict(), f, indent=2)

    def _archive_run(self) -> None:
        """Archive completed run to history file."""
        if not self.current_state:
            return

        history_path = self._get_history_path(self.current_state.client_name)

        # Load existing history
        history = []
        if history_path.exists():
            try:
                with open(history_path) as f:
                    history = json.load(f)
            except Exception:
                history = []

        # Append current run
        history.append(self.current_state.to_dict())

        # Keep last 12 runs (1 year of monthly audits)
        history = history[-12:]

        with open(history_path, "w") as f:
            json.dump(history, f, indent=2)

    def can_resume(self, client_name: str) -> bool:
        """
        Check if a failed/partial run can be resumed.

        Args:
            client_name: Client identifier

        Returns:
            True if resumable state exists
        """
        state = self.load_state(client_name)

        if not state:
            return False

        # Can resume if not finished and not too old (24 hours)
        if state.current_stage in [WorkflowStage.FINISHED]:
            return False

        # Check age
        try:
            started = datetime.fromisoformat(state.started_at)
            age_hours = (datetime.now() - started).total_seconds() / 3600

            if age_hours > 24:
                logger.info(f"[SCOUT] State too old ({age_hours:.1f}h), starting fresh")
                return False

        except Exception:
            return False

        return True

    def get_run_summary(self) -> Optional[Dict]:
        """
        Get summary of current run state.

        Returns:
            Dict with run summary or None
        """
        if not self.current_state:
            return None

        return {
            "run_id": self.current_state.run_id,
            "client_name": self.current_state.client_name,
            "current_stage": self.current_state.current_stage.value,
            "checkpoints_completed": list(self.current_state.checkpoints.keys()),
            "started_at": self.current_state.started_at,
            "error_message": self.current_state.error_message
        }
