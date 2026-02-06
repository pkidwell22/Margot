import pytest

from app.services.browser_control.tools import execute_internal_tool


class _MockFileHandler:
    def __init__(self):
        self.last_write = None
        self._existing = ""

    async def read_document_text(self, file_path: str):
        return self._existing

    async def write_document_text(self, file_path: str, content: str):
        self.last_write = {"path": file_path, "content": content}
        self._existing = content
        return {
            "success": True,
            "path": file_path,
            "bytes_written": len(content),
        }


@pytest.mark.asyncio
async def test_write_local_file_allows_tmp_paths():
    file_handler = _MockFileHandler()

    result = await execute_internal_tool(
        tool_name="write_local_file",
        params={
            "path": "/tmp/margot_pagespeed_run.json",
            "content": '{"url":"https://example.com","mobile":71}',
            "append": False,
        },
        file_handler=file_handler,
    )

    assert result["success"] is True
    assert result["path"].startswith("/tmp/")
    assert file_handler.last_write is not None


@pytest.mark.asyncio
async def test_write_local_file_blocks_non_tmp_paths():
    file_handler = _MockFileHandler()

    result = await execute_internal_tool(
        tool_name="write_local_file",
        params={
            "path": "/Users/user/Desktop/not-temp.json",
            "content": "test",
        },
        file_handler=file_handler,
    )

    assert result["success"] is False
    assert "only allows temporary paths" in result["error"]


@pytest.mark.asyncio
async def test_write_local_file_append_mode():
    file_handler = _MockFileHandler()
    file_handler._existing = "line1\n"

    result = await execute_internal_tool(
        tool_name="write_local_file",
        params={
            "path": "/tmp/margot_pagespeed_run.json",
            "content": "line2\n",
            "append": True,
        },
        file_handler=file_handler,
    )

    assert result["success"] is True
    assert file_handler.last_write is not None
    assert file_handler.last_write["content"] == "line1\nline2\n"
