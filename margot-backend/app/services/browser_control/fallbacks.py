"""
Fallback Strategies Layer

BROWSER-007: When primary actions fail, provides alternative approaches.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class FallbackStrategy:
    """
    Provides fallback actions when primary approach fails.

    Each strategy knows:
    - When to trigger (what failure pattern)
    - What alternatives to try
    - How many times to retry before giving up
    """

    # Fallback definitions
    FALLBACKS = {
        "click_failed": [
            {
                "name": "visual_click",
                "description": "Use Claude Vision to find and click element precisely",
                "action": None,  # Built dynamically with element text from context
                "when": "Standard click had no effect on complex UI element"
            },
            {
                "name": "try_enter_key",
                "description": "Press Enter instead of clicking",
                "action": {"tool": "browser_press_key", "params": {"key": "Enter"}},
                "when": "Click on search/submit button had no effect"
            },
            {
                "name": "scroll_and_retry",
                "description": "Scroll element into view and retry click",
                "action": {"tool": "browser_scroll", "params": {"direction": "down"}},
                "when": "Element might be off-screen"
            }
        ],
        "navigation_failed": [
            {
                "name": "wait_and_retry",
                "description": "Wait longer for page load",
                # browser_snapshot acts as implicit wait - fetches page state after network settles
                "action": {"tool": "browser_snapshot", "params": {}},
                "when": "Page might still be loading"
            },
            {
                "name": "refresh_page",
                "description": "Refresh and try again",
                "action": {"tool": "browser_press_key", "params": {"key": "F5"}},
                "when": "Page loaded incorrectly"
            }
        ],
        "type_failed": [
            {
                "name": "clear_and_type",
                "description": "Clear field contents first",
                "action": {"tool": "browser_press_key", "params": {"key": "Control+a"}},
                "when": "Field might have existing content"
            }
        ],
        "search_not_submitting": [
            {
                "name": "enter_in_field",
                "description": "Press Enter while in search field",
                "action": {"tool": "browser_press_key", "params": {"key": "Enter"}},
                "when": "Search button click didn't submit"
            },
            {
                "name": "tab_then_enter",
                "description": "Tab to button and press Enter",
                "action": [
                    {"tool": "browser_press_key", "params": {"key": "Tab"}},
                    {"tool": "browser_press_key", "params": {"key": "Enter"}}
                ],
                "when": "Need to focus submit button first"
            }
        ]
    }

    def __init__(self):
        self.attempted_fallbacks: dict = {}  # failure_type -> list of attempted

    def get_fallback(
        self,
        failure_type: str,
        context: dict = None
    ) -> Optional[dict]:
        """
        Get a fallback action for a failure type.

        Args:
            failure_type: Type of failure (click_failed, navigation_failed, etc.)
            context: Additional context (element ref, etc.)

        Returns:
            Fallback action dict or None if all exhausted
        """
        if failure_type not in self.FALLBACKS:
            return None

        fallbacks = self.FALLBACKS[failure_type]
        attempted = self.attempted_fallbacks.get(failure_type, [])

        for fallback in fallbacks:
            if fallback["name"] not in attempted:
                # Mark as attempted
                if failure_type not in self.attempted_fallbacks:
                    self.attempted_fallbacks[failure_type] = []
                self.attempted_fallbacks[failure_type].append(fallback["name"])

                logger.info(f"[FALLBACK] Trying: {fallback['description']}")

                # Return the action (may be static or need context)
                action = fallback["action"]
                if action is None and context:
                    action = self._build_dynamic_action(fallback["name"], context)

                return {
                    "name": fallback["name"],
                    "description": fallback["description"],
                    "action": action
                }

        return None  # All fallbacks exhausted

    def _build_dynamic_action(self, fallback_name: str, context: dict) -> Optional[dict]:
        """Build action that needs context."""

        if fallback_name == "visual_click":
            # Extract element description from context
            element = context.get("element", "")
            if element:
                # Use visual_click internal tool - expects "target" param
                return {"tool": "visual_click", "params": {"target": element}}
            return None

        if fallback_name == "click_then_type":
            ref = context.get("ref")
            text = context.get("text")
            if ref:
                return [
                    {"tool": "browser_click", "params": {"ref": ref}},
                    {"tool": "browser_type", "params": {"ref": ref, "text": text}}
                ]

        return None

    def reset(self):
        """Reset for new task/step."""
        self.attempted_fallbacks.clear()

    def reset_for_step(self, failure_type: str):
        """Reset fallbacks for a specific failure type."""
        if failure_type in self.attempted_fallbacks:
            del self.attempted_fallbacks[failure_type]


def get_fallback_for_verification_failure(verification_result: dict) -> Optional[str]:
    """
    Map verification failure to fallback type.

    Args:
        verification_result: Result from ActionVerifier

    Returns:
        Fallback type string or None
    """
    details = verification_result.get("details", "").lower()

    # Click failures - check for various phrases indicating click had no/minimal effect
    click_failed_phrases = [
        "no effect", "no visible effect", "minimal effect", "had no effect"
    ]
    if "click" in details and any(phrase in details for phrase in click_failed_phrases):
        if "search" in details:
            return "search_not_submitting"
        return "click_failed"

    if "navigation" in details and "failed" in details:
        return "navigation_failed"

    if "typed text not visible" in details:
        return "type_failed"

    return None
