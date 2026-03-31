"""
Browser Use agent wrapper for Margot.

Wraps the browser-use library's Agent with Margot's result contract,
failure taxonomy, and trace infrastructure.
"""

import logging
import re
import uuid
from typing import Any, Callable, Dict, List, Optional

from browser_use import Agent
from browser_use.agent.views import AgentHistoryList

from app.services.browser_control.failure_taxonomy import (
    FailureCode,
    FailureEnvelope,
    FailureOrigin,
    RetryClass,
    emit_failure_telemetry,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Failure classification
# ---------------------------------------------------------------------------

_CAPTCHA_PATTERNS = re.compile(
    r"captcha|recaptcha|bot.?detect|are.you.a.robot|verify.you.are.human",
    re.IGNORECASE,
)
_AUTH_PATTERNS = re.compile(
    r"login.required|sign.?in.required|auth.required|unauthorized|401\b|session.expired",
    re.IGNORECASE,
)
_PERMISSION_PATTERNS = re.compile(
    r"forbidden|403\b|permission.denied|access.denied",
    re.IGNORECASE,
)
_LOOP_PATTERNS = re.compile(
    r"timeout|max.?steps|stuck|infinite.?loop|not.?progressing|took.too.long",
    re.IGNORECASE,
)
_FORM_PATTERNS = re.compile(
    r"required.field|form.validation|invalid.input|please.fill|field.is.required",
    re.IGNORECASE,
)
_UI_PATTERNS = re.compile(
    r"element.not.found|selector|no.such.element|could.not.find|not.visible|not.clickable",
    re.IGNORECASE,
)


def classify_browser_use_failure(
    errors: List[Optional[str]],
    final_result: Optional[str] = None,
) -> FailureEnvelope:
    """Classify a Browser Use failure into a canonical FailureEnvelope.

    Matches conservatively: only classifies when patterns clearly apply.
    Unrecognized errors preserve the raw reason and get a retriable
    ``navigation_loop`` code as a safe operational bucket.
    """
    non_none_errors = [e for e in (errors or []) if e]
    combined = " ".join(non_none_errors)
    if final_result:
        combined = f"{combined} {final_result}"

    raw_reason = non_none_errors[0] if non_none_errors else "unknown browser_use failure"

    if _CAPTCHA_PATTERNS.search(combined):
        return FailureEnvelope(
            code=FailureCode.captcha_blocked,
            retriable=False,
            retry_class=RetryClass.no_retry,
            failure_origin=FailureOrigin.site_ui,
            message="Browser agent blocked by CAPTCHA or bot detection",
            checkpoint="",
            raw_reason=raw_reason,
        )

    if _AUTH_PATTERNS.search(combined):
        return FailureEnvelope(
            code=FailureCode.auth_required,
            retriable=False,
            retry_class=RetryClass.no_retry,
            failure_origin=FailureOrigin.site_ui,
            message="Authentication required — not logged in or session expired",
            checkpoint="",
            raw_reason=raw_reason,
        )

    if _PERMISSION_PATTERNS.search(combined):
        return FailureEnvelope(
            code=FailureCode.permission_blocked,
            retriable=False,
            retry_class=RetryClass.no_retry,
            failure_origin=FailureOrigin.site_ui,
            message="Access denied or forbidden by the target site",
            checkpoint="",
            raw_reason=raw_reason,
        )

    if _FORM_PATTERNS.search(combined):
        return FailureEnvelope(
            code=FailureCode.form_validation_blocked,
            retriable=True,
            retry_class=RetryClass.bounded_retry,
            failure_origin=FailureOrigin.site_ui,
            message="Form validation prevented submission",
            checkpoint="",
            raw_reason=raw_reason,
        )

    if _UI_PATTERNS.search(combined):
        return FailureEnvelope(
            code=FailureCode.ui_not_found,
            retriable=True,
            retry_class=RetryClass.bounded_retry,
            failure_origin=FailureOrigin.site_ui,
            message="Expected UI element not found on page",
            checkpoint="",
            raw_reason=raw_reason,
        )

    if _LOOP_PATTERNS.search(combined):
        return FailureEnvelope(
            code=FailureCode.navigation_loop,
            retriable=True,
            retry_class=RetryClass.bounded_retry,
            failure_origin=FailureOrigin.browser_tool,
            message="Browser agent timed out or hit step limit",
            checkpoint="",
            raw_reason=raw_reason,
        )

    # Unclassified — preserve raw reason, use retriable navigation_loop
    # as the least-wrong operational bucket.
    return FailureEnvelope(
        code=FailureCode.navigation_loop,
        retriable=True,
        retry_class=RetryClass.bounded_retry,
        failure_origin=FailureOrigin.browser_tool,
        message=f"Browser agent failed: {raw_reason[:200]}",
        checkpoint="",
        raw_reason=raw_reason,
    )


# ---------------------------------------------------------------------------
# Result mapping
# ---------------------------------------------------------------------------


def _map_history_to_result(history: AgentHistoryList) -> Dict[str, Any]:
    """Map AgentHistoryList into Margot's browser result envelope."""
    is_successful = history.is_successful()
    success = bool(is_successful) if is_successful is not None else False
    final = history.final_result()
    steps = history.number_of_steps()
    duration = history.total_duration_seconds()
    actions = history.action_names()
    errors = history.errors()

    result: Dict[str, Any] = {
        "success": success,
        "result": final or ("Browser task completed" if success else "Browser task failed"),
        "completed": 1 if success else 0,
        "total": 1,
        "details": actions,
    }

    if not success:
        non_none_errors = [e for e in errors if e]
        failure_reason = non_none_errors[-1] if non_none_errors else "Unknown failure"
        result["failure_reason"] = failure_reason

        envelope = classify_browser_use_failure(errors, final)
        result["failure_code"] = envelope.code.value
        result["failure"] = envelope.to_dict()

    return result


def _map_exception_to_result(exc: Exception) -> Dict[str, Any]:
    """Map an unhandled exception into Margot's browser result envelope."""
    reason = f"{type(exc).__name__}: {exc}"
    envelope = classify_browser_use_failure([reason])
    return {
        "success": False,
        "result": reason,
        "error": reason,
        "completed": 0,
        "total": 1,
        "details": [],
        "failure_reason": reason,
        "failure_code": envelope.code.value,
        "failure": envelope.to_dict(),
    }


# ---------------------------------------------------------------------------
# Agent wrapper
# ---------------------------------------------------------------------------


class BrowserUseAgent:
    """Thin wrapper over browser-use Agent with Margot integration.

    Handles:
    - LLM + browser construction from settings
    - Result mapping to Margot's envelope
    - Failure classification through existing taxonomy
    - Minimal trace emission when enabled
    """

    def __init__(
        self,
        max_steps: int = 75,
        extend_system_message: Optional[str] = None,
        on_step: Optional[Callable] = None,
    ):
        self.max_steps = max_steps
        self.extend_system_message = extend_system_message
        self.on_step = on_step

    async def run(
        self,
        task: str,
        context: Optional[Dict[str, Any]] = None,
        on_step: Optional[Callable] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Run a browser task and return Margot-format result dict."""
        from app.config import settings
        from app.services.browser.config import (
            build_browser,
            build_fallback_llm,
            build_primary_llm,
        )

        # Connection preflight for cdp_url strategy
        if settings.browser_use_connection_strategy == "cdp_url":
            from app.services.browser_control.connection import check_chrome_connection

            connection = await check_chrome_connection()
            if not connection:
                return {
                    "success": False,
                    "error": "Chrome not connected",
                    "message": "Please launch Chrome with: margot-chrome",
                    "completed": 0,
                    "total": 1,
                    "details": [],
                }

        # Build task description with user context
        full_task = task
        if context:
            context_parts = []
            if context.get("resume_path"):
                context_parts.append(f"Resume file: {context['resume_path']}")
            if context.get("user_name"):
                context_parts.append(f"User name: {context['user_name']}")
            if context.get("target_count") and context["target_count"] != 1:
                context_parts.append(f"Target count: {context['target_count']}")
            if context_parts:
                full_task = f"{task}\n\nContext:\n" + "\n".join(context_parts)

        # Generate run ID for logging
        run_id = str(uuid.uuid4())[:8]

        # Select and inject browser skills
        domain = _extract_domain_from_task(task)
        domain_url = f"https://{domain}" if domain else None
        try:
            partitioned = _select_browser_skills(task, domain_url)
            skill_content = _format_skill_injection(partitioned)
        except Exception as skill_exc:
            logger.warning(
                "[BROWSER_USE] Skill selection failed (run=%s): %s",
                run_id,
                skill_exc,
            )
            partitioned = None
            skill_content = None

        if partitioned and partitioned.inject:
            logger.info(
                "[BROWSER_USE] Skills injected (run=%s): %s",
                run_id,
                [(s.name, s.score) for s in partitioned.inject],
            )

        # Combine explicit override + auto-selected skill content
        msg_parts = [p for p in [self.extend_system_message, skill_content] if p]
        effective_message = "\n\n".join(msg_parts) if msg_parts else None

        # Build Browser Use objects
        try:
            llm = build_primary_llm(settings)
            fallback = build_fallback_llm(settings)
            browser = build_browser(settings)
        except Exception as exc:
            logger.error("[BROWSER_USE] Failed to build agent components: %s", exc)
            return {
                "success": False,
                "error": str(exc),
                "message": "Browser Use agent configuration error",
                "completed": 0,
                "total": 1,
                "details": [],
            }

        # Resolve vision setting
        vision_raw = settings.browser_use_use_vision
        if vision_raw == "true":
            use_vision: Any = True
        elif vision_raw == "false":
            use_vision = False
        else:
            use_vision = "auto"

        # Create and run Browser Use agent
        try:
            agent = Agent(
                task=full_task,
                llm=llm,
                fallback_llm=fallback,
                browser=browser,
                use_vision=use_vision,
                extend_system_message=effective_message,
            )

            logger.info(
                "[BROWSER_USE] Running task (run=%s, strategy=%s, model=%s, max_steps=%d)",
                run_id,
                settings.browser_use_connection_strategy,
                settings.browser_model,
                self.max_steps,
            )

            history = await agent.run(max_steps=self.max_steps)
            result = _map_history_to_result(history)

        except Exception as exc:
            logger.error("[BROWSER_USE] Agent run failed (run=%s): %s", run_id, exc)
            result = _map_exception_to_result(exc)
            history = None

        # Emit failure telemetry
        if not result.get("success") and "failure_code" in result:
            envelope = classify_browser_use_failure(
                [result.get("failure_reason", "")],
                result.get("result"),
            )
            domain = _extract_domain_from_task(task)
            emit_failure_telemetry(
                envelope, runtime="browser_use", domain=domain
            )

        # Minimal trace emission
        if settings.browser_trace_enabled:
            try:
                from app.services.browser_control.trace_collector import (
                    Lobster2TraceCollector,
                )

                collector = Lobster2TraceCollector(
                    run_id=run_id,
                    task_text=task,
                    runtime="browser_use",
                    artifacts_dir=settings.browser_trace_output_dir,
                )
                if not result.get("success") and result.get("failure"):
                    collector.set_failure(result["failure"])
                collector.write_trace()
            except Exception as trace_exc:
                logger.warning(
                    "[BROWSER_USE] Trace emission failed (run=%s): %s",
                    run_id,
                    trace_exc,
                )

        logger.info(
            "[BROWSER_USE] Task complete (run=%s): success=%s",
            run_id,
            result.get("success"),
        )
        return result


def _extract_domain_from_task(task: str) -> Optional[str]:
    """Best-effort domain extraction from task text for telemetry."""
    match = re.search(r"https?://([^\s/]+)", task or "")
    if match:
        return match.group(1)
    task_lower = (task or "").lower()
    if "linkedin" in task_lower:
        return "linkedin.com"
    if "upwork" in task_lower:
        return "upwork.com"
    return None


# ---------------------------------------------------------------------------
# Skill selection + injection
# ---------------------------------------------------------------------------


def _select_browser_skills(task: str, url: Optional[str] = None):
    """Select browser-relevant skills for a task using partitioned selection."""
    from app.services.skills.types import AgentType
    from app.services.skills_selector import execute_partitioned_selection

    return execute_partitioned_selection(
        task=task,
        url=url,
        agent_type=AgentType.BROWSER,
        runtime="browser_use",
        runtime_variant="browser_use_agent",
    )


def _format_browser_metadata(browser: Dict[str, Any]) -> Optional[str]:
    """Format minimal browser metadata hints from skill frontmatter."""
    parts = []

    if browser.get("success_markers"):
        markers = ", ".join(f'"{m}"' for m in browser["success_markers"])
        parts.append(f"Success markers: {markers}")

    if browser.get("failure_markers"):
        markers = ", ".join(f'"{m}"' for m in browser["failure_markers"])
        parts.append(f"Failure markers: {markers}")

    if browser.get("guardrails"):
        rails = "; ".join(browser["guardrails"])
        parts.append(f"Guardrails: {rails}")

    if not parts:
        return None

    return "BROWSER HINTS:\n" + "\n".join(parts)


def _format_skill_injection(partitioned) -> Optional[str]:
    """Format inject-tier skills into a text block for extend_system_message."""
    if not partitioned.inject:
        return None

    from app.services.skills_manager import get_skills_manager

    skills_manager = get_skills_manager()
    blocks = []

    for skill in partitioned.inject:
        lines = [f"--- SKILL: {skill.name} ---"]
        if skill.description:
            lines.append(skill.description)
        lines.append("")
        lines.append(skill.content)

        # Append minimal browser metadata if available
        metadata = skills_manager.skills.get(skill.name)
        if metadata and metadata.browser:
            hints = _format_browser_metadata(metadata.browser)
            if hints:
                lines.append("")
                lines.append(hints)

        blocks.append("\n".join(lines))

    return "\n\n".join(blocks)
