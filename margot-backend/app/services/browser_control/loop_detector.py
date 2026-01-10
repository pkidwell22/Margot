"""
Loop Detection Layer

BROWSER-007: Detects when the agent is stuck repeating the same action.
"""

import logging
from typing import Optional
from collections import deque

logger = logging.getLogger(__name__)


class LoopDetector:
    """
    Detects repetitive action patterns that indicate the agent is stuck.

    Tracks recent actions and URLs to identify:
    - Same action repeated N times
    - Same URL for too many iterations
    - Oscillating between two states
    """

    def __init__(
        self,
        max_same_action: int = 3,
        max_same_url: int = 10,  # Aligned with AGENTS spec - pages may need multiple actions before URL changes
        history_size: int = 10
    ):
        self.max_same_action = max_same_action
        self.max_same_url = max_same_url

        self.action_history: deque = deque(maxlen=history_size)
        self.url_history: deque = deque(maxlen=history_size)
        self.step_history: deque = deque(maxlen=history_size)

    def record_action(self, action: dict, url: str, step_index: int):
        """Record an action for loop detection."""
        action_sig = self._action_signature(action)

        self.action_history.append(action_sig)
        self.url_history.append(url)
        self.step_history.append(step_index)

    def check_for_loop(self) -> Optional[dict]:
        """
        Check if the agent is stuck in a loop.

        Returns:
            None if no loop detected, or dict with loop details:
            {
                "type": "same_action" | "same_url" | "same_step",
                "count": int,
                "recommendation": str
            }
        """
        if len(self.action_history) < 2:
            return None

        # Check for same action repeated
        same_action_count = self._count_consecutive_same(list(self.action_history))
        if same_action_count >= self.max_same_action:
            return {
                "type": "same_action",
                "count": same_action_count,
                "action": self.action_history[-1],
                "recommendation": f"Same action repeated {same_action_count}x with no progress. Force step completion or try alternative approach."
            }

        # Check for same URL too long
        same_url_count = self._count_consecutive_same(list(self.url_history))
        if same_url_count >= self.max_same_url:
            return {
                "type": "same_url",
                "count": same_url_count,
                "url": self.url_history[-1],
                "recommendation": f"Stuck on same page for {same_url_count} iterations. Page may not be responding to actions."
            }

        # Check for same step not advancing
        same_step_count = self._count_consecutive_same(list(self.step_history))
        if same_step_count >= self.max_same_action:
            return {
                "type": "same_step",
                "count": same_step_count,
                "step": self.step_history[-1],
                "recommendation": f"Step {self.step_history[-1]} attempted {same_step_count}x without completion. Consider marking complete or failed."
            }

        return None

    def _action_signature(self, action: dict) -> str:
        """Create a comparable signature for an action."""
        tool = action.get("tool", "")
        params = action.get("params", {})

        sig_parts = [tool]

        if "url" in params:
            sig_parts.append(f"url={params['url']}")
        if "ref" in params:
            sig_parts.append(f"ref={params['ref']}")
        if "element" in params:
            element = params['element']
            sig_parts.append(f"el={element[:20] if isinstance(element, str) else element}")
        if "text" in params:
            text = params['text']
            sig_parts.append(f"text={text[:20] if isinstance(text, str) else text}")
        if "key" in params:
            sig_parts.append(f"key={params['key']}")

        return "|".join(sig_parts)

    def _count_consecutive_same(self, items: list) -> int:
        """Count how many times the last item repeats consecutively."""
        if not items:
            return 0

        last = items[-1]
        count = 0

        for item in reversed(items):
            if item == last:
                count += 1
            else:
                break

        return count

    def reset(self):
        """Reset history for new task."""
        self.action_history.clear()
        self.url_history.clear()
        self.step_history.clear()


class StepCompletionTracker:
    """
    Tracks step completion and prevents re-doing completed steps.
    """

    def __init__(self):
        self.completed_steps: set = set()
        self.step_attempts: dict = {}  # step_index -> attempt_count

    def mark_complete(self, step_index: int):
        """Mark a step as complete."""
        self.completed_steps.add(step_index)

    def is_complete(self, step_index: int) -> bool:
        """Check if a step is already complete."""
        return step_index in self.completed_steps

    def record_attempt(self, step_index: int) -> int:
        """Record an attempt at a step, return attempt count."""
        self.step_attempts[step_index] = self.step_attempts.get(step_index, 0) + 1
        return self.step_attempts[step_index]

    def get_attempts(self, step_index: int) -> int:
        """Get number of attempts for a step."""
        return self.step_attempts.get(step_index, 0)

    def reset(self):
        """Reset for new task."""
        self.completed_steps.clear()
        self.step_attempts.clear()
