"""
Verification engine for Browser Agent v2.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Optional, Tuple

from app.services.browser_v2.core.state import BrowserState, ModalState
from app.services.browser_v2.core.failures import FailureReason
from app.services.browser_v2.tools.adapter import BrowserToolAdapter, ToolResult


@dataclass
class VerificationResult:
    verified: bool
    assumed: bool
    changed: bool
    details: str
    failure_reason: Optional[FailureReason] = None
    recommendation: Optional[str] = None


@dataclass
class VerifierConfig:
    diff_threshold: float = 0.02
    max_snapshot_chars: int = 8000


class BrowserVerifier:
    """Verify browser actions and step success criteria."""

    def __init__(self, adapter: BrowserToolAdapter, config: Optional[VerifierConfig] = None):
        self.adapter = adapter
        self.config = config or VerifierConfig()

    async def capture_state(self) -> Tuple[BrowserState, str]:
        snapshot_result = await self.adapter.snapshot()
        content = self._extract_snapshot(snapshot_result)
        snapshot_hash = self._hash_snapshot(content)
        url = self._extract_url(content)

        state = BrowserState(
            url=url or "unknown",
            snapshot_hash=snapshot_hash,
            modal=self._detect_modal(content),
        )
        return state, content

    def verify_action(
        self,
        action: str,
        before: BrowserState,
        after: BrowserState,
        tool_result: Optional[ToolResult] = None,
    ) -> VerificationResult:
        """Verify an action result using URL and snapshot signals."""
        if tool_result and not tool_result.success:
            return VerificationResult(
                verified=False,
                assumed=False,
                changed=False,
                details=tool_result.error or "Tool failed",
                failure_reason=FailureReason.UNKNOWN,
                recommendation="Retry or use alternate selector",
            )

        url_changed = before.url != after.url
        snapshot_changed = before.snapshot_hash != after.snapshot_hash

        if action == "navigate":
            if url_changed:
                return VerificationResult(
                    verified=True,
                    assumed=False,
                    changed=True,
                    details=f"URL changed to {after.url}",
                )
            return VerificationResult(
                verified=False,
                assumed=False,
                changed=False,
                details="URL did not change after navigation",
                failure_reason=FailureReason.NO_STATE_CHANGE,
                recommendation="Retry navigation or check URL",
            )

        if action in ("click", "press_key", "type", "select_option"):
            if url_changed or snapshot_changed:
                return VerificationResult(
                    verified=True,
                    assumed=False,
                    changed=True,
                    details="Page content changed",
                )
            if self._is_input_action(action):
                return VerificationResult(
                    verified=True,
                    assumed=True,
                    changed=False,
                    details="Input action assumed (no visible change)",
                )
            return VerificationResult(
                verified=False,
                assumed=False,
                changed=False,
                details="No observable change after action",
                failure_reason=FailureReason.NO_STATE_CHANGE,
                recommendation="Try alternate selector or replan",
            )

        return VerificationResult(
            verified=True,
            assumed=False,
            changed=snapshot_changed or url_changed,
            details="No specific verification rule",
        )

    def verify_step_success(
        self,
        snapshot_text: str,
        success_criteria: Optional[str],
    ) -> VerificationResult:
        if not success_criteria:
            return VerificationResult(
                verified=True,
                assumed=True,
                changed=False,
                details="No success criteria provided",
            )

        criteria = success_criteria.lower().strip()
        content = (snapshot_text or "").lower()

        if criteria and criteria in content:
            return VerificationResult(
                verified=True,
                assumed=False,
                changed=True,
                details="Success criteria matched in snapshot",
            )

        return VerificationResult(
            verified=False,
            assumed=False,
            changed=False,
            details="Success criteria not met",
            failure_reason=FailureReason.NO_STATE_CHANGE,
            recommendation="Continue to next action",
        )

    def _extract_snapshot(self, result: ToolResult) -> str:
        if not result or not result.success:
            return ""
        content = result.content
        if isinstance(content, str):
            return content[: self.config.max_snapshot_chars]
        return str(content)[: self.config.max_snapshot_chars]

    def _hash_snapshot(self, content: str) -> str:
        return hashlib.blake2b(content.encode("utf-8"), digest_size=8).hexdigest()

    def _extract_url(self, content: str) -> Optional[str]:
        match = re.search(r"https?://[^\s\"'>]+", content)
        return match.group(0) if match else None

    def _detect_modal(self, content: str) -> Optional[ModalState]:
        if not content:
            return None
        if "dialog" in content.lower() or "modal" in content.lower():
            return ModalState(active=True, blocking=True)
        return ModalState(active=False)

    def _is_input_action(self, action: str) -> bool:
        return action in ("type", "select_option")
