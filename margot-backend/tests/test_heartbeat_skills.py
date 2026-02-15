"""Tests for Skills V2 integration in the heartbeat service (HB-02)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from app.services.heartbeat_service import (
    HEARTBEAT_ALLOWED_TOOLS,
    HeartbeatService,
    _extract_tool_call_fields,
)

ET = ZoneInfo("America/New_York")

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _make_tool_def(name: str) -> dict:
    """Create a minimal OpenAI-style tool definition dict."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": f"Tool {name}",
            "parameters": {"type": "object", "properties": {}},
        },
    }


def _make_tools_cache() -> list:
    """Build a tools cache containing all heartbeat-allowed tools."""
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
    """LLM response with no tool calls (end of loop)."""
    return {"content": text, "tool_calls": None}


def _llm_tool_response(tool_calls: list, content: str = "") -> dict:
    """LLM response requesting tool calls."""
    return {"content": content, "tool_calls": tool_calls}


@dataclass
class _FakePartitionedSkills:
    inject: list = field(default_factory=list)
    available: list = field(default_factory=list)

    @property
    def inject_names(self) -> List[str]:
        return [s.name for s in self.inject]

    @property
    def available_names(self) -> List[str]:
        return [s.name for s in self.available]


@dataclass
class _FakeSelectedSkill:
    name: str
    allowed_tools: Optional[List[str]] = None


# ─────────────────────────────────────────────────────────────────────────────
# Unit: _extract_tool_call_fields
# ─────────────────────────────────────────────────────────────────────────────


class TestExtractToolCallFields:
    def test_object_style(self):
        tc = _FakeToolCall(id="tc-1", function=_FakeFunction(name="search_web", arguments='{"q":"test"}'))
        tc_id, name, args = _extract_tool_call_fields(tc)
        assert tc_id == "tc-1"
        assert name == "search_web"
        assert args == '{"q":"test"}'

    def test_dict_style(self):
        tc = {"id": "tc-2", "function": {"name": "send_notification", "arguments": '{"title":"hi"}'}}
        tc_id, name, args = _extract_tool_call_fields(tc)
        assert tc_id == "tc-2"
        assert name == "send_notification"
        assert args == '{"title":"hi"}'

    def test_malformed_dict_missing_keys(self):
        tc = {"id": "tc-3"}  # missing "function" key
        tc_id, name, args = _extract_tool_call_fields(tc)
        assert tc_id == "unknown"
        assert name == ""
        assert args == "{}"

    def test_malformed_none(self):
        tc_id, name, args = _extract_tool_call_fields(None)
        assert tc_id == "unknown"
        assert name == ""

    def test_malformed_empty_dict(self):
        tc_id, name, args = _extract_tool_call_fields({})
        assert tc_id == "unknown"
        assert name == ""


# ─────────────────────────────────────────────────────────────────────────────
# Integration: _run_coordinator with Skills V2
#
# All function-scoped imports in _run_coordinator are patched at their SOURCE
# modules (e.g. app.services.llm_service, app.routers.chat, app.mcp.tool_definitions).
# ─────────────────────────────────────────────────────────────────────────────

# Source-module patch paths for function-scoped imports
_P_LLM = "app.services.llm_service.get_llm_service"
_P_TOOLS_CACHE = "app.routers.chat._TOOLS_CACHE"
_P_INIT_CACHE = "app.routers.chat.initialize_tools_cache"
_P_EXEC_TOOL = "app.routers.chat.execute_tool_call"
_P_PREPARE = "app.routers.chat.prepare_skills_for_request"
_P_HANDLE_READ = "app.routers.chat.handle_read_skill"
_P_GET_READ_TOOL = "app.mcp.tool_definitions.get_read_skill_tool"
_P_SETTINGS = "app.services.heartbeat_service.settings"


def _patch_coordinator_deps(
    *,
    enable_skills: bool = False,
    tools_cache: list | None = None,
    llm_responses: list | None = None,
    prepare_skills_return=None,
    prepare_skills_raises: Exception | None = None,
):
    """Return a dict of context-manager patches and the mock LLM."""
    if tools_cache is None:
        tools_cache = _make_tools_cache()
    if llm_responses is None:
        llm_responses = [_llm_no_tools_response()]

    mock_llm = MagicMock()
    mock_llm.get_completion = AsyncMock(side_effect=llm_responses)

    patches = {
        "settings": patch(_P_SETTINGS, **{
            "heartbeat_user_id": "test-user",
            "enable_skills_v2": enable_skills,
        }),
        "llm": patch(_P_LLM, return_value=mock_llm),
        "tools_cache": patch(_P_TOOLS_CACHE, tools_cache),
        "init_cache": patch(_P_INIT_CACHE, new_callable=AsyncMock),
        "execute_tool": patch(_P_EXEC_TOOL, new_callable=AsyncMock),
    }

    if enable_skills:
        mock_prepare = AsyncMock()
        if prepare_skills_raises:
            mock_prepare.side_effect = prepare_skills_raises
        elif prepare_skills_return:
            mock_prepare.return_value = prepare_skills_return
        else:
            from app.routers.chat import ChatRequestContext
            mock_prepare.return_value = ("", ChatRequestContext())
        patches["prepare_skills"] = patch(_P_PREPARE, mock_prepare)
        patches["handle_read"] = patch(_P_HANDLE_READ, new_callable=AsyncMock)
        patches["get_read_tool"] = patch(
            _P_GET_READ_TOOL, return_value=_make_tool_def("read_skill"),
        )

    return patches, mock_llm


# ─────────────────────────────────────────────────────────────────────────────
# Test 1: Skills disabled path
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_skills_disabled_no_prepare_call():
    """When enable_skills_v2=False, prepare_skills_for_request is not called and read_skill is absent."""
    patches, mock_llm = _patch_coordinator_deps(enable_skills=False)
    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    with patches["settings"], patches["llm"], patches["tools_cache"], \
         patches["init_cache"], patches["execute_tool"]:
        text, tc, nc, _tl = await svc._run_coordinator("Check email", now)

    assert text == "HEARTBEAT_OK"
    call_args = mock_llm.get_completion.call_args
    tools_sent = call_args.kwargs.get("tools", call_args[1].get("tools", []))
    tool_names = {t["function"]["name"] for t in tools_sent}
    assert "read_skill" not in tool_names


# ─────────────────────────────────────────────────────────────────────────────
# Test 2: Skills enabled, no match
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_skills_enabled_no_match():
    """Skills enabled but prepare returns empty context — heartbeat uses base allowlist + read_skill."""
    from app.routers.chat import ChatRequestContext
    patches, mock_llm = _patch_coordinator_deps(
        enable_skills=True,
        prepare_skills_return=("", ChatRequestContext()),
    )
    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    with patches["settings"], patches["llm"], patches["tools_cache"], \
         patches["init_cache"], patches["execute_tool"], \
         patches["prepare_skills"], patches["handle_read"], patches["get_read_tool"]:
        text, tc, nc, _tl = await svc._run_coordinator("Check email", now)

    assert text == "HEARTBEAT_OK"
    call_args = mock_llm.get_completion.call_args
    tools_sent = call_args.kwargs.get("tools", call_args[1].get("tools", []))
    tool_names = {t["function"]["name"] for t in tools_sent}
    assert "read_skill" in tool_names


# ─────────────────────────────────────────────────────────────────────────────
# Test 3: read_skill interception routes through handle_read_skill
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_read_skill_interception():
    """read_skill tool call routes through handle_read_skill, not execute_tool_call."""
    from app.routers.chat import ChatRequestContext

    ctx = ChatRequestContext(available_skills=["price-monitor"])
    partitioned = _FakePartitionedSkills()
    ctx.partitioned_skills = partitioned

    tc_read = _FakeToolCall(
        id="tc-rs-1",
        function=_FakeFunction(name="read_skill", arguments='{"skill_name":"price-monitor"}'),
    )

    patches, mock_llm = _patch_coordinator_deps(
        enable_skills=True,
        prepare_skills_return=("Some skill context", ctx),
        llm_responses=[
            _llm_tool_response([tc_read]),
            _llm_no_tools_response("Done"),
        ],
    )

    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    with patches["settings"], patches["llm"], patches["tools_cache"], \
         patches["init_cache"], patches["execute_tool"] as mock_exec, \
         patches["prepare_skills"], patches["handle_read"] as mock_handle, \
         patches["get_read_tool"]:
        mock_handle.return_value = {"success": True, "content": "Skill loaded"}
        text, tc, nc, _tl = await svc._run_coordinator("Check prices", now)

    mock_handle.assert_awaited_once_with("price-monitor", ctx)
    mock_exec.assert_not_awaited()
    assert tc == 1


# ─────────────────────────────────────────────────────────────────────────────
# Test 4: read_skill arg fallback ({"name": ...} instead of {"skill_name": ...})
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_read_skill_arg_fallback():
    """Tool call with {"name": "my-skill"} instead of {"skill_name": "my-skill"} still works."""
    from app.routers.chat import ChatRequestContext

    ctx = ChatRequestContext(available_skills=["my-skill"])
    ctx.partitioned_skills = _FakePartitionedSkills()

    tc_read = _FakeToolCall(
        id="tc-rs-2",
        function=_FakeFunction(name="read_skill", arguments='{"name":"my-skill"}'),
    )

    patches, mock_llm = _patch_coordinator_deps(
        enable_skills=True,
        prepare_skills_return=("ctx", ctx),
        llm_responses=[
            _llm_tool_response([tc_read]),
            _llm_no_tools_response("OK"),
        ],
    )

    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    with patches["settings"], patches["llm"], patches["tools_cache"], \
         patches["init_cache"], patches["execute_tool"], \
         patches["prepare_skills"], patches["handle_read"] as mock_handle, \
         patches["get_read_tool"]:
        mock_handle.return_value = {"success": True, "content": "Loaded"}
        await svc._run_coordinator("Task", now)

    mock_handle.assert_awaited_once_with("my-skill", ctx)


# ─────────────────────────────────────────────────────────────────────────────
# Test 5: Skills prep failure — heartbeat continues
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_skills_prep_failure_continues():
    """If prepare_skills_for_request raises, heartbeat continues with empty skill context."""
    patches, mock_llm = _patch_coordinator_deps(
        enable_skills=True,
        prepare_skills_raises=RuntimeError("DB connection failed"),
    )

    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    with patches["settings"], patches["llm"], patches["tools_cache"], \
         patches["init_cache"], patches["execute_tool"], \
         patches["prepare_skills"], patches["handle_read"], patches["get_read_tool"]:
        text, tc, nc, _tl = await svc._run_coordinator("Check mail", now)

    assert text == "HEARTBEAT_OK"
    call_args = mock_llm.get_completion.call_args
    messages = call_args.kwargs.get("messages", call_args[1].get("messages", []))
    system_msgs = [m for m in messages if m["role"] == "system"]
    assert len(system_msgs) == 1  # only the base system prompt


# ─────────────────────────────────────────────────────────────────────────────
# Test 6: Permission boundary — inject skill narrows allowlist
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_permission_boundary_inject_skill_narrows():
    """Inject skill with allowed_tools narrows heartbeat allowlist; infrastructure tools preserved."""
    from app.routers.chat import ChatRequestContext

    inject_skill = _FakeSelectedSkill(
        name="price-monitor",
        allowed_tools=["search_web", "some_other_tool"],
    )
    partitioned = _FakePartitionedSkills(inject=[inject_skill])
    ctx = ChatRequestContext(
        available_skills=[],
        partitioned_skills=partitioned,
        skill_context="price monitoring context",
    )

    patches, mock_llm = _patch_coordinator_deps(
        enable_skills=True,
        prepare_skills_return=("price monitoring context", ctx),
    )

    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    with patches["settings"], patches["llm"], patches["tools_cache"], \
         patches["init_cache"], patches["execute_tool"], \
         patches["prepare_skills"], patches["handle_read"], patches["get_read_tool"]:
        await svc._run_coordinator("Check prices", now)

    call_args = mock_llm.get_completion.call_args
    tools_sent = call_args.kwargs.get("tools", call_args[1].get("tools", []))
    tool_names = {t["function"]["name"] for t in tools_sent}

    # search_web is in both HEARTBEAT_ALLOWED_TOOLS and inject's allowed_tools → present
    assert "search_web" in tool_names
    # some_other_tool is in inject's allowed_tools but NOT in HEARTBEAT_ALLOWED_TOOLS → absent
    assert "some_other_tool" not in tool_names
    # Infrastructure tools always present
    assert "send_notification" in tool_names
    assert "read_skill" in tool_names
    # gcloud tools NOT in inject hints → dropped by intersection
    assert "gcloud_gmail_search_messages" not in tool_names


# ─────────────────────────────────────────────────────────────────────────────
# Test 7: Cold cache — initialize_tools_cache runs
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cold_cache_initializes_failure_path():
    """When _TOOLS_CACHE is empty and init fails to populate, RuntimeError raised."""
    from app.routers.chat import ChatRequestContext

    mock_llm = MagicMock()
    mock_llm.get_completion = AsyncMock(return_value=_llm_no_tools_response())
    mock_prepare = AsyncMock(return_value=("", ChatRequestContext()))

    init_called = False

    async def mock_init_noop():
        nonlocal init_called
        init_called = True
        # Does NOT populate cache — simulates failed initialization

    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    with patch(_P_SETTINGS, heartbeat_user_id="test-user", enable_skills_v2=True), \
         patch(_P_LLM, return_value=mock_llm), \
         patch(_P_TOOLS_CACHE, []), \
         patch(_P_INIT_CACHE, AsyncMock(side_effect=mock_init_noop)), \
         patch(_P_EXEC_TOOL, new_callable=AsyncMock), \
         patch(_P_PREPARE, mock_prepare), \
         patch(_P_HANDLE_READ, new_callable=AsyncMock), \
         patch(_P_GET_READ_TOOL, return_value=_make_tool_def("read_skill")):
        with pytest.raises(RuntimeError, match="Tool cache unavailable"):
            await svc._run_coordinator("Check email", now)

    assert init_called


@pytest.mark.asyncio
async def test_cold_cache_initializes_success_path():
    """When _TOOLS_CACHE is empty, init populates it and coordinator proceeds normally."""
    import app.routers.chat as chat_module
    from app.routers.chat import ChatRequestContext

    mock_llm = MagicMock()
    mock_llm.get_completion = AsyncMock(return_value=_llm_no_tools_response())
    mock_prepare = AsyncMock(return_value=("", ChatRequestContext()))
    full_cache = _make_tools_cache()

    async def mock_init_populates():
        # Simulate initialize_tools_cache filling the module-level list
        chat_module._TOOLS_CACHE.extend(full_cache)

    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    # Start with empty list that init will mutate in-place
    empty_cache: list = []

    with patch(_P_SETTINGS, heartbeat_user_id="test-user", enable_skills_v2=True), \
         patch(_P_LLM, return_value=mock_llm), \
         patch.object(chat_module, "_TOOLS_CACHE", empty_cache), \
         patch(_P_INIT_CACHE, AsyncMock(side_effect=mock_init_populates)), \
         patch(_P_EXEC_TOOL, new_callable=AsyncMock), \
         patch(_P_PREPARE, mock_prepare), \
         patch(_P_HANDLE_READ, new_callable=AsyncMock), \
         patch(_P_GET_READ_TOOL, return_value=_make_tool_def("read_skill")):
        text, tc, nc, _tl = await svc._run_coordinator("Check email", now)

    assert text == "HEARTBEAT_OK"
    # read_skill should be present since skills v2 is on
    call_args = mock_llm.get_completion.call_args
    tools_sent = call_args.kwargs.get("tools", call_args[1].get("tools", []))
    tool_names = {t["function"]["name"] for t in tools_sent}
    assert "read_skill" in tool_names


# ─────────────────────────────────────────────────────────────────────────────
# Test 8: No conversation side effects
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_no_conversation_side_effects():
    """Heartbeat _run_coordinator never calls get_db_session or writes to conversations/messages."""
    patches, mock_llm = _patch_coordinator_deps(enable_skills=False)
    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    with patches["settings"], patches["llm"], patches["tools_cache"], \
         patches["init_cache"], patches["execute_tool"], \
         patch("app.services.heartbeat_service.get_db_session") as mock_db:
        text, tc, nc, _tl = await svc._run_coordinator("Check email", now)

    # get_db_session must never be called inside _run_coordinator
    mock_db.assert_not_called()

    # Only in-memory message roles
    call_args = mock_llm.get_completion.call_args
    messages = call_args.kwargs.get("messages", call_args[1].get("messages", []))
    for msg in messages:
        assert msg["role"] in ("system", "user", "assistant", "tool")

    assert text == "HEARTBEAT_OK"
    assert tc == 0
    assert nc == 0


@pytest.mark.asyncio
async def test_no_conversation_side_effects_with_tool_calls():
    """Even when tools execute, _run_coordinator never touches the DB directly."""
    from app.routers.chat import ChatRequestContext

    tc_search = _FakeToolCall(
        id="tc-sw-1",
        function=_FakeFunction(name="search_web", arguments='{"query":"test"}'),
    )

    patches, mock_llm = _patch_coordinator_deps(
        enable_skills=True,
        prepare_skills_return=("ctx", ChatRequestContext()),
        llm_responses=[
            _llm_tool_response([tc_search]),
            _llm_no_tools_response("HEARTBEAT_OK"),
        ],
    )

    svc = HeartbeatService()
    now = datetime(2025, 6, 15, 12, 0, tzinfo=ET)

    with patches["settings"], patches["llm"], patches["tools_cache"], \
         patches["init_cache"], patches["execute_tool"] as mock_exec, \
         patches["prepare_skills"], patches["handle_read"], patches["get_read_tool"], \
         patch("app.services.heartbeat_service.get_db_session") as mock_db:
        mock_exec.return_value = {"success": True, "content": "results"}
        text, tc, nc, _tl = await svc._run_coordinator("Check web", now)

    mock_db.assert_not_called()
    mock_exec.assert_awaited_once()
    assert tc == 1
