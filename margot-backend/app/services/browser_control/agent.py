"""
Browser Agent - Agentic browser control with agent-driven skill discovery.

BROWSER-004: Task Decomposition & Completion Tracking
BROWSER-006: Agent-Driven Skill Discovery
BROWSER-007: Reliability & State Verification
BROWSER-008: Reliability Layer Fixes (loop detection, input element handling, tabs)
BROWSER-009: Latency Optimization (removed fixed sleeps, parallel state capture)
BROWSER-010: Memory Architecture - Learn from successful/failed workflows
BROWSER-015: Ralph Wiggum Loop Pattern (NEW)
"""

import asyncio
import json
import logging
import os
import re
from typing import Callable, Optional, List, Dict, Any
from urllib.parse import urlparse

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

# BROWSER-010: Memory system integration
from app.services.memory.procedural import ProceduralMemory
from app.database import get_db_session

# BROWSER-015: Ralph Loop & Orchestrator
from .ralph_loop import RalphLoop, LoopConfig
from .orchestrator import BrowserOrchestrator, linkedin_apply_plan, pagespeed_audit_plan, FailureMode, OrchestrationPlan, LoopTask

load_dotenv()

logger = logging.getLogger(__name__)

class BrowserAgent:
    """
    Browser Agent with Ralph Loop architecture.
    
    Uses BrowserOrchestrator to manage sequences of tasks, each executing
    in a Ralph Loop for reliable, verified progress.
    """

    def __init__(
        self,
        max_steps: int = 75,
        max_retries_per_step: int = 3,
        model: str = "x-ai/grok-4.1-fast",
        enable_memory: bool = True,
        user_id: Optional[str] = None
    ):
        self.max_steps = max_steps
        self.max_retries_per_step = max_retries_per_step
        self.model = model
        self.user_id = user_id
        self.playwright: Optional[PlaywrightMCPClient] = None

        # Skill system (BROWSER-006)
        self.skill_registry: SkillRegistry = get_skill_registry()
        
        # File handler (lazy init)
        self.file_handler: Optional[BrowserFileHandler] = None

        # Internal tool names for routing
        self.internal_tool_names = get_internal_tool_names()

        # BROWSER-010: Memory system
        self.enable_memory = enable_memory
        self.procedural_memory_read = ProceduralMemory(user_id=user_id)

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

    async def run(
        self,
        task: str,
        on_step: Optional[Callable] = None,
        context: Optional[dict] = None
    ) -> dict:
        """
        Execute a browser task using Ralph Loop Orchestration.
        """
        # Verify Chrome is connected
        connection = await check_chrome_connection()
        if not connection:
            return {
                "success": False,
                "error": "Chrome not connected",
                "message": "Please launch Chrome with: margot-chrome"
            }

        try:
            self.playwright = await self._ensure_playwright()
        except Exception as e:
            logger.error(f"Failed to initialize Playwright: {e}")
            return {
                "success": False,
                "error": f"Failed to initialize browser control: {e}"
            }

        # Load skill if needed (for site knowledge in decomposition)
        skill_content = self._load_skill_for_task(task)
        
        # Create execution plan
        plan = await self._create_execution_plan(task, context, skill_content)
        
        # Create orchestrator
        orchestrator = BrowserOrchestrator(
            self.playwright,
            model="openai/gpt-4o-mini",  # Fast, cheap for iterations (via OpenRouter)
            tool_executor=self._execute_tool
        )
        orchestrator.skill_content = skill_content
        
        # Helper to bridge orchestrator progress to frontend on_step
        def progress_bridge(completed: int, total: int, status: str):
            if on_step:
                # Fire and forget callback wrapper
                asyncio.create_task(self._report_progress(on_step, completed, total, status))

        # Execute plan
        result = await orchestrator.execute_plan(
            plan,
            on_progress=progress_bridge
        )
        
        return {
            "success": result.success,
            "result": result.summary,
            "completed": result.completed_cycles,
            "total": result.total_cycles,
            "details": result.details,
            "failure_reason": result.failure_reason
        }

    async def _report_progress(self, on_step_callback, completed, total, status):
        """Async wrapper for progress reporting."""
        try:
            await on_step_callback({
                "current_step": completed + 1,
                "total_steps": total,
                "step_description": status,
                "completed": [],
                "url": "unknown",
                "retry": 0,
                "skill_loaded": False
            })
        except Exception as e:
            logger.warning(f"on_step callback failed: {e}")

    def _load_skill_for_task(self, task: str) -> Optional[str]:
        """Load relevant skill if task matches a known domain."""
        # Simple keyword matching for now
        if "linkedin" in task.lower():
            return self.skill_registry.load_skill("linkedin_jobs")
        return None

    def _extract_job_count(self, task: str) -> int:
        """Extract job count from task text like 'apply to one job' or 'apply to 5 jobs'."""
        task_lower = task.lower()

        # Word-to-number mapping
        word_numbers = {
            "one": 1, "a": 1, "1": 1,
            "two": 2, "2": 2,
            "three": 3, "3": 3,
            "four": 4, "4": 4,
            "five": 5, "5": 5,
            "six": 6, "6": 6,
            "seven": 7, "7": 7,
            "eight": 8, "8": 8,
            "nine": 9, "9": 9,
            "ten": 10, "10": 10,
        }

        # Try patterns like "apply to X job(s)", "X job application(s)"
        # Pattern: "apply to <number> job"
        match = re.search(r'apply to (\w+) jobs?', task_lower)
        if match:
            num_word = match.group(1)
            if num_word in word_numbers:
                return word_numbers[num_word]
            try:
                return int(num_word)
            except ValueError:
                pass

        # Pattern: "<number> job application"
        match = re.search(r'(\w+) job applications?', task_lower)
        if match:
            num_word = match.group(1)
            if num_word in word_numbers:
                return word_numbers[num_word]
            try:
                return int(num_word)
            except ValueError:
                pass

        # Pattern: just a number before "jobs" or "applications"
        match = re.search(r'(\d+)\s*(?:jobs?|applications?)', task_lower)
        if match:
            return int(match.group(1))

        # Default to 1 (safer than 10)
        return 1

    async def _create_execution_plan(
        self,
        task: str,
        context: Optional[dict],
        skill_content: Optional[str]
    ) -> OrchestrationPlan:
        """Use LLM to decompose task into Ralph loops."""
        
        # For known patterns, use pre-built plans
        if "linkedin" in task.lower() and "apply" in task.lower():
            count = 1  # Default to 1 for safety

            # Try to extract count from context first
            if context and context.get("target_count"):
                try:
                    count = int(context.get("target_count"))
                except (ValueError, TypeError):
                    count = 1
            else:
                # Extract count from task text
                count = self._extract_job_count(task)

            # Extract job query from task if possible
            job_query = "AI Engineer"  # Default
            if "apply to" in task.lower():
                parts = task.lower().split("apply to")
                if len(parts) > 1:
                    # heuristic extraction
                    query_part = parts[1].split("jobs")[0].strip()
                    if query_part:
                        job_query = query_part

            logger.info(f"[BROWSER] LinkedIn apply plan: count={count}, query='{job_query}'")
            return linkedin_apply_plan(job_query, count)
        
        if "pagespeed" in task.lower() and "audit" in task.lower():
             # Need URLs from context or extraction
             # Fallback to LLM creation for generic usage
             pass
        
        # For unknown tasks, have LLM create the plan
        return await self._llm_create_plan(task, skill_content)

    async def _llm_create_plan(self, task: str, skill_content: Optional[str]) -> OrchestrationPlan:
        """Ask LLM to decompose task into a sequence of loops."""
        prompt = f"""Decompose this browser task into a sequence of 1-5 "loops".
        
        A loop is a set of actions repeated until a success criteria is met.
        
        TASK: {task}
        
        {f"SKILL CONTEXT: {skill_content[:500]}..." if skill_content else ""}
        
        Return JSON structure:
        {{
            "loops": [
                {{
                    "name": "short_name",
                    "task": "Specific goal for this loop",
                    "success_criteria": "Verifiable visual state that means success",
                    "max_iterations": 10,
                    "timeout_seconds": 60,
                    "required": true
                }}
            ],
            "repeat_count": 1
        }}
        """
        
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1
            )
            
            data = json.loads(response.choices[0].message.content)
            
            loops = []
            for l in data.get("loops", []):
                loops.append(LoopTask(
                    name=l.get("name"),
                    task=l.get("task"),
                    success_criteria=l.get("success_criteria"),
                    max_iterations=l.get("max_iterations", 15),
                    timeout_seconds=l.get("timeout_seconds", 120),
                    required=l.get("required", True)
                ))
            
            return OrchestrationPlan(
                goal=task,
                loops=loops,
                repeat_count=data.get("repeat_count", 1)
            )
            
        except Exception as e:
            logger.error(f"Failed to create plan: {e}")
            # Fallback single loop
            return OrchestrationPlan(
                goal=task,
                loops=[LoopTask(
                    name="main_task",
                    task=task,
                    success_criteria="Task completed successfully",
                    max_iterations=20
                )]
            )

    async def _execute_tool(
        self,
        tool_name: str,
        params: dict,
        page_snapshot: str = ""
    ) -> dict:
        """
        Execute a tool - routes to internal tools or Playwright.
        Passed to BrowserOrchestrator/RalphLoop as tool_executor.
        """
        # Check if internal tool
        if tool_name in self.internal_tool_names:
            file_handler = await self._ensure_file_handler()
            result = await execute_internal_tool(
                tool_name=tool_name,
                params=params,
                skill_registry=self.skill_registry,
                file_handler=file_handler,
                browser_agent=self, # Pass self for cover letter generator if needed (though we moved logic to tools.py, execute_internal_tool might still use it if we didn't fully decouple)
                page_snapshot=page_snapshot,
                playwright=self.playwright
            )
            return result

        # Otherwise, it's a Playwright browser tool
        try:
            result = await self.playwright.call_tool(tool_name, params)
            return {"success": result.get("success", True), "result": result}
        except Exception as e:
            return {"success": False, "error": str(e)}


# Convenience function for simple usage
async def browser_control(
    task: str,
    on_step: Optional[Callable] = None,
    context: Optional[dict] = None,
    max_steps: int = 75,
    model: str = "x-ai/grok-4.1-fast"
) -> dict:
    """
    Convenience function to run a browser task.
    
    Args:
        task: The task to perform
        on_step: Optional callback for progress updates
        context: Optional context dict
        max_steps: Maximum steps allowed
        model: LLM model to use
        
    Returns:
        Result dict with success, result, details
    """
    agent = BrowserAgent(max_steps=max_steps, model=model)
    return await agent.run(task, on_step=on_step, context=context)
