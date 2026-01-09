"""
Browser Agent - Agentic browser control with agent-driven skill discovery.

BROWSER-004: Task Decomposition & Completion Tracking
BROWSER-006: Agent-Driven Skill Discovery
BROWSER-007: Reliability & State Verification
BROWSER-008: Reliability Layer Fixes (loop detection, input element handling, tabs)
BROWSER-009: Latency Optimization (removed fixed sleeps, parallel state capture)
BROWSER-010: Memory Architecture - Learn from successful/failed workflows

The agent decides when to load skills based on the task.
Skills provide site-specific knowledge for better automation.
Reliability layers verify actions and handle failures automatically.
Memory system enables learning from past executions.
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
    
    Memory Architecture (Bidirectional):
    - WRITES: Global (user_id=None) - universal browser learnings benefit all users
    - READS: Both global AND user-specific - leverages Margot's user knowledge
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

        # BROWSER-010: Memory system for learning from past workflows
        # Bidirectional memory architecture:
        # - Write global (user_id=None): Universal learnings like "Enter key more reliable than click"
        # - Read both global + user-specific: Leverage Margot's user knowledge + global patterns
        self.enable_memory = enable_memory
        self.procedural_memory_write = ProceduralMemory(user_id=None)  # Global for writes
        self.procedural_memory_read = ProceduralMemory(user_id=user_id)  # User+global for reads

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

    # =========================================================================
    # BROWSER-010: Memory System Methods
    # =========================================================================

    def _extract_task_tags(self, task: str) -> List[str]:
        """
        Extract relevant tags from task description for memory retrieval/storage.

        Args:
            task: Task description

        Returns:
            List of relevant tags
        """
        task_lower = task.lower()
        tags = []

        # Domain detection
        domain_keywords = {
            "linkedin": ["linkedin", "li.com"],
            "google": ["google", "gmail", "gdrive", "google drive", "google docs"],
            "twitter": ["twitter", "x.com", "tweet"],
            "facebook": ["facebook", "fb.com", "meta"],
            "github": ["github", "gh.com"],
            "youtube": ["youtube", "yt.com"],
            "amazon": ["amazon", "aws"],
        }

        for domain, keywords in domain_keywords.items():
            if any(kw in task_lower for kw in keywords):
                tags.append(domain)

        # Action detection
        action_keywords = {
            "search": ["search", "find", "look for", "lookup"],
            "job_application": ["apply", "application", "job apply"],
            "job_search": ["job", "jobs", "career", "position"],
            "posting": ["post", "tweet", "publish", "share"],
            "navigation": ["go to", "navigate", "open", "visit"],
            "login": ["login", "log in", "sign in", "authenticate"],
            "form_fill": ["fill", "enter", "type", "submit form"],
            "download": ["download", "save", "export"],
            "upload": ["upload", "attach", "send file"],
        }

        for action, keywords in action_keywords.items():
            if any(kw in task_lower for kw in keywords):
                tags.append(action)

        return tags

    def _extract_domain(self, url: str) -> Optional[str]:
        """
        Extract domain from URL for site-specific knowledge lookup.

        Args:
            url: URL string

        Returns:
            Domain string (e.g., 'linkedin.com') or None
        """
        if not url or url == "unknown":
            return None

        try:
            parsed = urlparse(url)
            domain = parsed.netloc
            # Remove www. prefix
            if domain.startswith("www."):
                domain = domain[4:]
            return domain
        except Exception:
            return None

    async def _retrieve_relevant_memories(
        self,
        task: str
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant workflows from procedural memory.
        
        Uses procedural_memory_read which queries both:
        - Global workflows (user_id=None) - universal browser learnings
        - User-specific workflows (user_id=X) - Margot's user knowledge

        Args:
            task: Task description

        Returns:
            List of relevant workflow memories
        """
        if not self.enable_memory:
            return []

        try:
            async with get_db_session() as db:
                # Query procedural memory for relevant workflows (global + user-specific)
                workflows = await self.procedural_memory_read.retrieve(
                    query=task,
                    db=db,
                    top_k=5,  # Increased to get both global and user workflows
                    filters={"min_success_rate": 0.7}
                )

                # Filter out failure patterns for task decomposition
                success_workflows = [
                    w for w in workflows
                    if not w.get("metadata", {}).get("is_failure", False)
                ]

                if success_workflows:
                    logger.info(
                        f"[BROWSER-010] Retrieved {len(success_workflows)} relevant workflows "
                        f"for task decomposition"
                    )

                return success_workflows

        except Exception as e:
            logger.warning(f"[BROWSER-010] Failed to retrieve memories: {e}")
            return []

    async def _get_site_knowledge(
        self,
        domain: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get site-specific knowledge from memory.

        Args:
            domain: Website domain (e.g., 'linkedin.com')

        Returns:
            Site knowledge dict or None
        """
        if not self.enable_memory or not domain:
            return None

        try:
            # Extract base domain for matching (e.g., 'linkedin' from 'linkedin.com')
            base_domain = domain.split('.')[0] if '.' in domain else domain

            async with get_db_session() as db:
                results = await self.procedural_memory_read.get_by_tags(
                    db=db,
                    tags=[base_domain, "site_knowledge"],
                    limit=1
                )

                if results:
                    logger.info(f"[BROWSER-010] Found site knowledge for {domain}")
                    return results[0]

                # Also check for failure patterns to avoid
                failures = await self.procedural_memory_read.retrieve_by_tags(
                    db=db,
                    tags=[base_domain, "failure"],
                    match_all=True,
                    limit=3
                )

                if failures:
                    logger.info(f"[BROWSER-010] Found {len(failures)} failure patterns for {domain}")
                    return {
                        "type": "failure_patterns",
                        "failures": [f.get("workflow_template", {}).get("failure", {}) for f in failures]
                    }

                return None

        except Exception as e:
            logger.warning(f"[BROWSER-010] Failed to get site knowledge: {e}")
            return None

    async def _store_successful_workflow(
        self,
        task: str,
        steps: List[Dict[str, Any]],
        total_iterations: int
    ) -> Optional[str]:
        """
        Store a successful workflow for future reference.

        Args:
            task: Original task description
            steps: List of completed steps
            total_iterations: Total iterations taken

        Returns:
            Workflow memory ID or None
        """
        if not self.enable_memory:
            return None

        try:
            tags = self._extract_task_tags(task) + ["browser_workflow"]

            workflow_template = {
                "original_task": task,
                "steps": [
                    {
                        "index": s.get("index", i),
                        "description": s.get("description", ""),
                        "iterations": s.get("iterations", 1),
                        "forced": s.get("forced", False)
                    }
                    for i, s in enumerate(steps)
                ],
                "total_iterations": total_iterations,
                "forced_steps": sum(1 for s in steps if s.get("forced", False)),
                "skill_used": self.loaded_skill_content is not None
            }

            # Generate a name based on tags
            name_parts = [t for t in tags if t not in ["browser_workflow"]]
            workflow_name = f"browser_workflow_{'_'.join(name_parts[:2]) if name_parts else 'general'}"

            async with get_db_session() as db:
                # Write to global memory (user_id=None) so universal browser learnings
                # benefit all users - e.g., "Enter key more reliable than clicking search"
                memory_id = await self.procedural_memory_write.create_workflow(
                    db=db,
                    name=workflow_name,
                    workflow_template=workflow_template,
                    description=task,
                    tags=tags,
                    metadata={"is_failure": False, "step_count": len(steps)}
                )

                logger.info(
                    f"[BROWSER-010] Stored successful workflow: {workflow_name} "
                    f"({len(steps)} steps, tags={tags})"
                )
                return memory_id

        except Exception as e:
            logger.warning(f"[BROWSER-010] Failed to store successful workflow: {e}")
            return None

    async def _store_failure_pattern(
        self,
        task: str,
        failed_step_index: int,
        error: str,
        steps_before_failure: List[Dict[str, Any]]
    ) -> Optional[str]:
        """
        Store a failure pattern to avoid in future.

        Args:
            task: Original task description
            failed_step_index: Index of the step that failed
            error: Error message
            steps_before_failure: Steps completed before failure

        Returns:
            Failure memory ID or None
        """
        if not self.enable_memory:
            return None

        try:
            tags = self._extract_task_tags(task) + ["failure", "anti_pattern"]

            workflow_template = {
                "original_task": task,
                "failure": {
                    "step_index": failed_step_index,
                    "error": error,
                    "successful_steps": len(steps_before_failure)
                },
                "steps_before_failure": [
                    {
                        "index": s.get("index", i),
                        "description": s.get("description", "")
                    }
                    for i, s in enumerate(steps_before_failure)
                ]
            }

            name_parts = [t for t in tags if t not in ["failure", "anti_pattern"]]
            failure_name = f"browser_failure_{'_'.join(name_parts[:2]) if name_parts else 'general'}"

            async with get_db_session() as db:
                # Write to global memory (user_id=None) so failure patterns
                # are learned across all users
                memory_id = await self.procedural_memory_write.create_workflow(
                    db=db,
                    name=failure_name,
                    workflow_template=workflow_template,
                    description=f"FAILURE: {task} - {error}",
                    tags=tags,
                    metadata={"is_failure": True}
                )

                logger.info(
                    f"[BROWSER-010] Stored failure pattern: {failure_name} "
                    f"(failed at step {failed_step_index})"
                )
                return memory_id

        except Exception as e:
            logger.warning(f"[BROWSER-010] Failed to store failure pattern: {e}")
            return None

    def _format_memory_context(self, memories: List[Dict[str, Any]]) -> str:
        """
        Format retrieved memories for inclusion in prompts.

        Args:
            memories: List of workflow memories

        Returns:
            Formatted string for prompt injection
        """
        if not memories:
            return ""

        lines = []
        for i, mem in enumerate(memories, 1):
            template = mem.get("workflow_template", {})
            steps = template.get("steps", [])
            success_rate = mem.get("success_rate", 1.0)
            usage_count = mem.get("usage_count", 0)

            lines.append(f"### Workflow {i}: {mem.get('name', 'Unknown')}")
            lines.append(f"- **Success Rate:** {success_rate:.0%} ({usage_count} uses)")
            lines.append(f"- **Original Task:** {template.get('original_task', 'N/A')}")
            lines.append(f"- **Steps:**")

            for step in steps[:5]:  # Limit to first 5 steps
                desc = step.get("description", "Unknown step")
                lines.append(f"  {step.get('index', 0)+1}. {desc}")

            if len(steps) > 5:
                lines.append(f"  ... and {len(steps) - 5} more steps")

            lines.append("")

        return "\n".join(lines)

    def _format_site_knowledge(self, site_knowledge: Optional[Dict[str, Any]]) -> str:
        """
        Format site-specific knowledge for inclusion in prompts.

        Args:
            site_knowledge: Site knowledge dict

        Returns:
            Formatted string for prompt injection
        """
        if not site_knowledge:
            return ""

        lines = []

        # Handle failure patterns
        if site_knowledge.get("type") == "failure_patterns":
            lines.append("### Known Failure Patterns (AVOID these approaches)")
            for failure in site_knowledge.get("failures", [])[:3]:
                error = failure.get("error", "Unknown error")
                step_idx = failure.get("step_index", "?")
                lines.append(f"- Failed at step {step_idx}: {error}")
            return "\n".join(lines)

        # Handle site knowledge
        template = site_knowledge.get("workflow_template", {})

        if "quirks" in template:
            lines.append("### Site-Specific Quirks")
            for quirk in template["quirks"][:5]:
                issue = quirk.get("issue", "Unknown")
                solution = quirk.get("solution", "No solution")
                lines.append(f"- **{issue}**: {solution}")

        if "common_selectors" in template:
            lines.append("\n### Reliable Selectors")
            for element, selectors in list(template["common_selectors"].items())[:5]:
                selector = selectors[0] if isinstance(selectors, list) else selectors
                lines.append(f"- **{element}**: `{selector}`")

        return "\n".join(lines)

    # =========================================================================
    # BROWSER-011a: Cover Letter Generation
    # =========================================================================

    async def _extract_job_context(self, snapshot: str) -> Dict[str, Any]:
        """
        Extract job context from current page snapshot for cover letter generation.

        Uses LLM to parse job details from LinkedIn job posting.

        Args:
            snapshot: Current page accessibility snapshot

        Returns:
            Dict with job_title, company_name, requirements, responsibilities, etc.
        """
        extraction_prompt = f"""Extract job information from this LinkedIn job posting:

{snapshot[:8000]}

Return JSON with:
{{
    "job_title": "exact job title",
    "company_name": "company name",
    "company_description": "1-2 sentence about the company if available",
    "job_type": "remote/hybrid/on-site if mentioned",
    "requirements": ["requirement 1", "requirement 2", ...],
    "responsibilities": ["responsibility 1", "responsibility 2", ...],
    "nice_to_have": ["optional qualification 1", ...]
}}

Extract only what's explicitly stated. Return valid JSON only."""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Extract structured job data. Return valid JSON only."},
                    {"role": "user", "content": extraction_prompt}
                ],
                temperature=0.1,
                max_tokens=1500
            )

            content = response.choices[0].message.content
            # Clean up potential markdown code blocks
            content = content.strip()
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            content = content.strip()

            job_context = json.loads(content)
            logger.info(
                f"[COVER-LETTER] Extracted job context: {job_context.get('job_title')} "
                f"at {job_context.get('company_name')}"
            )
            return job_context

        except Exception as e:
            logger.warning(f"[COVER-LETTER] Job context extraction failed: {e}")
            return {
                "job_title": "Unknown Position",
                "company_name": "Unknown Company",
                "requirements": [],
                "responsibilities": []
            }

    async def generate_cover_letter(
        self,
        snapshot: str,
        job_context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Generate a tailored cover letter for the current job posting.

        Args:
            snapshot: Current page accessibility snapshot
            job_context: Pre-extracted job context (optional, will extract if not provided)

        Returns:
            Generated cover letter text
        """
        from .cover_letter import get_cover_letter_generator
        from .user_config import get_user_context, get_example_cover_letters

        # Extract job context if not provided
        if job_context is None:
            job_context = await self._extract_job_context(snapshot)

        # Get user context and examples
        user_context = get_user_context()
        example_letters = get_example_cover_letters()

        # Generate cover letter
        generator = get_cover_letter_generator()
        cover_letter = await generator.generate(
            job_context=job_context,
            user_context=user_context,
            example_letters=example_letters,
            max_words=250
        )

        logger.info(
            f"[COVER-LETTER] Generated {len(cover_letter.split())} word letter "
            f"for {job_context.get('job_title')} at {job_context.get('company_name')}"
        )

        return cover_letter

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

                # BROWSER-010: Store successful workflow for future learning
                await self._store_successful_workflow(
                    task=task,
                    steps=completed_steps,
                    total_iterations=iteration
                )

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
                    error_msg = f"Failed step {current_step_index + 1}: {step_desc}"

                    # BROWSER-010: Store failure pattern for future avoidance
                    await self._store_failure_pattern(
                        task=task,
                        failed_step_index=current_step_index,
                        error=action.get("reason", "Max retries exceeded"),
                        steps_before_failure=completed_steps
                    )

                    return {
                        "success": False,
                        "error": error_msg,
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

                result = await self._execute_tool(tool_name, tool_params, page_snapshot=snapshot)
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
                        fallback_succeeded = False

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
                            else:
                                # BROWSER-014: All standard fallbacks exhausted - try visual_click
                                if fallback_type == "click_failed" and tool_name == "browser_click":
                                    element_desc = tool_params.get("element", "")
                                    if element_desc:
                                        print(f"[BROWSER] Standard fallbacks exhausted, trying visual_click for: {element_desc}")
                                        visual_result = await self._execute_tool(
                                            "visual_click",
                                            {"target": element_desc, "context": f"current URL: {current_url}"},
                                            page_snapshot=snapshot
                                        )
                                        if visual_result.get("success"):
                                            print(f"[BROWSER] ✓ Visual click succeeded: {visual_result.get('result', '')}")
                                            fallback_succeeded = True
                                        else:
                                            print(f"[BROWSER] ⚠ Visual click also failed: {visual_result.get('error', '')}")

                        # Record even failed action for loop detection
                        self.loop_detector.record_action(action, current_url, current_step_index)
            else:
                print(f"[BROWSER] No tool in response")

            # BROWSER-009: Removed fixed sleeps - verification layer handles timing
            # The verify_action() method already waits before checking state
            # Playwright MCP also waits for action completion internally

        # Max iterations reached
        print(f"[BROWSER] FAILED: Max iterations ({self.max_steps}) reached")

        # BROWSER-010: Store failure pattern for future avoidance
        await self._store_failure_pattern(
            task=task,
            failed_step_index=current_step_index,
            error=f"Max iterations ({self.max_steps}) reached",
            steps_before_failure=completed_steps
        )

        return {
            "success": False,
            "error": "Max iterations reached",
            "steps_completed": [s["description"] for s in completed_steps],
            "steps_remaining": len(steps) - current_step_index
        }

    async def _execute_tool(
        self,
        tool_name: str,
        params: dict,
        page_snapshot: str = ""
    ) -> dict:
        """
        Execute a tool - routes to internal tools or Playwright.

        Args:
            tool_name: Name of the tool to execute
            params: Tool parameters
            page_snapshot: Current page snapshot (for cover letter generation)
        """
        # Check if internal tool
        if tool_name in self.internal_tool_names:
            file_handler = await self._ensure_file_handler()
            result = await execute_internal_tool(
                tool_name=tool_name,
                params=params,
                skill_registry=self.skill_registry,
                file_handler=file_handler,
                browser_agent=self,
                page_snapshot=page_snapshot,
                playwright=self.playwright  # BROWSER-014: For visual_click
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

        BROWSER-010: Now includes memory context from past successful workflows.
        """
        # BROWSER-010: Retrieve relevant memories for task decomposition
        relevant_memories = await self._retrieve_relevant_memories(task)
        memory_context = self._format_memory_context(relevant_memories)

        if memory_context:
            print(f"[BROWSER-010] Including {len(relevant_memories)} relevant workflow(s) in decomposition")

        prompt = get_task_decomposition_prompt(
            skill_directory=skill_directory,
            memory_context=memory_context
        )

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

        BROWSER-010: Now includes site-specific knowledge from memory.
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
        # Increased from 12K to 24K for large pages like LinkedIn job search
        if len(page_content) > 24000:
            page_content = page_content[:12000] + "\n\n[...truncated...]\n\n" + page_content[-12000:]

        step_desc = current_step.get("description", f"Step {step_index + 1}")

        # BROWSER-010: Get site-specific knowledge from memory
        current_domain = self._extract_domain(current_url)
        site_knowledge = await self._get_site_knowledge(current_domain) if current_domain else None
        site_knowledge_text = self._format_site_knowledge(site_knowledge)

        # Get prompt with skill content and site knowledge if available
        system_prompt = get_step_execution_prompt(
            skill_directory=skill_directory,
            loaded_skill_content=self.loaded_skill_content,
            site_knowledge=site_knowledge_text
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
    context: Optional[dict] = None,
    enable_memory: bool = True,
    user_id: Optional[str] = None
) -> dict:
    """
    Control the browser to complete a task.

    Args:
        task: What to accomplish in the browser
        on_step: Optional callback for progress updates
        max_steps: Maximum number of actions to take (default 75 for long tasks)
        context: Optional context with resume_path, target_count, user_name, etc.
        enable_memory: Whether to use memory system for learning (default True)
        user_id: Optional user ID for bidirectional memory (reads user + global workflows)

    Returns:
        {success: bool, result: str, steps_completed: list, error: str}

    BROWSER-010: Memory integration enables learning from past workflows.
    - Writes to global memory (user_id=None) - universal learnings
    - Reads from both global AND user-specific memory (if user_id provided)
    """
    agent = BrowserAgent(
        max_steps=max_steps,
        enable_memory=enable_memory,
        user_id=user_id
    )
    return await agent.run(task, on_step=on_step, context=context)
