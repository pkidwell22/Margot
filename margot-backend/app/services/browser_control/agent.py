"""
Browser Agent - Agentic browser control with agent-driven skill discovery.

BROWSER-004: Task Decomposition & Completion Tracking
BROWSER-006: Agent-Driven Skill Discovery
BROWSER-007: Reliability & State Verification
BROWSER-008: Reliability Layer Fixes (loop detection, input element handling, tabs)
BROWSER-009: Latency Optimization (removed fixed sleeps, parallel state capture)

The agent decides when to load skills based on the task.
Skills provide site-specific knowledge for better automation.
Reliability layers verify actions and handle failures automatically.
"""

import asyncio
import json
import logging
import os
import re
from typing import Callable, Optional

from dotenv import load_dotenv
from openai import AsyncOpenAI

from app.mcp.playwright_client import get_playwright_client, PlaywrightMCPClient
from .prompts import get_task_decomposition_prompt, get_step_execution_prompt
from .connection import check_chrome_connection
from .skills.registry import get_skill_registry, SkillRegistry
from .tools import get_internal_tool_names, execute_internal_tool
from .file_handler import get_file_handler, BrowserFileHandler

# BROWSER-007: Reliability layers
from .verification import ActionVerifier
from .loop_detector import LoopDetector, StepCompletionTracker
from .fallbacks import FallbackStrategy, get_fallback_for_verification_failure

load_dotenv()

logger = logging.getLogger(__name__)

# BROWSER-009: Low-risk actions that don't need full verification
LOW_RISK_ACTIONS = {
    "browser_type",      # Typing into focused field
    "browser_press_key", # Key presses (except Enter/Return which may submit)
    "browser_scroll",    # Scrolling
}
SUBMIT_KEYS = {"Enter", "Return", "NumpadEnter"}


class BrowserAgent:
    """
    Browser Agent with agent-driven skill discovery and multi-layer reliability.

    Flow:
    1. Agent sees skill directory in prompt
    2. Agent decides to load skill if needed (first step)
    3. Skill content injected into subsequent prompts
    4. Execute steps with skill knowledge
    5. Verify actions worked (BROWSER-007)
    6. Handle failures with fallback strategies
    """

    def __init__(
        self,
        max_steps: int = 75,
        max_retries_per_step: int = 3,
        model: str = "x-ai/grok-4.1-fast"
    ):
        self.max_steps = max_steps
        self.max_retries_per_step = max_retries_per_step
        self.model = model
        self.playwright: Optional[PlaywrightMCPClient] = None

        # Skill system (BROWSER-006)
        self.skill_registry: SkillRegistry = get_skill_registry()
        self.loaded_skill_content: Optional[str] = None

        # File handler (lazy init)
        self.file_handler: Optional[BrowserFileHandler] = None

        # Internal tool names for routing
        self.internal_tool_names = get_internal_tool_names()

        # BROWSER-007: Reliability layers
        self.verifier: Optional[ActionVerifier] = None
        self.loop_detector = LoopDetector(max_same_action=3, max_same_url=5)
        self.step_tracker = StepCompletionTracker()
        self.fallback_strategy = FallbackStrategy()

        api_key = os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY not set in environment")

        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key
        )

    async def _ensure_file_handler(self) -> BrowserFileHandler:
        """Get file handler, initializing if needed."""
        if not self.file_handler:
            self.file_handler = await get_file_handler()
        return self.file_handler

    async def _ensure_playwright(self) -> PlaywrightMCPClient:
        """Get Playwright client, initializing if needed."""
        if not self.playwright:
            self.playwright = await get_playwright_client(use_cdp=True)
        return self.playwright

    def _get_skill_directory(self) -> str:
        """Get formatted skill directory for prompts."""
        return self.skill_registry.get_skill_directory()

    async def run(
        self,
        task: str,
        on_step: Optional[Callable] = None,
        context: Optional[dict] = None
    ) -> dict:
        """
        Execute a browser task with agent-driven skill discovery.

        Args:
            task: What the user wants to accomplish
            on_step: Optional callback for progress updates
            context: Optional context (resume_path, user_name, etc.)

        Returns:
            {success: bool, result: str, steps_completed: list, error: str}
        """
        # Reset skill state for new task
        self.loaded_skill_content = None

        # Verify Chrome is connected
        connection = await check_chrome_connection()
        if not connection:
            return {
                "success": False,
                "error": "Chrome not connected",
                "message": "Please launch Chrome with: margot-chrome\n\n"
                          "Or: /Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome "
                          "--remote-debugging-port=9222 --user-data-dir=\"$HOME/.margot-chrome\""
            }

        try:
            self.playwright = await self._ensure_playwright()
        except Exception as e:
            logger.error(f"Failed to initialize Playwright: {e}")
            return {
                "success": False,
                "error": f"Failed to initialize browser control: {e}"
            }

        # BROWSER-007: Initialize reliability layers
        self.verifier = ActionVerifier(self.playwright)
        self.loop_detector.reset()
        self.step_tracker.reset()
        self.fallback_strategy.reset()

        # Get skill directory for prompts
        skill_directory = self._get_skill_directory()
        print(f"[BROWSER] Available skills: {[s['name'] for s in self.skill_registry.list_skills()]}")

        # =====================================================================
        # PHASE 1: DECOMPOSE TASK INTO STEPS
        # =====================================================================
        print(f"[BROWSER] Decomposing task: {task}")
        steps = await self._decompose_task(task, skill_directory)

        if not steps:
            print("[BROWSER] ERROR: Could not decompose task into steps")
            return {
                "success": False,
                "error": "Could not decompose task into steps"
            }

        print(f"[BROWSER] Task decomposed into {len(steps)} steps:")
        for i, step in enumerate(steps, 1):
            print(f"  {i}. {step.get('description', 'Unknown')}")

        # =====================================================================
        # PHASE 2: EXECUTE WITH RELIABILITY LAYERS (BROWSER-007)
        # =====================================================================
        completed_steps = []
        current_step_index = 0
        retry_count = 0
        iteration = 0

        while iteration < self.max_steps:
            iteration += 1

            # Check if all steps complete
            if current_step_index >= len(steps):
                result_msg = f"Completed all {len(steps)} steps"
                print(f"[BROWSER] SUCCESS: {result_msg}")
                return {
                    "success": True,
                    "result": result_msg,
                    "task": task,
                    "steps_completed": [s["description"] for s in completed_steps],
                    "iterations": iteration,
                    "skill_used": self.loaded_skill_content is not None
                }

            # BROWSER-007: Check if step already complete (prevents re-doing)
            if self.step_tracker.is_complete(current_step_index):
                logger.info(f"[BROWSER] Step {current_step_index + 1} already complete, skipping")
                current_step_index += 1
                continue

            current_step = steps[current_step_index]
            step_desc = current_step.get("description", f"Step {current_step_index + 1}")

            # BROWSER-007/008: Check for loops BEFORE taking action
            loop_info = self.loop_detector.check_for_loop()
            if loop_info:
                logger.warning(f"[BROWSER] LOOP DETECTED: {loop_info['type']} ({loop_info['count']}x)")
                print(f"[BROWSER] ⚠ Loop detected: {loop_info['type']} ({loop_info['count']}x)")

                # BROWSER-008: Handle ALL loop types, not just same_action
                should_force_complete = False
                force_reason = ""

                if loop_info["type"] == "same_action":
                    if self.step_tracker.get_attempts(current_step_index) >= self.max_retries_per_step:
                        should_force_complete = True
                        force_reason = f"same action repeated {loop_info['count']}x"

                elif loop_info["type"] == "same_url":
                    if loop_info["count"] >= 10:  # Higher threshold for URL loops
                        should_force_complete = True
                        force_reason = f"stuck on same URL for {loop_info['count']} iterations"

                elif loop_info["type"] == "same_step":
                    if loop_info["count"] >= self.max_retries_per_step + 2:  # Allow extra attempts
                        should_force_complete = True
                        force_reason = f"step attempted {loop_info['count']}x without completion"

                if should_force_complete:
                    logger.warning(f"[BROWSER] Forcing step {current_step_index + 1} complete: {force_reason}")
                    print(f"[BROWSER] ⚠ Forcing step complete: {force_reason}")
                    self.step_tracker.mark_complete(current_step_index)
                    completed_steps.append({
                        "index": current_step_index,
                        "description": step_desc,
                        "forced": True,
                        "force_reason": force_reason
                    })
                    current_step_index += 1
                    self.fallback_strategy.reset()
                    retry_count = 0
                    continue

            # Record attempt
            self.step_tracker.record_attempt(current_step_index)

            # Get current page state
            snapshot = await self._get_snapshot()
            current_url = await self._get_current_url()

            # Report progress
            if on_step:
                try:
                    await on_step({
                        "iteration": iteration,
                        "current_step": current_step_index + 1,
                        "total_steps": len(steps),
                        "step_description": step_desc,
                        "completed": [s["description"] for s in completed_steps],
                        "url": current_url,
                        "retry": retry_count,
                        "skill_loaded": self.loaded_skill_content is not None
                    })
                except Exception as e:
                    logger.warning(f"on_step callback failed: {e}")

            print(f"[BROWSER] Step {current_step_index + 1}/{len(steps)}: {step_desc}")

            # Decide action for current step
            action = await self._get_action_for_step(
                task=task,
                current_step=current_step,
                step_index=current_step_index,
                total_steps=len(steps),
                completed_steps=completed_steps,
                page_content=snapshot,
                current_url=current_url,
                skill_directory=skill_directory
            )

            print(f"[BROWSER] Action: {action}")

            # Check if step is already complete
            if action.get("step_complete"):
                print(f"[BROWSER] ✓ Step complete: {action.get('reasoning', '')}")
                self.step_tracker.mark_complete(current_step_index)
                completed_steps.append({
                    "index": current_step_index,
                    "description": step_desc,
                    "iterations": retry_count + 1
                })
                current_step_index += 1
                retry_count = 0
                self.fallback_strategy.reset()
                continue

            # Check for step failure
            if action.get("step_failed"):
                retry_count += 1
                print(f"[BROWSER] Step failed (attempt {retry_count}): {action.get('reason', 'Unknown')}")

                if retry_count >= self.max_retries_per_step:
                    return {
                        "success": False,
                        "error": f"Failed step {current_step_index + 1}: {step_desc}",
                        "reason": action.get("reason", "Max retries exceeded"),
                        "steps_completed": [s["description"] for s in completed_steps],
                        "steps_remaining": len(steps) - current_step_index
                    }
                continue

            # Execute action
            tool_name = action.get("tool")
            tool_params = action.get("params", {})

            if tool_name:
                # BROWSER-007: Capture state BEFORE action for verification
                state_before = await self.verifier.capture_state()

                result = await self._execute_tool(tool_name, tool_params)
                print(f"[BROWSER] Tool result: success={result.get('success', False)}")

                if not result.get("success"):
                    print(f"[BROWSER] Tool error: {result.get('error', 'Unknown')}")
                    retry_count += 1
                else:
                    # Auto-complete internal tool steps on success
                    if tool_name in self.internal_tool_names:
                        print(f"[BROWSER] ✓ Internal tool success, step complete")
                        self.step_tracker.mark_complete(current_step_index)
                        completed_steps.append({
                            "index": current_step_index,
                            "description": step_desc,
                            "iterations": retry_count + 1
                        })
                        current_step_index += 1
                        retry_count = 0
                        self.fallback_strategy.reset()
                        continue

                    # BROWSER-009: Check if this is a low-risk action
                    is_low_risk = tool_name in LOW_RISK_ACTIONS
                    is_submit_key = (
                        tool_name == "browser_press_key" and
                        tool_params.get("key") in SUBMIT_KEYS
                    )

                    if is_low_risk and not is_submit_key:
                        # Skip full verification for low-risk actions
                        print(f"[BROWSER] ✓ Low-risk action complete (skipping verification)")
                        self.loop_detector.record_action(action, current_url, current_step_index)
                        continue

                    # BROWSER-007: Verify browser actions worked (high-risk only)
                    verification = await self.verifier.verify_action(
                        action_type=tool_name,
                        params=tool_params,
                        state_before=state_before
                    )

                    print(f"[BROWSER] Verification: verified={verification['verified']}, changed={verification['changed']}")

                    if verification["verified"]:
                        # Action worked - record for loop detection
                        self.loop_detector.record_action(action, current_url, current_step_index)
                    else:
                        # Action didn't work - try fallback
                        logger.warning(f"[BROWSER] Action not verified: {verification['details']}")
                        print(f"[BROWSER] ⚠ Not verified: {verification['details']}")

                        fallback_type = get_fallback_for_verification_failure(verification)
                        if fallback_type:
                            fallback = self.fallback_strategy.get_fallback(
                                fallback_type,
                                context={"ref": tool_params.get("ref"), "text": tool_params.get("text")}
                            )

                            if fallback and fallback["action"]:
                                print(f"[BROWSER] Trying fallback: {fallback['description']}")

                                fb_actions = fallback["action"]
                                if not isinstance(fb_actions, list):
                                    fb_actions = [fb_actions]

                                for fb_action in fb_actions:
                                    await self._execute_tool(
                                        fb_action["tool"],
                                        fb_action["params"]
                                    )
                                    await asyncio.sleep(0.5)

                        # Record even failed action for loop detection
                        self.loop_detector.record_action(action, current_url, current_step_index)
            else:
                print(f"[BROWSER] No tool in response")

            # BROWSER-009: Removed fixed sleeps - verification layer handles timing
            # The verify_action() method already waits before checking state
            # Playwright MCP also waits for action completion internally

        # Max iterations reached
        print(f"[BROWSER] FAILED: Max iterations ({self.max_steps}) reached")
        return {
            "success": False,
            "error": "Max iterations reached",
            "steps_completed": [s["description"] for s in completed_steps],
            "steps_remaining": len(steps) - current_step_index
        }

    async def _execute_tool(self, tool_name: str, params: dict) -> dict:
        """
        Execute a tool - routes to internal tools or Playwright.
        """
        # Check if internal tool
        if tool_name in self.internal_tool_names:
            file_handler = await self._ensure_file_handler()
            result = await execute_internal_tool(
                tool_name=tool_name,
                params=params,
                skill_registry=self.skill_registry,
                file_handler=file_handler
            )

            # If skill was loaded, store the content
            if tool_name == "load_browser_skill" and result.get("success"):
                self.loaded_skill_content = result.get("result")
                print(f"[BROWSER] Skill loaded ({len(self.loaded_skill_content)} chars)")

            return result

        # Otherwise, it's a Playwright browser tool
        try:
            result = await self.playwright.call_tool(tool_name, params)
            return {"success": result.get("success", True), "result": result}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _decompose_task(self, task: str, skill_directory: str) -> list[dict]:
        """
        Break task into discrete, sequential steps.
        Agent sees skill directory and may include skill loading as first step.
        """
        prompt = get_task_decomposition_prompt(skill_directory)

        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"Task: {task}"}
        ]

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.1,
                max_tokens=1000,
                response_format={"type": "json_object"}
            )

            content = response.choices[0].message.content
            result = json.loads(content)
            return result.get("steps", [])

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse decomposition response: {e}")
            return []
        except Exception as e:
            logger.error(f"Failed to decompose task: {e}")
            return []

    async def _get_action_for_step(
        self,
        task: str,
        current_step: dict,
        step_index: int,
        total_steps: int,
        completed_steps: list[dict],
        page_content: str,
        current_url: str,
        skill_directory: str
    ) -> dict:
        """
        Decide what action to take for the current step.
        Includes skill content if loaded.
        """
        # Build completed steps text
        if completed_steps:
            completed_text = "\n".join(
                f"  ✓ {s['index']+1}. {s['description']}"
                for s in completed_steps
            )
        else:
            completed_text = "  (none yet)"

        # Truncate page content if too long
        if len(page_content) > 12000:
            page_content = page_content[:6000] + "\n\n[...truncated...]\n\n" + page_content[-6000:]

        step_desc = current_step.get("description", f"Step {step_index + 1}")

        # Get prompt with skill content if loaded
        system_prompt = get_step_execution_prompt(
            skill_directory=skill_directory,
            loaded_skill_content=self.loaded_skill_content
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"""TASK: {task}

PROGRESS: Step {step_index + 1} of {total_steps}

COMPLETED:
{completed_text}

CURRENT STEP: {step_desc}

URL: {current_url}

PAGE CONTENT:
{page_content}

What action for this step? JSON only."""}
        ]

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.1,
                max_tokens=500,
                response_format={"type": "json_object"}
            )

            content = response.choices[0].message.content
            return json.loads(content)

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse step action response: {e}")
            return {"step_failed": True, "reason": "Invalid JSON response"}
        except Exception as e:
            logger.error(f"Failed to get step action: {e}")
            return {"step_failed": True, "reason": str(e)}

    async def _get_snapshot(self) -> str:
        """Get current page snapshot."""
        try:
            result = await self.playwright.call_tool("browser_snapshot", {})
            if result.get("success"):
                return result.get("content", "")
            else:
                return f"[Error: {result.get('error', 'Unknown')}]"
        except Exception as e:
            logger.error(f"Failed to get snapshot: {e}")
            return f"[Error getting page: {e}]"

    async def _get_current_url(self) -> str:
        """Get current page URL from tabs."""
        try:
            result = await self.playwright.call_tool("browser_tab_list", {})
            if result.get("success"):
                content = result.get("content", "")
                if "http" in content:
                    urls = re.findall(r'https?://[^\s\'">\]]+', content)
                    if urls:
                        return urls[0]
        except Exception as e:
            logger.debug(f"Could not get current URL: {e}")

        return "unknown"


# Convenience function for coordinator
async def browser_control(
    task: str,
    on_step: Optional[Callable] = None,
    max_steps: int = 75,
    context: Optional[dict] = None
) -> dict:
    """
    Control the browser to complete a task.

    Args:
        task: What to accomplish in the browser
        on_step: Optional callback for progress updates
        max_steps: Maximum number of actions to take (default 75 for long tasks)
        context: Optional context with resume_path, target_count, user_name, etc.

    Returns:
        {success: bool, result: str, steps_completed: list, error: str}
    """
    agent = BrowserAgent(max_steps=max_steps)
    return await agent.run(task, on_step=on_step, context=context)
