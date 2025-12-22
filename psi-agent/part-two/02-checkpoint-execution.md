# Ticket 02: Checkpoint-Based Execution

## Summary

Implement a state machine that tracks workflow progress through checkpoints. If any stage fails, the workflow can resume from the last successful checkpoint instead of restarting from scratch.

## Problem

Current workflow runs linearly with no recovery:
```
GA4 → PSI → Sheets → Doc → Email
                       ↑
                    Failure here = all work lost
```

If the email step fails (e.g., OAuth token expired), the entire workflow must restart, wasting:
- GA4 API calls
- 10+ PageSpeed API calls
- Sheets API operations
- Drive API operations

## Solution

Track state at each checkpoint and persist to disk:

```python
checkpoints = {
    "ga4_complete": {"timestamp": "...", "pages": [...]},
    "psi_complete": {"timestamp": "...", "results": {...}},
    "sheets_complete": {"timestamp": "...", "sheet_url": "..."},
    "doc_complete": {"timestamp": "...", "doc_id": "..."},
    "email_complete": {"timestamp": "...", "message_id": "..."}
}
```

On failure, `run_audit(resume=True)` loads the last checkpoint and continues.

## Implementation

### New File: `app/services/scout_state.py`

```python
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
```

### Update: `app/services/scout_service.py`

```python
from app.services.scout_state import ScoutStateManager, WorkflowStage


class ScoutService:
    """PageSpeed Insights audit service with checkpoint support."""
    
    def __init__(self, config: ScoutConfig, mcp_client: Any):
        self.config = config
        self.mcp_client = mcp_client
        self.state_manager = ScoutStateManager()
        
        # Results stored during run
        self.discovered_pages: List[str] = []
        self.page_scores: Dict[str, Dict] = {}
        self.tasks: List[TaskDetail] = []
        self.audit_findings: Dict[str, List[Dict]] = {}
    
    async def run_monthly_audit(self, resume: bool = True) -> Dict:
        """
        Run complete monthly audit workflow.
        
        Args:
            resume: If True, attempt to resume from last checkpoint
        
        Returns:
            Dict with run results
        """
        try:
            # Check for resumable state
            if resume and self.state_manager.can_resume(self.config.client_name):
                logger.info(f"[SCOUT] Resuming previous run")
                self.state_manager.load_state(self.config.client_name)
                self._restore_from_checkpoints()
            else:
                self.state_manager.start_new_run(self.config.client_name)
            
            # Stage 1: GA4 Discovery
            if not self.state_manager.should_skip_stage(WorkflowStage.GA4_COMPLETE):
                await self._stage_ga4_discovery()
            else:
                logger.info("[SCOUT] Skipping GA4 (already complete)")
            
            # Stage 2: PSI Analysis
            if not self.state_manager.should_skip_stage(WorkflowStage.PSI_COMPLETE):
                await self._stage_psi_analysis()
            else:
                logger.info("[SCOUT] Skipping PSI (already complete)")
            
            # Stage 3: Task Generation
            if not self.state_manager.should_skip_stage(WorkflowStage.TASKS_COMPLETE):
                self._stage_task_generation()
            else:
                logger.info("[SCOUT] Skipping task generation (already complete)")
            
            # Stage 4: Sheets Update
            if not self.state_manager.should_skip_stage(WorkflowStage.SHEETS_COMPLETE):
                await self._stage_sheets_update()
            else:
                logger.info("[SCOUT] Skipping Sheets (already complete)")
            
            # Stage 5: Doc Creation
            if not self.state_manager.should_skip_stage(WorkflowStage.DOC_COMPLETE):
                await self._stage_doc_creation()
            else:
                logger.info("[SCOUT] Skipping Doc (already complete)")
            
            # Stage 6: Email
            if not self.state_manager.should_skip_stage(WorkflowStage.EMAIL_COMPLETE):
                await self._stage_email_send()
            else:
                logger.info("[SCOUT] Skipping Email (already complete)")
            
            # Mark complete
            self.state_manager.mark_complete()
            
            return {
                "success": True,
                "run_id": self.state_manager.current_state.run_id,
                "pages_analyzed": len(self.discovered_pages),
                "tasks_generated": len(self.tasks)
            }
            
        except Exception as e:
            logger.exception(f"[SCOUT] Workflow failed: {e}")
            self.state_manager.mark_failed(str(e))
            raise
    
    async def _stage_ga4_discovery(self) -> None:
        """Stage 1: Discover top pages from GA4."""
        logger.info("[SCOUT] Stage 1: GA4 Discovery")
        
        self.discovered_pages = await self.discover_top_pages()
        
        self.state_manager.checkpoint(
            WorkflowStage.GA4_COMPLETE,
            {"pages": self.discovered_pages}
        )
    
    async def _stage_psi_analysis(self) -> None:
        """Stage 2: Run PageSpeed Insights analysis."""
        logger.info("[SCOUT] Stage 2: PSI Analysis")
        
        await self.analyze_pages(self.discovered_pages)
        
        # Serialize page_scores for checkpoint
        self.state_manager.checkpoint(
            WorkflowStage.PSI_COMPLETE,
            {
                "page_scores": self.page_scores,
                "audit_findings": self.audit_findings
            }
        )
    
    def _stage_task_generation(self) -> None:
        """Stage 3: Generate tasks from audit findings."""
        logger.info("[SCOUT] Stage 3: Task Generation")
        
        self.tasks = self.generate_tasks()
        
        # Serialize tasks for checkpoint
        tasks_data = [
            {
                "task_name": t.task_name,
                "priority": t.priority.value,
                "comment": t.format_comment(),
                "category": t.category,
                "hint": t.implementation_hint
            }
            for t in self.tasks
        ]
        
        self.state_manager.checkpoint(
            WorkflowStage.TASKS_COMPLETE,
            {"tasks": tasks_data}
        )
    
    async def _stage_sheets_update(self) -> None:
        """Stage 4: Update Google Sheets."""
        logger.info("[SCOUT] Stage 4: Sheets Update")
        
        sheet_url = await self.update_spreadsheet()
        
        self.state_manager.checkpoint(
            WorkflowStage.SHEETS_COMPLETE,
            {"sheet_url": sheet_url}
        )
    
    async def _stage_doc_creation(self) -> None:
        """Stage 5: Create Google Doc report."""
        logger.info("[SCOUT] Stage 5: Doc Creation")
        
        doc_id, doc_url = await self.create_report_doc()
        
        self.state_manager.checkpoint(
            WorkflowStage.DOC_COMPLETE,
            {"doc_id": doc_id, "doc_url": doc_url}
        )
    
    async def _stage_email_send(self) -> None:
        """Stage 6: Send summary email."""
        logger.info("[SCOUT] Stage 6: Email Send")
        
        # Get doc info from previous checkpoint
        doc_data = self.state_manager.get_checkpoint_data(WorkflowStage.DOC_COMPLETE)
        sheet_data = self.state_manager.get_checkpoint_data(WorkflowStage.SHEETS_COMPLETE)
        
        message_id = await self.send_summary_email(
            doc_id=doc_data.get("doc_id"),
            sheet_url=sheet_data.get("sheet_url")
        )
        
        self.state_manager.checkpoint(
            WorkflowStage.EMAIL_COMPLETE,
            {"message_id": message_id}
        )
    
    def _restore_from_checkpoints(self) -> None:
        """Restore instance state from saved checkpoints."""
        # Restore GA4 data
        ga4_data = self.state_manager.get_checkpoint_data(WorkflowStage.GA4_COMPLETE)
        if ga4_data:
            self.discovered_pages = ga4_data.get("pages", [])
        
        # Restore PSI data
        psi_data = self.state_manager.get_checkpoint_data(WorkflowStage.PSI_COMPLETE)
        if psi_data:
            self.page_scores = psi_data.get("page_scores", {})
            self.audit_findings = psi_data.get("audit_findings", {})
        
        # Note: Tasks are regenerated if needed, not restored
        
        logger.info(
            f"[SCOUT] Restored state: {len(self.discovered_pages)} pages, "
            f"{len(self.page_scores)} scores"
        )
```

## Testing

```python
# tests/test_scout_state.py

import pytest
import tempfile
import shutil
from pathlib import Path
from app.services.scout_state import (
    ScoutStateManager, WorkflowState, WorkflowStage, CheckpointData
)


class TestScoutStateManager:
    
    @pytest.fixture
    def state_manager(self):
        """Create state manager with temp directory."""
        temp_dir = tempfile.mkdtemp()
        manager = ScoutStateManager(state_dir=temp_dir)
        yield manager
        shutil.rmtree(temp_dir)
    
    def test_start_new_run(self, state_manager):
        state = state_manager.start_new_run("Test Client")
        
        assert state.client_name == "Test Client"
        assert state.current_stage == WorkflowStage.INITIALIZED
        assert state.run_id is not None
    
    def test_checkpoint_saves_data(self, state_manager):
        state_manager.start_new_run("Test Client")
        
        state_manager.checkpoint(
            WorkflowStage.GA4_COMPLETE,
            {"pages": ["/", "/products"]}
        )
        
        data = state_manager.get_checkpoint_data(WorkflowStage.GA4_COMPLETE)
        assert data["pages"] == ["/", "/products"]
    
    def test_should_skip_completed_stages(self, state_manager):
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.GA4_COMPLETE, {})
        state_manager.checkpoint(WorkflowStage.PSI_COMPLETE, {})
        
        # GA4 and PSI should be skipped
        assert state_manager.should_skip_stage(WorkflowStage.GA4_COMPLETE) == True
        assert state_manager.should_skip_stage(WorkflowStage.PSI_COMPLETE) == True
        
        # Tasks should not be skipped
        assert state_manager.should_skip_stage(WorkflowStage.TASKS_COMPLETE) == False
    
    def test_load_state_persists(self, state_manager):
        # Start and checkpoint
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(
            WorkflowStage.GA4_COMPLETE,
            {"pages": ["/test"]}
        )
        run_id = state_manager.current_state.run_id
        
        # Create new manager and load
        new_manager = ScoutStateManager(state_dir=state_manager.state_dir)
        loaded = new_manager.load_state("Test Client")
        
        assert loaded is not None
        assert loaded.run_id == run_id
        assert loaded.current_stage == WorkflowStage.GA4_COMPLETE
    
    def test_can_resume_returns_true_for_partial(self, state_manager):
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.PSI_COMPLETE, {})
        
        assert state_manager.can_resume("Test Client") == True
    
    def test_can_resume_returns_false_for_finished(self, state_manager):
        state_manager.start_new_run("Test Client")
        state_manager.mark_complete()
        
        assert state_manager.can_resume("Test Client") == False
    
    def test_mark_failed_sets_error(self, state_manager):
        state_manager.start_new_run("Test Client")
        state_manager.mark_failed("OAuth token expired")
        
        assert state_manager.current_state.current_stage == WorkflowStage.FAILED
        assert "OAuth" in state_manager.current_state.error_message
    
    def test_mark_complete_archives_run(self, state_manager):
        state_manager.start_new_run("Test Client")
        state_manager.checkpoint(WorkflowStage.EMAIL_COMPLETE, {})
        state_manager.mark_complete()
        
        # Current state should be cleared
        state_path = state_manager._get_state_path("Test Client")
        assert not state_path.exists()
        
        # History should have the run
        history_path = state_manager._get_history_path("Test Client")
        assert history_path.exists()
```

## Acceptance Criteria

- [ ] State persisted to JSON after each checkpoint
- [ ] `resume=True` loads and continues from last checkpoint
- [ ] Skips already-completed stages on resume
- [ ] Failed runs can be retried with `resume=True`
- [ ] Completed runs archived to history
- [ ] History limited to last 12 runs
- [ ] State files stored per client
- [ ] Old states (>24h) ignored for resume

## Dependencies

- Part One complete

## Estimated Effort

4 hours
