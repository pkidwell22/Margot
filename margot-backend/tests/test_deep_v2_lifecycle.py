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

    @pytest.mark.asyncio
    async def test_cleanup_removes_terminal_sessions(self):
        orch = MainOrchestrator()

        now = datetime.utcnow()
        old = now - timedelta(hours=48)

        # 1 running, 1 completed-old, 1 error-old
        await orch._session_store.set(
            "running",
            _make_state("running", ResearchPhase.ROUND_1, created_at=old),
        )
        await orch._session_store.set(
            "complete-old",
            _make_state(
                "complete-old", ResearchPhase.COMPLETE, created_at=old, completed_at=old
            ),
        )
        await orch._session_store.set(
            "error-old",
            _make_state(
                "error-old", ResearchPhase.ERROR, created_at=old, completed_at=old
            ),
        )

        with patch(
            "app.services.deep_research_v2.main_orchestrator.settings"
        ) as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 500
            mock_settings.deep_v2_max_buffered_events = 200
            expired, evicted = await orch.cleanup_old_sessions()

        assert expired == 2
        assert await orch._session_store.get("running") is not None
        assert await orch._session_store.get("complete-old") is None
        assert await orch._session_store.get("error-old") is None


class TestCleanupRemovesMatchingEventBuffers:
    """Test that cleanup removes event buffers alongside sessions."""

    @pytest.mark.asyncio
    async def test_cleanup_removes_matching_event_buffers(self):
        orch = MainOrchestrator()

        old = datetime.utcnow() - timedelta(hours=48)

        await orch._session_store.set(
            "sess1",
            _make_state(
                "sess1", ResearchPhase.COMPLETE, created_at=old, completed_at=old
            ),
        )
        await orch._buffer_store.append("sess1", {"type": "deep_v2_complete"})

        with patch(
            "app.services.deep_research_v2.main_orchestrator.settings"
        ) as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 500
            mock_settings.deep_v2_max_buffered_events = 200
            await orch.cleanup_old_sessions()

        assert await orch._session_store.get("sess1") is None
        assert await orch._buffer_store.size("sess1") == 0


class TestCleanupRemovesOrphanedBuffers:
    """Test that cleanup removes orphaned event buffers."""

    @pytest.mark.asyncio
    async def test_cleanup_removes_orphaned_buffers(self):
        orch = MainOrchestrator()

        # Add buffer without matching session
        await orch._buffer_store.append("orphan1", {"type": "progress"})
        await orch._buffer_store.append("orphan2", {"type": "progress"})

        with patch(
            "app.services.deep_research_v2.main_orchestrator.settings"
        ) as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 500
            mock_settings.deep_v2_max_buffered_events = 200
            await orch.cleanup_old_sessions()

        assert len(await orch._buffer_store.list_ids()) == 0


class TestMaxEntriesEvictsOldestTerminal:
    """Test that max-size enforcement evicts oldest terminal sessions."""

    @pytest.mark.asyncio
    async def test_max_entries_evicts_oldest_terminal(self):
        orch = MainOrchestrator()

        now = datetime.utcnow()

        # Create 3 terminal sessions, all recent (within TTL)
        for i in range(3):
            completed = now - timedelta(minutes=30 - i * 10)  # oldest first
            await orch._session_store.set(
                f"sess{i}",
                _make_state(
                    f"sess{i}",
                    ResearchPhase.COMPLETE,
                    created_at=completed - timedelta(minutes=5),
                    completed_at=completed,
                ),
            )

        with patch(
            "app.services.deep_research_v2.main_orchestrator.settings"
        ) as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 2
            mock_settings.deep_v2_max_buffered_events = 200
            expired, evicted = await orch.cleanup_old_sessions()

        assert expired == 0
        assert evicted == 1
        assert await orch._session_store.size() == 2
        assert await orch._session_store.get("sess0") is None  # Oldest was evicted


class TestCapEventBufferPreservesTail:
    """Test that event buffer capping preserves terminal events at the tail."""

    @pytest.mark.asyncio
    async def test_cap_event_buffer_preserves_tail(self):
        orch = MainOrchestrator()

        # Add 300 events, terminal at position 299
        events = [{"type": "progress", "i": i} for i in range(299)]
        events.append({"type": "deep_v2_complete", "i": 299})
        for event in events:
            await orch._buffer_store.append("sess1", event)

        with patch(
            "app.services.deep_research_v2.main_orchestrator.settings"
        ) as mock_settings:
            mock_settings.deep_v2_max_buffered_events = 200
            trimmed = await orch._cap_event_buffer("sess1")

        assert trimmed == 100
        remaining = await orch._buffer_store.peek("sess1")
        assert len(remaining) == 200
        # Terminal event should be the last one
        assert remaining[-1]["type"] == "deep_v2_complete"


class TestRunningSessionsNeverEvicted:
    """Test that running sessions are never evicted even when over max."""

    @pytest.mark.asyncio
    async def test_running_sessions_never_evicted(self):
        orch = MainOrchestrator()

        now = datetime.utcnow()

        # Fill with 5 running sessions, max=2
        for i in range(5):
            await orch._session_store.set(
                f"running{i}",
                _make_state(
                    f"running{i}",
                    ResearchPhase.ROUND_1,
                    created_at=now - timedelta(hours=i),
                ),
            )

        with patch(
            "app.services.deep_research_v2.main_orchestrator.settings"
        ) as mock_settings:
            mock_settings.deep_v2_registry_ttl_hours = 24
            mock_settings.deep_v2_registry_max_entries = 2
            mock_settings.deep_v2_max_buffered_events = 200
            expired, evicted = await orch.cleanup_old_sessions()

        # None evicted because all are running (non-terminal)
        assert expired == 0
        assert evicted == 0
        assert await orch._session_store.size() == 5


class TestMaintenanceCalledOnStart:
    """Test that _run_maintenance is called when starting research."""

    @pytest.mark.asyncio
    async def test_maintenance_called_on_start(self):
        orch = MainOrchestrator()
        orch.config = {"enable_qualifying_questions": False}
        orch.angle_orchestrator = AsyncMock()
        orch.angle_orchestrator.process_query = AsyncMock(
            side_effect=Exception("test abort")
        )

        maintenance_calls = []

        async def mock_maintenance(context, reserve_slots=0):
            maintenance_calls.append((context, reserve_slots))

        orch._run_maintenance = mock_maintenance

        await orch.start_research(
            query="test query",
            user_id="test-user",
        )

        assert len(maintenance_calls) >= 1
        assert maintenance_calls[0] == ("start", 1)
