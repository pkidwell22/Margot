"""Tests for recording REST endpoints and session store."""

import json
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.services.browser_control.recording_session import RecordingSessionStore


# ── Session Store Unit Tests ───────────────────────────────────────────


class TestRecordingSessionStore:
    """Test file-based session store."""

    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = RecordingSessionStore(session_dir=Path(self.tmpdir))

    def test_create_session(self):
        session = self.store.create_session(
            flow_name="test_flow",
            skill_name="test_skill",
            user_id="user1",
            start_url="https://example.com",
        )
        assert session["session_id"].startswith("rec_")
        assert session["flow_name"] == "test_flow"
        assert session["skill_name"] == "test_skill"
        assert session["user_id"] == "user1"
        assert session["status"] == "recording"
        assert session["start_url"] == "https://example.com"

    def test_get_session(self):
        created = self.store.create_session(flow_name="f1")
        fetched = self.store.get_session(created["session_id"])
        assert fetched is not None
        assert fetched["session_id"] == created["session_id"]

    def test_get_session_nonexistent(self):
        assert self.store.get_session("rec_doesnotexist") is None

    def test_get_active_session(self):
        self.store.create_session(flow_name="f1")
        active = self.store.get_active_session()
        assert active is not None
        assert active["status"] == "recording"

    def test_get_active_session_none_when_stopped(self):
        session = self.store.create_session(flow_name="f1")
        self.store.update_session(session["session_id"], status="stopped")
        assert self.store.get_active_session() is None

    def test_only_one_active_session(self):
        s1 = self.store.create_session(flow_name="f1")
        self.store.update_session(s1["session_id"], status="stopped")
        s2 = self.store.create_session(flow_name="f2")
        active = self.store.get_active_session()
        assert active["session_id"] == s2["session_id"]

    def test_update_session(self):
        session = self.store.create_session(flow_name="f1")
        updated = self.store.update_session(
            session["session_id"],
            status="stopped",
            event_count=42,
        )
        assert updated["status"] == "stopped"
        assert updated["event_count"] == 42

    def test_update_nonexistent_session(self):
        result = self.store.update_session("rec_nope", status="stopped")
        assert result is None

    def test_get_last_session(self):
        self.store.create_session(flow_name="f1")
        self.store.create_session(flow_name="f2")
        last = self.store.get_last_session()
        assert last is not None
        assert last["flow_name"] == "f2"

    def test_list_sessions(self):
        for i in range(5):
            self.store.create_session(flow_name=f"f{i}")
        sessions = self.store.list_sessions(limit=3)
        assert len(sessions) == 3

    def test_session_ownership_fields(self):
        session = self.store.create_session(
            flow_name="f1",
            user_id="owner_abc",
        )
        assert session["user_id"] == "owner_abc"

    def test_atomic_write_persistence(self):
        """Session is persisted to disk and survives store re-instantiation."""
        session = self.store.create_session(flow_name="persist_test")
        new_store = RecordingSessionStore(session_dir=Path(self.tmpdir))
        fetched = new_store.get_session(session["session_id"])
        assert fetched is not None
        assert fetched["flow_name"] == "persist_test"


# ── Recording Service Unit Tests ───────────────────────────────────────


class TestRecordingService:
    """Test recording service functions with mocked browser."""

    @pytest.fixture(autouse=True)
    def _setup_store(self, tmp_path):
        """Use temp dir for session store in all service tests."""
        self.store = RecordingSessionStore(session_dir=tmp_path)
        self.patcher = patch(
            "app.services.browser_control.recording_service.get_session_store",
            return_value=self.store,
        )
        self.patcher.start()
        yield
        self.patcher.stop()

    @pytest.mark.asyncio
    async def test_start_recording_success(self):
        mock_client = AsyncMock()
        mock_client.call_tool = AsyncMock(return_value={"success": True})

        with (
            patch(
                "app.services.browser_control.recording_service.get_playwright_client",
                return_value=mock_client,
            ),
            patch(
                "app.services.browser_control.recording_service.start_recording",
                return_value={"success": True},
            ),
        ):
            from app.services.browser_control.recording_service import (
                service_start_recording,
            )

            result = await service_start_recording(
                flow_name="test_flow",
                skill_name="test_skill",
                user_id="user1",
            )
            assert result["success"] is True
            assert result["session_id"].startswith("rec_")
            assert result["flow_name"] == "test_flow"

    @pytest.mark.asyncio
    async def test_start_recording_blocked_when_active(self):
        self.store.create_session(flow_name="already_active")

        from app.services.browser_control.recording_service import (
            service_start_recording,
        )

        result = await service_start_recording(
            flow_name="new_flow",
            skill_name="s",
            user_id="u",
        )
        assert result["success"] is False
        assert result["error"] == "recording_already_active"

    @pytest.mark.asyncio
    async def test_start_recording_uses_skill_start_url_when_current_tab_differs(self):
        mock_client = AsyncMock()

        with (
            patch(
                "app.services.browser_control.recording_service.get_playwright_client",
                return_value=mock_client,
            ),
            patch(
                "app.services.browser_control.recording_service._get_skill_start_url",
                return_value="https://www.upwork.com",
            ),
            patch(
                "app.services.browser_control.recording_service._get_current_url",
                return_value="https://www.linkedin.com/jobs/",
            ),
            patch(
                "app.services.browser_control.recording_service.open_new_tab_for_recording",
                return_value={"success": True, "attached_to_current": True},
            ) as mock_open,
            patch(
                "app.services.browser_control.recording_service.start_recording",
                return_value={"success": True},
            ),
        ):
            from app.services.browser_control.recording_service import (
                service_start_recording,
            )

            result = await service_start_recording(
                flow_name="upwork-proposals",
                skill_name="upwork-proposals",
                user_id="user1",
            )

            assert result["success"] is True
            mock_open.assert_awaited_once_with(mock_client, "https://www.upwork.com")

    @pytest.mark.asyncio
    async def test_stop_recording_returns_steps(self):
        session = self.store.create_session(flow_name="f1", user_id="u1")

        fake_events = [
            {"type": "click", "selector": "#btn", "timestamp": 1000},
        ]
        fake_stop_result = {
            "success": True,
            "events": fake_events,
            "flow_name": "f1",
            "skill_name": "s1",
            "metadata": {"url": "https://example.com"},
        }

        with (
            patch(
                "app.services.browser_control.recording_service.get_playwright_client",
                return_value=AsyncMock(),
            ),
            patch(
                "app.services.browser_control.recording_service.stop_recording_any_tab",
                return_value=fake_stop_result,
            ),
            patch(
                "app.services.browser_control.recording_service.build_script_from_events",
                return_value=[{"action": "click", "selector": "#btn"}],
            ),
            patch(
                "app.services.browser_control.recording_service.infer_anchors",
                return_value=["btn"],
            ),
        ):
            from app.services.browser_control.recording_service import (
                service_stop_recording,
            )

            result = await service_stop_recording(user_id="u1")
            assert result["success"] is True
            assert result["session_id"] == session["session_id"]
            assert len(result["steps"]) == 1
            assert result["anchors"] == ["btn"]

    @pytest.mark.asyncio
    async def test_stop_recording_no_events_returns_error(self):
        self.store.create_session(flow_name="f1", user_id="u1")

        fake_stop_result = {
            "success": True,
            "events": [],
            "flow_name": "f1",
            "skill_name": "s1",
            "metadata": {"url": "https://example.com"},
        }

        with (
            patch(
                "app.services.browser_control.recording_service.get_playwright_client",
                return_value=AsyncMock(),
            ),
            patch(
                "app.services.browser_control.recording_service.stop_recording_any_tab",
                return_value=fake_stop_result,
            ),
        ):
            from app.services.browser_control.recording_service import (
                service_stop_recording,
            )

            result = await service_stop_recording(user_id="u1")
            assert result["success"] is False
            assert result["error"] == "no_events_captured"

    @pytest.mark.asyncio
    async def test_stop_recording_ownership_mismatch(self):
        self.store.create_session(flow_name="f1", user_id="owner")

        from app.services.browser_control.recording_service import (
            service_stop_recording,
        )

        result = await service_stop_recording(user_id="intruder")
        assert result["success"] is False
        assert result["error"] == "session_ownership_mismatch"

    @pytest.mark.asyncio
    async def test_cancel_recording_success(self):
        session = self.store.create_session(flow_name="f1", user_id="u1")

        with (
            patch(
                "app.services.browser_control.recording_service.get_playwright_client",
                return_value=AsyncMock(),
            ),
            patch(
                "app.services.browser_control.recording_service.stop_recording_any_tab",
                return_value={"success": True},
            ),
        ):
            from app.services.browser_control.recording_service import (
                service_cancel_recording,
            )

            result = await service_cancel_recording(user_id="u1")
            assert result["success"] is True
            assert result["session_id"] == session["session_id"]

        # Session should be marked cancelled
        updated = self.store.get_session(session["session_id"])
        assert updated["status"] == "cancelled"

    @pytest.mark.asyncio
    async def test_cancel_recording_no_active(self):
        from app.services.browser_control.recording_service import (
            service_cancel_recording,
        )

        result = await service_cancel_recording()
        assert result["success"] is False
        assert result["error"] == "no_active_recording"

    @pytest.mark.asyncio
    async def test_save_recording_success(self):
        session = self.store.create_session(flow_name="f1", user_id="u1")

        with patch(
            "app.services.browser_control.recording_service.upsert_recorded_flow",
            return_value=Path("/tmp/test_skill.md"),
        ):
            from app.services.browser_control.recording_service import (
                service_save_recording,
            )

            result = await service_save_recording(
                session_id=session["session_id"],
                steps=[{"action": "click", "selector": "#btn"}],
                anchors=["btn"],
                user_id="u1",
            )
            assert result["success"] is True
            assert result["flow_name"] == "f1"

        # Session should be marked saved
        updated = self.store.get_session(session["session_id"])
        assert updated["status"] == "saved"

    @pytest.mark.asyncio
    async def test_save_recording_with_versioning(self, tmp_path):
        """Test save via JSON-first path with version tracking."""
        # Create a skill file so _get_skill_recording_path can resolve it
        skill_md = tmp_path / "SKILL.md"
        skill_md.write_text("# Test Skill\n\nSome content.\n")
        session = self.store.create_session(
            flow_name="apply", skill_name="test_skill", user_id="u1"
        )

        with patch(
            "app.services.browser_control.recording_service._get_skill_recording_path",
            return_value=skill_md,
        ):
            from app.services.browser_control.recording_service import (
                service_save_recording,
            )

            # First save — no archive
            r1 = await service_save_recording(
                session_id=session["session_id"],
                steps=[{"action": "click", "selector": "#a"}],
                anchors=["A"],
                user_id="u1",
            )
            assert r1["success"] is True
            assert r1["version"] == 1
            assert r1["previous_version_archived"] is False

        # Second save — archives v1
        session2 = self.store.create_session(
            flow_name="apply", skill_name="test_skill", user_id="u1"
        )
        # Mark first session as saved so we can create another
        self.store.update_session(session["session_id"], status="saved")

        with patch(
            "app.services.browser_control.recording_service._get_skill_recording_path",
            return_value=skill_md,
        ):
            r2 = await service_save_recording(
                session_id=session2["session_id"],
                steps=[{"action": "click", "selector": "#b"}],
                anchors=["B"],
                user_id="u1",
            )
            assert r2["success"] is True
            assert r2["version"] == 2
            assert r2["previous_version_archived"] is True

    @pytest.mark.asyncio
    async def test_save_recording_no_steps(self):
        from app.services.browser_control.recording_service import (
            service_save_recording,
        )

        result = await service_save_recording(
            session_id=None,
            steps=[],
            anchors=[],
        )
        assert result["success"] is False
        assert result["error"] == "no_steps"

    @pytest.mark.asyncio
    async def test_get_status_active(self):
        self.store.create_session(flow_name="f1")

        with patch(
            "app.services.browser_control.recording_service.get_playwright_client",
            side_effect=Exception("no browser"),
        ):
            from app.services.browser_control.recording_service import (
                service_get_status,
            )

            result = await service_get_status()
            assert result["active"] is True
            assert result["flow_name"] == "f1"

    @pytest.mark.asyncio
    async def test_get_status_inactive(self):
        from app.services.browser_control.recording_service import (
            service_get_status,
        )

        result = await service_get_status()
        assert result["active"] is False

    @pytest.mark.asyncio
    async def test_placeholder_detection(self):
        session = self.store.create_session(flow_name="f1")

        fake_stop_result = {
            "success": True,
            "events": [],
            "flow_name": "f1",
            "skill_name": "",
            "metadata": {},
        }
        steps_with_placeholders = [
            {"action": "fill", "selector": "#name", "value": "{{first_name}}"},
            {"action": "fill", "selector": "#email", "value": "{{email}}"},
            {"action": "click", "selector": "#submit"},
        ]

        with (
            patch(
                "app.services.browser_control.recording_service.get_playwright_client",
                return_value=AsyncMock(),
            ),
            patch(
                "app.services.browser_control.recording_service.stop_recording_any_tab",
                return_value=fake_stop_result,
            ),
            patch(
                "app.services.browser_control.recording_service.build_script_from_events",
                return_value=steps_with_placeholders,
            ),
            patch(
                "app.services.browser_control.recording_service.infer_anchors",
                return_value=[],
            ),
        ):
            from app.services.browser_control.recording_service import (
                service_stop_recording,
            )

            result = await service_stop_recording()
            assert result["success"] is True
            assert "{{email}}" in result["placeholders_detected"]
            assert "{{first_name}}" in result["placeholders_detected"]
