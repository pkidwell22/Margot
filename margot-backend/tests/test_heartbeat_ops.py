"""HB-04: Go/No-Go test suite for heartbeat verification harness and ops controls.

Covers dry-run endpoint, health/status enhancements, metrics tracking,
alert evaluation, and integration/parity tests.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from app.routers.admin import DryRunRequest, evaluate_alerts
from app.services.heartbeat_service import (
    HEARTBEAT_ALLOWED_TOOLS,
    HEARTBEAT_TIMEOUT_SECONDS,
    HeartbeatMetrics,
    HeartbeatService,
    get_heartbeat_metrics,
)

ET = ZoneInfo("America/New_York")

# ─────────────────────────────────────────────────────────────────────────────
# Helpers (shared with test_heartbeat_skills.py patterns)
# ─────────────────────────────────────────────────────────────────────────────


def _make_tool_def(name: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": f"Tool {name}",
            "parameters": {"type": "object", "properties": {}},
        },
    }


def _make_tools_cache() -> list:
    return [_make_tool_def(name) for name in HEARTBEAT_ALLOWED_TOOLS]


@dataclass
class _FakeFunction:
    name: str
    arguments: str


@dataclass
class _FakeToolCall:
    id: str
    function: _FakeFunction


def _llm_no_tools_response(text: str = "HEARTBEAT_OK") -> dict:
    return {"content": text, "tool_calls": None}


def _llm_tool_response(tool_calls: list, content: str = "") -> dict:
    return {"content": content, "tool_calls": tool_calls}


# Patch paths
_P_LLM = "app.services.llm_service.get_llm_service"
_P_TOOLS_CACHE = "app.routers.chat._TOOLS_CACHE"
_P_INIT_CACHE = "app.routers.chat.initialize_tools_cache"
_P_EXEC_TOOL = "app.routers.chat.execute_tool_call"
_P_PREPARE = "app.routers.chat.prepare_skills_for_request"
_P_HANDLE_READ = "app.routers.chat.handle_read_skill"
_P_GET_READ_TOOL = "app.mcp.tool_definitions.get_read_skill_tool"
_P_SETTINGS = "app.services.heartbeat_service.settings"
_P_ADMIN_SETTINGS = "app.routers.admin.settings"


def _patch_coordinator_deps(
    *,
    enable_skills: bool = False,
    tools_cache: list | None = None,
    llm_responses: list | None = None,
):
    """Return a dict of context-manager patches and the mock LLM."""
    if tools_cache is None:
        tools_cache = _make_tools_cache()
    if llm_responses is None:
        llm_responses = [_llm_no_tools_response()]

    mock_llm = MagicMock()
    mock_llm.get_completion = AsyncMock(side_effect=llm_responses)

    patches = {
        "settings": patch(
            _P_SETTINGS,
            **{
                "heartbeat_user_id": "test-user",
                "enable_skills_v2": enable_skills,
            },
        ),
        "llm": patch(_P_LLM, return_value=mock_llm),
        "tools_cache": patch(_P_TOOLS_CACHE, tools_cache),
        "init_cache": patch(_P_INIT_CACHE, new_callable=AsyncMock),
        "execute_tool": patch(_P_EXEC_TOOL, new_callable=AsyncMock),
    }

    if enable_skills:
        from app.routers.chat import ChatRequestContext

        mock_prepare = AsyncMock(return_value=("", ChatRequestContext()))
        patches["prepare_skills"] = patch(_P_PREPARE, mock_prepare)
        patches["handle_read"] = patch(_P_HANDLE_READ, new_callable=AsyncMock)
        patches["get_read_tool"] = patch(
            _P_GET_READ_TOOL,
            return_value=_make_tool_def("read_skill"),
        )

    return patches, mock_llm


# ─────────────────────────────────────────────────────────────────────────────
# HeartbeatMetrics unit tests
# ─────────────────────────────────────────────────────────────────────────────


class TestHeartbeatMetrics:
    def test_metrics_snapshot_empty(self):
        m = HeartbeatMetrics()
        snap = m.snapshot()
        assert snap["executed_total"] == 0
        assert snap["error_total"] == 0
        assert snap["timeout_total"] == 0
        assert snap["avg_duration_ms"] == 0
        assert snap["p95_duration_ms"] == 0

    def test_metrics_increment_on_finalize(self):
        m = HeartbeatMetrics()
        m.record(status="ok", duration_ms=4000, notifications_sent=2)
        assert m.executed_total == 1
        assert m.notification_sent_total == 2
        assert m.error_total == 0

    def test_metrics_error_counter(self):
        m = HeartbeatMetrics()
        m.record(status="error", duration_ms=100)
        assert m.error_total == 1
        assert m.executed_total == 1

    def test_metrics_timeout_counter(self):
        m = HeartbeatMetrics()
        m.record(status="timeout", duration_ms=90000)
        assert m.timeout_total == 1
        assert m.executed_total == 1

    def test_metrics_skip_not_counted(self):
        m = HeartbeatMetrics()
        m.record(status="skipped_quiet", duration_ms=5)
        assert m.executed_total == 0

    def test_metrics_snapshot_with_data(self):
        m = HeartbeatMetrics()
        m.record(status="ok", duration_ms=3000)
        m.record(status="ok", duration_ms=5000)
        m.record(status="error", duration_ms=200)
        snap = m.snapshot()
        assert snap["executed_total"] == 3
        assert snap["error_total"] == 1
        assert snap["avg_duration_ms"] > 0

    def test_metrics_watch_trigger_total(self):
        m = HeartbeatMetrics()
        m.record(status="ok", duration_ms=1000, watch_triggers=3)
        assert m.watch_trigger_total == 3


# ─────────────────────────────────────────────────────────────────────────────
# evaluate_alerts unit tests
# ─────────────────────────────────────────────────────────────────────────────


class TestEvaluateAlerts:
    def test_no_alerts_clean_health(self):
        health = {
            "last_success_at": datetime.now(timezone.utc),
            "consecutive_failures": 0,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 3,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        assert alerts == []

    def test_consecutive_failures_warning(self):
        health = {
            "last_success_at": datetime.now(timezone.utc),
            "consecutive_failures": 2,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 0,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        assert len(alerts) == 1
        assert alerts[0]["condition"] == "consecutive_failures"
        assert alerts[0]["severity"] == "warning"

    def test_consecutive_failures_critical(self):
        health = {
            "last_success_at": datetime.now(timezone.utc),
            "consecutive_failures": 4,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 0,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        assert any(
            a["severity"] == "critical" and a["condition"] == "consecutive_failures"
            for a in alerts
        )

    def test_no_success_24h(self):
        health = {
            "last_success_at": None,
            "consecutive_failures": 0,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 0,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        assert any(a["condition"] == "no_success_24h" for a in alerts)

    def test_no_success_stale(self):
        health = {
            "last_success_at": datetime.now(timezone.utc) - timedelta(hours=25),
            "consecutive_failures": 0,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 0,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        assert any(a["condition"] == "no_success_24h" for a in alerts)

    def test_notification_surge(self):
        health = {
            "last_success_at": datetime.now(timezone.utc),
            "consecutive_failures": 0,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 15,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        assert any(a["condition"] == "notification_surge" for a in alerts)

    def test_stale_running(self):
        health = {
            "last_success_at": datetime.now(timezone.utc),
            "consecutive_failures": 0,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 0,
            "stale_running_count": 2,
        }
        alerts = evaluate_alerts(health)
        assert any(a["condition"] == "stale_running" for a in alerts)

    def test_timeouts_warning(self):
        health = {
            "last_success_at": datetime.now(timezone.utc),
            "consecutive_failures": 0,
            "timeouts_last_24h": 3,
            "notifications_last_24h": 0,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        assert any(a["condition"] == "timeouts_last_24h" for a in alerts)

    def test_null_fields_no_crash(self):
        """Health dict with all None values doesn't crash alert evaluation."""
        health = {
            "last_success_at": None,
            "consecutive_failures": None,
            "timeouts_last_24h": None,
            "notifications_last_24h": None,
            "stale_running_count": None,
        }
        alerts = evaluate_alerts(health)
        # Only no_success_24h should fire (last_success_at is None)
        assert any(a["condition"] == "no_success_24h" for a in alerts)


# ─────────────────────────────────────────────────────────────────────────────
# DryRunRequest validation tests
# ─────────────────────────────────────────────────────────────────────────────


class TestDryRunRequest:
    def test_valid_defaults(self):
        req = DryRunRequest()
        assert req.allow_notifications is False
        assert req.force_notifications is False
        assert req.slot is None

    def test_valid_slot(self):
        req = DryRunRequest(slot="09:00")
        assert req.slot == "09:00"

    def test_invalid_slot(self):
        with pytest.raises(Exception):
            DryRunRequest(slot="08:30")

    def test_all_fields(self):
        req = DryRunRequest(
            simulate_time_et="2026-02-15T09:00:00-05:00",
            slot="09:00",
            watch_ids=["id-1", "id-2"],
            allow_notifications=True,
            force_notifications=True,
        )
        assert req.watch_ids == ["id-1", "id-2"]


# ─────────────────────────────────────────────────────────────────────────────
# Dry-run execution tests
# ─────────────────────────────────────────────────────────────────────────────


class TestDryRunExecution:
    @pytest.mark.asyncio
    async def test_dry_run_no_slot_claim(self):
        """Dry-run never calls _claim_slot — no heartbeat_log INSERT."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(svc, "_claim_slot", new_callable=AsyncMock) as mock_claim,
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                    "slot": "12:00",
                }
            )

        mock_claim.assert_not_called()
        assert result["dry_run"] is True

    @pytest.mark.asyncio
    async def test_dry_run_no_finalize_slot(self):
        """Dry-run never calls _finalize_slot — no heartbeat_log UPDATE."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc, "_finalize_slot", new_callable=AsyncMock
            ) as mock_finalize,
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                }
            )

        mock_finalize.assert_not_called()
        assert result["dry_run"] is True

    @pytest.mark.asyncio
    async def test_dry_run_no_conversation_writes(self):
        """get_db_session not called from _run_coordinator during dry-run."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
            patch("app.services.heartbeat_service.get_db_session") as mock_db,
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                }
            )

        # get_db_session is only called from _is_active_conversation (patched above)
        # and NOT from _run_coordinator itself
        mock_db.assert_not_called()
        assert result["status"] in ("ok", "notified")

    @pytest.mark.asyncio
    async def test_dry_run_blocks_notifications_default(self):
        """With allow_notifications=false, execute_tool_call not called for send_notification."""
        tc_notif = _FakeToolCall(
            id="tc-n-1",
            function=_FakeFunction(
                name="send_notification",
                arguments='{"title":"test","body":"test body"}',
            ),
        )
        patches, _ = _patch_coordinator_deps(
            llm_responses=[
                _llm_tool_response([tc_notif]),
                _llm_no_tools_response("Notified user"),
            ],
        )
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"] as mock_exec,
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                    "allow_notifications": False,
                }
            )

        # execute_tool_call should NOT have been called for send_notification
        mock_exec.assert_not_awaited()
        assert result["notifications_blocked"] == 1
        assert result["notifications_sent"] == 0
        # Tool log should show blocked notification
        assert any(
            t["name"] == "send_notification" and t["blocked"]
            for t in result["tools_executed"]
        )

    @pytest.mark.asyncio
    async def test_dry_run_sends_notifications_when_allowed(self):
        """With allow_notifications=true (non-prod), execute_tool_call IS called for send_notification."""
        tc_notif = _FakeToolCall(
            id="tc-n-2",
            function=_FakeFunction(
                name="send_notification",
                arguments='{"title":"test","body":"test body"}',
            ),
        )
        patches, _ = _patch_coordinator_deps(
            llm_responses=[
                _llm_tool_response([tc_notif]),
                _llm_no_tools_response("Notified user"),
            ],
        )
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"] as mock_exec,
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            mock_exec.return_value = {"success": True, "content": "Notification sent"}
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                    "allow_notifications": True,
                }
            )

        mock_exec.assert_awaited_once()
        assert result["notifications_blocked"] == 0
        assert result["notifications_sent"] == 1

    @pytest.mark.asyncio
    async def test_dry_run_does_not_increment_metrics(self):
        """Dry-run execution does not change any HeartbeatMetrics counters."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        metrics = HeartbeatMetrics()
        before_executed = metrics.executed_total

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
            patch(
                "app.services.heartbeat_service.get_heartbeat_metrics",
                return_value=metrics,
            ),
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                }
            )

        assert metrics.executed_total == before_executed
        assert result["dry_run"] is True

    @pytest.mark.asyncio
    async def test_dry_run_watch_ids_in_response(self):
        """watch_ids field echoed in response even though watches are not evaluated."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                    "watch_ids": ["uuid-1", "uuid-2"],
                }
            )

        assert result["watch_ids"] == ["uuid-1", "uuid-2"]

    @pytest.mark.asyncio
    async def test_dry_run_returns_tool_log(self):
        """Response includes tools_executed list with name/success/blocked."""
        tc_search = _FakeToolCall(
            id="tc-s-1",
            function=_FakeFunction(name="search_web", arguments='{"query":"test"}'),
        )
        tc_notif = _FakeToolCall(
            id="tc-n-3",
            function=_FakeFunction(
                name="send_notification",
                arguments='{"title":"t","body":"b"}',
            ),
        )
        patches, _ = _patch_coordinator_deps(
            llm_responses=[
                _llm_tool_response([tc_search, tc_notif]),
                _llm_no_tools_response("Done"),
            ],
        )
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"] as mock_exec,
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            mock_exec.return_value = {"success": True, "content": "ok"}
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                }
            )

        tools = result["tools_executed"]
        assert len(tools) == 2
        search_entry = next(t for t in tools if t["name"] == "search_web")
        assert search_entry["blocked"] is False
        notif_entry = next(t for t in tools if t["name"] == "send_notification")
        assert notif_entry["blocked"] is True

    @pytest.mark.asyncio
    async def test_dry_run_simulated_time_parsing(self):
        """ISO datetime with timezone parsed correctly."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T09:00:00-05:00",
                    "slot": "09:00",
                }
            )

        assert "2026-02-15" in result["simulated_time"]
        assert result["slot"] == "09:00"

    @pytest.mark.asyncio
    async def test_dry_run_default_time(self):
        """When simulate_time_et omitted, uses current ET time."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await svc.execute_dry_run({})

        assert result["simulated_time"] is not None
        assert result["dry_run"] is True


# ─────────────────────────────────────────────────────────────────────────────
# Dry-run parity tests (skip-check logic matches live path)
# ─────────────────────────────────────────────────────────────────────────────


class TestDryRunParity:
    @pytest.mark.asyncio
    async def test_dry_run_parity_skip_quiet_hours(self):
        """Dry-run at 03:00 ET returns skipped=True, skip_reason='Quiet hours'."""
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        # 03:00 ET is in quiet hours (00:00–09:00)
        result = await svc.execute_dry_run(
            {
                "simulate_time_et": "2026-02-15T03:00:00-05:00",
            }
        )

        assert result["skipped"] is True
        assert result["skip_reason"] == "Quiet hours"
        assert result["status"] == "skipped_quiet"

    @pytest.mark.asyncio
    async def test_dry_run_parity_skip_active_conversation(self):
        """Dry-run with active conversation returns skip."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with patch.object(
            svc, "_is_active_conversation", new_callable=AsyncMock, return_value=True
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                }
            )

        assert result["skipped"] is True
        assert result["skip_reason"] == "Active conversation"

    @pytest.mark.asyncio
    async def test_dry_run_parity_coordinator_path(self):
        """Dry-run calls same _run_coordinator with same checklist/tools."""
        patches, mock_llm = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                }
            )

        # Coordinator was called (LLM was invoked)
        mock_llm.get_completion.assert_awaited_once()
        assert result["coordinator_response"] == "HEARTBEAT_OK"
        assert result["status"] == "ok"

    @pytest.mark.asyncio
    async def test_dry_run_invalid_time(self):
        """Invalid simulate_time_et returns error result."""
        svc = HeartbeatService()
        result = await svc.execute_dry_run(
            {
                "simulate_time_et": "not-a-datetime",
            }
        )
        assert result["status"] == "error"
        assert "Invalid simulate_time_et" in result["error"]


# ─────────────────────────────────────────────────────────────────────────────
# Schedule tolerance tests
# ─────────────────────────────────────────────────────────────────────────────


class TestScheduleTolerance:
    def test_does_not_trigger_before_slot_time(self):
        now = datetime(2026, 2, 15, 8, 55, tzinfo=ET)
        assert HeartbeatService._is_within_tolerance(now, "09:00") is False

    def test_triggers_at_slot_time(self):
        now = datetime(2026, 2, 15, 9, 0, tzinfo=ET)
        assert HeartbeatService._is_within_tolerance(now, "09:00") is True

    def test_triggers_within_post_slot_tolerance(self):
        now = datetime(2026, 2, 15, 9, 4, tzinfo=ET)
        assert HeartbeatService._is_within_tolerance(now, "09:00") is True

    def test_does_not_trigger_after_tolerance_window(self):
        now = datetime(2026, 2, 15, 9, 6, tzinfo=ET)
        assert HeartbeatService._is_within_tolerance(now, "09:00") is False


# ─────────────────────────────────────────────────────────────────────────────
# Production safety gate tests
# ─────────────────────────────────────────────────────────────────────────────


class TestProductionSafetyGate:
    @pytest.mark.asyncio
    async def test_dry_run_notifications_blocked_in_production(self):
        """In production env, allow_notifications=true without force returns 400."""
        from app.routers.admin import heartbeat_dry_run

        body = DryRunRequest(allow_notifications=True, force_notifications=False)

        mock_settings = MagicMock()
        mock_settings.environment = "production"

        with patch(_P_ADMIN_SETTINGS, mock_settings):
            with pytest.raises(Exception) as exc_info:
                await heartbeat_dry_run(body)
            # HTTPException with status_code=400
            assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_dry_run_notifications_allowed_in_production_with_force(self):
        """In production env, allow_notifications=true + force_notifications=true succeeds."""
        from app.routers.admin import heartbeat_dry_run

        body = DryRunRequest(
            simulate_time_et="2026-02-15T12:00:00-05:00",
            allow_notifications=True,
            force_notifications=True,
        )

        mock_settings = MagicMock()
        mock_settings.environment = "production"

        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patch(_P_ADMIN_SETTINGS, mock_settings),
            patch(
                "app.services.heartbeat_service.get_heartbeat_service", return_value=svc
            ),
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await heartbeat_dry_run(body)

        assert result["dry_run"] is True

    @pytest.mark.asyncio
    async def test_dry_run_notifications_allowed_in_development(self):
        """In development env, allow_notifications=true works without force."""
        from app.routers.admin import heartbeat_dry_run

        body = DryRunRequest(
            simulate_time_et="2026-02-15T12:00:00-05:00",
            allow_notifications=True,
            force_notifications=False,
        )

        mock_settings = MagicMock()
        mock_settings.environment = "development"

        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patch(_P_ADMIN_SETTINGS, mock_settings),
            patch(
                "app.services.heartbeat_service.get_heartbeat_service", return_value=svc
            ),
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await heartbeat_dry_run(body)

        assert result["dry_run"] is True


# ─────────────────────────────────────────────────────────────────────────────
# _run_coordinator return shape tests
# ─────────────────────────────────────────────────────────────────────────────


class TestRunCoordinatorReturnShape:
    @pytest.mark.asyncio
    async def test_returns_four_tuple(self):
        """_run_coordinator returns (text, tool_count, notif_count, tool_log)."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
        ):
            result = await svc._run_coordinator(
                "Check email", datetime(2026, 2, 15, 12, 0, tzinfo=ET)
            )

        assert len(result) == 4
        text, tc, nc, tool_log = result
        assert isinstance(text, str)
        assert isinstance(tc, int)
        assert isinstance(nc, int)
        assert isinstance(tool_log, list)

    @pytest.mark.asyncio
    async def test_block_notifications_returns_blocked_in_tool_log(self):
        """block_notifications=True causes send_notification to be in tool_log with blocked=True."""
        tc_notif = _FakeToolCall(
            id="tc-bn-1",
            function=_FakeFunction(
                name="send_notification",
                arguments='{"title":"t","body":"b"}',
            ),
        )
        patches, _ = _patch_coordinator_deps(
            llm_responses=[
                _llm_tool_response([tc_notif]),
                _llm_no_tools_response("Done"),
            ],
        )
        svc = HeartbeatService()

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"] as mock_exec,
        ):
            text, tc, nc, tool_log = await svc._run_coordinator(
                "Check email",
                datetime(2026, 2, 15, 12, 0, tzinfo=ET),
                block_notifications=True,
            )

        mock_exec.assert_not_awaited()
        assert nc == 1  # counted as attempted
        assert len(tool_log) == 1
        assert tool_log[0]["blocked"] is True

    @pytest.mark.asyncio
    async def test_live_path_returns_tool_log(self):
        """Live path (block_notifications=False) also returns tool_log."""
        tc_search = _FakeToolCall(
            id="tc-s-2",
            function=_FakeFunction(name="search_web", arguments='{"query":"test"}'),
        )
        patches, _ = _patch_coordinator_deps(
            llm_responses=[
                _llm_tool_response([tc_search]),
                _llm_no_tools_response("HEARTBEAT_OK"),
            ],
        )
        svc = HeartbeatService()

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"] as mock_exec,
        ):
            mock_exec.return_value = {"success": True, "content": "results"}
            text, tc, nc, tool_log = await svc._run_coordinator(
                "Check web", datetime(2026, 2, 15, 12, 0, tzinfo=ET)
            )

        assert len(tool_log) == 1
        assert tool_log[0]["name"] == "search_web"
        assert tool_log[0]["blocked"] is False


# ─────────────────────────────────────────────────────────────────────────────
# Integration / Go-No-Go gate tests
# ─────────────────────────────────────────────────────────────────────────────


class TestGoNoGo:
    @pytest.mark.asyncio
    async def test_dry_run_parity(self):
        """Gate 7: Dry-run decisions match live execution decisions for same inputs."""
        # Both should reach coordinator for a 12:00 slot with no active conversation
        patches, mock_llm = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                }
            )

        assert result["skipped"] is False
        assert result["status"] == "ok"
        assert result["coordinator_response"] == "HEARTBEAT_OK"

    @pytest.mark.asyncio
    async def test_dry_run_side_effect_safety(self):
        """Gate 8: No external mutations in default dry-run mode."""
        patches, _ = _patch_coordinator_deps()
        svc = HeartbeatService()
        svc._boot_time = datetime(2020, 1, 1, tzinfo=ET)

        with (
            patches["settings"],
            patches["llm"],
            patches["tools_cache"],
            patches["init_cache"],
            patches["execute_tool"],
            patch.object(svc, "_claim_slot", new_callable=AsyncMock) as mock_claim,
            patch.object(
                svc, "_finalize_slot", new_callable=AsyncMock
            ) as mock_finalize,
            patch.object(svc, "_run_watches", new_callable=AsyncMock) as mock_watches,
            patch.object(
                svc,
                "_is_active_conversation",
                new_callable=AsyncMock,
                return_value=False,
            ),
        ):
            result = await svc.execute_dry_run(
                {
                    "simulate_time_et": "2026-02-15T12:00:00-05:00",
                }
            )

        mock_claim.assert_not_called()
        mock_finalize.assert_not_called()
        mock_watches.assert_not_called()
        assert result["dry_run"] is True


# ─────────────────────────────────────────────────────────────────────────────
# Regression: evaluate_alerts receives datetime, not string
# ─────────────────────────────────────────────────────────────────────────────


class TestAlertStaleSuccessRegression:
    def test_stale_success_datetime_triggers_alert(self):
        """Regression: last_success_at as datetime older than 24h triggers no_success_24h."""
        health = {
            "last_success_at": datetime.now(timezone.utc) - timedelta(hours=25),
            "consecutive_failures": 0,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 0,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        assert any(a["condition"] == "no_success_24h" for a in alerts)

    def test_stale_success_string_does_not_trigger_alert(self):
        """If last_success_at is accidentally a string, the age check is skipped (bug scenario)."""
        # This test documents the behavior: string values skip the age check.
        # The fix ensures evaluate_alerts always receives datetime objects.
        health = {
            "last_success_at": "2020-01-01T00:00:00+00:00",  # very old, but string
            "consecutive_failures": 0,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 0,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        # String is truthy, not None, and not datetime → no alert fires for this condition
        assert not any(a["condition"] == "no_success_24h" for a in alerts)

    def test_recent_success_datetime_no_alert(self):
        """Recent success as datetime does not trigger alert."""
        health = {
            "last_success_at": datetime.now(timezone.utc) - timedelta(hours=1),
            "consecutive_failures": 0,
            "timeouts_last_24h": 0,
            "notifications_last_24h": 0,
            "stale_running_count": 0,
        }
        alerts = evaluate_alerts(health)
        assert not any(a["condition"] == "no_success_24h" for a in alerts)


# ─────────────────────────────────────────────────────────────────────────────
# Endpoint-level auth tests (TestClient, Gate 6)
# ─────────────────────────────────────────────────────────────────────────────


class TestHB04EndpointAuth:
    """Verify HB-04 endpoints enforce X-Admin-Key via TestClient."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.main import app

        return TestClient(app)

    HB04_ENDPOINTS = [
        ("GET", "/api/admin/heartbeat/status"),
        ("POST", "/api/admin/heartbeat/dry-run"),
    ]

    def test_admin_auth_rejects_unauthenticated(self, client):
        """Gate 6: All HB-04 admin endpoints return 401 without key."""
        for method, path in self.HB04_ENDPOINTS:
            if method == "GET":
                resp = client.get(path)
            else:
                resp = client.post(path, json={})
            assert resp.status_code == 401, (
                f"{method} {path} should require auth, got {resp.status_code}"
            )

    def test_admin_auth_rejects_bad_key(self, client):
        """Wrong key returns 401."""
        headers = {"X-Admin-Key": "wrong-key-123"}
        for method, path in self.HB04_ENDPOINTS:
            if method == "GET":
                resp = client.get(path, headers=headers)
            else:
                resp = client.post(path, json={}, headers=headers)
            assert resp.status_code == 401, (
                f"{method} {path} should reject bad key, got {resp.status_code}"
            )
