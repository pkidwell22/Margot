"""Tests for Deep Research V2 session lifecycle and buffer cleanup (Ticket 02)."""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, AsyncMock

from app.services.deep_research_v2.models import (
    DeepResearchState,
    ResearchPhase,
)
from app.services.deep_research_v2.main_orchestrator import MainOrchestrator


def _make_state(
    research_id: str,
    phase: ResearchPhase = ResearchPhase.COMPLETE,
    created_at: datetime = None,
    completed_at: datetime = None,
) -> DeepResearchState:
    """Helper to create a minimal DeepResearchState."""
    now = datetime.utcnow()
    return DeepResearchState(
        research_id=research_id,
        user_id="test-user",
        original_query="test query",
        current_phase=phase,
        created_at=created_at or now,
        completed_at=completed_at,
    )


class TestCleanupRemovesTerminalSessions:
    """Test that cleanup removes terminal sessions past TTL."""

    def test_cleanup_removes_terminal_sessions(self):
        orch = MainOrchestrator.__new__(MainOrchestrator)
        orch.active_research = {}
        orch._event_buffers = {}

        now = datetime.utcnow()
        old = now - timedelta(hours=48)

        # 1 running, 1 completed-old, 1 error-old
        orch.active_research["running"] = _make_state(
            "running", ResearchPhase.ROUND_1, created_at=old,
        )
        orch.active_research["complete-old"] = _make_state(
            "complete-old", ResearchPhase.COMPLETE, created_at=old, completed_at=old,
        )
        orch.active_research["error-old"] = _make_state(
            "error-old", ResearchPhase.ERROR, created_at=old, completed_at=old,
        )

        with patch("app.services.deep_research_v2.main_orchestrator.settings") as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 500
            mock_settings.deep_v2_max_buffered_events = 200
            expired, evicted = orch.cleanup_old_sessions()

        assert expired == 2
        assert "running" in orch.active_research
        assert "complete-old" not in orch.active_research
        assert "error-old" not in orch.active_research


class TestCleanupRemovesMatchingEventBuffers:
    """Test that cleanup removes event buffers alongside sessions."""

    def test_cleanup_removes_matching_event_buffers(self):
        orch = MainOrchestrator.__new__(MainOrchestrator)
        orch.active_research = {}
        orch._event_buffers = {}

        old = datetime.utcnow() - timedelta(hours=48)

        orch.active_research["sess1"] = _make_state(
            "sess1", ResearchPhase.COMPLETE, created_at=old, completed_at=old,
        )
        orch._event_buffers["sess1"] = [{"type": "deep_v2_complete"}]

        with patch("app.services.deep_research_v2.main_orchestrator.settings") as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 500
            mock_settings.deep_v2_max_buffered_events = 200
            orch.cleanup_old_sessions()

        assert "sess1" not in orch.active_research
        assert "sess1" not in orch._event_buffers


class TestCleanupRemovesOrphanedBuffers:
    """Test that cleanup removes orphaned event buffers."""

    def test_cleanup_removes_orphaned_buffers(self):
        orch = MainOrchestrator.__new__(MainOrchestrator)
        orch.active_research = {}
        orch._event_buffers = {}

        # Add buffer without matching session
        orch._event_buffers["orphan1"] = [{"type": "progress"}]
        orch._event_buffers["orphan2"] = [{"type": "progress"}]

        with patch("app.services.deep_research_v2.main_orchestrator.settings") as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 500
            mock_settings.deep_v2_max_buffered_events = 200
            orch.cleanup_old_sessions()

        assert len(orch._event_buffers) == 0


class TestMaxEntriesEvictsOldestTerminal:
    """Test that max-size enforcement evicts oldest terminal sessions."""

    def test_max_entries_evicts_oldest_terminal(self):
        orch = MainOrchestrator.__new__(MainOrchestrator)
        orch.active_research = {}
        orch._event_buffers = {}

        now = datetime.utcnow()

        # Create 3 terminal sessions, all recent (within TTL)
        for i in range(3):
            completed = now - timedelta(minutes=30 - i * 10)  # oldest first
            orch.active_research[f"sess{i}"] = _make_state(
                f"sess{i}", ResearchPhase.COMPLETE,
                created_at=completed - timedelta(minutes=5),
                completed_at=completed,
            )

        with patch("app.services.deep_research_v2.main_orchestrator.settings") as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 2
            mock_settings.deep_v2_max_buffered_events = 200
            expired, evicted = orch.cleanup_old_sessions()

        assert evicted == 1
        assert len(orch.active_research) == 2
        assert "sess0" not in orch.active_research  # Oldest was evicted


class TestCapEventBufferPreservesTail:
    """Test that event buffer capping preserves terminal events at the tail."""

    def test_cap_event_buffer_preserves_tail(self):
        orch = MainOrchestrator.__new__(MainOrchestrator)
        orch.active_research = {}
        orch._event_buffers = {}

        # Add 300 events, terminal at position 299
        events = [{"type": "progress", "i": i} for i in range(299)]
        events.append({"type": "deep_v2_complete", "i": 299})
        orch._event_buffers["sess1"] = events

        with patch("app.services.deep_research_v2.main_orchestrator.settings") as mock_settings:
            mock_settings.deep_v2_max_buffered_events = 200
            trimmed = orch._cap_event_buffer("sess1")

        assert trimmed == 100
        assert len(orch._event_buffers["sess1"]) == 200
        # Terminal event should be the last one
        assert orch._event_buffers["sess1"][-1]["type"] == "deep_v2_complete"


class TestRunningSessionsNeverEvicted:
    """Test that running sessions are never evicted even when over max."""

    def test_running_sessions_never_evicted(self):
        orch = MainOrchestrator.__new__(MainOrchestrator)
        orch.active_research = {}
        orch._event_buffers = {}

        now = datetime.utcnow()

        # Fill with 5 running sessions, max=2
        for i in range(5):
            orch.active_research[f"running{i}"] = _make_state(
                f"running{i}", ResearchPhase.ROUND_1,
                created_at=now - timedelta(hours=i),
            )

        with patch("app.services.deep_research_v2.main_orchestrator.settings") as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 2
            mock_settings.deep_v2_max_buffered_events = 200
            expired, evicted = orch.cleanup_old_sessions()

        # None evicted because all are running (non-terminal)
        assert evicted == 0
        assert len(orch.active_research) == 5


class TestMaintenanceCalledOnStart:
    """Test that _run_maintenance is called when starting research."""

    @pytest.mark.asyncio
    async def test_maintenance_called_on_start(self):
        orch = MainOrchestrator.__new__(MainOrchestrator)
        orch.active_research = {}
        orch._event_buffers = {}
        orch.emit_event = None
        orch.llm = None
        orch.config = {"enable_qualifying_questions": False}
        orch.angle_orchestrator = AsyncMock()
        orch.angle_orchestrator.process_query = AsyncMock(side_effect=Exception("test abort"))

        maintenance_calls = []
        original_run_maintenance = orch._run_maintenance

        def mock_maintenance(context, reserve_slots=0):
            maintenance_calls.append((context, reserve_slots))

        orch._run_maintenance = mock_maintenance

        result = await orch.start_research(
            query="test query",
            user_id="test-user",
        )

        assert len(maintenance_calls) >= 1
        assert maintenance_calls[0] == ("start", 1)
