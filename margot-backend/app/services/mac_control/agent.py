"""
Mac Agent - controls native macOS applications.
"""

import asyncio
import logging
from typing import Callable, Optional
from .vision import ClaudeComputerUse
from .executor import MacExecutor

logger = logging.getLogger(__name__)


class MacAgent:
    """
    Agent that controls the computer through vision and action.

    Uses a ReAct-style loop:
    1. Observe (screenshot)
    2. Think (vision model)
    3. Act (execute)
    4. Repeat until done or max steps
    """

    def __init__(
        self,
        max_steps: int = 30,
        step_delay: float = 0.5
    ):
        self.vision = ClaudeComputerUse()
        self.executor = MacExecutor()
        self.max_steps = max_steps
        self.step_delay = step_delay
        self.history: list[dict] = []
        self.aborted = False

    def abort(self):
        """Signal the agent to stop."""
        self.aborted = True
        logger.info("[COMPUTER] Abort signal received")

    async def run(
        self,
        task: str,
        on_step: Optional[Callable] = None,
        on_screenshot: Optional[Callable] = None
    ) -> dict:
        """
        Execute a task by controlling the computer.

        Args:
            task: Natural language description of what to do
            on_step: Callback for each step (for streaming to UI)
            on_screenshot: Callback with screenshot (for live preview)

        Returns:
            Result dict with success status and outcome
        """
        self.history = []
        self.aborted = False
        self.vision.reset()  # Reset conversation state for new task

        logger.info(f"[COMPUTER] Starting task: {task}")

        for step in range(self.max_steps):
            if self.aborted:
                logger.info(f"[COMPUTER] Aborted at step {step + 1}")
                return {
                    "success": False,
                    "result": "Aborted by user",
                    "steps": step
                }

            # 1. Capture screenshot
            try:
                screenshot_b64 = self.executor.screenshot()
            except Exception as e:
                logger.error(f"[COMPUTER] Screenshot failed: {e}")
                return {
                    "success": False,
                    "result": f"Screenshot failed: {str(e)}",
                    "steps": step
                }

            if on_screenshot:
                try:
                    await on_screenshot(screenshot_b64)
                except Exception as e:
                    logger.warning(f"[COMPUTER] Screenshot callback failed: {e}")

            # 2. Get action from vision model
            # Use screenshot dimensions (after resize) not screen dimensions
            action = await self.vision.get_action(
                screenshot_b64=screenshot_b64,
                task=task,
                history=self.history,
                screen_width=self.executor.screenshot_width,
                screen_height=self.executor.screenshot_height
            )

            # 3. Report step to UI
            if on_step:
                try:
                    await on_step({
                        "step": step + 1,
                        "max_steps": self.max_steps,
                        "thinking": action.get("thinking", ""),
                        "action": action.get("action", "unknown"),
                        "details": {
                            k: v for k, v in action.items()
                            if k not in ["thinking", "action"]
                        }
                    })
                except Exception as e:
                    logger.warning(f"[COMPUTER] Step callback failed: {e}")

            # 4. Check for completion
            if action.get("action") == "done":
                result = action.get("result", "Task completed")
                logger.info(f"[COMPUTER] Task completed in {step + 1} steps: {result}")
                return {
                    "success": True,
                    "result": result,
                    "steps": step + 1
                }

            # 5. Check for error
            if action.get("action") == "error":
                # Try to recover - maybe retry
                if step < self.max_steps - 1:
                    logger.warning(f"[COMPUTER] Error at step {step + 1}, retrying...")
                    await asyncio.sleep(1)
                    continue
                return {
                    "success": False,
                    "result": action.get("error", "Unknown error"),
                    "steps": step + 1
                }

            # 6. Execute action
            logger.info(f"[COMPUTER] Step {step + 1}: Executing action: {action}")
            result = self.executor.execute(action)

            # 7. Record in history
            self.history.append({
                **action,
                "result": result
            })

            # 8. Wait for UI to update
            await asyncio.sleep(self.step_delay)

        logger.warning(f"[COMPUTER] Max steps ({self.max_steps}) reached")
        return {
            "success": False,
            "result": "Max steps reached without completing task",
            "steps": self.max_steps
        }


# Convenience function for simple usage
async def mac_control(task: str) -> dict:
    """
    Control the Mac to complete a task.

    Usage:
        result = await mac_control("Open Calculator and compute 15% of 847")
    """
    agent = MacAgent()
    return await agent.run(task)


# Backwards compatibility alias
ComputerControlAgent = MacAgent
control_computer = mac_control
