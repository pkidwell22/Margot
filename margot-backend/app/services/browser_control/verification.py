"""
Action Verification Layer

BROWSER-007: Verifies that browser actions had their expected effect.
BROWSER-008: Fixes for input element detection and tab awareness.
BROWSER-009: Latency optimization (parallel capture, reduced waits).
"""

import asyncio
import hashlib
import logging
import re
from typing import Optional
from difflib import SequenceMatcher
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class ActionVerifier:
    """
    Verifies browser actions actually worked.

    After each action, checks that the expected change occurred.
    Returns verified success/failure, not just "tool completed".

    BROWSER-008 additions:
    - Tab count tracking (detects new tabs opening)
    - Input element detection (assumes success for focus actions)
    """

    def __init__(self, playwright_client):
        self.playwright = playwright_client
        self._last_snapshot: Optional[str] = None
        self._last_url: Optional[str] = None
        self._last_tab_count: int = 1

    async def capture_state(self) -> dict:
        """Capture current page state for comparison.

        BROWSER-009: Parallel fetch for snapshot + tab metadata.
        """
        snapshot_task = self._get_snapshot()
        tabs_task = self._get_tabs_state()
        snapshot, tabs_state = await asyncio.gather(snapshot_task, tabs_task)

        url = tabs_state.get("url", "unknown")
        tab_count = tabs_state.get("tab_count", 1)

        state = {
            "url": url,
            "snapshot": snapshot,
            # Use stable hash (blake2b) instead of Python's randomized hash()
            "snapshot_hash": hashlib.blake2b(
                snapshot[:5000].encode(), digest_size=8
            ).hexdigest()
            if snapshot
            else None,
            "tab_count": tab_count,
        }

        self._last_snapshot = snapshot
        self._last_url = url
        self._last_tab_count = tab_count

        return state

    async def capture_lightweight_state(self) -> dict:
        """Capture URL/tab state without expensive DOM snapshot."""
        tabs_state = await self._get_tabs_state()
        url = tabs_state.get("url", "unknown")
        tab_count = tabs_state.get("tab_count", 1)

        self._last_url = url
        self._last_tab_count = tab_count

        return {
            "url": url,
            "snapshot": self._last_snapshot or "",
            "snapshot_hash": None,
            "tab_count": tab_count,
        }

    async def verify_action(
        self,
        action_type: str,
        params: dict,
        state_before: dict,
        expected_outcome: Optional[dict] = None,
    ) -> dict:
        """
        Verify an action had its expected effect.

        Args:
            action_type: Type of action (navigate, click, type, etc.)
            params: Action parameters
            state_before: Page state before action
            expected_outcome: Optional expected changes

        Returns:
            {
                "verified": bool,
                "changed": bool,
                "details": str,
                "new_url": str,
                "recommendation": str  # What to do if verification failed
            }
        """
        logger.info(f"[VERIFY] verify_action called with action_type={action_type}")

        element_desc = params.get("element", params.get("ref", "unknown"))
        is_linkedin = "linkedin.com" in (state_before.get("url", "") or "")
        is_easy_apply = "easy apply" in str(element_desc).lower()

        # HOTFIX BROWSER-016: Trust click actions without verification
        # Click verification is too strict for LinkedIn's subtle UI changes.
        # Ralph Loop will naturally retry via success criteria if click didn't work.
        # EXCEPTION: LinkedIn Easy Apply clicks must be verified.
        if action_type == "browser_click" and not (is_linkedin and is_easy_apply):
            logger.info("[VERIFY] BROWSER-016 hotfix triggered - trusting click")

            tab_before = state_before.get("tab_count", 1)
            tab_switched, tab_after, switched_url = await self._maybe_switch_to_new_tab(
                tab_before
            )

            if tab_switched:
                return {
                    "verified": True,
                    "assumed": True,
                    "changed": True,
                    "details": (
                        "Click action trusted (BROWSER-016); detected new tab and switched "
                        f"({tab_before}->{tab_after})"
                    ),
                    "new_url": switched_url,
                }

            return {
                "verified": True,
                "assumed": True,
                "changed": False,
                "details": "Click action trusted without verification (BROWSER-016)",
                "new_url": state_before.get("url", "unknown"),
            }

        # BROWSER-009: Brief wait for page to settle
        # Playwright already waits for action completion internally
        await asyncio.sleep(0.1)

        state_after = await self.capture_state()

        # BROWSER-008: Check if a new tab was opened
        tab_before = state_before.get("tab_count", 1)
        tab_after = state_after.get("tab_count", 1)
        tab_opened = tab_after > tab_before

        if tab_opened:
            logger.info(
                f"[BROWSER] New tab detected ({tab_before} -> {tab_after}), switching to it"
            )
            print(f"[BROWSER] New tab detected, switching...")
            switched = await self._switch_to_newest_tab()
            if switched:
                await asyncio.sleep(0.15)
                # Re-capture state from new tab
                state_after = await self.capture_state()

        url_changed = state_before["url"] != state_after["url"]
        content_changed = state_before["snapshot_hash"] != state_after["snapshot_hash"]

        # Verification logic based on action type
        if action_type == "browser_navigate":
            return await self._verify_navigation(
                params, state_before, state_after, url_changed
            )

        elif action_type == "browser_click":
            result = await self._verify_click(
                params,
                state_before,
                state_after,
                url_changed,
                content_changed,
                tab_opened,
            )

            if is_linkedin and is_easy_apply:
                dialog_present = self._detect_easy_apply_dialog(
                    state_after.get("snapshot", "")
                )
                if not dialog_present:
                    logger.warning(
                        "[VERIFY] Easy Apply click failed: no apply dialog detected"
                    )
                    return {
                        "verified": False,
                        "assumed": False,
                        "changed": False,
                        "details": "Easy Apply click had no effect (no apply dialog detected)",
                        "new_url": state_after.get("url", "unknown"),
                        "recommendation": "Use visual_click fallback",
                    }
                if not result.get("verified"):
                    result["verified"] = True
                    result["changed"] = True
                    result["details"] = "Easy Apply dialog detected after click"
                logger.info(
                    "[VERIFY] Easy Apply dialog detected after click "
                    f"url={state_after.get('url', 'unknown')}"
                )
                return result

            return result

        elif action_type == "browser_type":
            return await self._verify_type(
                params, state_before, state_after, content_changed
            )

        elif action_type == "browser_press_key":
            return await self._verify_key_press(
                params, state_before, state_after, url_changed, content_changed
            )

        # Default: assume success if tool didn't error
        return {
            "verified": True,
            "changed": content_changed or url_changed,
            "details": "Action completed (no specific verification)",
            "new_url": state_after["url"],
        }

    @staticmethod
    def detect_form_validation(snapshot: str) -> bool:
        """Return True when *snapshot* contains common form-validation markers."""
        from .failure_taxonomy import detect_form_validation_in_snapshot

        return detect_form_validation_in_snapshot(snapshot)

    @staticmethod
    def _detect_easy_apply_dialog(snapshot: str) -> bool:
        if not snapshot:
            return False
        lower = snapshot.lower()
        if "dialog" in lower and (
            "apply to" in lower
            or "application progress" in lower
            or "review your application" in lower
            or "your job application progress" in lower
            or "easy apply" in lower
        ):
            return True
        return False

    async def _verify_navigation(
        self, params: dict, state_before: dict, state_after: dict, url_changed: bool
    ) -> dict:
        """Verify navigation actually changed the URL."""
        target_url = params.get("url", "")
        current_url = state_after["url"]

        # Check if we're at the target URL (or close to it)
        target_domain = self._extract_domain(target_url)
        target_path = self._extract_path(target_url)
        current_domain = self._extract_domain(current_url)
        current_path = self._extract_path(current_url)

        domain_matches = (
            target_domain in current_domain or current_domain in target_domain
        )
        path_matches = target_path in current_path or current_path.startswith(
            target_path.rstrip("/")
        )

        if domain_matches and path_matches:
            return {
                "verified": True,
                "changed": True,
                "details": f"Navigation successful: {current_url}",
                "new_url": current_url,
            }

        if url_changed:
            return {
                "verified": True,
                "changed": True,
                "details": f"URL changed to {current_url} (expected {target_url})",
                "new_url": current_url,
                "recommendation": "URL changed but not to exact target - may be redirect, proceed",
            }

        return {
            "verified": False,
            "changed": False,
            "details": f"Navigation failed: still at {current_url}, expected {target_url}",
            "new_url": current_url,
            "recommendation": "Try navigation again or check if already at destination",
        }

    async def _verify_click(
        self,
        params: dict,
        state_before: dict,
        state_after: dict,
        url_changed: bool,
        content_changed: bool,
        tab_opened: bool = False,
    ) -> dict:
        """Verify click had an effect."""
        element_desc = params.get("element", params.get("ref", "unknown"))

        # BROWSER-008: Check if click opened a new tab
        if tab_opened:
            return {
                "verified": True,
                "changed": True,
                "details": f"Click on '{element_desc}' opened new tab: {state_after['url']}",
                "new_url": state_after["url"],
                "new_tab": True,
            }

        if url_changed:
            return {
                "verified": True,
                "changed": True,
                "details": f"Click on '{element_desc}' triggered navigation to {state_after['url']}",
                "new_url": state_after["url"],
            }

        if content_changed:
            # Check how much content changed
            similarity = self._content_similarity(
                state_before["snapshot"][:5000] if state_before["snapshot"] else "",
                state_after["snapshot"][:5000] if state_after["snapshot"] else "",
            )

            if similarity < 0.95:  # Significant change
                return {
                    "verified": True,
                    "changed": True,
                    "details": f"Click on '{element_desc}' changed page content ({int((1 - similarity) * 100)}% different)",
                    "new_url": state_after["url"],
                }

        # BROWSER-008: For input/focus elements, assume success if no error
        # Clicking a text field doesn't change the DOM, it just places cursor
        if self._is_input_element(element_desc):
            return {
                "verified": True,
                "changed": False,  # Acknowledge no visible change
                "details": f"Click on input element '{element_desc}' assumed successful (focus action)",
                "new_url": state_after["url"],
                "assumed": True,  # Flag that this was assumed, not proven
            }

        # Only mark as failed for non-input elements with no change
        if not content_changed:
            return {
                "verified": False,
                "changed": False,
                "details": f"Click on '{element_desc}' had no visible effect",
                "new_url": state_after["url"],
                "recommendation": "Click had no effect. Try pressing Enter key or finding alternative element",
            }

        # Minimal change on non-input element
        similarity = self._content_similarity(
            state_before["snapshot"][:5000] if state_before["snapshot"] else "",
            state_after["snapshot"][:5000] if state_after["snapshot"] else "",
        )
        return {
            "verified": False,
            "changed": False,
            "details": f"Click on '{element_desc}' had minimal effect (page {int(similarity * 100)}% similar)",
            "new_url": state_after["url"],
            "recommendation": "Click may not have worked. Try: 1) Press Enter instead, 2) Click different element, 3) Scroll to make element visible",
        }

    async def _verify_type(
        self, params: dict, state_before: dict, state_after: dict, content_changed: bool
    ) -> dict:
        """Verify text was typed into field."""
        text = params.get("text", "")
        element_desc = params.get("element", params.get("ref", "unknown"))
        snapshot = state_after["snapshot"] or ""

        # Check if typed text appears in new snapshot
        if text.lower() in snapshot.lower():
            return {
                "verified": True,
                "changed": True,
                "details": f"Text '{text[:30]}...' typed into '{element_desc}'",
                "new_url": state_after["url"],
            }

        if content_changed:
            return {
                "verified": True,
                "changed": True,
                "details": f"Content changed after typing (text may be in field)",
                "new_url": state_after["url"],
            }

        return {
            "verified": False,
            "changed": False,
            "details": f"Typed text not visible in page content",
            "new_url": state_after["url"],
            "recommendation": "Text may not have been typed. Try clicking the field first, then typing",
        }

    async def _verify_key_press(
        self,
        params: dict,
        state_before: dict,
        state_after: dict,
        url_changed: bool,
        content_changed: bool,
    ) -> dict:
        """Verify key press had an effect."""
        key = params.get("key", "unknown")

        if url_changed:
            return {
                "verified": True,
                "changed": True,
                "details": f"'{key}' key triggered navigation to {state_after['url']}",
                "new_url": state_after["url"],
            }

        if content_changed:
            return {
                "verified": True,
                "changed": True,
                "details": f"'{key}' key changed page content",
                "new_url": state_after["url"],
            }

        # Enter key with no change is suspicious
        if key.lower() == "enter":
            return {
                "verified": False,
                "changed": False,
                "details": f"Enter key had no effect",
                "new_url": state_after["url"],
                "recommendation": "Enter didn't submit. Try clicking the submit button directly",
            }

        return {
            "verified": True,
            "changed": False,
            "details": f"'{key}' key pressed (no visible change expected)",
            "new_url": state_after["url"],
        }

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        try:
            return urlparse(url).netloc
        except Exception:
            return url

    def _extract_path(self, url: str) -> str:
        """Extract path from URL."""
        try:
            return urlparse(url).path
        except Exception:
            return "/"

    def _content_similarity(self, text1: str, text2: str) -> float:
        """Calculate similarity ratio between two texts."""
        if not text1 or not text2:
            return 0.0
        return SequenceMatcher(None, text1, text2).ratio()

    async def _get_snapshot(self) -> str:
        """Get page snapshot."""
        try:
            result = await self.playwright.call_tool("browser_snapshot", {})
            return result.get("content", "") if result.get("success") else ""
        except Exception:
            return ""

    async def _get_current_url(self) -> str:
        """Get current URL."""
        tabs_state = await self._get_tabs_state()
        return tabs_state.get("url", "unknown")

    async def _get_tabs_state(self) -> dict:
        """Get active URL + estimated tab count in one call."""
        try:
            result = await self.playwright.call_tool("browser_tabs", {"action": "list"})
            if result.get("success"):
                content = result.get("content", "")
                urls = re.findall(r'https?://[^\s\'">\]]+', content)
                lines = [
                    line
                    for line in content.split("\n")
                    if line.strip() and ("http" in line or "tab" in line.lower())
                ]
                return {
                    "url": urls[0] if urls else "unknown",
                    "tab_count": max(1, len(lines)),
                }
        except Exception:
            pass
        return {"url": "unknown", "tab_count": 1}

    # BROWSER-008: New helper methods

    def _is_input_element(self, element_desc: str) -> bool:
        """Check if element description suggests an input/focus target."""
        input_indicators = [
            "input",
            "field",
            "textarea",
            "textbox",
            "text box",
            "search",
            "edit",
            "content",
            "body",
            "document",
            "contenteditable",
            "editor",
            "compose",
            "write",
            "title",
            "name",
            "email",
            "password",
            "username",
            "form",
            "entry",
            "area",
            "box",
        ]
        element_lower = element_desc.lower()
        return any(indicator in element_lower for indicator in input_indicators)

    async def _get_tab_count(self) -> int:
        """Get number of open tabs."""
        tabs_state = await self._get_tabs_state()
        return tabs_state.get("tab_count", 1)

    async def _switch_to_newest_tab(self) -> bool:
        """Switch to the most recently opened tab."""
        try:
            result = await self.playwright.call_tool("browser_tabs", {"action": "list"})
            if result.get("success"):
                content = result.get("content", "")
                # Count tabs by looking for lines with URLs
                lines = [
                    l for l in content.split("\n") if l.strip() and "http" in l.lower()
                ]
                if len(lines) > 0:
                    newest_index = len(lines) - 1  # Last tab (0-indexed)
                    logger.info(f"[BROWSER] Switching to tab index: {newest_index}")
                    switch_result = await self.playwright.call_tool(
                        "browser_tabs", {"action": "select", "index": newest_index}
                    )
                    return switch_result.get("success", False)
        except Exception as e:
            logger.warning(f"[BROWSER] Failed to switch tabs: {e}")
        return False

    async def _maybe_switch_to_new_tab(
        self, tab_before: int, checks: int = 2
    ) -> tuple[bool, int, str]:
        """Best-effort new-tab adoption for trusted click actions.

        Some sites (Drive -> Sheets) open targets in a new tab. Because click actions are
        currently trusted (BROWSER-016), verification can early-return before the normal
        new-tab logic runs. This helper preserves that trust while still promoting the
        active tab when a new tab appears shortly after click.
        """
        tab_after = tab_before

        for _ in range(max(1, checks)):
            await asyncio.sleep(0.1)
            tab_after = await self._get_tab_count()
            if tab_after > tab_before:
                switched = await self._switch_to_newest_tab()
                if switched:
                    await asyncio.sleep(0.15)
                    return True, tab_after, await self._get_current_url()
                return False, tab_after, await self._get_current_url()

        fallback_url = self._last_url if self._last_url else "unknown"
        return False, tab_after, fallback_url
