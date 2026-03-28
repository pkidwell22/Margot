"""Compatibility/fallback Google runtime implementations.

- SubprocessGoogleRuntime: wraps GoogleCloudMCPClient for subprocess execution
- ShadowGoogleRuntime: dual-run telemetry for migration validation (dormant)

The canonical runtime is DirectGoogleRuntime in runtime.py.
These implementations are wired as safety-net infrastructure and are not
the preferred direction for new workflow design.
"""

import asyncio
import logging
import time
from typing import Optional

from app.services.google_cloud.runtime import (
    MUTATING_TOOLS,
    DirectGoogleRuntime,
    _strip_gcloud_prefix,
)

logger = logging.getLogger(__name__)


class SubprocessGoogleRuntime:
    """Wraps the existing GoogleCloudMCPClient as a GoogleToolRuntime."""

    async def list_tools_for_llm(self) -> list[dict]:
        from app.mcp.google_cloud_client import get_google_cloud_client
        from app.services.google_cloud.tool_definitions import BANNED_TOOLS

        client = await get_google_cloud_client()
        all_tools = client.get_tools_for_llm()
        return [
            t
            for t in all_tools
            if t["function"]["name"].removeprefix("gcloud_") not in BANNED_TOOLS
        ]

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict,
        user_id: str,
        connection_id: Optional[str] = None,
    ) -> dict:
        from app.mcp.google_cloud_client import get_google_cloud_client

        client = await get_google_cloud_client()
        enhanced_args = {**arguments}
        if user_id:
            enhanced_args["user_id"] = user_id
        if connection_id:
            enhanced_args["connection_id"] = connection_id
        return await client.call_tool(tool_name, enhanced_args)


class ShadowGoogleRuntime:
    """Runs both subprocess and direct, serves subprocess result, logs comparison.

    Safety: mutating tools are NOT dual-run — only subprocess executes.
    """

    def __init__(
        self,
        subprocess_rt: SubprocessGoogleRuntime,
        direct_rt: DirectGoogleRuntime,
    ):
        self._subprocess = subprocess_rt
        self._direct = direct_rt

    async def list_tools_for_llm(self) -> list[dict]:
        return await self._subprocess.list_tools_for_llm()

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict,
        user_id: str,
        connection_id: Optional[str] = None,
    ) -> dict:
        bare_name = _strip_gcloud_prefix(tool_name)

        # Always run subprocess (source of truth)
        sub_start = time.monotonic()
        subprocess_result = await self._subprocess.call_tool(
            tool_name, arguments, user_id, connection_id
        )
        sub_ms = int((time.monotonic() - sub_start) * 1000)

        # Skip direct path for mutating tools (prevent duplicate side effects)
        if bare_name in MUTATING_TOOLS:
            logger.info(
                "[SHADOW_SKIP] tool=%s reason=mutating",
                tool_name,
                extra={"tool": tool_name, "mode": "shadow", "skip_reason": "mutating"},
            )
            return subprocess_result

        # Skip if tool not yet registered in direct mode
        if bare_name not in self._direct._handlers:
            return subprocess_result

        # Run direct path for comparison (fire-and-forget style with timeout)
        try:
            dir_start = time.monotonic()
            direct_result = await asyncio.wait_for(
                self._direct.call_tool(tool_name, arguments, user_id, connection_id),
                timeout=30.0,
            )
            dir_ms = int((time.monotonic() - dir_start) * 1000)
            self._log_comparison(
                tool_name, subprocess_result, direct_result, sub_ms, dir_ms
            )
        except asyncio.TimeoutError:
            logger.warning(
                "[SHADOW] direct mode timed out for %s",
                tool_name,
                extra={"tool": tool_name, "mode": "shadow", "error": "timeout"},
            )
        except Exception as e:
            logger.warning(
                "[SHADOW] direct mode failed for %s: %s",
                tool_name,
                e,
                extra={"tool": tool_name, "mode": "shadow", "error": str(e)},
            )

        return subprocess_result

    def _log_comparison(
        self,
        tool_name: str,
        sub_result: dict,
        dir_result: dict,
        sub_ms: int,
        dir_ms: int,
    ):
        """Log structured comparison between subprocess and direct results."""
        from app.services.google_cloud.shadow_comparator import compare_results

        compare_results(tool_name, sub_result, dir_result, sub_ms, dir_ms)
