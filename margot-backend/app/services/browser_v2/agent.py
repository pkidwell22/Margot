"""
Browser Agent v2 orchestrator.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Optional, Callable
from urllib.parse import urlparse

from app.services.browser_control.connection import check_chrome_connection
from app.services.browser_v2.planner.service import BrowserPlanner, PlannerConfig
from app.services.browser_v2.executor.loop import BrowserExecutor, ExecutorConfig, PolicyContext
from app.services.browser_v2.tools.adapter import BrowserToolAdapter
from app.services.browser_v2.skills.loader import BrowserSkillLoader
from app.services.browser_v2.models.router import ModelRouter, DEFAULT_ROUTING_CONFIG
from app.services.browser_v2.telemetry.tracer import BrowserTraceLogger, default_trace_config
from app.services.browser_v2.verifier.engine import BrowserVerifier
from app.services.browser_v2.core.failures import FailureReason
from app.services.browser_control.failure_taxonomy import classify_v2_failure, emit_failure_telemetry
from app.config import settings

logger = logging.getLogger(__name__)


class BrowserAgentV2:
    """Planner + Executor orchestration for browser tasks."""

    def __init__(
        self,
        max_steps: int = 75,
        model_router: Optional[ModelRouter] = None,
    ) -> None:
        self.max_steps = max_steps
        self.model_router = model_router or ModelRouter(DEFAULT_ROUTING_CONFIG)
        self.adapter = BrowserToolAdapter()
        self.skill_loader = BrowserSkillLoader()

    async def run(
        self,
        task: str,
        context: Optional[dict] = None,
        on_step: Optional[Callable] = None,
    ) -> dict:
        connection = await check_chrome_connection()
        if not connection:
            return {
                "success": False,
                "error": "Chrome not connected",
                "message": "Please launch Chrome with: margot-chrome",
            }

        domain = self._extract_domain(task)
        skill_match = self.skill_loader.best_match(task, domain)
        skill_content = skill_match.content if skill_match else None

        if context:
            context_block = json.dumps(context, indent=2)
            if skill_content:
                skill_content = f"{skill_content}\n\nUSER_CONTEXT:\n{context_block}"
            else:
                skill_content = f"USER_CONTEXT:\n{context_block}"
        context_keys = list(context.keys()) if context else None

        tracer = BrowserTraceLogger(default_trace_config())

        planner = BrowserPlanner(
            config=PlannerConfig(max_steps=10),
            model_router=self.model_router,
            domain=domain,
            tracer=tracer,
        )
        try:
            plan = await planner.create_plan(
                task,
                skill_context=skill_content,
                context_keys=context_keys,
            )
        except Exception as exc:
            trace_summary = tracer.finalize(0, ["planner_failed"])
            envelope = classify_v2_failure(
                failure_reason_value=FailureReason.UNKNOWN.value,
                details=[],
                message=str(exc),
            )
            emit_failure_telemetry(envelope, runtime="browser_v2", domain=domain)
            return {
                "success": False,
                "error": f"Planner failed: {exc}",
                "result": f"Trace: {trace_summary.trace_path}",
                "completed": 0,
                "total": 0,
                "details": [],
                "failure_reason": FailureReason.UNKNOWN.value,
                "failure_code": envelope.code.value,
                "failure": envelope.to_dict(),
                "pending_confirmation": None,
            }

        resolution_error = self._resolve_plan_params(plan, context or {})
        if resolution_error:
            trace_summary = tracer.finalize(0, ["missing_context"])
            envelope = classify_v2_failure(
                failure_reason_value=FailureReason.UNKNOWN.value,
                details=[],
                message=resolution_error,
            )
            emit_failure_telemetry(envelope, runtime="browser_v2", domain=domain)
            return {
                "success": False,
                "error": resolution_error,
                "result": f"{resolution_error} Trace: {trace_summary.trace_path}",
                "completed": 0,
                "total": 0,
                "details": [],
                "failure_reason": FailureReason.UNKNOWN.value,
                "failure_code": envelope.code.value,
                "failure": envelope.to_dict(),
                "pending_confirmation": None,
            }

        # LOBSTER2-003: Build policy context from selected skill metadata
        # BrowserSkillMatch stores allowed_tools inside .metadata dict, not as
        # a top-level attribute.
        policy_ctx = None
        if skill_match:
            skill_allowed = (
                skill_match.metadata.get("allowed_tools")
                if skill_match.metadata
                else None
            )
            if skill_allowed:
                policy_ctx = PolicyContext(
                    allowed_tools=sorted(skill_allowed),
                    skill_names=[skill_match.name],
                    mode=settings.skills_policy_mode,
                )

        executor = BrowserExecutor(
            adapter=self.adapter,
            tracer=tracer,
            config=ExecutorConfig(
                max_steps=self.max_steps,
                policy_context=policy_ctx,
            ),
        )

        result = await executor.execute_plan(plan, on_step=on_step)

        verification = await self._final_verify(
            skill_match=skill_match,
            prior_success=result.success,
        )

        success = result.success
        failure_reason = result.failure_reason
        message = result.message

        if verification["verified"] is False:
            success = False
            failure_reason = FailureReason.VERIFICATION_FAILED
            trace_note = f" {result.message}" if result.message else ""
            message = f"Steps completed but success criteria not found.{trace_note}"

        detail_dicts = [
            {
                "step_id": outcome.step_id,
                "success": outcome.success,
                "attempts": outcome.attempts,
                "failure_reason": outcome.failure_reason.value if outcome.failure_reason else None,
            }
            for outcome in result.outcomes
        ]
        failure_reason_value = failure_reason.value if failure_reason else None

        response = {
            "success": success,
            "result": message,
            "completed": result.completed_steps,
            "total": result.total_steps,
            "details": detail_dicts,
            "failure_reason": failure_reason_value,
            "pending_confirmation": {
                "step": result.pending_confirmation.step.step_id,
                "reason": result.pending_confirmation.reason,
                "timeout_seconds": result.pending_confirmation.timeout_seconds,
            }
            if result.pending_confirmation
            else None,
            "verification": verification,
        }

        # LOBSTER2-004: Classify every failed run into canonical envelope
        if not success:
            envelope = classify_v2_failure(
                failure_reason_value=failure_reason_value,
                details=detail_dicts,
                message=message,
            )
            response["failure_code"] = envelope.code.value
            response["failure"] = envelope.to_dict()
            emit_failure_telemetry(
                envelope, runtime="browser_v2", domain=domain,
            )

        return response

    @staticmethod
    def _extract_domain(task: str) -> Optional[str]:
        match = re.search(r"https?://[^\s]+", task)
        if not match:
            task_lower = task.lower()
            if "linkedin" in task_lower:
                return "linkedin.com"
            if "drive" in task_lower:
                return "drive.google.com"
            if "sheets" in task_lower:
                return "docs.google.com"
            if "pagespeed" in task_lower:
                return "pagespeed.web.dev"
            return None
        try:
            return urlparse(match.group(0)).netloc
        except Exception:
            return None

    async def _final_verify(self, skill_match, prior_success: bool) -> dict:
        if not prior_success:
            return {"verified": None, "reason": "prior_failure"}

        success_markers = []
        success_criteria = None
        if skill_match:
            browser_meta = skill_match.browser or {}
            success_markers = browser_meta.get("success_markers") or []
            success_criteria = skill_match.metadata.get("success_criteria") if skill_match.metadata else None

        verifier = BrowserVerifier(self.adapter)
        _, snapshot_text = await verifier.capture_state()
        return self._evaluate_success(snapshot_text, success_markers, success_criteria)

    @staticmethod
    def _evaluate_success(
        snapshot_text: str,
        success_markers: list,
        success_criteria: Optional[str],
    ) -> dict:
        if not success_markers and not success_criteria:
            return {"verified": None, "reason": "no_success_criteria"}

        content = (snapshot_text or "").lower()

        if success_markers:
            for marker in success_markers:
                if marker and marker.lower() in content:
                    return {"verified": True, "reason": "success_markers", "matched": marker}
            return {"verified": False, "reason": "success_markers"}

        if success_criteria:
            if success_criteria.lower() in content:
                return {"verified": True, "reason": "success_criteria", "matched": success_criteria}
            return {"verified": False, "reason": "success_criteria"}

        return {"verified": None, "reason": "no_success_criteria"}

    @staticmethod
    def _resolve_plan_params(plan, context: dict) -> Optional[str]:
        missing = set()
        long_params = set()
        placeholder_pattern = re.compile(r"{{\s*([a-zA-Z0-9_]+)\s*}}")

        for step in plan.steps:
            if not step.params:
                continue
            params = dict(step.params)

            if "context_key" in params:
                key = params.get("context_key")
                if not key or key not in context:
                    missing.add(key)
                else:
                    params["text"] = str(context[key])
                params.pop("context_key", None)

            for param_key, value in list(params.items()):
                if isinstance(value, str):
                    def replace(match):
                        key = match.group(1)
                        if key not in context:
                            missing.add(key)
                            return match.group(0)
                        return str(context[key])

                    resolved = placeholder_pattern.sub(replace, value)
                    params[param_key] = resolved
                    if len(resolved) > 120:
                        long_params.add(param_key)

            step.params = params

        if missing:
            missing_list = ", ".join(sorted((str(item) for item in missing)))
            return f"Missing required context keys: {missing_list}"
        if long_params:
            return (
                "Planner produced long param(s): "
                f"{', '.join(sorted(long_params))}. Use context placeholders."
            )
        return None
