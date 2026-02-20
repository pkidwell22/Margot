"""Tests for browser modal-state recovery in BrowserAgent."""

from pathlib import Path
from typing import Any, cast

import pytest

from app.services.browser_control.agent import BrowserAgent


class _FakePlaywright:
    def __init__(self, behavior):
        self.behavior = behavior
        self.calls = []

    async def call_tool(self, tool_name, params, timeout=None):
        self.calls.append((tool_name, params))
        handler = self.behavior.get(tool_name)
        if handler is None:
            return {"success": True, "content": "ok"}
        return handler(params)


@pytest.mark.asyncio
async def test_modal_recovery_uses_file_upload(monkeypatch, tmp_path: Path):
    """Resume upload modal should recover via browser_file_upload."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    resume_path = tmp_path / "resume.pdf"
    resume_path.write_text("fake-pdf-content")

    fake = _FakePlaywright(
        {
            "browser_click": lambda _params: {
                "success": True,
                "content": (
                    '### Error\nError: Tool "browser_click" does not handle the modal state.'
                ),
            },
            "browser_file_upload": lambda params: {
                "success": True,
                "content": f"uploaded {params.get('paths', [])}",
            },
        }
    )

    agent = BrowserAgent(max_steps=5, enable_memory=False)
    agent.playwright = cast(Any, fake)
    agent._active_context = {"resume_path": str(resume_path)}

    result = await agent._execute_tool("browser_click", {"ref": "e99"})

    assert result["success"] is True
    assert result["modal_recovery"] == "browser_file_upload"
    assert fake.calls[0][0] == "browser_click"
    assert fake.calls[1][0] == "browser_file_upload"
    assert fake.calls[1][1]["paths"] == [str(resume_path)]


@pytest.mark.asyncio
async def test_modal_recovery_falls_back_to_handle_dialog(monkeypatch):
    """Non-file modal should recover via browser_handle_dialog."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    fake = _FakePlaywright(
        {
            "browser_click": lambda _params: {
                "success": True,
                "content": (
                    '### Error\nError: Tool "browser_click" does not handle the modal state.'
                ),
            },
            "browser_file_upload": lambda _params: {
                "success": True,
                "content": (
                    "### Error\nError: synthetic upload recovery failure for test"
                ),
            },
            "browser_handle_dialog": lambda _params: {
                "success": True,
                "content": "dialog accepted",
            },
        }
    )

    agent = BrowserAgent(max_steps=5, enable_memory=False)
    agent.playwright = cast(Any, fake)
    agent._active_context = {}

    result = await agent._execute_tool("browser_click", {"ref": "e11"})

    assert result["success"] is True
    assert result["modal_recovery"] == "browser_handle_dialog"
    assert fake.calls[0][0] == "browser_click"
    assert fake.calls[1][0] == "browser_file_upload"
    assert fake.calls[2][0] == "browser_handle_dialog"


@pytest.mark.asyncio
async def test_modal_recovery_cancels_file_chooser_when_resume_unknown(monkeypatch):
    """Modal-state recovery should cancel a file chooser when path is unknown."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    fake = _FakePlaywright(
        {
            "browser_click": lambda _params: {
                "success": True,
                "content": (
                    '### Error\nError: Tool "browser_click" does not handle the modal state.'
                ),
            },
            "browser_file_upload": lambda params: {
                "success": True,
                "content": f"upload/cancel {params}",
            },
        }
    )

    agent = BrowserAgent(max_steps=5, enable_memory=False)
    agent.playwright = cast(Any, fake)
    agent._active_context = {}

    result = await agent._execute_tool("browser_click", {"ref": "e17"})

    assert result["success"] is True
    assert result["modal_recovery"] == "browser_file_upload_cancel"
    assert fake.calls[0][0] == "browser_click"
    assert fake.calls[1][0] == "browser_file_upload"
    assert fake.calls[1][1] == {}


@pytest.mark.asyncio
async def test_modal_recovery_retries_click_after_clearing_modal(monkeypatch):
    """After modal recovery, the original click should be retried once."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    click_calls = {"count": 0}

    def click_behavior(_params):
        click_calls["count"] += 1
        if click_calls["count"] == 1:
            return {
                "success": True,
                "content": (
                    '### Error\nError: Tool "browser_click" does not handle the modal state.'
                ),
            }
        return {"success": True, "content": "clicked"}

    fake = _FakePlaywright(
        {
            "browser_click": click_behavior,
            "browser_file_upload": lambda _params: {
                "success": True,
                "content": "cancelled chooser",
            },
        }
    )

    agent = BrowserAgent(max_steps=5, enable_memory=False)
    agent.playwright = cast(Any, fake)
    agent._active_context = {}

    result = await agent._execute_tool("browser_click", {"ref": "e33"})

    assert result["success"] is True
    assert result["retried_action"] is True
    assert result["modal_recovery"] == "browser_file_upload_cancel"
    assert fake.calls[0][0] == "browser_click"
    assert fake.calls[1][0] == "browser_file_upload"
    assert fake.calls[2][0] == "browser_click"


@pytest.mark.asyncio
async def test_browser_file_upload_infers_resume_path(monkeypatch, tmp_path: Path):
    """browser_file_upload should normalize params and inject resume path."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    resume_path = tmp_path / "resume.pdf"
    resume_path.write_text("resume")

    fake = _FakePlaywright(
        {
            "browser_file_upload": lambda params: {
                "success": True,
                "content": f"uploaded {params.get('paths', [])}",
            }
        }
    )

    agent = BrowserAgent(max_steps=5, enable_memory=False)
    agent.playwright = cast(Any, fake)
    agent._active_context = {"resume_path": str(resume_path)}

    result = await agent._execute_tool(
        "browser_file_upload", {"ref": "upload-input", "element": "Upload resume"}
    )

    assert result["success"] is True
    assert fake.calls[0][0] == "browser_file_upload"
    assert fake.calls[0][1] == {"paths": [str(resume_path)]}


@pytest.mark.asyncio
async def test_browser_file_upload_requires_valid_path(monkeypatch):
    """browser_file_upload should fail fast when no path can be resolved."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    fake = _FakePlaywright({"browser_file_upload": lambda _params: {"success": True}})

    agent = BrowserAgent(max_steps=5, enable_memory=False)
    agent.playwright = cast(Any, fake)
    agent._active_context = {}

    result = await agent._execute_tool("browser_file_upload", {"ref": "upload-input"})

    assert result["success"] is False
    assert "requires a valid local file path" in result["error"]
    assert fake.calls == []


def test_extract_resume_path_from_task_with_spaces(tmp_path: Path):
    """Resume path extraction should handle absolute paths with spaces."""
    folder = tmp_path / "February 2026"
    folder.mkdir()
    resume = folder / "February-2026-upwork.docx.pdf"
    resume.write_text("resume")

    task = f"Apply to this Upwork job. My resume is here: {resume}"

    extracted = BrowserAgent._extract_resume_path_from_task(task)
    assert extracted == str(resume)
