"""
Browser tool adapter for Browser Agent v2.

Normalizes Playwright MCP tool calls and enforces selector schema.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional

from app.mcp.playwright_client import get_playwright_client, PlaywrightMCPClient
from app.services.browser_v2.core.types import Selector


class ToolErrorType(str, Enum):
    TIMEOUT = "timeout"
    INVALID_INPUT = "invalid_input"
    TOOL_NOT_FOUND = "tool_not_found"
    UNAVAILABLE = "unavailable"
    TOOL_ERROR = "tool_error"
    UNKNOWN = "unknown"


@dataclass
class ToolResult:
    success: bool
    content: Optional[Any] = None
    error: Optional[str] = None
    error_type: Optional[ToolErrorType] = None
    raw: Optional[Dict[str, Any]] = None
    duration_ms: Optional[int] = None


@dataclass
class AdapterConfig:
    timeout_seconds: float = 20.0
    retries: int = 1
    use_cdp: bool = True
    allow_role_name_fallback: bool = True
    allow_css: bool = True


class BrowserToolAdapter:
    """Normalize browser tool calls with validation and timeouts."""

    def __init__(
        self,
        client: Optional[PlaywrightMCPClient] = None,
        config: Optional[AdapterConfig] = None,
    ) -> None:
        self._client = client
        self.config = config or AdapterConfig()
        self._tab_list_tool: Optional[str] = None
        self._tab_select_tool: Optional[str] = None

    async def _ensure_client(self) -> PlaywrightMCPClient:
        if self._client is None:
            self._client = await get_playwright_client(use_cdp=self.config.use_cdp)
        return self._client

    async def snapshot(self) -> ToolResult:
        return await self._call_tool("browser_snapshot", {})

    async def screenshot(self) -> ToolResult:
        return await self._call_tool("browser_screenshot", {})

    async def navigate(self, url: str) -> ToolResult:
        if not url:
            return ToolResult(
                success=False,
                error="url is required",
                error_type=ToolErrorType.INVALID_INPUT,
            )
        return await self._call_tool("browser_navigate", {"url": url})

    async def click(self, selector: Selector, element: Optional[str] = None) -> ToolResult:
        try:
            selector.validate()
        except ValueError as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                error_type=ToolErrorType.INVALID_INPUT,
            )

        ref, element_value = self._selector_to_params(selector)
        params: Dict[str, Any] = {}
        if ref:
            params["ref"] = ref
        if element_value:
            params["element"] = element_value
        if element and "element" not in params:
            params["element"] = element

        if not params:
            return ToolResult(
                success=False,
                error="click requires selector or element",
                error_type=ToolErrorType.INVALID_INPUT,
            )

        return await self._call_tool("browser_click", params)

    async def type(self, selector: Selector, text: str, element: Optional[str] = None) -> ToolResult:
        if not text:
            return ToolResult(
                success=False,
                error="text is required",
                error_type=ToolErrorType.INVALID_INPUT,
            )

        try:
            selector.validate()
        except ValueError as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                error_type=ToolErrorType.INVALID_INPUT,
            )

        ref, element_value = self._selector_to_params(selector)
        params: Dict[str, Any] = {"text": text}
        if ref:
            params["ref"] = ref
        if element_value:
            params["element"] = element_value
        if element and "element" not in params:
            params["element"] = element

        return await self._call_tool("browser_type", params)

    async def press_key(self, key: str) -> ToolResult:
        if not key:
            return ToolResult(
                success=False,
                error="key is required",
                error_type=ToolErrorType.INVALID_INPUT,
            )
        return await self._call_tool("browser_press_key", {"key": key})

    async def select_option(
        self,
        selector: Selector,
        values: list[str],
        element: Optional[str] = None,
    ) -> ToolResult:
        if not values:
            return ToolResult(
                success=False,
                error="values is required",
                error_type=ToolErrorType.INVALID_INPUT,
            )

        try:
            selector.validate()
        except ValueError as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                error_type=ToolErrorType.INVALID_INPUT,
            )

        ref, element_value = self._selector_to_params(selector)
        params: Dict[str, Any] = {"values": values}
        if ref:
            params["ref"] = ref
        if element_value:
            params["element"] = element_value
        if element and "element" not in params:
            params["element"] = element

        return await self._call_tool("browser_select_option", params)

    async def tab_list(self) -> ToolResult:
        tool_name = await self._resolve_tab_list_tool()
        if tool_name == "browser_tabs":
            result = await self._call_tool(tool_name, {"action": "list"})
        else:
            result = await self._call_tool(tool_name, {})

        if result.error_type == ToolErrorType.TOOL_NOT_FOUND:
            result = await self._call_tool("browser_tabs", {"action": "list"})
            self._tab_list_tool = "browser_tabs"

        return result

    async def tab_select(self, index: int) -> ToolResult:
        if index < 0:
            return ToolResult(
                success=False,
                error="index must be >= 0",
                error_type=ToolErrorType.INVALID_INPUT,
            )
        tool_name = await self._resolve_tab_select_tool()
        if tool_name == "browser_tabs":
            result = await self._call_tool(tool_name, {"action": "select", "index": index})
        else:
            result = await self._call_tool(tool_name, {"index": index})

        if result.error_type == ToolErrorType.TOOL_NOT_FOUND:
            result = await self._call_tool("browser_tabs", {"action": "select", "index": index})
            self._tab_select_tool = "browser_tabs"

        return result

    def _selector_to_params(self, selector: Selector) -> tuple[Optional[str], Optional[str]]:
        """Map selector to ref/element parameters."""
        if selector.ref:
            return selector.ref, None

        if selector.role and selector.name:
            if not self.config.allow_role_name_fallback:
                raise ValueError("role+name selector not allowed in strict mode")
            # Degrade to visible name. Role is logged by caller if needed.
            return None, selector.name

        if selector.css:
            if not self.config.allow_css:
                raise ValueError("css selector not allowed in strict mode")
            return None, selector.css

        return None, None

    async def _resolve_tab_list_tool(self) -> str:
        if self._tab_list_tool:
            return self._tab_list_tool

        client = await self._ensure_client()
        tool_names = {tool.get("name") for tool in getattr(client, "available_tools", [])}

        if "browser_tab_list" in tool_names:
            self._tab_list_tool = "browser_tab_list"
        elif "tab_list" in tool_names:
            self._tab_list_tool = "tab_list"
        else:
            self._tab_list_tool = "browser_tabs"

        return self._tab_list_tool

    async def _resolve_tab_select_tool(self) -> str:
        if self._tab_select_tool:
            return self._tab_select_tool

        client = await self._ensure_client()
        tool_names = {tool.get("name") for tool in getattr(client, "available_tools", [])}

        if "browser_tab_select" in tool_names:
            self._tab_select_tool = "browser_tab_select"
        elif "tab_select" in tool_names:
            self._tab_select_tool = "tab_select"
        else:
            self._tab_select_tool = "browser_tabs"

        return self._tab_select_tool

    async def _call_tool(self, tool_name: str, params: Dict[str, Any]) -> ToolResult:
        client = await self._ensure_client()
        attempts = max(1, self.config.retries + 1)
        last_error: Optional[ToolResult] = None

        for _ in range(attempts):
            start = time.time()
            try:
                response = await asyncio.wait_for(
                    client.call_tool(tool_name, params),
                    timeout=self.config.timeout_seconds,
                )
                duration_ms = int((time.time() - start) * 1000)

                if response.get("success"):
                    return ToolResult(
                        success=True,
                        content=response.get("content"),
                        raw=response,
                        duration_ms=duration_ms,
                    )

                error_text = response.get("error") or "Tool call failed"
                error_type = self._classify_error(error_text)

                last_error = ToolResult(
                    success=False,
                    error=error_text,
                    error_type=error_type,
                    raw=response,
                    duration_ms=duration_ms,
                )

                # Retry only on timeouts/unavailable errors
                if error_type not in (ToolErrorType.TIMEOUT, ToolErrorType.UNAVAILABLE):
                    break

            except asyncio.TimeoutError:
                last_error = ToolResult(
                    success=False,
                    error=f"Timeout calling {tool_name}",
                    error_type=ToolErrorType.TIMEOUT,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = ToolResult(
                    success=False,
                    error=str(exc),
                    error_type=ToolErrorType.UNKNOWN,
                )
                break

        return last_error or ToolResult(
            success=False,
            error="Tool call failed",
            error_type=ToolErrorType.UNKNOWN,
        )

    def _classify_error(self, error_text: str) -> ToolErrorType:
        normalized = error_text.lower()

        if "timeout" in normalized:
            return ToolErrorType.TIMEOUT
        if "required" in normalized or "invalid" in normalized or "validation" in normalized:
            return ToolErrorType.INVALID_INPUT
        if "not found" in normalized or "unknown tool" in normalized:
            return ToolErrorType.TOOL_NOT_FOUND
        if "not initialized" in normalized or "unavailable" in normalized:
            return ToolErrorType.UNAVAILABLE
        if "error" in normalized:
            return ToolErrorType.TOOL_ERROR

        return ToolErrorType.UNKNOWN
