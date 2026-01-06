"""
Browser Agent - Agentic browser control with task decomposition.

BROWSER-004: Task Decomposition & Completion Tracking

Before executing, breaks the task into a checklist of discrete steps.
Tracks completion of each step. Doesn't stop until ALL steps are done.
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
from .prompts import TASK_DECOMPOSITION_PROMPT, STEP_EXECUTION_PROMPT
from .connection import check_chrome_connection

# Ensure env vars are loaded
load_dotenv()

logger = logging.getLogger(__name__)


class BrowserAgent:
    """
    Browser Agent with task decomposition and step tracking.

    Flow:
    1. DECOMPOSE: Break task into discrete steps
    2. EXECUTE: Work through each step with observe-act loop
    3. VERIFY: Don't stop until ALL steps are complete
    """

    def __init__(
        self,
        max_steps: int = 30,
        max_retries_per_step: int = 3,
        model: str = "x-ai/grok-4.1-fast"
    ):
        self.max_steps = max_steps
        self.max_retries_per_step = max_retries_per_step
        self.model = model
        self.playwright: Optional[PlaywrightMCPClient] = None

        # Get API key with validation
        api_key = os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY not set in environment")

        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key
        )

    async def _ensure_playwright(self) -> PlaywrightMCPClient:
        """Get Playwright client, initializing if needed."""
        if not self.playwright:
            self.playwright = await get_playwright_client(use_cdp=True)
        return self.playwright

    async def run(
        self,
        task: str,
        on_step: Optional[Callable] = None
    ) -> dict:
        """
        Execute a browser task with decomposition and tracking.

        Args:
            task: What the user wants to accomplish
            on_step: Optional callback for progress updates

        Returns:
            {success: bool, result: str, steps_completed: list, error: str}
        """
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

        # =====================================================================
        # PHASE 1: DECOMPOSE TASK INTO STEPS
        # =====================================================================
        print(f"[BROWSER] Decomposing task: {task}")
        steps = await self._decompose_task(task)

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
        # PHASE 2: EXECUTE WITH TRACKING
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
                    "iterations": iteration
                }

            current_step = steps[current_step_index]
            step_desc = current_step.get("description", f"Step {current_step_index + 1}")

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
                        "retry": retry_count
                    })
                except Exception as e:
                    logger.warning(f"on_step callback failed: {e}")

            print(f"[BROWSER] Step {current_step_index + 1}/{len(steps)}: {step_desc}")

            # Debug: Show snapshot preview to verify refs are present
            if snapshot and len(snapshot) > 100:
                # Show first 500 chars to see if refs are present
                preview = snapshot[:500].replace('\n', ' ')
                print(f"[BROWSER] Snapshot preview: {preview}...")
                # Check if refs are in the snapshot
                if "[ref=" in snapshot or "ref=" in snapshot:
                    print(f"[BROWSER] ✓ Found refs in snapshot")
                else:
                    print(f"[BROWSER] ⚠ WARNING: No refs found in snapshot!")

            # Decide action for current step
            action = await self._get_action_for_step(
                task=task,
                current_step=current_step,
                step_index=current_step_index,
                total_steps=len(steps),
                completed_steps=completed_steps,
                page_content=snapshot,
                current_url=current_url
            )

            print(f"[BROWSER] Action response: {action}")

            # Check if step is already complete
            if action.get("step_complete"):
                print(f"[BROWSER] ✓ Step {current_step_index + 1} complete: {action.get('reasoning', '')}")
                completed_steps.append({
                    "index": current_step_index,
                    "description": step_desc,
                    "iterations": retry_count + 1
                })
                current_step_index += 1
                retry_count = 0
                continue

            # Check for step failure
            if action.get("step_failed"):
                retry_count += 1
                print(f"[BROWSER] Step {current_step_index + 1} failed (attempt {retry_count}): {action.get('reason', 'Unknown')}")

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
                print(f"[BROWSER] Action: {tool_name}({tool_params})")
                try:
                    result = await self.playwright.call_tool(tool_name, tool_params)
                    # Log full result for debugging
                    result_content = result.get("content", "")
                    if len(result_content) > 200:
                        result_preview = result_content[:200] + "..."
                    else:
                        result_preview = result_content
                    print(f"[BROWSER] Tool result: success={result.get('success')}, content={result_preview}")

                    if result.get("success"):
                        print(f"[BROWSER] Action succeeded")
                    else:
                        print(f"[BROWSER] Action returned error: {result.get('error', 'Unknown')}")
                        retry_count += 1
                except Exception as e:
                    print(f"[BROWSER] Action exception: {e}")
                    retry_count += 1
            else:
                print(f"[BROWSER] No tool in response: {action}")

            # Wait for page to update (longer for navigation/click)
            if tool_name in ["browser_navigate", "browser_click"]:
                await asyncio.sleep(1.5)  # Longer wait for page load
                # Check if URL changed after click (indicates successful navigation)
                new_url = await self._get_current_url()
                if new_url != current_url and new_url != "unknown":
                    print(f"[BROWSER] URL changed: {current_url} → {new_url}")
            else:
                await asyncio.sleep(0.5)

        # Max iterations reached
        print(f"[BROWSER] FAILED: Max iterations ({self.max_steps}) reached. Completed {len(completed_steps)}/{len(steps)} steps")
        return {
            "success": False,
            "error": "Max iterations reached",
            "steps_completed": [s["description"] for s in completed_steps],
            "steps_remaining": len(steps) - current_step_index
        }

    async def _decompose_task(self, task: str) -> list[dict]:
        """
        Break task into discrete, sequential steps.

        Returns:
            List of step dicts: [{"description": "...", "type": "..."}, ...]
        """
        messages = [
            {"role": "system", "content": TASK_DECOMPOSITION_PROMPT},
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
        current_url: str
    ) -> dict:
        """
        Decide what action to take for the current step.

        Returns:
            {tool: str, params: dict} or
            {step_complete: True, reasoning: str} or
            {step_failed: True, reason: str}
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

        messages = [
            {"role": "system", "content": STEP_EXECUTION_PROMPT},
            {"role": "user", "content": f"""OVERALL TASK: {task}

PROGRESS: Step {step_index + 1} of {total_steps}

COMPLETED STEPS:
{completed_text}

CURRENT STEP: {step_desc}

CURRENT URL: {current_url}

PAGE CONTENT:
{page_content}

What action should I take to complete the current step? Respond with JSON only."""}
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
    max_steps: int = 30
) -> dict:
    """
    Control the browser to complete a task.

    Args:
        task: What to accomplish in the browser
        on_step: Optional callback for progress updates
        max_steps: Maximum number of actions to take (default 30)

    Returns:
        {success: bool, result: str, steps_completed: list, error: str}
    """
    agent = BrowserAgent(max_steps=max_steps)
    return await agent.run(task, on_step=on_step)
