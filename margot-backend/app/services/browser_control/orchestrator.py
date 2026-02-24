"""
Browser Orchestrator - Manages sequences of Ralph Loops.

Holds the task plan and progress. Individual loops are stateless.
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Callable, Any, TYPE_CHECKING

if TYPE_CHECKING:
    from .trace_collector import Lobster2TraceCollector
from enum import Enum
from time import time

from app.config import settings
from app.mcp.playwright_client import PlaywrightMCPClient
from .ralph_loop import RalphLoop, LoopConfig, RalphResult, LoopExitReason

logger = logging.getLogger(__name__)


class FailureMode(Enum):
    """How to handle loop failures."""

    FAIL_FAST = "fail_fast"  # Stop everything on first required failure
    SKIP_CYCLE = "skip_cycle"  # Skip rest of current cycle, continue to next
    CONTINUE = "continue"  # Log failure and continue (dangerous)


@dataclass
class LoopTask:
    """A single Ralph loop to execute."""

    name: str
    task: str
    success_criteria: str
    max_iterations: int = 15
    timeout_seconds: int = 120
    required: bool = True  # If False, failure doesn't trigger failure mode


@dataclass
class OrchestrationPlan:
    """Plan for executing multiple Ralph loops."""

    goal: str
    loops: List[LoopTask]
    repeat_count: int = 1  # For "apply to 10 jobs" style tasks
    skill_name: Optional[str] = None
    failure_mode: FailureMode = FailureMode.FAIL_FAST
    min_success_rate: float = 0.0  # 0 = any failure is overall failure


@dataclass
class OrchestrationResult:
    """Result of orchestrated execution."""

    success: bool
    completed_cycles: int
    total_cycles: int
    completed_loops: int
    total_loops: int
    iterations_used: int
    elapsed_seconds: float
    summary: str
    details: List[dict] = field(default_factory=list)
    failure_reason: Optional[str] = None


class BrowserOrchestrator:
    """
    Orchestrates multiple Ralph Loops for complex tasks.

    Example: "Apply to 10 jobs" becomes:
    - Loop 1: Find next Easy Apply job (repeat 10x)
    - Loop 2: Complete application (repeat 10x)
    - Loop 3: Return to list (repeat 10x)

    Failure modes:
    - FAIL_FAST: Stop everything on first required-loop failure
    - SKIP_CYCLE: Skip rest of current cycle, try next cycle
    - CONTINUE: Log and continue (use with caution)
    """

    def __init__(
        self,
        playwright: PlaywrightMCPClient,
        model: str = settings.browser_model,
        fallback_model: Optional[str] = settings.browser_model_fallback,
        tool_executor: Optional[Callable[[str, dict, str], Any]] = None,
        trace_collector: Optional["Lobster2TraceCollector"] = None,
    ):
        self.playwright = playwright
        self.model = model
        self.fallback_model = fallback_model
        self.tool_executor = tool_executor
        self.trace_collector = trace_collector
        self.skill_content: Optional[str] = None
        self.recorded_flows: Optional[Dict[str, Any]] = None
        self.placeholder_overrides: Optional[Dict[str, str]] = None
        # Legacy single-flow fields (backward compat)
        self.recorded_flow: Optional[dict] = None
        self.recorded_flow_name: Optional[str] = None

    async def load_skill(self, skill_name: str) -> bool:
        """Load a skill for use in loops."""
        from .skills.registry import get_skill_registry

        registry = get_skill_registry()
        content = registry.load_skill(skill_name)
        if content:
            self.skill_content = content
            return True
        return False

    async def execute_plan(
        self,
        plan: OrchestrationPlan,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
    ) -> OrchestrationResult:
        """
        Execute an orchestration plan.

        Args:
            plan: The plan to execute
            on_progress: Callback(completed_cycles, total_cycles, status_message)
        """
        start_time = time()

        if plan.skill_name:
            await self.load_skill(plan.skill_name)

        total_loops = len(plan.loops) * plan.repeat_count
        completed_loops = 0
        completed_cycles = 0
        iterations_used = 0
        details = []
        failure_reason = None
        should_pin_linkedin_tab = self._should_pin_linkedin_tab(plan)

        # Outer loop: Repeat the sequence N times (cycles)
        for cycle in range(plan.repeat_count):
            # LOBSTER2-005: Update trace cycle
            if self.trace_collector:
                self.trace_collector.set_cycle(cycle + 1)

            if on_progress:
                on_progress(
                    completed_cycles,
                    plan.repeat_count,
                    f"Starting cycle {cycle + 1}/{plan.repeat_count}",
                )
            logger.info(
                f"[ORCHESTRATOR] Starting cycle {cycle + 1}/{plan.repeat_count}"
            )

            cycle_success = True

            # Inner loop: Execute sequence of Ralph Loops
            for loop_task in plan.loops:
                if on_progress:
                    on_progress(
                        completed_cycles,
                        plan.repeat_count,
                        f"Cycle {cycle + 1}: {loop_task.name}",
                    )
                logger.info(f"[ORCHESTRATOR] Entering loop: {loop_task.name}")
                # Ensure we are operating on a LinkedIn tab only for LinkedIn plans.
                if should_pin_linkedin_tab:
                    await self._ensure_linkedin_tab_selected()

                config = LoopConfig(
                    task=loop_task.task,
                    success_criteria=loop_task.success_criteria,
                    max_iterations=loop_task.max_iterations,
                    timeout_seconds=loop_task.timeout_seconds,
                    model=self.model,
                    fallback_model=self.fallback_model,
                    skill_context=self.skill_content,
                    recorded_flows=self.recorded_flows,
                    placeholder_overrides=self.placeholder_overrides,
                    # Legacy fields for backward compat
                    recorded_flow=self.recorded_flow,
                    recorded_flow_name=self.recorded_flow_name,
                )

                ralph = RalphLoop(
                    config,
                    self.playwright,
                    self.tool_executor,
                    trace_collector=self.trace_collector,
                )
                ralph.trace_loop_name = loop_task.name
                result = await ralph.run()
                logger.info(
                    "[ORCHESTRATOR] Loop result: "
                    f"name={loop_task.name} success={result.success} "
                    f"exit={result.exit_reason.value} iterations={result.iterations}"
                )

                iterations_used += result.iterations
                details.append(
                    {
                        "cycle": cycle + 1,
                        "loop": loop_task.name,
                        "success": result.success,
                        "exit_reason": result.exit_reason.value,
                        "iterations": result.iterations,
                        "elapsed_seconds": result.elapsed_seconds,
                        "message": result.final_message,
                    }
                )

                if result.success:
                    completed_loops += 1
                elif loop_task.required:
                    if self._should_soften_required_failure(loop_task, result):
                        details[-1]["softened_failure"] = True
                        details[-1]["softened_reason"] = "auth_loop_transient"
                        completed_loops += 1
                        logger.warning(
                            "[ORCHESTRATOR] Softening required auth-loop failure '%s' (exit=%s)",
                            loop_task.name,
                            result.exit_reason.value,
                        )
                        continue

                    # Required loop failed
                    cycle_success = False
                    failure_reason = f"Required loop '{loop_task.name}' failed: {result.final_message}"

                    if plan.failure_mode == FailureMode.FAIL_FAST:
                        logger.error(
                            f"[ORCHESTRATOR] {failure_reason} - aborting (FAIL_FAST)"
                        )
                        self._emit_orchestration_completed_event(
                            success=False,
                            completed_cycles=completed_cycles,
                            total_cycles=plan.repeat_count,
                            failure_reason=failure_reason,
                        )
                        return OrchestrationResult(
                            success=False,
                            completed_cycles=completed_cycles,
                            total_cycles=plan.repeat_count,
                            completed_loops=completed_loops,
                            total_loops=total_loops,
                            iterations_used=iterations_used,
                            elapsed_seconds=time() - start_time,
                            summary=f"Aborted: {failure_reason}",
                            details=details,
                            failure_reason=failure_reason,
                        )
                    elif plan.failure_mode == FailureMode.SKIP_CYCLE:
                        logger.warning(
                            f"[ORCHESTRATOR] {failure_reason} - skipping rest of cycle"
                        )
                        break  # Break inner loop, continue to next cycle
                    # CONTINUE mode: just log and continue
                    else:
                        logger.warning(
                            f"[ORCHESTRATOR] {failure_reason} - continuing anyway"
                        )
                else:
                    # Optional loop failed - continue
                    completed_loops += 1  # Count as "attempted"

            if cycle_success:
                completed_cycles += 1
                logger.info(
                    f"[ORCHESTRATOR] ✓ Cycle {cycle + 1} completed successfully ({completed_cycles}/{plan.repeat_count} applications)"
                )
            else:
                logger.warning(
                    f"[ORCHESTRATOR] ✗ Cycle {cycle + 1} failed ({completed_cycles}/{plan.repeat_count} applications)"
                )

            # Brief pause between cycles
            if cycle < plan.repeat_count - 1:
                await asyncio.sleep(1)

        # Determine overall success
        if plan.min_success_rate > 0:
            success_rate = completed_cycles / plan.repeat_count
            success = success_rate >= plan.min_success_rate
        else:
            # Default: all cycles must succeed
            success = completed_cycles == plan.repeat_count

        logger.info(
            f"[ORCHESTRATOR] === FINAL RESULT: {completed_cycles}/{plan.repeat_count} applications completed ==="
        )

        self._emit_orchestration_completed_event(
            success=success,
            completed_cycles=completed_cycles,
            total_cycles=plan.repeat_count,
            failure_reason=failure_reason,
        )

        return OrchestrationResult(
            success=success,
            completed_cycles=completed_cycles,
            total_cycles=plan.repeat_count,
            completed_loops=completed_loops,
            total_loops=total_loops,
            iterations_used=iterations_used,
            elapsed_seconds=time() - start_time,
            summary=self._generate_summary(
                completed_cycles, plan.repeat_count, details
            ),
            details=details,
            failure_reason=failure_reason if not success else None,
        )

    async def _ensure_linkedin_tab_selected(self) -> None:
        """Select a LinkedIn jobs tab if one exists; log current tab URLs."""
        try:
            result = await self.playwright.call_tool("browser_tabs", {"action": "list"})
        except Exception as exc:
            logger.warning(f"[ORCHESTRATOR] Could not list tabs: {exc}")
            return

        if not (isinstance(result, dict) and result.get("success")):
            logger.warning(f"[ORCHESTRATOR] Could not list tabs: {result}")
            return

        content = result.get("content", "") or ""
        urls = re.findall(r'https?://[^\s\'"\]>]+', content)
        if urls:
            logger.info(f"[ORCHESTRATOR] Tabs: {urls}")

        linkedin_urls = [u for u in urls if "linkedin.com/jobs" in u]
        if not linkedin_urls:
            return

        target = linkedin_urls[0]
        target_index = urls.index(target)
        try:
            select_result = await self.playwright.call_tool(
                "browser_tabs", {"action": "select", "index": target_index}
            )
            if isinstance(select_result, dict) and select_result.get("success"):
                logger.info(f"[ORCHESTRATOR] Selected LinkedIn tab: {target}")
            else:
                logger.warning(
                    f"[ORCHESTRATOR] Failed to select LinkedIn tab: {select_result}"
                )
        except Exception as exc:
            logger.warning(f"[ORCHESTRATOR] Error selecting LinkedIn tab: {exc}")

    def _emit_orchestration_completed_event(
        self,
        *,
        success: bool,
        completed_cycles: int,
        total_cycles: int,
        failure_reason: Optional[str],
    ) -> None:
        """Emit stable orchestration completion telemetry payload."""
        event = {
            "event": "browser.orchestration.completed",
            "runtime": "ralph",
            "success": success,
            "completed_cycles": completed_cycles,
            "total_cycles": total_cycles,
            "failure_reason": failure_reason,
        }
        logger.info("[ORCHESTRATOR] %s", json.dumps(event))

    @staticmethod
    def _should_pin_linkedin_tab(plan: OrchestrationPlan) -> bool:
        """Whether LinkedIn tab pinning should run for this plan."""
        skill_name = (plan.skill_name or "").lower()
        goal = (plan.goal or "").lower()

        if "linkedin" in skill_name:
            return True

        if "linkedin" in goal or "easy apply" in goal:
            return True

        for loop_task in plan.loops:
            loop_text = f"{loop_task.name} {loop_task.task} {loop_task.success_criteria}".lower()
            if "linkedin" in loop_text or "easy apply" in loop_text:
                return True

        return False

    @staticmethod
    def _is_authentication_loop(loop_task: LoopTask) -> bool:
        """Heuristic detection for login/auth loops."""
        loop_text = (
            f"{loop_task.name} {loop_task.task} {loop_task.success_criteria}".lower()
        )
        markers = (
            "navigate_login",
            "login",
            "log in",
            "sign in",
            "sign-in",
            "signin",
            "authenticate",
            "authentication",
            "auth required",
            "session expired",
            "2fa",
            "otp",
        )
        return any(marker in loop_text for marker in markers)

    @classmethod
    def _should_soften_required_failure(
        cls, loop_task: LoopTask, result: RalphResult
    ) -> bool:
        """Soften transient auth failures to avoid premature aborts."""
        if not cls._is_authentication_loop(loop_task):
            return False

        return result.exit_reason in {
            LoopExitReason.TIMEOUT,
            LoopExitReason.CANNOT_COMPLETE,
        }

    def _generate_summary(
        self, completed_cycles: int, total_cycles: int, details: List[dict]
    ) -> str:
        """Generate human-readable summary."""
        successful_loops = sum(1 for d in details if d["success"])
        failed_loops = len(details) - successful_loops

        # Be VERY explicit to prevent Coordinator hallucination
        if total_cycles > 1:
            return (
                f"ACTUAL RESULT: Completed exactly {completed_cycles} out of {total_cycles} requested applications. "
                f"DO NOT report more than {completed_cycles} applications - only {completed_cycles} were actually submitted. "
                f"Technical details: {successful_loops} loops succeeded, {failed_loops} failed."
            )
        else:
            return (
                f"Completed {completed_cycles}/{total_cycles} cycles. "
                f"Loops: {successful_loops} succeeded, {failed_loops} failed."
            )


# Pre-built plans for common tasks


def linkedin_apply_plan(job_query: str, count: int = 10) -> OrchestrationPlan:
    """Pre-built plan for LinkedIn job applications."""
    return OrchestrationPlan(
        goal=f"Apply to {count} '{job_query}' jobs on LinkedIn",
        skill_name="linkedin_jobs",
        repeat_count=count,
        failure_mode=FailureMode.SKIP_CYCLE,  # Skip failed jobs, try next
        min_success_rate=0.5,  # 50% success is acceptable
        loops=[
            LoopTask(
                name="find_job",
                task=f"Find and click the next Easy Apply job for '{job_query}'",
                success_criteria="Job detail page visible with 'Easy Apply' button",
                max_iterations=5,
                timeout_seconds=60,
            ),
            LoopTask(
                name="open_easy_apply",
                task="Click the Easy Apply button to open the application modal",
                success_criteria="Application dialog/modal is visible (e.g., dialog 'Apply to ...')",
                max_iterations=5,
                timeout_seconds=60,
            ),
            LoopTask(
                name="apply",
                task="Complete the Easy Apply form in the modal (fill required fields, resolve validation alerts, then submit)",
                success_criteria="'Application submitted' or 'Applied' confirmation visible",
                max_iterations=20,
                timeout_seconds=180,
            ),
            LoopTask(
                name="return_to_list",
                task="Close any modals and return to the job search results",
                success_criteria="Job search results list visible",
                max_iterations=3,
                timeout_seconds=30,
                required=False,  # Not critical if this fails
            ),
        ],
    )


def pagespeed_audit_plan(urls: List[str]) -> OrchestrationPlan:
    """Pre-built plan for PageSpeed Insights audits."""
    return OrchestrationPlan(
        goal=f"Run PageSpeed audits on {len(urls)} URLs",
        skill_name="pagespeed_insights",
        repeat_count=len(urls),
        failure_mode=FailureMode.SKIP_CYCLE,
        min_success_rate=0.8,  # 80% success required
        loops=[
            LoopTask(
                name="navigate_psi",
                task="Navigate to PageSpeed Insights (pagespeed.web.dev)",
                success_criteria="PageSpeed Insights page with URL input visible",
                max_iterations=3,
                timeout_seconds=30,
            ),
            LoopTask(
                name="run_audit",
                task="Enter URL and run analysis",
                success_criteria="Analysis results showing performance score",
                max_iterations=10,
                timeout_seconds=120,
            ),
            LoopTask(
                name="extract_results",
                task="Extract performance scores and key metrics",
                success_criteria="Scores extracted (look for numbers 0-100)",
                max_iterations=3,
                timeout_seconds=30,
            ),
        ],
    )
