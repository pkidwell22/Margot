"""
Ralph Wiggum Loop Pattern for Browser Automation.

Core principle: Fresh context each iteration. The browser IS the memory.

IMPORTANT: This integrates with existing reliability layers from BROWSER-007:
- ActionVerifier: Verifies actions had expected effect
- LoopDetector: Detects repetitive patterns and forces progress
- Fallbacks: Provides alternative approaches when actions fail
"""

import asyncio
import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Optional, Callable, Any, Dict, List, Union, cast, TYPE_CHECKING

if TYPE_CHECKING:
    from .trace_collector import Lobster2TraceCollector
from enum import Enum
from time import time

from app.config import settings
from app.mcp.playwright_client import PlaywrightMCPClient
from app.services.llm_service import get_llm_service
from .verification import ActionVerifier
from .loop_detector import LoopDetector
from .fallbacks import FallbackStrategy, get_fallback_for_verification_failure
from .visual_click import get_visual_click_assistant
from .screenshot_utils import extract_base64_from_screenshot_result
from . import teach_telemetry

logger = logging.getLogger(__name__)


class LoopExitReason(Enum):
    SUCCESS = "success"
    MAX_ITERATIONS = "max_iterations"
    TIMEOUT = "timeout"
    CANNOT_COMPLETE = "cannot_complete"
    ERROR = "error"
    CHECKPOINT_BLOCKED = "checkpoint_blocked"  # TEACH-007
    DRY_RUN_HALT = "dry_run_halt"  # TEACH-007


@dataclass
class RalphResult:
    """Result of a Ralph loop execution."""

    success: bool
    exit_reason: LoopExitReason
    iterations: int
    elapsed_seconds: float
    final_message: str
    extracted_data: Optional[dict] = None
    completed_flows: Optional[list] = (
        None  # BROWSER-020: ordered list of completed flow names
    )
    blocker_report: Optional[dict] = None  # TEACH-007: structured checkpoint failure


@dataclass
class ActionOutcome:
    """Result of _execute_with_verification for trace capture."""

    success: bool = True
    detail: str = "executed"
    used_fallback: bool = False


@dataclass
class LoopConfig:
    """Configuration for a Ralph loop."""

    task: str
    success_criteria: str
    max_iterations: int = 15
    timeout_seconds: int = 300
    model: str = settings.browser_model
    fallback_model: Optional[str] = settings.browser_model_fallback
    skill_context: Optional[str] = None
    use_fallbacks: bool = True  # Use existing fallback strategies
    verify_actions: bool = True  # Use existing ActionVerifier
    recorded_flow: Optional[dict] = None
    recorded_flow_name: Optional[str] = None
    recorded_flows: Optional[Dict[str, Any]] = None  # All flows from skill
    placeholder_overrides: Optional[Dict[str, str]] = (
        None  # Per-request placeholder overrides
    )


class RalphLoop:
    """
    Ralph Wiggum Loop - iterate until success with fresh context.

    Each iteration:
    1. Take FRESH page snapshot (no history)
    2. Check if success criteria already met
    3. Decide ONE action based on current state + task
    4. Execute action WITH VERIFICATION (existing ActionVerifier)
    5. Apply FALLBACK if action failed (existing fallbacks.py)
    6. Repeat until success or limits reached

    Integrates with BROWSER-007 reliability layers - does NOT replace them.
    """

    MAX_SHEET_CELL_TEXT = 220
    SHEET_CHUNK_SIZE = 72

    def __init__(
        self,
        config: LoopConfig,
        playwright: PlaywrightMCPClient,
        tool_executor: Optional[Callable[[str, dict, str], Any]] = None,
        trace_collector: Optional["Lobster2TraceCollector"] = None,
    ):
        self.config = config
        self.playwright = playwright
        self.tool_executor = tool_executor
        self.iteration = 0
        self.start_time: Optional[float] = None

        # LOBSTER2-005: Trace capture
        self.trace_collector = trace_collector
        self.trace_loop_name: str = ""

        # Use app's LLM wrapper (includes logging, retries, config)
        self.llm = get_llm_service()

        # Integrate existing reliability layers
        self.verifier = ActionVerifier(playwright) if config.verify_actions else None
        self.loop_detector = LoopDetector()
        self.fallback_strategy = FallbackStrategy() if config.use_fallbacks else None

        # BROWSER-016: Element blacklisting for loop recovery
        self.blacklisted_refs: set = set()
        self.max_blacklisted = 5  # Hard break after this many blacklisted elements

        # BROWSER-018: Visual fallback tracking
        self.visual_assist_used_this_iteration = False
        self.failed_click_attempts: list[str] = []
        self.location_auto_filled = False

        # BROWSER-018: Multi-flow support
        if config.recorded_flows:
            self.recorded_flows = config.recorded_flows
        elif config.recorded_flow and config.recorded_flow_name:
            # Legacy single-flow backward compat: wrap into dict
            self.recorded_flows = {config.recorded_flow_name: config.recorded_flow}
        else:
            self.recorded_flows = None

        self.active_flow: Optional[dict] = None
        self.active_flow_name: Optional[str] = None
        self.active_flow_miss_count: int = 0
        self.recorded_flow_index = 0
        self.disabled_flows: set = set()  # Per-flow disable tracking
        self._completed_flow_set: set = set()  # BROWSER-020: Fast lookup for filtering
        self._completed_flow_order: list = []  # BROWSER-020: Stable insertion order for logs/results
        self.placeholder_overrides = config.placeholder_overrides
        self.external_reference_data: str = ""

        # TEACH-007: Checkpoint execution state
        self._checkpoint_index: int = 0  # Next checkpoint to verify
        self._checkpoint_retries: int = 0  # Retries for current checkpoint
        self._checkpoint_start_url: Optional[str] = None  # URL at segment start
        self._checkpoint_flex_used: bool = False  # Flex iteration consumed this segment
        self._use_checkpoints: bool = False  # Set per-flow in _select_and_gate

    async def run(
        self, on_iteration: Optional[Callable[[int, str], None]] = None
    ) -> RalphResult:
        """
        Execute the Ralph loop with timeout enforcement.

        Args:
            on_iteration: Optional callback(iteration_num, action_taken)
        """
        self.start_time = time()

        try:
            result = await asyncio.wait_for(
                self._run_loop(on_iteration), timeout=self.config.timeout_seconds
            )
        except asyncio.TimeoutError:
            elapsed = time() - (self.start_time or time())
            result = RalphResult(
                success=False,
                exit_reason=LoopExitReason.TIMEOUT,
                iterations=self.iteration,
                elapsed_seconds=elapsed,
                final_message=f"Timeout after {self.config.timeout_seconds}s",
                completed_flows=list(self._completed_flow_order)
                if self._completed_flow_order
                else None,
            )

        # TEACH-010: Flow-level telemetry
        self._emit_flow_telemetry(result)
        return result

    async def _run_loop(self, on_iteration: Optional[Callable]) -> RalphResult:
        """Internal loop implementation."""

        while self.iteration < self.config.max_iterations:
            self.iteration += 1

            try:
                result = await self._execute_iteration(on_iteration)
                if result is not None:
                    # Fix: Ensure self.start_time is not None
                    start = self.start_time or time()
                    result.elapsed_seconds = time() - start
                    return result
            except Exception as e:
                logger.error(f"[RALPH] Iteration {self.iteration} error: {e}")
                start = self.start_time or time()
                if "connection" in str(e).lower():
                    return RalphResult(
                        success=False,
                        exit_reason=LoopExitReason.ERROR,
                        iterations=self.iteration,
                        elapsed_seconds=time() - start,
                        final_message=f"Connection error: {e}",
                        completed_flows=list(self._completed_flow_order)
                        if self._completed_flow_order
                        else None,
                    )

            # Brief pause between iterations (kept small to reduce UI lag)
            await asyncio.sleep(0.1)

        start = self.start_time or time()
        return RalphResult(
            success=False,
            exit_reason=LoopExitReason.MAX_ITERATIONS,
            iterations=self.iteration,
            elapsed_seconds=time() - start,
            final_message=f"Max iterations ({self.config.max_iterations}) reached",
            completed_flows=list(self._completed_flow_order)
            if self._completed_flow_order
            else None,
        )

    async def _execute_iteration(
        self, on_iteration: Optional[Callable]
    ) -> Optional[RalphResult]:
        """Execute a single iteration. Returns RalphResult if loop should exit."""

        # LOBSTER2-005: Iteration timing for trace capture
        iter_start = time()
        _tln = self.trace_loop_name or self.config.task[:80]

        # BROWSER-018: Reset visual assist flag for new iteration
        self.visual_assist_used_this_iteration = False

        # 1. OBSERVE: Fresh page state (NO HISTORY)
        page_state = await self._get_fresh_state()
        if page_state.get("url"):
            logger.info(f"[RALPH] Current URL: {page_state.get('url')}")

        # 2. VERIFY: Check if already successful
        success_met = await self._check_success(page_state)

        # LOBSTER2-005: Record verification
        if self.trace_collector:
            from .trace_collector import TraceVerification
            from datetime import datetime

            self.trace_collector.record_verification(
                TraceVerification(
                    iteration=self.iteration,
                    loop_name=_tln,
                    check_type="success_criteria",
                    passed=success_met,
                    detail=self.config.success_criteria[:200],
                    timestamp=datetime.utcnow().isoformat() + "Z",
                )
            )

        if success_met:
            return RalphResult(
                success=True,
                exit_reason=LoopExitReason.SUCCESS,
                iterations=self.iteration,
                elapsed_seconds=0,  # Will be set by caller
                final_message="Success criteria met",
                completed_flows=list(self._completed_flow_order)
                if self._completed_flow_order
                else None,
            )

        # BROWSER-016: Hard break if too many elements blacklisted
        if len(self.blacklisted_refs) >= self.max_blacklisted:
            logger.error(
                f"[RALPH] Hard break: {len(self.blacklisted_refs)} elements blacklisted, cannot progress"
            )
            return RalphResult(
                success=False,
                exit_reason=LoopExitReason.CANNOT_COMPLETE,
                iterations=self.iteration,
                elapsed_seconds=0,
                final_message=f"Too many failed elements ({len(self.blacklisted_refs)}): {', '.join(self.blacklisted_refs)}",
                completed_flows=list(self._completed_flow_order)
                if self._completed_flow_order
                else None,
            )

        modal_open = ActionVerifier._detect_easy_apply_dialog(
            page_state.get("content", "") or ""
        )
        # Only reset when active flow has scope="modal" AND modal closed
        active_flow = self.active_flow
        if not modal_open and active_flow is not None:
            active_flow_dict = cast(Dict[str, Any], active_flow)
            active_scope = (active_flow_dict.get("scope") or "modal").lower()
            if active_scope == "modal" and (
                self.recorded_flow_index > 0
                or self.active_flow_name in self.disabled_flows
            ):
                logger.info(
                    "[RALPH] Modal closed, resetting modal-scoped recorded flow state"
                )
                self._reset_recorded_flow()

        if self._select_and_gate_recorded_flow(page_state, modal_open):
            step = self._get_current_recorded_step()
            if step:
                active_flow_for_log = cast(Dict[str, Any], self.active_flow or {})
                logger.info(
                    f"[RALPH] Recorded flow step {self.recorded_flow_index + 1}/"
                    f"{len(active_flow_for_log.get('steps', []))}"
                )
                step_result = await self._execute_recorded_step(step)

                # LOBSTER2-005: Record recorded-flow step
                if self.trace_collector:
                    from .trace_collector import TraceStep
                    from datetime import datetime

                    self.trace_collector.record_step(
                        TraceStep(
                            iteration=self.iteration,
                            loop_name=_tln,
                            cycle=self.trace_collector.current_cycle,
                            action="recorded_flow_step",
                            params=step,
                            recorded_flow_active=self.active_flow_name or "",
                            result_success=step_result.get("success", False),
                            result_detail=step_result.get("reason", "ok"),
                            url=page_state.get("url", ""),
                            timestamp=datetime.utcnow().isoformat() + "Z",
                            elapsed_ms=int((time() - iter_start) * 1000),
                        )
                    )

                if step_result.get("success"):
                    self.recorded_flow_index += 1

                    # TEACH-007: Check if we've reached a checkpoint gate
                    if self._use_checkpoints:
                        cp_result = await self._check_checkpoint_gate(page_state)
                        if cp_result is not None:
                            return cp_result

                    return None

                # TEACH-007: On step failure with checkpoints, allow one flex
                # iteration (LLM handles dynamic content) before disabling flow
                if self._use_checkpoints and not self._checkpoint_flex_used:
                    self._checkpoint_flex_used = True
                    logger.info(
                        f"[RALPH] Checkpoint mode: step {self.recorded_flow_index} "
                        f"failed ({step_result.get('reason')}), "
                        f"granting 1 flex iteration"
                    )
                    # Don't advance index or disable — let LLM handle it,
                    # then retry the same step next iteration
                    return None  # Fall through to LLM decision below

                # Step hard-failed: disable THIS flow only
                if self.active_flow_name:
                    self.disabled_flows.add(self.active_flow_name)
                logger.warning(
                    f"[RALPH] Recorded flow '{self.active_flow_name}' step failed, "
                    f"disabling it: {step_result.get('reason')}"
                )
                self._release_active_flow()
            else:
                # Flow complete (all steps done) or empty

                # TEACH-008: Strict terminal confirmation via success_signal
                if self._use_checkpoints and self.active_flow:
                    terminal_result = await self._verify_terminal_signal(
                        self.active_flow, page_state
                    )
                    if terminal_result is not None:
                        return terminal_result

                completed_name = self.active_flow_name
                if completed_name and completed_name not in self._completed_flow_set:
                    self._completed_flow_set.add(completed_name)
                    self._completed_flow_order.append(completed_name)
                logger.info(
                    f"[RALPH] Flow '{completed_name}' completed "
                    f"({len(self._completed_flow_order)} total in chain: "
                    f"{' -> '.join(self._completed_flow_order)})"
                )
                self._release_active_flow()

        # Deterministic auto-fill for LinkedIn Easy Apply location field
        if (
            self._should_force_location_fill(page_state)
            and not self.location_auto_filled
        ):
            location = self._get_default_location()
            if location:
                logger.info(f"[RALPH] Auto-filling location (city): {location}")
                filled = await self._try_fill_location_city(location)
                if filled:
                    self.location_auto_filled = True
                    return None

        # Deterministic Easy Apply click for LinkedIn job pages (LLM bypass)
        if self._should_force_easy_apply(page_state):
            logger.info("[RALPH] Force Easy Apply action (LLM bypass)")
            await self._execute_with_verification(
                "browser_click",
                {"element": "Easy Apply"},
                page_state.get("content", ""),
            )
            return None

        # 3. DECIDE: What action to take (fresh reasoning, no history)
        decision = await self._decide_action(page_state)

        if on_iteration:
            on_iteration(self.iteration, decision.get("action", "unknown"))

        # 4. CHECK: Agent says done?
        if decision.get("complete"):
            # IMPORTANT: Re-verify the claim, don't blindly trust LLM
            if await self._check_success(page_state):
                return RalphResult(
                    success=True,
                    exit_reason=LoopExitReason.SUCCESS,
                    iterations=self.iteration,
                    elapsed_seconds=0,
                    final_message=decision.get("message", "Task complete"),
                    extracted_data=decision.get("data"),
                    completed_flows=list(self._completed_flow_order)
                    if self._completed_flow_order
                    else None,
                )
            else:
                # LLM claimed complete but verification failed - continue
                logger.warning(
                    "[RALPH] LLM claimed complete but verification failed, continuing"
                )

        # 5. CHECK: Agent says cannot complete?
        if decision.get("cannot_complete"):
            return RalphResult(
                success=False,
                exit_reason=LoopExitReason.CANNOT_COMPLETE,
                iterations=self.iteration,
                elapsed_seconds=0,
                final_message=decision.get("reason", "Cannot complete task"),
                completed_flows=list(self._completed_flow_order)
                if self._completed_flow_order
                else None,
            )

        # 6. EXECUTE: Perform the action with verification
        action = decision.get("action")
        params = decision.get("params", {})

        if action:
            outcome = await self._execute_with_verification(
                action, params, page_state.get("content", "")
            )

            # LOBSTER2-005: Record LLM-decided action step with actual outcome
            if self.trace_collector:
                from .trace_collector import TraceStep
                from datetime import datetime

                detail = outcome.detail if outcome else "executed"
                if outcome and outcome.used_fallback:
                    detail = f"{detail} (fallback)"
                self.trace_collector.record_step(
                    TraceStep(
                        iteration=self.iteration,
                        loop_name=_tln,
                        cycle=self.trace_collector.current_cycle,
                        action=action,
                        params=params,
                        recorded_flow_active=self.active_flow_name or "",
                        result_success=outcome.success if outcome else True,
                        result_detail=detail,
                        url=page_state.get("url", ""),
                        timestamp=datetime.utcnow().isoformat() + "Z",
                        elapsed_ms=int((time() - iter_start) * 1000),
                    )
                )

        return None  # Continue loop

    def _should_force_easy_apply(self, page_state: dict) -> bool:
        """Decide whether to bypass LLM and force Easy Apply click."""
        try:
            url = page_state.get("url", "") or ""
            if "linkedin.com/jobs" not in url:
                return False

            task_lower = (self.config.task or "").lower()
            if "apply" not in task_lower:
                return False

            snapshot = page_state.get("content", "") or ""
            if "easy apply" not in snapshot.lower():
                return False

            # If dialog already open, let LLM handle modal steps
            if ActionVerifier._detect_easy_apply_dialog(snapshot):
                return False
        except Exception:
            return False

        return True

    def _should_force_location_fill(self, page_state: dict) -> bool:
        """Detect if LinkedIn Easy Apply location field needs a deterministic fill."""
        url = page_state.get("url", "") or ""
        if "linkedin.com/jobs" not in url:
            return False
        content = (page_state.get("content", "") or "").lower()
        if "location (city)" not in content and "location city" not in content:
            return False
        if (
            "apply to" not in content
            and "contact info" not in content
            and "resume" not in content
        ):
            return False
        # If LinkedIn shows a validation error, prioritize auto-fill
        if "please enter a valid answer" in content:
            return True
        return True

    def _release_active_flow(self) -> None:
        """Release the current active flow without clearing the disabled set."""
        self.active_flow = None
        self.active_flow_name = None
        self.active_flow_miss_count = 0
        self.recorded_flow_index = 0
        # TEACH-007: Reset checkpoint state
        self._checkpoint_index = 0
        self._checkpoint_retries = 0
        self._checkpoint_start_url = None
        self._checkpoint_flex_used = False
        self._use_checkpoints = False

    def _reset_recorded_flow(self) -> None:
        """Full reset: clear active flow AND re-enable all disabled flows.

        Note (BROWSER-020): ``_completed_flow_set`` and ``_completed_flow_order``
        are intentionally NOT cleared here.  Modal reset is for LinkedIn modal
        cycling; completed page-scoped chain flows should not be re-run.  Each
        LoopTask gets a fresh ``RalphLoop.__init__`` anyway, so both structures
        reset per-loop naturally.
        """
        self._release_active_flow()
        self.disabled_flows.clear()

    def _select_and_gate_recorded_flow(
        self, page_state: dict, modal_open: bool
    ) -> bool:
        """Select the best matching recorded flow and decide whether to run it.

        Implements flow stickiness: once a flow is active with remaining steps,
        it stays active unless anchors miss for 2 consecutive iterations or the
        flow is explicitly disabled.
        """
        from .skills.recorded_flows import select_best_flow

        if not self.recorded_flows:
            return False

        # Filter out disabled flows before selection
        eligible = {
            k: v
            for k, v in self.recorded_flows.items()
            if k not in self.disabled_flows and k not in self._completed_flow_set
        }
        if not eligible:
            return False

        content = page_state.get("content", "") or ""

        def _resolver(text: str) -> str:
            return self._resolve_placeholders(text, self.placeholder_overrides)

        result, info = select_best_flow(
            eligible, content, modal_open, resolve_placeholder=_resolver
        )

        logger.debug(f"[RALPH] Flow selection: {info}")

        if result is None:
            # No flow matched. If we have a sticky active flow, increment miss counter.
            if self.active_flow_name:
                self.active_flow_miss_count += 1
                if self.active_flow_miss_count < 2:
                    logger.info(
                        f"[RALPH] Flow '{self.active_flow_name}' anchors missed "
                        f"({self.active_flow_miss_count}/2), keeping sticky"
                    )
                    return True  # still run the active flow's next step
                else:
                    logger.info(
                        f"[RALPH] Flow '{self.active_flow_name}' lost anchor match, releasing"
                    )
                    self._release_active_flow()
            return False

        flow_name, flow_dict = result
        self.active_flow_miss_count = 0  # Reset on successful match

        if flow_name != self.active_flow_name:
            logger.info(
                f"[RALPH] Recorded flow selected: {flow_name} (was: {self.active_flow_name})"
            )
            if self._completed_flow_order:
                logger.info(
                    f"[RALPH] Chain progress: {' -> '.join(self._completed_flow_order)} -> {flow_name}"
                )
            self.active_flow = flow_dict
            self.active_flow_name = flow_name
            self.recorded_flow_index = 0

            # TEACH-007: Activate checkpoint execution if flow declares checkpoints
            # AND the feature flag is enabled
            self._use_checkpoints = bool(
                flow_dict.get("checkpoints") and settings.enable_checkpoint_execution
            )
            self._checkpoint_index = 0
            self._checkpoint_retries = 0
            self._checkpoint_flex_used = False
            if self._use_checkpoints:
                logger.info(
                    f"[RALPH] Checkpoint execution enabled for '{flow_name}' "
                    f"({len(flow_dict['checkpoints'])} checkpoints)"
                )

        return True

    # ------------------------------------------------------------------
    # TEACH-007: Checkpoint gate verification
    # ------------------------------------------------------------------

    async def _check_checkpoint_gate(self, page_state: dict) -> Optional[RalphResult]:
        """After a step succeeds, check if the new step index hits a checkpoint.

        If the just-completed step index matches a checkpoint's ``after_step``,
        verify the checkpoint's ``expect`` clauses.  On failure, retry up to
        ``retry_budget``.  On exhaustion, halt with a blocker report.

        Returns ``RalphResult`` if the loop should exit (blocked or dry_run_halt),
        or ``None`` to continue.
        """
        from .checkpoint_verifier import (
            verify_checkpoint,
            build_blocker_report,
        )

        if not self.active_flow:
            return None

        checkpoints = self.active_flow.get("checkpoints") or []
        if self._checkpoint_index >= len(checkpoints):
            return None

        current_cp = checkpoints[self._checkpoint_index]
        # ``after_step`` is 0-based; ``recorded_flow_index`` was just
        # incremented, so it now equals the completed step index + 1.
        # The checkpoint fires when we've completed step ``after_step``
        # (i.e., recorded_flow_index == after_step + 1).
        trigger_index = current_cp.get("after_step", -1) + 1
        if self.recorded_flow_index != trigger_index:
            return None

        # Record checkpoint start URL on first encounter for url_changed clause
        if self._checkpoint_start_url is None:
            self._checkpoint_start_url = page_state.get("url", "")

        # Re-fetch fresh page state for verification
        fresh_state = await self._get_fresh_state()
        content = fresh_state.get("content", "") or ""
        url = fresh_state.get("url", "") or ""

        cp_result = verify_checkpoint(
            current_cp,
            content,
            url,
            checkpoint_start_url=self._checkpoint_start_url,
        )

        logger.info(
            f"[RALPH] Checkpoint '{cp_result.checkpoint_name}' "
            f"{'PASSED' if cp_result.passed else 'FAILED'}: {cp_result.detail}"
        )

        # TEACH-010: Telemetry
        teach_telemetry.checkpoint_verified(
            flow_name=self.active_flow_name or "",
            checkpoint_name=cp_result.checkpoint_name,
            passed=cp_result.passed,
            retry_attempt=self._checkpoint_retries,
            clause_results=cp_result.clause_results,
        )

        if cp_result.passed:
            # TEACH-007: Check for dry_run_halt before advancing
            if current_cp.get("dry_run_halt") and self.active_flow.get(
                "dry_run_before_submit", False
            ):
                logger.info(
                    f"[RALPH] Dry run halt at checkpoint '{cp_result.checkpoint_name}'"
                )
                return RalphResult(
                    success=False,
                    exit_reason=LoopExitReason.DRY_RUN_HALT,
                    iterations=self.iteration,
                    elapsed_seconds=0,
                    final_message=(
                        f"Dry run halt at checkpoint "
                        f"'{cp_result.checkpoint_name}'. "
                        f"Confirm to proceed with final submit."
                    ),
                    extracted_data={
                        "halted_checkpoint": cp_result.checkpoint_name,
                        "next_step_index": self.recorded_flow_index,
                        "page_url": url,
                    },
                    completed_flows=list(self._completed_flow_order)
                    if self._completed_flow_order
                    else None,
                )

            # Checkpoint passed — advance to next checkpoint
            self._checkpoint_index += 1
            self._checkpoint_retries = 0
            self._checkpoint_start_url = None
            self._checkpoint_flex_used = False
            return None

        # Checkpoint FAILED — retry logic
        retry_budget = current_cp.get("retry_budget", 2)
        self._checkpoint_retries += 1

        if self._checkpoint_retries <= retry_budget:
            # Retry: reset step index to re-execute the segment
            segment_start = current_cp.get("after_step", 0)
            # Find where the previous checkpoint ended (or 0)
            if self._checkpoint_index > 0:
                prev_cp = checkpoints[self._checkpoint_index - 1]
                segment_start = prev_cp.get("after_step", 0) + 1
            else:
                segment_start = 0

            logger.warning(
                f"[RALPH] Checkpoint '{cp_result.checkpoint_name}' failed "
                f"(retry {self._checkpoint_retries}/{retry_budget}), "
                f"re-executing from step {segment_start}"
            )
            self.recorded_flow_index = segment_start
            return None

        # Retries exhausted — halt with blocker report
        logger.error(
            f"[RALPH] Checkpoint '{cp_result.checkpoint_name}' BLOCKED "
            f"after {retry_budget} retries"
        )
        report = build_blocker_report(current_cp, cp_result, retry_budget, url, content)
        # TEACH-010: Telemetry
        teach_telemetry.checkpoint_blocked(
            flow_name=self.active_flow_name or "",
            checkpoint_name=cp_result.checkpoint_name,
            expected=current_cp.get("expect"),
            actual_summary=content[:200] if content else "",
            retries_exhausted=retry_budget,
        )
        return RalphResult(
            success=False,
            exit_reason=LoopExitReason.CHECKPOINT_BLOCKED,
            iterations=self.iteration,
            elapsed_seconds=0,
            final_message=(
                f"Blocked at checkpoint '{report.blocked_at_checkpoint}': "
                f"{report.suggestion}"
            ),
            blocker_report={
                "blocked_at_checkpoint": report.blocked_at_checkpoint,
                "expected": report.expected,
                "actual_state": report.actual_state,
                "retries_exhausted": report.retries_exhausted,
                "suggestion": report.suggestion,
            },
            completed_flows=list(self._completed_flow_order)
            if self._completed_flow_order
            else None,
        )

    # ------------------------------------------------------------------
    # TEACH-008: Strict terminal confirmation
    # ------------------------------------------------------------------

    async def _verify_terminal_signal(
        self, flow: Dict[str, Any], page_state: dict
    ) -> Optional[RalphResult]:
        """Verify ``success_signal`` after all recorded steps complete.

        If the flow declares a ``success_signal``, verify it deterministically.
        If it fails, the flow is marked as failed — no LLM fallthrough.

        Returns ``RalphResult`` on failure, or ``None`` to continue normally.
        """
        success_signal = flow.get("success_signal")
        if not success_signal:
            return None  # No terminal signal declared, proceed normally

        from .checkpoint_verifier import verify_checkpoint

        # Re-fetch fresh page state for verification
        fresh_state = await self._get_fresh_state()
        content = fresh_state.get("content", "") or ""
        url = fresh_state.get("url", "") or ""

        # Build a synthetic checkpoint for verification
        terminal_cp = {
            "name": "terminal_verification",
            "expect": success_signal,
        }
        result = verify_checkpoint(terminal_cp, content, url)

        if result.passed:
            logger.info(
                f"[RALPH] Terminal verification PASSED for flow "
                f"'{self.active_flow_name}': {result.detail}"
            )
            return None  # Continue → flow will be marked completed

        logger.warning(
            f"[RALPH] Terminal verification FAILED for flow "
            f"'{self.active_flow_name}': {result.detail}"
        )
        # TEACH-010: Telemetry
        teach_telemetry.checkpoint_blocked(
            flow_name=self.active_flow_name or "",
            checkpoint_name="terminal_verification",
            expected=success_signal,
            actual_summary=content[:200] if content else "",
        )
        return RalphResult(
            success=False,
            exit_reason=LoopExitReason.CHECKPOINT_BLOCKED,
            iterations=self.iteration,
            elapsed_seconds=0,
            final_message=(
                f"Flow '{self.active_flow_name}' completed all steps but "
                f"terminal verification failed: {result.detail}"
            ),
            blocker_report={
                "blocked_at_checkpoint": "terminal_verification",
                "expected": success_signal,
                "actual_state": {
                    "page_url": url,
                    "content_preview": content[:500],
                },
                "retries_exhausted": 0,
                "suggestion": (
                    "All recorded steps executed but the expected success "
                    "signal was not found. The page may not have updated yet, "
                    "or the layout may have changed."
                ),
            },
            completed_flows=list(self._completed_flow_order)
            if self._completed_flow_order
            else None,
        )

    # ------------------------------------------------------------------
    # TEACH-010: Flow-level telemetry
    # ------------------------------------------------------------------

    def _emit_flow_telemetry(self, result: RalphResult) -> None:
        """Emit flow.completed or flow.failed telemetry after the loop exits."""
        if not self._use_checkpoints:
            return  # Only emit for checkpoint-enabled flows

        flow_name = self.active_flow_name or ""
        if result.success or result.exit_reason == LoopExitReason.SUCCESS:
            teach_telemetry.flow_completed(
                flow_name=flow_name,
                iterations=result.iterations,
                elapsed_s=result.elapsed_seconds,
                checkpoints_passed=self._checkpoint_index,
            )
        else:
            blocker = None
            if result.blocker_report:
                blocker = result.blocker_report.get("blocked_at_checkpoint")
            teach_telemetry.flow_failed(
                flow_name=flow_name,
                exit_reason=result.exit_reason.value
                if isinstance(result.exit_reason, LoopExitReason)
                else str(result.exit_reason),
                blocker_checkpoint=blocker,
                iterations=result.iterations,
                elapsed_s=result.elapsed_seconds,
            )

    def _get_current_recorded_step(self) -> Optional[dict]:
        if not self.active_flow:
            return None
        steps = self.active_flow.get("steps") or []
        if self.recorded_flow_index >= len(steps):
            return None
        return steps[self.recorded_flow_index]

    @staticmethod
    def _resolve_placeholders(
        value: str, overrides: Optional[Dict[str, str]] = None
    ) -> str:
        """Resolve {{placeholder}} tokens in a string using 3-tier priority.

        Resolution order (lowest → highest priority):
        1. WORKFLOW_DEFAULTS — sheet_name, sheet_tab, etc.
        2. USER_PROFILE identity map — full_name, email, google_account_email, etc.
        3. Per-request *overrides* dict (accepts both bare and braced key forms).

        All tiers are merged into a single map so that higher-priority values
        overwrite lower-priority ones before any substitution occurs.
        """
        if not isinstance(value, str) or not value:
            return value

        replacements: Dict[str, str] = {}

        # Tier 1 (lowest): workflow defaults
        try:
            from .user_config import WORKFLOW_DEFAULTS

            for key, val in WORKFLOW_DEFAULTS.items():
                if val:
                    replacements["{{" + key + "}}"] = val
        except Exception:
            pass

        # Tier 2: identity from USER_PROFILE
        try:
            from .user_config import USER_PROFILE

            identity_map = {
                "{{full_name}}": USER_PROFILE.get("name", ""),
                "{{email}}": USER_PROFILE.get("email", ""),
                "{{google_account_email}}": USER_PROFILE.get(
                    "google_account_email", ""
                ),
                "{{phone}}": USER_PROFILE.get("phone", ""),
                "{{location_city}}": USER_PROFILE.get("location", ""),
                "{{resume_path}}": USER_PROFILE.get("resume_path", ""),
            }
            for placeholder, actual in identity_map.items():
                if actual:
                    replacements[placeholder] = actual
        except Exception:
            pass

        # Tier 3 (highest): per-request overrides
        if overrides:
            for key, val in overrides.items():
                if val:
                    bare = key.strip("{} ")
                    replacements["{{" + bare + "}}"] = str(val)

        # Single pass replacement
        for placeholder, actual in replacements.items():
            if placeholder in value:
                value = value.replace(placeholder, actual)

        return value

    @staticmethod
    def _resolve_step_placeholders(
        step: dict, overrides: Optional[Dict[str, str]] = None
    ) -> dict:
        """Resolve placeholders in all relevant string fields of a step dict."""
        resolved = dict(step)

        # Normalize common aliases from legacy/generated flows
        action = str(resolved.get("action") or "").strip().lower()
        if action == "fill":
            resolved["action"] = "type"

        # Normalize selector payloads that may be stored as plain strings
        selector_raw = resolved.get("selector")
        if isinstance(selector_raw, str):
            parsed_selector: Optional[dict] = None
            selector_text = selector_raw.strip()
            if selector_text.startswith("{") and selector_text.endswith("}"):
                try:
                    parsed = json.loads(selector_text)
                    if isinstance(parsed, dict):
                        parsed_selector = parsed
                except json.JSONDecodeError:
                    parsed_selector = None

            if parsed_selector is None:
                parsed_selector = {
                    "text": selector_text,
                    "label": selector_text,
                    "ariaLabel": selector_text,
                    "name": selector_text,
                    "placeholder": selector_text,
                }

            resolved["selector"] = parsed_selector

        # Normalize legacy upload steps recorded as fill/type into upload_file.
        action = str(resolved.get("action") or "").strip().lower()
        if action in {"fill", "type"} and RalphLoop._looks_like_upload_step(resolved):
            resolved["action"] = "upload_file"

        # Top-level string fields
        for field in ("value", "url"):
            if isinstance(resolved.get(field), str):
                resolved[field] = RalphLoop._resolve_placeholders(
                    resolved[field], overrides
                )

        # Nested selector fields
        if isinstance(resolved.get("selector"), dict):
            resolved["selector"] = dict(resolved["selector"])
            for sel_field in (
                "text",
                "ariaLabel",
                "title",
                "label",
                "name",
                "placeholder",
            ):
                if isinstance(resolved["selector"].get(sel_field), str):
                    resolved["selector"][sel_field] = RalphLoop._resolve_placeholders(
                        resolved["selector"][sel_field], overrides
                    )

        return resolved

    @staticmethod
    def _looks_like_upload_step(step: dict) -> bool:
        """Heuristic for legacy file-upload steps captured as fill/type."""
        value = str(step.get("value") or "").strip().lower()
        selector = step.get("selector")

        selector_text = ""
        if isinstance(selector, dict):
            selector_text = " ".join(
                [
                    str(selector.get("text") or ""),
                    str(selector.get("label") or ""),
                    str(selector.get("ariaLabel") or ""),
                    str(selector.get("name") or ""),
                    str(selector.get("placeholder") or ""),
                    str(selector.get("title") or ""),
                ]
            ).lower()
        elif isinstance(selector, str):
            selector_text = selector.lower()

        selector_has_upload_hints = any(
            token in selector_text
            for token in (
                "upload",
                "attach",
                "resume",
                "cv",
                "file",
                "document",
                "portfolio",
                "cover letter",
            )
        )
        value_has_path_hints = bool(
            re.search(r"\{\{[a-z0-9_]*_path\}\}", value)
            or re.search(r"\.(pdf|doc|docx|txt|rtf)$", value)
            or value.startswith("/")
            or value.startswith("~/")
        )

        return selector_has_upload_hints and value_has_path_hints

    @staticmethod
    def _extract_playwright_error_content(result: Any) -> str:
        """Extract embedded MCP error text from tool payloads."""
        if not isinstance(result, dict):
            return ""
        content = result.get("content")
        if not isinstance(content, str):
            return ""
        if "### Error" not in content:
            return ""

        match = re.search(r"### Error\s*(.+?)(?:\n###|\Z)", content, re.DOTALL)
        if match:
            return match.group(1).strip()
        return content.strip()

    async def _prime_upload_target(self, selector: Any) -> None:
        """Best-effort click on likely upload control before file upload."""
        if not isinstance(selector, dict):
            return

        js_template = """
() => {
  const selector = __SELECTOR__;

  const norm = (v) => String(v || "").toLowerCase().trim();
  const tokens = [
    norm(selector.text),
    norm(selector.label),
    norm(selector.ariaLabel),
    norm(selector.name),
    norm(selector.placeholder),
  ].filter(Boolean);

  if (!tokens.length) {
    return JSON.stringify({ success: false, reason: "no_selector_tokens" });
  }

  const getLabelText = (inputEl) => {
    if (!inputEl) return "";
    const aria = inputEl.getAttribute("aria-label") || "";
    const name = inputEl.getAttribute("name") || "";
    const placeholder = inputEl.getAttribute("placeholder") || "";
    const id = inputEl.getAttribute("id") || "";
    if (aria) return aria;
    if (placeholder) return placeholder;
    if (name) return name;
    if (id) {
      const label = document.querySelector(`label[for="${id}"]`);
      if (label && (label.innerText || label.textContent)) {
        return (label.innerText || label.textContent || "").trim();
      }
    }
    return "";
  };

  const score = (text) => {
    const hay = norm(text);
    if (!hay) return 0;
    let points = 0;
    for (const token of tokens) {
      if (hay.includes(token)) points += 3;
      if (token.includes(hay) && hay.length > 3) points += 1;
    }
    return points;
  };

  let bestInput = null;
  let bestScore = 0;
  for (const input of Array.from(document.querySelectorAll('input[type="file"]'))) {
    const s = Math.max(
      score(getLabelText(input)),
      score(input.getAttribute("aria-label") || ""),
      score(input.getAttribute("name") || ""),
      score(input.getAttribute("placeholder") || "")
    );
    if (s > bestScore) {
      bestScore = s;
      bestInput = input;
    }
  }

  if (bestInput && bestScore > 0) {
    const id = bestInput.getAttribute("id") || "";
    const label = id ? document.querySelector(`label[for="${id}"]`) : null;
    if (label && typeof label.click === "function") {
      label.click();
      return JSON.stringify({ success: true, reason: "clicked_input_label" });
    }
    if (typeof bestInput.click === "function") {
      bestInput.click();
      return JSON.stringify({ success: true, reason: "clicked_file_input" });
    }
  }

  let bestTrigger = null;
  let bestTriggerScore = 0;
  const triggerSelector = [
    'button',
    '[role="button"]',
    'a',
    'label',
    '[data-test]',
    '[data-testid]',
  ].join(', ');
  for (const el of Array.from(document.querySelectorAll(triggerSelector))) {
    const t = (el.innerText || el.textContent || "").trim();
    const s = Math.max(score(t), score(el.getAttribute("aria-label") || ""));
    if (s > bestTriggerScore) {
      bestTriggerScore = s;
      bestTrigger = el;
    }
  }

  if (bestTrigger && bestTriggerScore > 0 && typeof bestTrigger.click === "function") {
    bestTrigger.click();
    return JSON.stringify({ success: true, reason: "clicked_upload_trigger" });
  }

  return JSON.stringify({ success: false, reason: "no_upload_target" });
}
"""

        js = js_template.replace("__SELECTOR__", json.dumps(selector))
        try:
            await self.playwright.call_tool("browser_evaluate", {"function": js})
        except Exception:
            return

    async def _execute_recorded_step(self, step: dict) -> dict:
        """Execute a deterministic recorded step via DOM evaluation."""
        if not step:
            return {"success": False, "reason": "empty_step"}

        resolved = self._resolve_step_placeholders(step, self.placeholder_overrides)
        action = str(resolved.get("action") or "").strip().lower()

        if action == "upload_file":
            raw_path = str(resolved.get("value") or "").strip()
            if not raw_path:
                return {"success": False, "reason": "missing_file_path"}

            # If an unknown placeholder survives resolution, default to resume_path.
            if re.fullmatch(r"\{\{[^{}]+\}\}", raw_path):
                fallback_resume = self._resolve_placeholders(
                    "{{resume_path}}", self.placeholder_overrides
                ).strip()
                if fallback_resume and not re.fullmatch(
                    r"\{\{[^{}]+\}\}", fallback_resume
                ):
                    raw_path = fallback_resume

            path = os.path.abspath(os.path.expanduser(raw_path))
            if not os.path.isfile(path):
                return {"success": False, "reason": "file_not_found"}

            await self._prime_upload_target(resolved.get("selector"))

            try:
                result = await self.playwright.call_tool(
                    "browser_file_upload", {"paths": [path]}
                )
            except Exception as exc:
                return {"success": False, "reason": str(exc)}

            mcp_error = self._extract_playwright_error_content(result)
            if mcp_error:
                return {"success": False, "reason": mcp_error}

            if not isinstance(result, dict) or not result.get("success"):
                reason = "browser_file_upload_failed"
                if isinstance(result, dict) and isinstance(result.get("error"), str):
                    reason = result.get("error")
                return {"success": False, "reason": reason}

            return {"success": True, "reason": "uploaded"}

        js_template = """
() => {
  const step = __STEP__;
  const action = step.action;
  const selector = step.selector || {};

  const isVisible = (el) => {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    if (!style || style.visibility === "hidden" || style.display === "none") return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  };

  const textOf = (el) => (el && (el.innerText || el.textContent) || "").trim();

  const scoreMatch = (el) => {
    let score = 0;
    const role = (el.getAttribute("role") || "").toLowerCase();
    const tag = (el.tagName || "").toLowerCase();
    const text = textOf(el).toLowerCase();
    const aria = (el.getAttribute("aria-label") || "").toLowerCase();
    const title = (el.getAttribute("title") || "").toLowerCase();
    const dataControl = (el.getAttribute("data-control-name") || "").toLowerCase();
    const dataTest = (el.getAttribute("data-live-test-job-apply-button") || "").toLowerCase();

    if (selector.role && (role === selector.role.toLowerCase() || tag === selector.role.toLowerCase())) score += 2;
    if (selector.text && text.includes(selector.text.toLowerCase())) score += 5;
    if (selector.ariaLabel && aria.includes(selector.ariaLabel.toLowerCase())) score += 4;
    if (selector.title && title.includes(selector.title.toLowerCase())) score += 3;
    if (selector.dataControlName && dataControl.includes(selector.dataControlName.toLowerCase())) score += 3;
    if (selector.dataTest && dataTest.includes(selector.dataTest.toLowerCase())) score += 3;

    const rect = el.getBoundingClientRect();
    if (rect && rect.left + rect.width / 2 > window.innerWidth * 0.45) score += 1;
    return score;
  };

  const disabled = (el) => {
    if (!el) return true;
    if (el.hasAttribute("disabled")) return true;
    const aria = (el.getAttribute("aria-disabled") || "").toLowerCase();
    return aria === "true";
  };

  const getLabel = (el) => {
    if (!el) return "";
    const aria = el.getAttribute("aria-label") || "";
    const name = el.getAttribute("name") || "";
    const placeholder = el.getAttribute("placeholder") || "";
    const id = el.getAttribute("id") || "";
    if (aria) return aria;
    if (placeholder) return placeholder;
    if (name) return name;
    if (id) return id;
    const label = id ? document.querySelector(`label[for="${id}"]`) : null;
    if (label && label.innerText) return label.innerText.trim();
    return "";
  };

  if (action === "click") {
    const findBest = (elements) => {
      let best = null;
      let bestScore = 0;
      for (const el of elements) {
        const target = el.closest('button, a, [role="button"], [role="link"], [role="option"]') || el;
        if (!isVisible(target) || disabled(target)) continue;
        const score = Math.max(scoreMatch(el), scoreMatch(target));
        if (score > bestScore) {
          bestScore = score;
          best = target;
        }
      }
      return {best, bestScore};
    };

    const primaryElements = Array.from(document.querySelectorAll('button, a, [role="button"], [role="link"], [role="option"]'));
    let {best, bestScore} = findBest(primaryElements);

    if ((!best || bestScore === 0) && (selector.text || selector.ariaLabel)) {
      // Fallback for account chooser cards (often non-button wrappers in Google UI).
      const fallbackElements = Array.from(
        document.querySelectorAll('li, div, span, [role="listitem"], [role="menuitem"], [data-email], [data-identifier]')
      );
      const fallbackResult = findBest(fallbackElements);
      best = fallbackResult.best;
      bestScore = fallbackResult.bestScore;
    }

    if (!best || bestScore === 0) {
      return {success: false, reason: "no_match"};
    }
    best.scrollIntoView({block: "center", inline: "center"});
    best.click();
    return {
      success: true,
      reason: "clicked",
      matchedText: textOf(best)
    };
  }

  if (action === "type" || action === "select") {
    const inputs = Array.from(document.querySelectorAll("input, textarea, select"));
    let best = null;
    let bestScore = 0;
    for (const el of inputs) {
      if (!isVisible(el) || disabled(el)) continue;
      const label = getLabel(el).toLowerCase();
      const aria = (el.getAttribute("aria-label") || "").toLowerCase();
      const name = (el.getAttribute("name") || "").toLowerCase();
      const placeholder = (el.getAttribute("placeholder") || "").toLowerCase();

      let score = 0;
      if (selector.label && label.includes(selector.label.toLowerCase())) score += 5;
      if (selector.ariaLabel && aria.includes(selector.ariaLabel.toLowerCase())) score += 4;
      if (selector.name && name.includes(selector.name.toLowerCase())) score += 3;
      if (selector.placeholder && placeholder.includes(selector.placeholder.toLowerCase())) score += 3;

      if (score > bestScore) {
        bestScore = score;
        best = el;
      }
    }
    if (!best || bestScore === 0) {
      return {success: false, reason: "no_match"};
    }
    best.scrollIntoView({block: "center", inline: "center"});

    if (action === "select" && best.tagName === "SELECT") {
      const value = step.value || "";
      const options = Array.from(best.options || []);
      let matched = null;
      for (const opt of options) {
        if (opt.value === value || (opt.text || "").includes(value)) {
          matched = opt.value;
          break;
        }
      }
      if (matched === null) {
        return {success: false, reason: "option_not_found"};
      }
      best.value = matched;
      best.dispatchEvent(new Event("change", {bubbles: true}));
      return {success: true, reason: "selected", matchedValue: matched};
    }

    best.focus();
    best.value = step.value || "";
    best.dispatchEvent(new Event("input", {bubbles: true}));
    best.dispatchEvent(new Event("change", {bubbles: true}));
    return {success: true, reason: "typed"};
  }

  return {success: false, reason: "unsupported_action"};
}
"""
        js = js_template.replace("__STEP__", json.dumps(resolved))
        try:
            result = await self.playwright.call_tool(
                "browser_evaluate", {"function": js}
            )
        except Exception as exc:
            return {"success": False, "reason": str(exc)}

        if not isinstance(result, dict) or not result.get("success"):
            return {"success": False, "reason": "browser_evaluate_failed"}

        content = result.get("content", "")
        try:
            parsed = json.loads(content) if isinstance(content, str) else content
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict) and parsed.get("success"):
            return {"success": True, "reason": parsed.get("reason", "ok")}
        return {"success": False, "reason": (parsed or {}).get("reason", "no_match")}

    @staticmethod
    def _get_default_location() -> Optional[str]:
        try:
            from .user_config import USER_PROFILE

            return USER_PROFILE.get("location")
        except Exception:
            return None

    def _extract_ref_from_snapshot(self, snapshot: str, needle: str) -> Optional[str]:
        """Best-effort extraction of a ref ID for a given label from snapshot text."""
        if not snapshot or not needle:
            return None

        lower_needle = needle.lower()
        lines = snapshot.splitlines()
        patterns = [r'ref="([^"]+)"', r"\[ref=([^\]]+)\]", r"ref=([A-Za-z0-9_-]+)"]

        for line in lines:
            if lower_needle not in line.lower():
                continue
            for pattern in patterns:
                match = re.search(pattern, line)
                if match:
                    return match.group(1)
        return None

    @staticmethod
    def _is_browser_action(action: str) -> bool:
        return isinstance(action, str) and action.startswith("browser_")

    @staticmethod
    def _looks_like_drive_sheet_open_click(
        action: str, params: dict, current_url: str
    ) -> bool:
        """Heuristic for Drive result clicks that should open a Sheet tab."""
        if action != "browser_click":
            return False

        drive_like = "drive.google.com" in (current_url or "")
        element_desc = str((params or {}).get("element", "")).lower()
        sheet_like = (
            "spreadsheet" in element_desc
            or "google sheets" in element_desc
            or "gate depot reports" in element_desc
        )
        return drive_like and sheet_like

    async def _focus_existing_sheet_tab(self, sheet_name_hint: str = "") -> bool:
        """If a Google Sheets tab already exists, select it and continue there."""
        try:
            result = await self.playwright.call_tool("browser_tabs", {"action": "list"})
        except Exception as exc:
            logger.warning("[RALPH] Failed to list tabs while focusing sheet: %s", exc)
            return False

        if not (isinstance(result, dict) and result.get("success")):
            return False

        content = (result.get("content", "") or "").strip()
        if not content:
            return False

        urls = re.findall(r"https?://[^\s\'\"\]>]+", content)
        if not urls:
            return False

        target_index = None
        normalized_sheet = " ".join((sheet_name_hint or "").lower().split())
        lines = content.splitlines()

        # First try to find a line that references both a Sheets URL and the
        # requested sheet name (if available).
        if normalized_sheet:
            for line in lines:
                line_norm = " ".join(line.lower().split())
                if "docs.google.com/spreadsheets" not in line_norm:
                    continue
                if normalized_sheet not in line_norm:
                    continue

                line_urls = re.findall(r"https?://[^\s\'\"\]>]+", line)
                if not line_urls:
                    continue

                for idx, url in enumerate(urls):
                    if url == line_urls[0]:
                        target_index = idx
                        break

                if target_index is not None:
                    break

        # Fallback: pick first Google Sheets tab.
        if target_index is None:
            for idx, url in enumerate(urls):
                if "docs.google.com/spreadsheets" in url:
                    target_index = idx
                    break

        if target_index is None:
            return False

        try:
            select_result = await self.playwright.call_tool(
                "browser_tabs", {"action": "select", "index": target_index}
            )
            if isinstance(select_result, dict) and select_result.get("success"):
                logger.info(
                    "[RALPH] Focused existing Google Sheets tab (index=%s)",
                    target_index,
                )
                await asyncio.sleep(0.2)
                return True
        except Exception as exc:
            logger.warning("[RALPH] Failed to select sheet tab: %s", exc)

        return False

    @staticmethod
    def _sanitize_sheet_cell_text(raw_text: str) -> str:
        """Normalize Sheet cell text for reliable browser typing."""
        if not isinstance(raw_text, str):
            return ""

        # Collapse control characters/newlines to single spaces.
        normalized = re.sub(r"[\x00-\x1F\x7F]+", " ", raw_text)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        if len(normalized) <= RalphLoop.MAX_SHEET_CELL_TEXT:
            return normalized

        # Chunk by words into concise phrase segments for safer cell writes.
        words = normalized.split(" ")
        segments: list[str] = []
        current = ""
        consumed_all = True

        for word in words:
            candidate = f"{current} {word}".strip() if current else word
            if len(candidate) <= RalphLoop.SHEET_CHUNK_SIZE:
                current = candidate
                continue

            if current:
                segments.append(current)
            current = word

            preview = " | ".join(segments + [current])
            if len(preview) >= RalphLoop.MAX_SHEET_CELL_TEXT - 3:
                consumed_all = False
                break

        if consumed_all and current:
            segments.append(current)

        compact = " | ".join(segments).strip()
        if len(compact) > RalphLoop.MAX_SHEET_CELL_TEXT:
            compact = compact[: RalphLoop.MAX_SHEET_CELL_TEXT - 3].rstrip()
            consumed_all = False

        if not compact:
            compact = normalized[: RalphLoop.MAX_SHEET_CELL_TEXT - 3].rstrip()
            consumed_all = False

        return f"{compact}..." if not consumed_all else compact

    def _is_google_sheets_context(self, current_url: str) -> bool:
        """Best-effort context check for Google Sheets typing safeguards."""
        url = (current_url or "").lower()
        if "docs.google.com/spreadsheets" in url:
            return True

        task_lower = (self.config.task or "").lower()
        return "google sheet" in task_lower or "spreadsheet" in task_lower

    def _prepare_browser_type_params(self, params: dict, current_url: str) -> dict:
        """Apply text safety guardrails for spreadsheet cell writes."""
        text = params.get("text")
        if not isinstance(text, str):
            return params

        if not self._is_google_sheets_context(current_url):
            return params

        sanitized = self._sanitize_sheet_cell_text(text)
        if sanitized == text:
            return params

        logger.info(
            "[RALPH] Sanitized/chunked spreadsheet cell text (%d -> %d chars)",
            len(text),
            len(sanitized),
        )
        updated = dict(params)
        updated["text"] = sanitized
        return updated

    def _update_external_reference_data(
        self, action: str, params: dict, result: dict
    ) -> None:
        """Persist useful internal-tool outputs for future LLM iterations."""
        if not isinstance(result, dict):
            return

        if not result.get("success"):
            return

        if action == "read_local_file":
            content = result.get("result")
            if not isinstance(content, str) or not content.strip():
                return

            path = params.get("path", "") if isinstance(params, dict) else ""
            truncated = content[:8000]
            if len(content) > 8000:
                truncated += "\n... [truncated]"
            self.external_reference_data = f"Source file: {path}\n{truncated}"

        elif action == "write_local_file":
            path = result.get("path") or (
                params.get("path", "") if isinstance(params, dict) else ""
            )
            bytes_written = result.get("bytes_written")
            self.external_reference_data = (
                f"Source file: {path}\nWrite status: success ({bytes_written} bytes)"
            )

    async def _execute_with_verification(
        self, action: str, params: dict, snapshot: str = ""
    ) -> ActionOutcome:
        """
        Execute action using existing ActionVerifier and fallbacks.

        This integrates BROWSER-007's reliability layers.
        Returns ActionOutcome for LOBSTER2-005 trace capture.
        """
        is_browser_action = self._is_browser_action(action)

        # Capture state BEFORE browser action (existing pattern)
        before_state = None
        current_url = "unknown"
        if is_browser_action and self.verifier:
            # Most clicks are trusted (BROWSER-016), so a lightweight pre-state
            # capture avoids an expensive extra DOM snapshot before action.
            element_desc = str(params.get("element", "")).lower()
            if action == "browser_click" and "easy apply" not in element_desc:
                before_state = await self.verifier.capture_lightweight_state()
                if (before_state or {}).get("url") in ("", "unknown", None):
                    before_state = await self.verifier.capture_state()
            else:
                before_state = await self.verifier.capture_state()
            current_url = before_state.get("url", "unknown")

        # Build action dict for LoopDetector (matches existing API)
        action_dict = {"tool": action, "params": params}

        # Execute the action
        dom_click_succeeded = False
        execution_result: Any = None
        try:
            if self._looks_like_drive_sheet_open_click(action, params, current_url):
                sheet_name_hint = (
                    (self.placeholder_overrides or {}).get("sheet_name", "")
                    if isinstance(self.placeholder_overrides, dict)
                    else ""
                )
                if await self._focus_existing_sheet_tab(sheet_name_hint):
                    self.loop_detector.reset()
                    return ActionOutcome(True, "drive_sheet_focus")

            if (
                is_browser_action
                and action == "browser_click"
                and "linkedin.com" in (current_url or "")
                and "easy apply" in str(params.get("element", "")).lower()
            ):
                logger.info("[RALPH] Attempting DOM-based Easy Apply click")
                dom_result = await self._try_dom_easy_apply_click()
                if dom_result.get("clicked"):
                    dom_click_succeeded = True
                    logger.info(
                        f"[RALPH] DOM Easy Apply click success: "
                        f"text={dom_result.get('elementText')} rect={dom_result.get('rect')}"
                    )
                else:
                    logger.warning(
                        f"[RALPH] DOM Easy Apply click failed; "
                        f"candidates={dom_result.get('candidates', 0)}"
                    )
                debug_msg = (
                    "[RALPH] Easy Apply DOM debug: "
                    f"source={dom_result.get('source')} "
                    f"score={dom_result.get('bestScore')} "
                    f"frames={dom_result.get('scannedFrames')} "
                    f"shadows={dom_result.get('scannedShadowRoots')} "
                    f"scrolled={dom_result.get('scrolled')} "
                    f"scrollTarget={dom_result.get('scrollTarget')}"
                )
                if dom_result.get("candidates", 0) == 0:
                    logger.warning(debug_msg)
                else:
                    logger.info(debug_msg)

            if not dom_click_succeeded:
                if (
                    is_browser_action
                    and action == "browser_click"
                    and not params.get("ref")
                ):
                    resolved_ref = self._extract_ref_from_snapshot(
                        snapshot, "Easy Apply"
                    )
                    if resolved_ref:
                        logger.info(
                            f"[RALPH] Resolved Easy Apply ref from snapshot: {resolved_ref}"
                        )
                        params = {**params, "ref": resolved_ref}
                    else:
                        logger.warning(
                            "[RALPH] No ref found for Easy Apply; skipping ref click"
                        )
                        # Skip ref-based click if we can't resolve a ref
                        raise RuntimeError("Missing ref for browser_click")

                if is_browser_action and action == "browser_type":
                    params = self._prepare_browser_type_params(params, current_url)

                if self.tool_executor:
                    execution_result = await self.tool_executor(
                        action, params, snapshot
                    )
                else:
                    execution_result = await self.playwright.call_tool(action, params)

                if isinstance(execution_result, dict) and not execution_result.get(
                    "success", True
                ):
                    error_detail = (
                        execution_result.get("error")
                        or execution_result.get("message")
                        or "tool_failed"
                    )
                    raise RuntimeError(str(error_detail))

                # Drive can open spreadsheets in a new tab without switching context.
                # Promote focus to the sheet tab immediately when we detect this click.
                if self._looks_like_drive_sheet_open_click(action, params, current_url):
                    sheet_name_hint = (
                        (self.placeholder_overrides or {}).get("sheet_name", "")
                        if isinstance(self.placeholder_overrides, dict)
                        else ""
                    )
                    await self._focus_existing_sheet_tab(sheet_name_hint)

            if not is_browser_action:
                self._update_external_reference_data(
                    action,
                    params,
                    execution_result if isinstance(execution_result, dict) else {},
                )
                return ActionOutcome(True, "executed")
        except Exception as e:
            logger.warning(f"[RALPH] Action {action} failed: {e}")

            if not is_browser_action:
                return ActionOutcome(False, str(e))

            # Try fallback if enabled
            used_fallback = False
            if self.fallback_strategy:
                # Use "generic_failure" or infer from action type
                fallback_type = "click_failed" if "click" in action else "type_failed"

                fallback = self.fallback_strategy.get_fallback(fallback_type, params)
                if fallback:
                    used_fallback = True
                    logger.info(f"[RALPH] Trying fallback: {fallback}")
                    try:
                        # Fallback action structure from strategy: {"action": {"tool":..., "params":...}}
                        fb_action = fallback["action"]
                        # Handle list of actions (e.g. key press sequence)
                        if isinstance(fb_action, list):
                            for act in fb_action:
                                if self.tool_executor:
                                    await self.tool_executor(
                                        act["tool"], act["params"], snapshot
                                    )
                                else:
                                    await self.playwright.call_tool(
                                        act["tool"], act["params"]
                                    )
                        else:
                            if self.tool_executor:
                                await self.tool_executor(
                                    fb_action["tool"], fb_action["params"], snapshot
                                )
                            else:
                                await self.playwright.call_tool(
                                    fb_action["tool"], fb_action["params"]
                                )
                    except Exception as e2:
                        logger.warning(f"[RALPH] Fallback also failed: {e2}")
            return ActionOutcome(False, str(e), used_fallback=used_fallback)

        # Record action for loop detection (existing API: record_action then check_for_loop)
        self.loop_detector.record_action(action_dict, current_url, self.iteration)

        # ALWAYS check for loops - regardless of verification status
        # This catches repeated identical actions even when clicks are "trusted"
        loop_info = self.loop_detector.check_for_loop()
        if loop_info:
            # DIAGNOSTIC: Log exactly what action is being repeated
            element_preview = (
                str(params.get("element", ""))[:50] if params.get("element") else ""
            )
            logger.warning(
                f"[RALPH] Loop detected: {loop_info.get('recommendation')} | "
                f"action={action} | ref={params.get('ref')} | element={element_preview}"
            )

            # Pragmatic escape hatch for repeated typing loops (e.g. Drive search box).
            # Press Enter once to submit typed value before trying heavier recovery.
            if action == "browser_type":
                try:
                    logger.warning(
                        "[RALPH] Repeated browser_type loop detected; pressing Enter to force progress"
                    )
                    if self.tool_executor:
                        await self.tool_executor(
                            "browser_press_key", {"key": "Enter"}, snapshot
                        )
                    else:
                        await self.playwright.call_tool(
                            "browser_press_key", {"key": "Enter"}
                        )
                    self.loop_detector.reset()
                    return ActionOutcome(
                        True, "loop_recovery_enter", used_fallback=True
                    )
                except Exception as enter_exc:
                    logger.warning(
                        f"[RALPH] Enter fallback failed after browser_type loop: {enter_exc}"
                    )

            # Drive search results often require keyboard confirmation after row focus
            # (single click can only select). If repeated clicks on a spreadsheet row
            # are detected, press Enter once to force open.
            if action == "browser_click":
                try:
                    if self._looks_like_drive_sheet_open_click(
                        action, params, current_url
                    ):
                        sheet_name_hint = (
                            (self.placeholder_overrides or {}).get("sheet_name", "")
                            if isinstance(self.placeholder_overrides, dict)
                            else ""
                        )
                        if await self._focus_existing_sheet_tab(sheet_name_hint):
                            self.loop_detector.reset()
                            return ActionOutcome(
                                True, "drive_sheet_focus", used_fallback=True
                            )

                        logger.warning(
                            "[RALPH] Repeated Drive spreadsheet click loop detected; "
                            "pressing Enter to open selected file"
                        )
                        if self.tool_executor:
                            await self.tool_executor(
                                "browser_press_key", {"key": "Enter"}, snapshot
                            )
                        else:
                            await self.playwright.call_tool(
                                "browser_press_key", {"key": "Enter"}
                            )
                        self.loop_detector.reset()
                        return ActionOutcome(
                            True, "loop_recovery_enter", used_fallback=True
                        )
                except Exception as enter_exc:
                    logger.warning(
                        "[RALPH] Enter fallback failed after Drive click loop: %s",
                        enter_exc,
                    )

            is_linkedin_context = "linkedin.com" in (current_url or "")

            # BROWSER-018: Try visual assist for ANY stuck action (not just clicks)
            if is_linkedin_context and not self.visual_assist_used_this_iteration:
                logger.warning(f"[RALPH] Attempting visual assist for {action}...")
                element_desc = params.get("element", params.get("ref", "unknown"))
                self.failed_click_attempts.append(f"{action}:{element_desc}")

                visual_result = await self._try_visual_assist(
                    action=action,
                    params=params,
                    failed_attempts=self.failed_click_attempts,
                )

                if visual_result.get("success"):
                    logger.warning(
                        f"[RALPH] Visual assist succeeded: {visual_result.get('action_taken')}"
                    )
                    self.loop_detector.reset()
                    self.visual_assist_used_this_iteration = False
                    return ActionOutcome(True, "visual_assist", used_fallback=True)

                # Visual also failed - mark used, then continue to blacklisting
                self.visual_assist_used_this_iteration = True
                logger.warning(
                    f"[RALPH] Visual assist failed: {visual_result.get('error')}"
                )
            elif not is_linkedin_context:
                logger.info("[RALPH] Skipping visual assist outside LinkedIn context")

            # BROWSER-016: Blacklist the element ref if this is a click action
            if action == "browser_click" and "ref" in params:
                ref = params["ref"]
                if ref not in self.blacklisted_refs:
                    self.blacklisted_refs.add(ref)
                    logger.info(
                        f"[RALPH] Blacklisted element ref={ref} ({len(self.blacklisted_refs)}/{self.max_blacklisted})"
                    )
                    # Reset loop detector so next action gets a fresh start
                    self.loop_detector.reset()

        # Verify action had expected effect
        if self.verifier and before_state:
            verified = await self.verifier.verify_action(action, params, before_state)

            # ActionVerifier returns dict with "verified" and "assumed" keys (not .success)
            if not verified.get("verified") and not verified.get("assumed"):
                logger.warning(
                    f"[RALPH] Action not verified: {verified.get('details', 'unknown')}"
                )

                # Try fallback if enabled - BOTH when loop detected and when not
                # When stuck in a loop, fallback is even MORE important
                used_fallback = False
                if self.fallback_strategy:
                    # Get specific failure type from verification result
                    fallback_type = get_fallback_for_verification_failure(verified)
                    if fallback_type:
                        fallback = self.fallback_strategy.get_fallback(
                            fallback_type, params
                        )
                        if fallback:
                            used_fallback = True
                            element_desc = params.get("element", params.get("ref", ""))
                            if (
                                action == "browser_click"
                                and "easy apply" in str(element_desc).lower()
                                and fallback.get("name") == "visual_click"
                            ):
                                logger.warning(
                                    "[RALPH] Easy Apply verification failed; attempting visual_click fallback"
                                )
                            logger.info(
                                f"[RALPH] Trying fallback after verification failure"
                            )
                            try:
                                fb_action = fallback["action"]
                                if isinstance(fb_action, list):
                                    for act in fb_action:
                                        if self.tool_executor:
                                            await self.tool_executor(
                                                act["tool"], act["params"], snapshot
                                            )
                                        else:
                                            await self.playwright.call_tool(
                                                act["tool"], act["params"]
                                            )
                                else:
                                    if self.tool_executor:
                                        await self.tool_executor(
                                            fb_action["tool"],
                                            fb_action["params"],
                                            snapshot,
                                        )
                                    else:
                                        await self.playwright.call_tool(
                                            fb_action["tool"], fb_action["params"]
                                        )
                            except:
                                pass  # Next iteration will handle it
                detail = verified.get("details", "verification_failed")
                return ActionOutcome(
                    False, f"verification_failed: {detail}", used_fallback
                )

        return ActionOutcome(True, "executed")

    async def _try_dom_easy_apply_click(self) -> dict:
        """
        Attempt to click LinkedIn's Easy Apply button using DOM queries.

        Returns:
            {
                "clicked": bool,
                "candidates": int,
                "elementText": str,
                "rect": {x, y, width, height},
                "error": str (optional)
            }
        """
        js = """
() => {
  try {
    const normalize = (s) => (s || "").toLowerCase();
    const matchesEasyApply = (text) => normalize(text).includes("easy apply");
    const isDisabled = (el) => el.disabled || el.getAttribute("aria-disabled") === "true";

    let scannedFrames = 0;
    let scannedShadowRoots = 0;

    const isVisible = (el) => {
      const rect = el.getBoundingClientRect();
      if (!rect || rect.width === 0 || rect.height === 0) return false;
      const style = window.getComputedStyle(el);
      if (!style) return false;
      return style.visibility !== "hidden" && style.display !== "none" && style.opacity !== "0";
    };

    const collectCandidates = (root, sourceLabel) => {
      const elements = Array.from(root.querySelectorAll('button, a, div, span, [role="button"]'));
      const out = [];
      for (const el of elements) {
        if (!isVisible(el) || isDisabled(el)) continue;
        const text = (el.innerText || el.textContent || "").trim();
        const aria = (el.getAttribute("aria-label") || "").trim();
        const title = (el.getAttribute("title") || "").trim();
        const dataControl = (el.getAttribute("data-control-name") || "").trim();
        const dataApply = (el.getAttribute("data-apply-on-linkedin") || "").trim();
        const dataTest = (el.getAttribute("data-live-test-job-apply-button") || "").trim();
        const meta = [aria, title, dataControl, dataApply, dataTest].join(" ").trim();
        const haystack = normalize([text, meta].join(" "));
        if (!matchesEasyApply(haystack)) continue;
        const rect = el.getBoundingClientRect();
        const centerX = rect.left + rect.width / 2;
        const score =
          (matchesEasyApply(text) ? 5 : 0) +
          ((matchesEasyApply(aria) || matchesEasyApply(title)) ? 4 : 0) +
          ((matchesEasyApply(dataControl) || matchesEasyApply(dataApply) || matchesEasyApply(dataTest)) ? 3 : 0) +
          ((el.tagName === "BUTTON" || el.getAttribute("role") === "button") ? 2 : 0) +
          (centerX > (0.5 * (window.innerWidth || 1)) ? 1 : 0);
        out.push({
          el,
          text,
          aria,
          rect,
          centerX,
          score,
          source: sourceLabel
        });
      }
      return out;
    };

    const collectFromShadow = (root, sourceLabel) => {
      let candidates = [];
      const nodes = root.querySelectorAll("*");
      for (const node of nodes) {
        if (node.shadowRoot) {
          scannedShadowRoots += 1;
          candidates = candidates.concat(collectCandidates(node.shadowRoot, sourceLabel));
        }
      }
      return candidates;
    };

    const collectFromFrames = () => {
      let candidates = [];
      const frames = Array.from(document.querySelectorAll("iframe"));
      for (const frame of frames) {
        try {
          const doc = frame.contentDocument;
          if (!doc) continue;
          scannedFrames += 1;
          candidates = candidates.concat(collectCandidates(doc, "iframe"));
          candidates = candidates.concat(collectFromShadow(doc, "iframe-shadow"));
        } catch (e) {
          // Cross-origin: ignore
        }
      }
      return candidates;
    };

    const pickCandidate = (candidates) => {
      if (!candidates.length) return null;
      let best = candidates[0];
      for (const c of candidates.slice(1)) {
        if (c.score > best.score) {
          best = c;
        } else if (c.score === best.score && c.centerX > best.centerX) {
          best = c;
        }
      }
      return best;
    };

    const clickCandidate = (candidate) => {
      if (!candidate) return {clicked: false};
      const target = candidate.el.closest("button, a, [role=\\"button\\"]") || candidate.el;
      target.scrollIntoView({block: "center", inline: "center"});
      target.click();
      return {
        clicked: true,
        source: candidate.source,
        bestScore: candidate.score,
        elementText: candidate.text || candidate.aria || "",
        rect: {
          x: candidate.rect.x,
          y: candidate.rect.y,
          width: candidate.rect.width,
          height: candidate.rect.height
        }
      };
    };

    let candidates = [];
    candidates = candidates.concat(collectCandidates(document, "top"));
    candidates = candidates.concat(collectFromShadow(document, "shadow"));
    candidates = candidates.concat(collectFromFrames());

    let best = pickCandidate(candidates);
    if (!best) {
      // Scroll and retry
      let scrolled = false;
      let scrollTarget = "window";
      const detail = document.querySelector('[aria-label*="Job details"], [data-job-details], main');
      if (detail && detail.scrollBy) {
        detail.scrollBy(0, 400);
        scrolled = true;
        scrollTarget = "job-details";
      } else {
        window.scrollBy(0, 400);
        scrolled = true;
      }

      candidates = [];
      candidates = candidates.concat(collectCandidates(document, "top"));
      candidates = candidates.concat(collectFromShadow(document, "shadow"));
      candidates = candidates.concat(collectFromFrames());
      best = pickCandidate(candidates);

      if (!best) {
        return JSON.stringify({
          clicked: false,
          candidates: 0,
          scannedFrames,
          scannedShadowRoots,
          scrolled,
          scrollTarget
        });
      }

      const clickResult = clickCandidate(best);
      return JSON.stringify({
        ...clickResult,
        candidates: candidates.length,
        scannedFrames,
        scannedShadowRoots,
        scrolled,
        scrollTarget
      });
    }

    const clickResult = clickCandidate(best);
    return JSON.stringify({
      ...clickResult,
      candidates: candidates.length,
      scannedFrames,
      scannedShadowRoots,
      scrolled: false,
      scrollTarget: null
    });
  } catch (e) {
    return JSON.stringify({clicked: false, error: String(e)});
  }
}
"""
        try:
            result = await self.playwright.call_tool(
                "browser_evaluate", {"function": js}
            )
        except Exception as e:
            return {"clicked": False, "error": str(e)}

        if not (isinstance(result, dict) and result.get("success")):
            return {"clicked": False, "error": "browser_evaluate failed"}

        content = result.get("content", "")
        if not isinstance(content, str) or not content.strip():
            return {"clicked": False, "error": "Empty evaluate result"}

        parsed: Optional[dict] = None
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group())
                except json.JSONDecodeError:
                    parsed = None

        if isinstance(parsed, str):
            try:
                parsed = json.loads(parsed)
            except json.JSONDecodeError:
                parsed = None

        if not isinstance(parsed, dict):
            return {"clicked": False, "error": "Could not parse evaluate result"}

        if "clicked" not in parsed:
            parsed["clicked"] = False

        return parsed

    async def _try_visual_assist(
        self, action: str, params: dict, failed_attempts: list[str]
    ) -> dict:
        """
        BROWSER-018: Vision-based assistance when stuck.

        Handles:
        - browser_click failures: Find correct element to click
        - browser_type failures: Diagnose form and fill empty fields
        - Other actions: Log and return failure
        """
        logger.warning(f"[RALPH] _try_visual_assist entered: action={action}")
        try:
            # 1. Take screenshot
            logger.warning("[RALPH] Taking screenshot for visual assist...")
            screenshot_result = await self.playwright.call_tool(
                "browser_take_screenshot", {}
            )
            logger.warning(
                f"[RALPH] Screenshot result: {type(screenshot_result).__name__}, success={screenshot_result.get('success') if isinstance(screenshot_result, dict) else 'N/A'}"
            )
            # DEBUG: Log actual content structure to diagnose extraction issue
            if isinstance(screenshot_result, dict):
                content = screenshot_result.get("content", "")
                content_preview = str(content)[:200] if content else "EMPTY"
                logger.warning(
                    f"[RALPH] Screenshot content type={type(content).__name__}, preview={content_preview}"
                )
            if not (
                isinstance(screenshot_result, dict) and screenshot_result.get("success")
            ):
                return {"success": False, "error": "Failed to take screenshot"}

            # 2. Extract base64 data
            screenshot_base64 = self._extract_screenshot_base64(screenshot_result)
            if not screenshot_base64:
                return {"success": False, "error": "Could not extract screenshot data"}

            assistant = get_visual_click_assistant()
            context = f"LinkedIn Easy Apply. Failed: {', '.join(failed_attempts)}"

            # 3. Handle browser_click - find element to click
            if action == "browser_click":
                target = params.get("element", params.get("ref", "button"))
                logger.warning(f"[RALPH] Calling Claude Vision to identify: {target}")

                result = await assistant.identify_element(
                    screenshot_base64=screenshot_base64,
                    target_description=target,
                    context=context,
                )
                logger.warning(
                    f"[RALPH] Claude Vision returned: found={result.get('found')}, element={result.get('element_text', 'N/A')}"
                )

                if result.get("found") and result.get("element_text"):
                    element_text = result["element_text"]
                    logger.warning(
                        f"[RALPH] Vision identified: {element_text} (confidence: {result.get('confidence')})"
                    )
                    click_function = (
                        "() => {"
                        f"const target = {json.dumps(element_text)};"
                        "const buttons = Array.from(document.querySelectorAll('button'));"
                        "const match = buttons.find(btn => (btn.innerText || '').includes(target));"
                        "if (match) { match.click(); return true; }"
                        "return false;"
                        "}"
                    )
                    click_result = await self.playwright.call_tool(
                        "browser_evaluate", {"function": click_function}
                    )
                    if isinstance(click_result, dict) and click_result.get("success"):
                        return {
                            "success": True,
                            "action_taken": f"clicked button containing '{element_text}'",
                        }

                # Coordinate fallback for clicks
                coords_result = await assistant.get_click_coordinates(
                    screenshot_base64=screenshot_base64, target_description=target
                )

                if coords_result.get("found"):
                    x, y = coords_result["x"], coords_result["y"]
                    js_result = await self.playwright.call_tool(
                        "browser_evaluate",
                        {
                            "function": f"() => document.elementFromPoint({x}, {y})?.click()"
                        },
                    )
                    if isinstance(js_result, dict) and js_result.get("success"):
                        return {
                            "success": True,
                            "action_taken": f"clicked at ({x}, {y})",
                        }

                return {"success": False, "error": f"Could not click: {target}"}

            # 4. Handle browser_type - diagnose form and fill fields
            elif action == "browser_type":
                result = await assistant.diagnose_form(
                    screenshot_base64=screenshot_base64,
                    context="LinkedIn Easy Apply form - identify empty required fields",
                )

                if result.get("empty_fields"):
                    # Fill the first empty required field
                    field = result["empty_fields"][0]
                    logger.warning(
                        f"[RALPH] Vision found empty field: {field.get('label')} -> suggesting '{field.get('suggested_value')}'"
                    )

                    type_result = await self.playwright.call_tool(
                        "browser_type",
                        {"element": field["label"], "text": field["suggested_value"]},
                    )
                    if isinstance(type_result, dict) and type_result.get("success"):
                        return {
                            "success": True,
                            "action_taken": f"filled '{field['label']}' with '{field['suggested_value']}'",
                        }

                return {
                    "success": False,
                    "error": f"Could not fill form: {result.get('diagnosis', 'unknown issue')}",
                }

            # 5. Other actions - not yet supported
            else:
                return {
                    "success": False,
                    "error": f"Visual assist not implemented for action: {action}",
                }

        except Exception as e:
            import traceback

            logger.error(f"[RALPH] Visual assist error: {type(e).__name__}: {e}")
            logger.error(f"[RALPH] Traceback:\n{traceback.format_exc()}")
            return {"success": False, "error": str(e)}

    def _extract_screenshot_base64(self, screenshot_result: dict) -> Optional[str]:
        """Extract base64 data from browser_take_screenshot result."""
        return extract_base64_from_screenshot_result(screenshot_result)

    async def _get_fresh_state(self) -> dict:
        """Get current page state. No history, just NOW."""
        try:
            # Parallel capture for speed (from BROWSER-009)
            snapshot_task = self.playwright.call_tool("browser_snapshot", {})
            url_task = self._get_current_url()

            snapshot_result, url = await asyncio.gather(snapshot_task, url_task)

            # Extract content from response dict (matches existing ActionVerifier pattern)
            snapshot_content = ""
            if isinstance(snapshot_result, dict):
                if snapshot_result.get("success"):
                    snapshot_content = snapshot_result.get("content", "")
            elif isinstance(snapshot_result, str):
                snapshot_content = snapshot_result

            # If LinkedIn modal is open, try to extract modal-only DOM content for LLM.
            # Avoid extra browser_evaluate calls when no modal markers are present.
            modal_only = None
            if "linkedin.com/jobs" in (url or "") and self._detect_modal_in_snapshot(
                snapshot_content
            ):
                modal_only = await self._get_modal_only_content()
            if modal_only:
                logger.info(
                    f"[RALPH] Using modal-only DOM snapshot ({len(modal_only)} chars)"
                )
                snapshot_content = modal_only

            return {
                "url": url,
                "content": self._truncate_snapshot(snapshot_content),
                "iteration": self.iteration,
            }
        except Exception as e:
            return {"error": str(e), "iteration": self.iteration}

    async def _check_success(self, page_state: dict) -> bool:
        """Machine-verify if success criteria are met."""
        prompt = f"""You are checking if success criteria are met.

CURRENT PAGE STATE:
URL: {page_state.get("url", "unknown")}
Content: {page_state.get("content", "error")}

SUCCESS CRITERIA: {self.config.success_criteria}

Is the success criteria DEFINITELY met based on what you see?
Respond with ONLY "YES" or "NO".
"""
        try:
            response = await self._get_completion_with_fallback(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
            )
            # get_completion returns dict: {"content": "...", "usage": {...}}
            content = (
                response.get("content", "")
                if isinstance(response, dict)
                else str(response)
            )
            return "YES" in content.upper()
        except Exception as e:
            logger.error(f"[RALPH] Success check failed: {e}")
            return False

    async def _decide_action(self, page_state: dict) -> dict:
        """Decide what action to take. Fresh reasoning each time."""

        skill_section = ""
        if self.config.skill_context:
            skill_section = f"""

## DOMAIN KNOWLEDGE
{self.config.skill_context}
"""

        # BROWSER-016: Element blacklist - tell LLM which elements to avoid
        blacklist_section = ""
        if self.blacklisted_refs:
            refs_list = ", ".join(sorted(self.blacklisted_refs))
            blacklist_section = f"""

## ⛔ BLACKLISTED ELEMENTS - DO NOT CLICK

These elements have been tried multiple times without success:
{refs_list}

DO NOT click any element with these refs. Try alternative approaches:
- Look for a different button or link that accomplishes the same goal
- Fill in any empty form fields first
- Try scrolling to reveal other elements
- Press Enter key instead of clicking
"""

        external_data_section = ""
        if self.external_reference_data:
            external_data_section = f"""

## EXTERNAL REFERENCE DATA
Use this as source-of-truth data for spreadsheet updates and reporting:
{self.external_reference_data}
"""

        prompt = f"""You are a browser automation agent. Take ONE action to complete the task.

## TASK
{self.config.task}

## SUCCESS LOOKS LIKE
{self.config.success_criteria}

## CURRENT PAGE STATE
URL: {page_state.get("url", "unknown")}

Content:
{page_state.get("content", "error getting page")}
{skill_section}{blacklist_section}{external_data_section}
## AVAILABLE ACTIONS
- browser_click: {{"ref": "e5", "element": "Sign In button"}} - Use ref from snapshot + description
- browser_type: {{"ref": "e5", "element": "search box", "text": "what to type"}}
- browser_navigate: {{"url": "https://..."}}
- browser_press_key: {{"key": "Enter"}}
- browser_select_option: {{"ref": "e5", "element": "dropdown", "values": ["option1", "option2"]}}
- browser_scroll: {{"direction": "down", "amount": 500}}
- read_local_file: {{"path": "/tmp/margot_pagespeed_run.json"}} - load temp context data
- write_local_file: {{"path": "/tmp/margot_pagespeed_run.json", "content": "...", "append": false}} - persist temp context data

## ELEMENT TARGETING (CRITICAL)

The page snapshot shows elements with ref IDs like: ref="e5", ref="a12"

ALWAYS provide BOTH "ref" (the ID) AND "element" (description) as separate params:
✓ CORRECT: {{"ref": "e5", "element": "Sign In button"}}
✗ WRONG: {{"element": "ref=e5"}}
✗ WRONG: {{"element": "Sign In button"}} (missing ref)

## MODAL/DIALOG PRIORITY

If you see an ACTIVE dialog or modal in the content (look for 'dialog' or 'modal' with [active]),
you MUST interact with elements INSIDE that dialog, not elements behind it.
- Dialogs contain "Dialog content start" and "Dialog content end" markers
- Forms inside dialogs have buttons like "Next", "Continue", "Submit", "Review"
- IGNORE elements outside the dialog until it's closed

## EASY APPLY BUTTON TARGETING (LINKEDIN)

When opening Easy Apply, click the **button** element that contains "Easy Apply" as nested text.
The button will have [cursor=pointer]. Do NOT click `generic: Easy Apply` directly —
that's either the badge (wrong) or the text inside the button (also wrong).
Click the button ref that wraps the Easy Apply text.

## FORM FIELD PRIORITY

When filling forms, you MUST complete empty required fields BEFORE clicking submit/next/review buttons:
- Required fields are marked with * in their label
- A textbox with NO value shown after its ref (like [ref=f1e32]) is EMPTY and needs input
- A textbox with a value (like [ref=f1e45]: "1") is already filled
- Type reasonable values: for "years of experience" questions, use "3" or "5"
- Fill ALL empty required fields before proceeding

## CONTEXT FILE STRATEGY

If the task includes a lot of external metrics (for example PageSpeed results), persist them
to a temp file using `write_local_file`, then use `read_local_file` when needed.
- Use only `/tmp/...` or `/private/tmp/...` paths.
- Prefer JSON or line-based text for easy lookup.
- While updating sheets, rely on this file data instead of memory guesses.

## RESPONSE FORMAT (JSON only)

To take an action:
{{"action": "browser_click", "params": {{"ref": "e5", "element": "Sign In button"}}, "reasoning": "clicking sign in to log in"}}

If task is complete:
{{"complete": true, "message": "Successfully submitted form", "data": {{...optional extracted data...}}}}

If task cannot be completed:
{{"cannot_complete": true, "reason": "Login required but no credentials available"}}

Respond with JSON only. Take ONE action.
"""

        prompt += (
            "\nIMPORTANT: If 'Easy Apply' is visible on the page, your next action MUST be clicking it. "
            "Do not click anything else.\n"
        )

        try:
            response = await self._get_completion_with_fallback(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.1,
            )

            # get_completion returns dict: {"content": "...", "usage": {...}}
            content = (
                response.get("content", "")
                if isinstance(response, dict)
                else str(response)
            )
            return self._parse_json_response(content)

        except Exception as e:
            logger.error(f"[RALPH] Decision failed: {e}")
            return {"cannot_complete": True, "reason": f"Decision error: {e}"}

    async def _get_completion_with_fallback(self, **kwargs) -> dict:
        """Run browser-loop completion with model fallback."""
        primary_model = self.config.model
        fallback_model = self.config.fallback_model

        try:
            return await self.llm.get_completion(model=primary_model, **kwargs)
        except Exception as primary_exc:
            if fallback_model and fallback_model != primary_model:
                logger.warning(
                    "[RALPH] Primary model failed (%s): %s. Retrying with fallback %s",
                    primary_model,
                    primary_exc,
                    fallback_model,
                )
                return await self.llm.get_completion(model=fallback_model, **kwargs)
            raise

    def _parse_json_response(self, content: str) -> dict:
        """
        Parse JSON response with fallback for models that don't support response_format.
        """
        # Try direct parse first
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # Fallback: extract JSON from response (handles markdown code blocks, etc.)
        # Try to find JSON object
        match = re.search(r"\{[^{}]*\}", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        # Try with nested braces
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        logger.error(f"[RALPH] Could not parse JSON from: {content[:200]}")
        return {"cannot_complete": True, "reason": "Could not parse action response"}

    async def _get_current_url(self) -> str:
        """Get current page URL.

        API Note: browser_tabs with action="list" returns {"success": bool, "content": str}
        URLs must be extracted from content string using regex.
        """
        try:
            result = await self.playwright.call_tool("browser_tabs", {"action": "list"})
            if isinstance(result, dict) and result.get("success"):
                content = result.get("content", "")
                # Extract URLs from content (same pattern as ActionVerifier)
                urls = re.findall(r'https?://[^\s\'"\]>]+', content)
                if urls:
                    return urls[0]
        except:
            pass
        return "unknown"

    @staticmethod
    def _detect_modal_in_snapshot(snapshot: str) -> bool:
        if not snapshot:
            return False
        lower = snapshot.lower()
        if "dialog content start." in lower and "dialog content end." in lower:
            return True
        if "dialog" in lower and "[active]" in lower:
            return True
        if "apply to" in lower and "contact info" in lower:
            return True
        return False

    async def _get_modal_only_content(self) -> Optional[str]:
        """Extract modal-only content via DOM to avoid background noise."""
        js = """
() => {
  try {
    const candidates = Array.from(document.querySelectorAll('[role="dialog"], .artdeco-modal, .jobs-easy-apply-modal, .artdeco-modal__content'));
    let modal = candidates.find(el => el && el.offsetParent !== null);
    if (!modal && candidates.length) {
      modal = candidates[0];
    }
    if (!modal) {
      return "";
    }
    const text = modal.innerText || modal.textContent || "";
    const title = (modal.querySelector('h1, h2, h3') || {}).innerText || "";
    const footer = (modal.querySelector('.artdeco-modal__footer') || {}).innerText || "";
    const header = (modal.querySelector('.artdeco-modal__header') || {}).innerText || "";
    return JSON.stringify({
      title,
      header,
      footer,
      text
    });
  } catch (e) {
    return "";
  }
}
"""
        try:
            result = await self.playwright.call_tool(
                "browser_evaluate", {"function": js}
            )
        except Exception as exc:
            logger.warning(f"[RALPH] Modal DOM extract failed: {exc}")
            return None

        if not (isinstance(result, dict) and result.get("success")):
            return None

        content = result.get("content", "")
        if not isinstance(content, str) or not content.strip():
            return None

        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group())
                except json.JSONDecodeError:
                    parsed = None
            else:
                parsed = None

        if not isinstance(parsed, dict):
            return None

        text = parsed.get("text", "")
        header = parsed.get("header", "")
        footer = parsed.get("footer", "")
        title = parsed.get("title", "")
        combined = "\n".join(
            part
            for part in [title, header, text, footer]
            if isinstance(part, str) and part.strip()
        )
        combined = combined.strip() if combined else None
        if not combined:
            return None
        lower = combined.lower()
        # Only treat as modal if it looks like Easy Apply content
        if any(
            token in lower
            for token in (
                "apply to",
                "contact info",
                "resume",
                "review your application",
            )
        ):
            return combined
        return None

    async def _try_fill_location_city(self, location: str) -> bool:
        """Fill LinkedIn Easy Apply Location (city) field via DOM when empty."""
        if not location:
            return False
        js = f"""
() => {{
  try {{
    const labelMatch = (el) => {{
      const text = (el.innerText || el.textContent || "").toLowerCase();
      return text.includes("location (city)") || text.includes("location city");
    }};
    const candidates = Array.from(document.querySelectorAll('input, textarea'));
    let target = null;
    for (const input of candidates) {{
      const aria = (input.getAttribute("aria-label") || "").toLowerCase();
      const name = (input.getAttribute("name") || "").toLowerCase();
      if (aria.includes("location") || name.includes("location")) {{
        target = input;
        break;
      }}
    }}
    if (!target) {{
      // Try matching label -> input association
      const labels = Array.from(document.querySelectorAll('label'));
      for (const label of labels) {{
        if (!labelMatch(label)) continue;
        const forId = label.getAttribute("for");
        if (forId) {{
          const input = document.getElementById(forId);
          if (input) {{ target = input; break; }}
        }}
        const nested = label.querySelector('input, textarea');
        if (nested) {{ target = nested; break; }}
      }}
    }}
    if (!target) {{
      return JSON.stringify({{success: false, reason: "no_target"}});
    }}
    const current = (target.value || "").trim();
    if (current && current.toLowerCase() === {json.dumps(location.lower())}) {{
      return JSON.stringify({{success: true, reason: "already_set"}});
    }}
    if (current.length > 0 && current.toLowerCase() !== {json.dumps(location.lower())}) {{
      target.value = "";
    }}
    target.focus();
    target.value = {json.dumps(location)};
    target.dispatchEvent(new Event("input", {{ bubbles: true }}));
    target.dispatchEvent(new Event("change", {{ bubbles: true }}));
    return JSON.stringify({{success: true, reason: "set"}}); 
  }} catch (e) {{
    return JSON.stringify({{success: false, reason: String(e)}}); 
  }}
}}
"""
        try:
            result = await self.playwright.call_tool(
                "browser_evaluate", {"function": js}
            )
        except Exception as exc:
            logger.warning(f"[RALPH] Location fill failed: {exc}")
            return False

        if not (isinstance(result, dict) and result.get("success")):
            return False
        content = result.get("content", "")
        try:
            parsed = json.loads(content) if isinstance(content, str) else None
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict) and parsed.get("success"):
            logger.info(f"[RALPH] Location fill result: {parsed.get('reason')}")
            return True
        return False

    def _truncate_snapshot(self, snapshot: Any, max_chars: int = 40000) -> str:
        """Truncate snapshot to prevent context overflow.

        Strips console messages section which can be massive (100K+ chars of errors)
        and drowns out actual page content.

        Note: Increased from 15000 to 40000 to capture LinkedIn's Easy Apply button
        which appears around position 30000 in the accessibility tree.
        gpt-4o-mini has 128k context so this is safe.
        """
        text = str(snapshot) if not isinstance(snapshot, str) else snapshot

        # Strip console messages section - it's noise that prevents seeing actual page
        if "### New console messages" in text:
            # Find where console messages end (next ### section or end)
            console_start = text.find("### New console messages")
            # Look for the next section header after console messages
            next_section = text.find("###", console_start + 10)
            if next_section > console_start:
                # Keep everything before console messages + everything after
                text = text[:console_start] + text[next_section:]
            else:
                # No next section, just remove console messages to end
                text = text[:console_start]

        # MODAL/DIALOG FOCUS: Extract ONLY modal content if LinkedIn dialog present
        # LinkedIn Easy Apply uses: dialog "Job Title" ... Dialog content start/end.
        # We also support heuristics when those markers are missing.
        modal_content = None
        modal_match = re.search(
            r'(dialog\s+"[^"]+".*?Dialog content start\..*?Dialog content end\.)',
            text,
            re.DOTALL | re.IGNORECASE,
        )
        if modal_match:
            modal_content = modal_match.group(1)
        else:
            # Heuristic fallback: find a dialog line near Easy Apply or Apply to
            lines = text.splitlines()
            start_idx = None
            for i, line in enumerate(lines):
                lower = line.lower()
                if "dialog" in lower and any(
                    token in lower
                    for token in (
                        "apply to",
                        "easy apply",
                        "review your application",
                        "contact info",
                        "resume",
                    )
                ):
                    start_idx = i
                    break
            if start_idx is None:
                for i, line in enumerate(lines):
                    lower = line.lower()
                    if "dialog" in lower and "[active]" in lower:
                        start_idx = i
                        break
            if start_idx is not None:
                end_idx = None
                for j in range(start_idx + 1, min(len(lines), start_idx + 800)):
                    lower = lines[j].lower()
                    if "dialog content end." in lower:
                        end_idx = j + 1
                        break
                    if "dialog" in lower and j > start_idx + 5 and "[active]" in lower:
                        end_idx = j
                        break
                if end_idx is None:
                    end_idx = min(len(lines), start_idx + 800)
                modal_content = "\n".join(lines[start_idx:end_idx])

        if modal_content and len(modal_content) > 300:
            logger.info(
                f"[RALPH] Modal detected, focusing on {len(modal_content)} chars of modal content "
                f"(filtered {len(text) - len(modal_content)} chars of background)"
            )
            text = f"[MODAL ACTIVE - Only showing modal content, background elements filtered]\n\n{modal_content}"

        # Now truncate if still too long
        if len(text) > max_chars:
            half = max_chars // 2
            return text[:half] + "\n\n[...truncated...]\n\n" + text[-half:]
        return text
