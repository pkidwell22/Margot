"""
Executor loop for Browser Agent v2.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import logging

from app.services.browser_v2.core.plan import TaskPlan, PlanStep
from app.services.browser_v2.core.state import BrowserState
from app.services.browser_v2.core.types import ActionResult
from app.services.browser_v2.core.failures import FailureReason
from app.services.browser_v2.tools.adapter import BrowserToolAdapter, ToolResult, ToolErrorType
from app.services.browser_v2.verifier.engine import BrowserVerifier
from app.services.browser_v2.telemetry.tracer import BrowserTraceLogger, TraceEntry, default_trace_config
from app.services.skills.policy import (
    ActiveCapabilities,
    build_active_skill_capabilities,
    evaluate_tool_policy,
    log_policy_violation,
)

logger = logging.getLogger(__name__)


@dataclass
class PolicyContext:
    """Lightweight policy context for executor-level enforcement."""
    allowed_tools: List[str] = field(default_factory=list)
    skill_names: List[str] = field(default_factory=list)
    mode: str = "monitor"


@dataclass
class ExecutorConfig:
    max_steps: int = 50
    max_retries_per_step: int = 2
    loop_history: int = 8
    policy_context: Optional[PolicyContext] = None


@dataclass
class StepOutcome:
    step_id: str
    success: bool
    action_result: ActionResult
    failure_reason: Optional[FailureReason] = None
    attempts: int = 0


@dataclass
class ExecutorResult:
    success: bool
    completed_steps: int
    total_steps: int
    outcomes: List[StepOutcome] = field(default_factory=list)
    failure_reason: Optional[FailureReason] = None
    message: Optional[str] = None
    pending_confirmation: Optional["PendingConfirmation"] = None


@dataclass
class PendingConfirmation:
    step: PlanStep
    reason: str
    timeout_seconds: int = 300


class LoopDetector:
    """Detect repeated actions with no progress."""

    def __init__(self, max_history: int = 8):
        self.max_history = max_history
        self.actions: List[str] = []
        self.urls: List[str] = []
        self.snapshot_hashes: List[str] = []
        self.modal_flags: List[bool] = []

    def record(self, action_sig: str, state: BrowserState) -> None:
        self.actions.append(action_sig)
        self.urls.append(state.url)
        self.snapshot_hashes.append(state.snapshot_hash or "")
        self.modal_flags.append(bool(state.modal and state.modal.active))

        self.actions = self.actions[-self.max_history :]
        self.urls = self.urls[-self.max_history :]
        self.snapshot_hashes = self.snapshot_hashes[-self.max_history :]
        self.modal_flags = self.modal_flags[-self.max_history :]

    def is_stuck(self) -> bool:
        if len(self.actions) < 3:
            return False

        last_action = self.actions[-1]
        if self.actions.count(last_action) >= 3:
            return True

        if len(set(self.urls)) == 1 and len(self.urls) >= self.max_history:
            return True

        if len(set(self.snapshot_hashes)) == 1 and len(self.snapshot_hashes) >= self.max_history:
            return True

        if len(set(self.modal_flags)) == 1 and len(self.modal_flags) >= self.max_history:
            return True

        return False


class BrowserExecutor:
    """Execute a TaskPlan with retries, budgets, and loop detection."""

    def __init__(
        self,
        adapter: BrowserToolAdapter,
        verifier: Optional[BrowserVerifier] = None,
        tracer: Optional[BrowserTraceLogger] = None,
        config: Optional[ExecutorConfig] = None,
    ) -> None:
        self.adapter = adapter
        self.config = config or ExecutorConfig()
        self.loop_detector = LoopDetector(max_history=self.config.loop_history)
        self.verifier = verifier or BrowserVerifier(adapter)
        self.tracer = tracer or BrowserTraceLogger(default_trace_config())

    async def execute_plan(self, plan: TaskPlan, on_step=None) -> ExecutorResult:
        outcomes: List[StepOutcome] = []
        completed_steps = 0
        total_steps = len(plan.steps)
        steps_executed = 0
        failures: List[str] = []
        trace_summary = None

        for step in plan.steps:
            if on_step:
                await self._emit_step(
                    on_step,
                    {
                        "stage": "start",
                        "step_id": step.step_id,
                        "action": step.action,
                        "description": step.description or step.action,
                    },
                )
            if steps_executed >= self.config.max_steps:
                trace_summary = self.tracer.finalize(completed_steps, failures)
                return ExecutorResult(
                    success=False,
                    completed_steps=completed_steps,
                    total_steps=total_steps,
                    outcomes=outcomes,
                    failure_reason=FailureReason.NO_STATE_CHANGE,
                    message=f"Global step budget exceeded. Trace: {trace_summary.trace_path}",
                )

            if step.gated:
                trace_summary = self.tracer.finalize(completed_steps, failures)
                return ExecutorResult(
                    success=False,
                    completed_steps=completed_steps,
                    total_steps=total_steps,
                    outcomes=outcomes,
                    failure_reason=None,
                    message=f"Step requires confirmation. Trace: {trace_summary.trace_path}",
                    pending_confirmation=PendingConfirmation(
                        step=step,
                        reason="gated_action",
                        timeout_seconds=300,
                    ),
                )

            outcome = await self._execute_step(step)
            outcomes.append(outcome)
            steps_executed += 1
            if on_step:
                await self._emit_step(
                    on_step,
                    {
                        "stage": "complete",
                        "step_id": outcome.step_id,
                        "success": outcome.success,
                        "attempts": outcome.attempts,
                    },
                )

            if outcome.success:
                completed_steps += 1
                continue

            if step.required:
                failures.append(step.step_id)
                trace_summary = self.tracer.finalize(completed_steps, failures)
                return ExecutorResult(
                    success=False,
                    completed_steps=completed_steps,
                    total_steps=total_steps,
                    outcomes=outcomes,
                    failure_reason=outcome.failure_reason,
                    message=f"Required step failed. Trace: {trace_summary.trace_path}",
                )

        trace_summary = self.tracer.finalize(completed_steps, failures)
        return ExecutorResult(
            success=True,
            completed_steps=completed_steps,
            total_steps=total_steps,
            outcomes=outcomes,
            message=f"Trace: {trace_summary.trace_path}",
        )

    async def _emit_step(self, callback, payload: dict) -> None:
        try:
            result = callback(payload)
            if hasattr(result, "__await__"):
                await result
        except Exception:
            return

    async def _execute_step(self, step: PlanStep) -> StepOutcome:
        attempts = 0
        failure_reason = None
        last_result: Optional[ActionResult] = None

        while attempts <= max(self.config.max_retries_per_step, step.retries):
            attempts += 1
            state_before, _ = await self.verifier.capture_state()
            result, snapshot_text = await self._perform_action(step)
            state_after, post_snapshot = await self.verifier.capture_state()

            verification = self.verifier.verify_action(
                step.action,
                state_before,
                state_after,
            )
            if not verification.verified:
                if verification.failure_reason:
                    failure_reason = verification.failure_reason
            if step.success_criteria:
                step_verification = self.verifier.verify_step_success(
                    post_snapshot or snapshot_text,
                    step.success_criteria,
                )
                if step_verification.verified:
                    verification = step_verification
            last_result = result

            action_sig = f"{step.action}:{step.selector.to_dict() if step.selector else ''}:{step.params}"
            self.loop_detector.record(action_sig, state_after)

            timestamp_ms = int(time.time() * 1000)
            self.tracer.add_entry(
                TraceEntry(
                    step_id=step.step_id,
                    action=step.action,
                    params=step.params,
                    before_state=state_before.to_dict(),
                    after_state=state_after.to_dict(),
                    verification={
                        "verified": verification.verified,
                        "assumed": verification.assumed,
                        "changed": verification.changed,
                        "details": verification.details,
                    },
                    duration_ms=result.telemetry.get("duration_ms", 0),
                    timestamp_ms=timestamp_ms,
                )
            )

            if result.success and verification.verified:
                return StepOutcome(
                    step_id=step.step_id,
                    success=True,
                    action_result=result,
                    attempts=attempts,
                )

            if self.loop_detector.is_stuck():
                failure_reason = FailureReason.NO_STATE_CHANGE
                break

            failure_reason = FailureReason.UNKNOWN

        return StepOutcome(
            step_id=step.step_id,
            success=False,
            action_result=last_result or ActionResult(success=False, changed=False),
            failure_reason=failure_reason,
            attempts=attempts,
        )

    # LOBSTER2-003: Map plan actions to concrete browser tool names
    ACTION_TO_TOOL = {
        "navigate": "browser_navigate",
        "click": "browser_click",
        "type": "browser_type",
        "press_key": "browser_press_key",
        "select_option": "browser_select_option",
        "wait": "browser_snapshot",
        "verify": "browser_snapshot",
        "snapshot": "browser_snapshot",
    }

    async def _perform_action(self, step: PlanStep) -> Tuple[ActionResult, str]:
        """Execute a single action and return ActionResult and new BrowserState.

        Note: verification is handled in BROWSER-005.
        """
        # LOBSTER2-003: Policy enforcement before adapter call
        _monitor_violation = None  # Stash for monitor-mode annotation
        policy_ctx = self.config.policy_context
        if policy_ctx and policy_ctx.allowed_tools:
            concrete_tool = self.ACTION_TO_TOOL.get(step.action, step.action)
            caps = build_active_skill_capabilities(
                inject_skills=[
                    {"name": n, "allowed_tools": policy_ctx.allowed_tools}
                    for n in (policy_ctx.skill_names or ["unknown"])
                ],
            )
            policy_result = evaluate_tool_policy(concrete_tool, policy_ctx.mode, caps)
            if policy_result.get("reason") == "tool_not_allowed":
                log_policy_violation(policy_result, runtime="browser_v2")
                if policy_result["blocked"]:
                    return (
                        ActionResult(
                            success=False,
                            changed=False,
                            error="tool_not_allowed",
                            failure_reason=None,
                            telemetry={
                                "policy_violation": policy_result,
                                "risk_governor": {
                                    "risk_class": policy_result["risk_class"],
                                    "policy_mode": policy_result["policy_mode"],
                                    "blocked": True,
                                    "reason": policy_result["reason"],
                                },
                            },
                        ),
                        "",
                    )
                # Monitor mode: stash violation for annotation after execution
                _monitor_violation = policy_result

        start = time.time()
        tool_result: Optional[ToolResult] = None

        if step.action == "navigate":
            tool_result = await self.adapter.navigate(step.params.get("url"))
        elif step.action == "click":
            if not step.selector:
                tool_result = ToolResult(
                    success=False,
                    error="click requires selector",
                    error_type=ToolErrorType.INVALID_INPUT,
                )
            else:
                tool_result = await self.adapter.click(step.selector, element=step.params.get("element"))
        elif step.action == "type":
            if not step.selector:
                tool_result = ToolResult(
                    success=False,
                    error="type requires selector",
                    error_type=ToolErrorType.INVALID_INPUT,
                )
            else:
                tool_result = await self.adapter.type(step.selector, text=step.params.get("text"), element=step.params.get("element"))
        elif step.action == "press_key":
            tool_result = await self.adapter.press_key(step.params.get("key"))
        elif step.action == "select_option":
            if not step.selector:
                tool_result = ToolResult(
                    success=False,
                    error="select_option requires selector",
                    error_type=ToolErrorType.INVALID_INPUT,
                )
            else:
                tool_result = await self.adapter.select_option(
                    step.selector,
                    values=step.params.get("values") or [],
                    element=step.params.get("element"),
                )
        elif step.action in ("wait", "verify"):
            tool_result = await self.adapter.snapshot()
        elif step.action == "snapshot":
            tool_result = await self.adapter.snapshot()
        else:
            tool_result = ToolResult(
                success=False,
                error=f"Unsupported action: {step.action}",
                error_type=ToolErrorType.INVALID_INPUT,
            )

        duration_ms = int((time.time() - start) * 1000)

        telemetry_data = {
            "duration_ms": duration_ms,
            "tool_error_type": tool_result.error_type.value if tool_result.error_type else None,
        }
        # LOBSTER2-003: Annotate telemetry with monitor-mode violation
        if _monitor_violation:
            telemetry_data["policy_violation"] = _monitor_violation

        action_result = ActionResult(
            success=tool_result.success,
            changed=tool_result.success,
            error=tool_result.error,
            failure_reason=None,
            telemetry=telemetry_data,
        )

        snapshot_text = ""
        if step.action in ("wait", "verify", "snapshot") and tool_result:
            snapshot_text = tool_result.content or ""

        return action_result, str(snapshot_text)
