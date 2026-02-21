"""
Browser Agent - Agentic browser control with agent-driven skill discovery.

BROWSER-004: Task Decomposition & Completion Tracking
BROWSER-006: Agent-Driven Skill Discovery
BROWSER-007: Reliability & State Verification
BROWSER-008: Reliability Layer Fixes (loop detection, input element handling, tabs)
BROWSER-009: Latency Optimization (removed fixed sleeps, parallel state capture)
BROWSER-010: Memory Architecture - Learn from successful/failed workflows
BROWSER-015: Ralph Wiggum Loop Pattern (NEW)
SKILLS-V2: Unified Skills Framework with intelligent skill selection
"""

import asyncio
import json
import logging
import os
import re
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Callable, Optional, List, Dict, Any, Set
from urllib.parse import urlparse
from urllib.parse import quote
from urllib.parse import parse_qsl
from urllib.parse import unquote_plus
from urllib.parse import urlencode
from urllib.parse import urlunparse

from dotenv import load_dotenv
from openai import AsyncOpenAI

from app.mcp.playwright_client import (
    get_playwright_client,
    close_playwright_client,
    PlaywrightMCPClient,
)
from app.config import settings
from .prompts import get_task_decomposition_prompt, get_step_execution_prompt
from .connection import check_chrome_connection
from .skills.registry import get_skill_registry, SkillRegistry
from .skills.recorded_flows import (
    load_recorded_flow_from_text,
    load_recorded_flow_from_file,
    parse_recorded_flows_from_text,
    load_flows_with_precedence,
)
from .tools import get_internal_tool_names, execute_internal_tool
from .file_handler import get_file_handler, BrowserFileHandler

# BROWSER-007: Reliability layers
from .verification import ActionVerifier
from .loop_detector import LoopDetector, StepCompletionTracker
from .fallbacks import FallbackStrategy, get_fallback_for_verification_failure
from .failure_taxonomy import (
    classify_ralph_failure,
    emit_failure_telemetry,
    emit_failure_telemetry_from_dict,
)
from .upwork_adapter import run_upwork_adapter
from .trace_collector import (
    Lobster2TraceCollector,
    derive_resume_checkpoint,
    emit_trace_telemetry,
)

# BROWSER-010: Memory system integration
from app.services.memory.procedural import ProceduralMemory
from app.database import get_db_session

# BROWSER-015: Ralph Loop & Orchestrator
from .ralph_loop import RalphLoop, LoopConfig
from .orchestrator import (
    BrowserOrchestrator,
    linkedin_apply_plan,
    pagespeed_audit_plan,
    FailureMode,
    OrchestrationPlan,
    LoopTask,
)

# SKILLS-V2: Unified skill selection
from app.services.skills import (
    AgentType,
    PartitionedSkills,
    SkillReevalPolicy,
    DEFAULT_SKILL_TOKEN_BUDGET,
)
from app.services.skills.policy import (
    build_active_skill_capabilities,
    evaluate_tool_policy,
    log_policy_violation,
)
from app.services.skills_selector import (
    execute_partitioned_selection,
    extract_domain,
    log_skill_reeval,
)
from app.services.recovery_orchestrator import RecoveryOrchestrator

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
        user_id: Optional[str] = None,
        skill_reeval_policy: Optional[SkillReevalPolicy] = None,
        skill_budget_tokens: int = DEFAULT_SKILL_TOKEN_BUDGET,
    ):
        self.max_steps = max_steps
        self.max_retries_per_step = max_retries_per_step
        self.model = model
        self.user_id = user_id
        self.playwright: Optional[PlaywrightMCPClient] = None
        self.use_cdp: bool = True

        # Skill system (BROWSER-006)
        self.skill_registry: SkillRegistry = get_skill_registry()

        # SKILLS-V2: Unified skill selection
        self.skill_reeval_policy = skill_reeval_policy or SkillReevalPolicy()
        self.skill_budget_tokens = skill_budget_tokens
        self._current_skill_selection: Optional[PartitionedSkills] = None
        self._consecutive_failures: int = 0
        self._last_domain: Optional[str] = None

        # File handler (lazy init)
        self.file_handler: Optional[BrowserFileHandler] = None
        self._active_context: Dict[str, Any] = {}

        # Internal tool names for routing
        self.internal_tool_names = get_internal_tool_names()

        # BROWSER-010: Memory system
        self.enable_memory = enable_memory
        self.procedural_memory_read = ProceduralMemory(user_id=user_id)

        api_key = os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY not set in environment")

        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1", api_key=api_key
        )

    async def _ensure_file_handler(self) -> BrowserFileHandler:
        """Get file handler, initializing if needed."""
        if not self.file_handler:
            self.file_handler = await get_file_handler()
        return self.file_handler

    async def _ensure_playwright(self) -> PlaywrightMCPClient:
        """Get Playwright client, initializing if needed."""
        if not self.playwright:
            self.playwright = await get_playwright_client(use_cdp=self.use_cdp)
        return self.playwright

    async def _is_playwright_responsive(self, timeout: float = 12.0) -> bool:
        """Quick health check for MCP responsiveness."""
        try:
            playwright = await self._ensure_playwright()
            # Avoid browser_tabs here because it can hang in some MCP/CDP states.
            # browser_wait_for returns promptly (often with an expected timeout error
            # payload) when the transport is healthy.
            result = await playwright.call_tool(
                "browser_wait_for",
                {"text": "__margot_health_check__", "timeout": 1000},
                timeout=timeout,
            )
            if not isinstance(result, dict):
                return False

            error_text = self._extract_playwright_error(result)
            if "No open pages available" in error_text:
                return False

            return True
        except Exception as exc:
            logger.warning("[BROWSER] Playwright health check failed: %s", exc)
            return False

    @staticmethod
    def _extract_playwright_error(result: Any) -> str:
        """Extract MCP error text embedded inside successful-looking payloads."""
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

    async def _ensure_open_browser_page(self, force_new: bool = False) -> bool:
        """Ensure CDP session has at least one page target via Chrome DevTools HTTP."""
        if not self.use_cdp:
            try:
                playwright = await self._ensure_playwright()
                nav_result = await playwright.call_tool(
                    "browser_navigate", {"url": "about:blank"}, timeout=20.0
                )
                nav_error = self._extract_playwright_error(nav_result)
                return not bool(nav_error)
            except Exception as exc:
                logger.warning(
                    "[BROWSER] Failed to ensure standalone page target: %s", exc
                )
                return False

        def _list_targets() -> List[Dict[str, Any]]:
            req = urllib.request.Request("http://localhost:9222/json/list")
            with urllib.request.urlopen(req, timeout=5) as response:
                payload = response.read().decode("utf-8")
            data = json.loads(payload) if payload else []
            if isinstance(data, list):
                return data
            return []

        def _create_target(url: str) -> bool:
            encoded = quote(url, safe=":/?=&%")
            req = urllib.request.Request(
                f"http://localhost:9222/json/new?{encoded}", method="PUT"
            )
            with urllib.request.urlopen(req, timeout=8) as response:
                response.read()
            return True

        try:
            targets = await asyncio.to_thread(_list_targets)
        except Exception as exc:
            logger.warning("[BROWSER] Failed to list CDP targets: %s", exc)
            targets = []

        has_page_target = any(t.get("type") == "page" for t in targets)
        needs_new_page = force_new or not has_page_target

        if not needs_new_page:
            return True

        logger.warning("[BROWSER] Creating fresh CDP page target")
        try:
            await asyncio.to_thread(_create_target, "about:blank")
            return True
        except Exception as exc:
            logger.warning("[BROWSER] Failed to create CDP page target: %s", exc)
            return False

    async def _reconnect_playwright(
        self, reason: str, allow_mode_fallback: bool = True
    ) -> bool:
        """Reconnect Playwright MCP client and verify responsiveness."""
        logger.warning(
            "[BROWSER] Reconnecting Playwright MCP: %s (mode=%s)",
            reason,
            "cdp" if self.use_cdp else "standalone",
        )
        try:
            await close_playwright_client()
        except Exception as exc:
            logger.warning(
                "[BROWSER] Failed to close Playwright client cleanly: %s", exc
            )

        self.playwright = None

        try:
            self.playwright = await self._ensure_playwright()
        except Exception as exc:
            logger.error("[BROWSER] Failed to reinitialize Playwright MCP: %s", exc)
            if self.use_cdp and allow_mode_fallback:
                logger.warning("[BROWSER] Falling back from CDP to standalone MCP mode")
                self.use_cdp = False
                self.playwright = None
                return await self._reconnect_playwright(
                    "fallback-standalone", allow_mode_fallback=False
                )
            return False

        healthy = await self._is_playwright_responsive(timeout=15.0)
        if not healthy:
            if not self.use_cdp:
                opened = await self._ensure_open_browser_page(force_new=True)
                if opened:
                    healthy = await self._is_playwright_responsive(timeout=15.0)

        if not healthy:
            logger.error(
                "[BROWSER] Playwright MCP remained unresponsive after reconnect"
            )
            if self.use_cdp and allow_mode_fallback:
                logger.warning("[BROWSER] Falling back from CDP to standalone MCP mode")
                self.use_cdp = False
                self.playwright = None
                return await self._reconnect_playwright(
                    "fallback-standalone", allow_mode_fallback=False
                )

        if healthy:
            await self._ensure_open_browser_page()

        return healthy

    async def run(
        self,
        task: str,
        on_step: Optional[Callable] = None,
        context: Optional[dict] = None,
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
                "message": "Please launch Chrome with: margot-chrome",
            }

        try:
            self.playwright = await self._ensure_playwright()
        except Exception as e:
            logger.error(f"Failed to initialize Playwright: {e}")
            return {
                "success": False,
                "error": f"Failed to initialize browser control: {e}",
            }

        # LOBSTER2-005: Create trace collector when enabled
        run_id = uuid.uuid4().hex[:12]
        trace_collector = None
        if settings.browser_trace_enabled:
            trace_collector = Lobster2TraceCollector(
                run_id=run_id,
                task_text=task,
                runtime="ralph",
            )

        is_upwork_task = self._is_upwork_task(task, context)

        # LOBSTER2-008: Upwork adapter (deterministic state machine)
        if settings.enable_upwork_adapter and is_upwork_task:
            logger.info("[BROWSER] Routing to Upwork adapter v1")
            adapter_result = await run_upwork_adapter(
                playwright=self.playwright,
                task=task,
                trace_collector=trace_collector,
                context=context,
            )
            # Assemble response — omit absent optional keys
            response = {
                "success": adapter_result.success,
                "result": adapter_result.summary,
                "completed": len(adapter_result.completed_checkpoints),
                "total": adapter_result.total_checkpoints,
                "details": adapter_result.details,
            }
            if adapter_result.failure_reason:
                response["failure_reason"] = adapter_result.failure_reason
            if not adapter_result.success and adapter_result.failure_envelope:
                response["failure_code"] = adapter_result.failure_envelope.get("code")
                response["failure"] = adapter_result.failure_envelope
                emit_failure_telemetry_from_dict(
                    adapter_result.failure_envelope,
                    runtime="upwork_v1",
                    domain="upwork.com",
                    elapsed_seconds=adapter_result.elapsed_seconds,
                )
                # Trace persistence (same pattern as lines 499-534)
                if trace_collector is not None:
                    trace_collector.set_failure(adapter_result.failure_envelope)
                    last_cp = (
                        adapter_result.completed_checkpoints[-1]
                        if adapter_result.completed_checkpoints
                        else "init"
                    )
                    trace_collector.set_checkpoint(
                        checkpoint_id=f"upwork:{last_cp}",
                        last_verified_state={
                            "completed_checkpoints": adapter_result.completed_checkpoints,
                        },
                        next_action_hint="Resume from last passed Upwork checkpoint",
                    )
                    trace_path = trace_collector.write_trace()
                    if trace_path is not None:
                        response["trace_id"] = run_id
                        response["trace_path"] = str(trace_path)
                        emit_trace_telemetry(
                            run_id=run_id,
                            runtime="upwork_v1",
                            failure_code=adapter_result.failure_envelope.get(
                                "code", "unknown"
                            ),
                            trace_path=str(trace_path),
                            step_count=len(trace_collector.steps),
                            domain="upwork.com",
                        )
                await self._maybe_run_recovery(
                    task=task,
                    response=response,
                    runtime="upwork_v1",
                )
            return response

        task_lower = (task or "").lower()
        is_google_drive_sheets_task = self._is_google_drive_sheets_task(task_lower)

        if context is None:
            context = {}

        if "resume_path" not in context:
            inferred_resume_path = self._extract_resume_path_from_task(task)
            if inferred_resume_path:
                context["resume_path"] = inferred_resume_path
                logger.info(
                    "[BROWSER] Inferred resume_path from task: %s",
                    inferred_resume_path,
                )
        self._active_context = context

        if is_upwork_task and not settings.enable_upwork_adapter:
            try:
                await self._prime_upwork_job_context(task, context)
            except Exception as exc:
                logger.warning("[BROWSER] Upwork preflight failed: %s", exc)

        if is_google_drive_sheets_task:
            self._apply_google_defaults(context)
            self._overlay_google_targets_from_task(task, context)
            await self._ensure_open_browser_page()

            if not await self._is_playwright_responsive(timeout=12.0):
                await self._reconnect_playwright("unresponsive before Google preflight")

            prime_ok = await self._prime_google_account_context(context)
            bootstrap_ok = await self._bootstrap_google_spreadsheet_context(context)

            if not (prime_ok and bootstrap_ok):
                recovered = await self._reconnect_playwright(
                    "google preflight action timeout"
                )
                if recovered:
                    prime_ok = await self._prime_google_account_context(context)
                    bootstrap_ok = await self._bootstrap_google_spreadsheet_context(
                        context
                    )

            if not (prime_ok and bootstrap_ok) and self.use_cdp:
                logger.warning(
                    "[BROWSER] Google preflight still failing in CDP mode; trying standalone fallback"
                )
                self.use_cdp = False
                self.playwright = None
                recovered = await self._reconnect_playwright(
                    "google preflight cdp fallback",
                    allow_mode_fallback=False,
                )
                if recovered:
                    prime_ok = await self._prime_google_account_context(context)
                    bootstrap_ok = await self._bootstrap_google_spreadsheet_context(
                        context
                    )

            # If preflight timed out and MCP is wedged, reconnect once and retry.
            if not await self._is_playwright_responsive(timeout=12.0):
                recovered = await self._reconnect_playwright(
                    "unresponsive after Google preflight"
                )
                if recovered:
                    await self._prime_google_account_context(context)
                    await self._bootstrap_google_spreadsheet_context(context)

        # Load skill if needed (for site knowledge in decomposition)
        skill_content = self._load_skill_for_task(task)

        # TEACH-004: Load recorded flows with JSON-first precedence
        recorded_flows = None
        skill_path = self._resolve_skill_path(task)
        if skill_path:
            recorded_flows = load_flows_with_precedence(skill_path)
            if recorded_flows:
                logger.info(
                    f"[BROWSER] Loaded {len(recorded_flows)} recorded flow(s) "
                    f"from skill (JSON-first): {list(recorded_flows.keys())}"
                )

        # Markdown fallback from skill_content if no JSON flows found
        if not recorded_flows and skill_content:
            recorded_flows = parse_recorded_flows_from_text(skill_content)
            if recorded_flows:
                logger.info(
                    f"[BROWSER] Loaded {len(recorded_flows)} recorded flow(s) "
                    f"from skill markdown: {list(recorded_flows.keys())}"
                )

        # Legacy fallback: only if no skill was loaded AND task is explicitly LinkedIn apply
        if not recorded_flows:
            task_lower = (task or "").lower()
            if "linkedin" in task_lower and "apply" in task_lower:
                from .skills.recorded_flows import LINKEDIN_SKILL_PATH

                if LINKEDIN_SKILL_PATH.exists():
                    recorded_flows = load_flows_with_precedence(LINKEDIN_SKILL_PATH)
                    if not recorded_flows:
                        recorded_flows = parse_recorded_flows_from_text(
                            LINKEDIN_SKILL_PATH.read_text()
                        )
                    if recorded_flows:
                        logger.info(
                            f"[BROWSER] Loaded recorded flows from LinkedIn fallback: "
                            f"{list(recorded_flows.keys())}"
                        )

        # Create execution plan
        plan = await self._create_execution_plan(task, context, skill_content)

        playwright = self.playwright
        if playwright is None:
            return {
                "success": False,
                "error": "Playwright client unavailable after initialization",
            }

        # Create orchestrator
        orchestrator = BrowserOrchestrator(
            playwright,
            model=settings.browser_model,
            fallback_model=settings.browser_model_fallback,
            tool_executor=self._execute_tool,
            trace_collector=trace_collector,
        )
        logger.info(
            "[BROWSER] Ralph loop model=%s fallback=%s",
            settings.browser_model,
            settings.browser_model_fallback,
        )
        orchestrator.skill_content = skill_content
        orchestrator.recorded_flows = recorded_flows

        # BROWSER-019: Extract placeholder overrides from task context
        if context:
            override_keys = {"google_account_email", "sheet_name", "sheet_tab"}
            overrides = {k: v for k, v in context.items() if k in override_keys and v}
            if overrides:
                orchestrator.placeholder_overrides = overrides
                logger.info(
                    f"[BROWSER] Placeholder overrides from context: {list(overrides.keys())}"
                )

        # Helper to bridge orchestrator progress to frontend on_step
        def progress_bridge(completed: int, total: int, status: str):
            if on_step:
                # Fire and forget callback wrapper
                asyncio.create_task(
                    self._report_progress(on_step, completed, total, status)
                )

        # Execute plan
        result = await orchestrator.execute_plan(plan, on_progress=progress_bridge)

        response = {
            "success": result.success,
            "result": result.summary,
            "completed": result.completed_cycles,
            "total": result.total_cycles,
            "details": result.details,
            "failure_reason": result.failure_reason,
        }

        # LOBSTER2-004: Classify every failed run into canonical envelope
        if not result.success:
            exit_reason = self._extract_exit_reason_from_details(result.details)
            domain = self._extract_domain_from_task(task)
            envelope = classify_ralph_failure(
                exit_reason=exit_reason,
                final_message=result.summary,
                details=result.details,
                failure_reason=result.failure_reason,
            )
            response["failure_code"] = envelope.code.value
            response["failure"] = envelope.to_dict()
            emit_failure_telemetry(
                envelope,
                runtime="ralph",
                domain=domain,
                elapsed_seconds=result.elapsed_seconds,
            )

            # LOBSTER2-005: Persist trace artifact on failure
            if trace_collector is not None:
                trace_collector.set_failure(envelope.to_dict())

                last_url = ""
                last_iteration = 0
                if trace_collector.steps:
                    last_url = trace_collector.steps[-1].url
                    last_iteration = trace_collector.steps[-1].iteration

                completed_flows = [
                    d["loop"]
                    for d in (result.details or [])
                    if d.get("success") and d.get("loop")
                ]

                checkpoint = derive_resume_checkpoint(
                    details=result.details,
                    failure_envelope=envelope.to_dict(),
                    last_url=last_url,
                    completed_flows=completed_flows,
                    last_iteration=last_iteration,
                )
                trace_collector.set_checkpoint(**checkpoint)

                trace_path = trace_collector.write_trace()
                if trace_path is not None:
                    response["trace_id"] = run_id
                    response["trace_path"] = str(trace_path)
                    emit_trace_telemetry(
                        run_id=run_id,
                        runtime="ralph",
                        failure_code=envelope.code.value,
                        trace_path=str(trace_path),
                        step_count=len(trace_collector.steps),
                        domain=domain,
                    )
            await self._maybe_run_recovery(
                task=task,
                response=response,
                runtime="ralph",
            )

        return response

    async def _maybe_run_recovery(
        self, task: str, response: Dict[str, Any], runtime: str = "ralph"
    ) -> None:
        """Run LOBSTER2 recovery loop after failed trace-backed runs."""
        if not settings.enable_browser_self_healing:
            return
        if response.get("success") is not False:
            return

        trace_id = response.get("trace_id")
        failure = response.get("failure")
        if not isinstance(trace_id, str) or not trace_id:
            response["recovery"] = {
                "status": "failed",
                "failure_code": response.get("failure_code", "unknown"),
                "retries_used": 0,
                "stopped_reason": "validation_failed",
                "user_message": "Recovery skipped because no trace artifact was available.",
            }
            self._emit_candidate_decision_event(
                task=task,
                response=response,
                runtime=runtime,
                recovery_result=response["recovery"],
            )
            return

        try:
            orchestrator = RecoveryOrchestrator()
            recovery_result = await orchestrator.run(
                run_id=trace_id,
                goal=task,
                trace_id=trace_id,
                failure_envelope=failure if isinstance(failure, dict) else None,
            )
            response["recovery"] = recovery_result
            self._emit_candidate_decision_event(
                task=task,
                response=response,
                runtime=runtime,
                recovery_result=recovery_result,
            )
        except Exception as exc:
            logger.error("[BROWSER] Recovery orchestrator failed: %s", exc)
            response["recovery"] = {
                "status": "failed",
                "failure_code": response.get("failure_code", "unknown"),
                "retries_used": 0,
                "stopped_reason": "validation_failed",
                "user_message": "Recovery failed due to an internal error.",
            }
            self._emit_candidate_decision_event(
                task=task,
                response=response,
                runtime=runtime,
                recovery_result=response["recovery"],
            )

    def _emit_candidate_decision_event(
        self,
        *,
        task: str,
        response: Dict[str, Any],
        runtime: str,
        recovery_result: Dict[str, Any],
    ) -> None:
        """Emit bounded candidate decision telemetry payload."""
        decision_event = {
            "event": "browser.candidate.decision",
            "domain": self._extract_domain_from_task(task),
            "runtime": runtime,
            "failure_code": response.get("failure_code", "unknown"),
            "candidate_status": self._derive_candidate_status(recovery_result),
            "recovery_attempts": recovery_result.get("retries_used", 0),
        }
        logger.info("[BROWSER_CANDIDATE] %s", json.dumps(decision_event))

    @staticmethod
    def _derive_candidate_status(recovery_result: Dict[str, Any]) -> str:
        """Map recovery result payload to bounded candidate status set."""
        status = str(recovery_result.get("status") or "").lower()
        stopped_reason = str(recovery_result.get("stopped_reason") or "").lower()

        if status == "recovered":
            return "promoted"
        if status == "stopped":
            if stopped_reason == "validation_failed":
                return "no_candidate"
            return "rejected"
        if status == "failed":
            if stopped_reason == "validation_failed":
                return "no_candidate"
            return "rejected"
        return "unknown"

    @staticmethod
    def _extract_exit_reason_from_details(
        details: Optional[List[dict]],
    ) -> Optional[str]:
        """Extract exit_reason from the last failed detail entry."""
        if not details:
            return None
        for detail in reversed(details):
            if not detail.get("success", True):
                return detail.get("exit_reason")
        return None

    @staticmethod
    def _is_upwork_task(task: str, context: Optional[dict] = None) -> bool:
        """Detect whether this task should be routed to the Upwork adapter."""
        task_lower = (task or "").lower()
        if "upwork.com" in task_lower:
            return True
        if context:
            ctx_url = (context.get("url") or context.get("current_url") or "").lower()
            if "upwork.com" in ctx_url:
                return True
        return "upwork" in task_lower and any(
            kw in task_lower for kw in ("apply", "proposal", "job")
        )

    @staticmethod
    def _canonicalize_upwork_job_url(url: str) -> str:
        """Strip tracking params from Upwork job URLs for stable navigation."""
        if not url:
            return ""
        try:
            parsed = urlparse(url)
            return urlunparse(parsed._replace(query="", fragment=""))
        except Exception:
            return url

    @classmethod
    def _extract_upwork_job_url(
        cls, task: str, context: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """Extract a direct Upwork job/proposal URL from context or task text."""
        if isinstance(context, dict):
            for key in ("job_url", "apply_url", "upwork_job_url", "url", "current_url"):
                value = context.get(key)
                if isinstance(value, str) and "upwork.com" in value.lower():
                    return cls._canonicalize_upwork_job_url(value.strip())

        text = task or ""
        matches = re.findall(r"https?://[^\s'\"\]>]+", text)
        for url in matches:
            lowered = url.lower()
            if "upwork.com" not in lowered:
                continue
            if any(
                seg in lowered for seg in ("/jobs/~", "/job/", "/ab/proposals/job/")
            ):
                return cls._canonicalize_upwork_job_url(url.strip())
        return None

    async def _prime_upwork_job_context(
        self, task: str, context: Dict[str, Any]
    ) -> bool:
        """Best-effort preflight for direct Upwork job links before planning."""
        direct_job_url = self._extract_upwork_job_url(task, context)
        if not direct_job_url:
            return True

        context["upwork_job_url"] = direct_job_url
        logger.info("[BROWSER] Upwork preflight: direct job URL %s", direct_job_url)

        try:
            playwright = await self._ensure_playwright()
            await self._ensure_open_browser_page()

            for attempt in range(2):
                nav_result = await playwright.call_tool(
                    "browser_navigate", {"url": direct_job_url}
                )
                nav_error = self._extract_playwright_error(nav_result)
                if nav_error:
                    logger.warning(
                        "[BROWSER] Upwork preflight navigate error (attempt %s): %s",
                        attempt + 1,
                        nav_error,
                    )
                    if (
                        "No open pages available" in nav_error
                        or "Frame has been detached" in nav_error
                    ):
                        await self._ensure_open_browser_page(force_new=True)
                        continue

                await asyncio.sleep(0.8)

                for marker in (
                    "Submit a Proposal",
                    "Apply now",
                    "Apply Now",
                    "Job details",
                    "Client's questions",
                ):
                    try:
                        wait_result = await playwright.call_tool(
                            "browser_wait_for", {"text": marker, "timeout": 6000}
                        )
                    except Exception:
                        continue

                    wait_error = self._extract_playwright_error(wait_result)
                    if not wait_error:
                        logger.info(
                            "[BROWSER] Upwork preflight ready marker detected: %s",
                            marker,
                        )
                        return True

            logger.warning(
                "[BROWSER] Upwork preflight did not detect ready markers after retries"
            )
            return False
        except Exception as exc:
            logger.warning("[BROWSER] Upwork preflight exception: %s", exc)
            return False

    @staticmethod
    def _extract_domain_from_task(task: str) -> Optional[str]:
        """Extract domain from task text for telemetry."""
        match = re.search(r"https?://([^\s/]+)", task or "")
        if match:
            return match.group(1)
        task_lower = (task or "").lower()
        if "upwork" in task_lower:
            return "upwork.com"
        if "linkedin" in task_lower:
            return "linkedin.com"
        if "drive" in task_lower or "sheet" in task_lower:
            return "drive.google.com"
        return None

    async def _report_progress(self, on_step_callback, completed, total, status):
        """Async wrapper for progress reporting."""
        try:
            await on_step_callback(
                {
                    "current_step": completed + 1,
                    "total_steps": total,
                    "step_description": status,
                    "completed": [],
                    "url": "unknown",
                    "retry": 0,
                    "skill_loaded": False,
                }
            )
        except Exception as e:
            logger.warning(f"on_step callback failed: {e}")

    def _resolve_skill_path(self, task: str) -> Optional[Path]:
        """Resolve the skill file path for a task (for JSON flow loading)."""
        task_lower = (task or "").lower()
        try:
            from app.services.skills_manager import get_skills_manager

            manager = get_skills_manager()
            # Try to find matching skill by keyword
            for skill_name_guess in self._skill_name_candidates(task_lower):
                for variant in [
                    skill_name_guess,
                    skill_name_guess.replace("_", "-"),
                    skill_name_guess.replace("-", "_"),
                ]:
                    metadata = manager.get_skill(variant)
                    if metadata and metadata.path:
                        skill_md = metadata.path / "SKILL.md"
                        if skill_md.exists():
                            return skill_md
        except Exception:
            pass

        # Legacy browser_control skills
        from .skills.recorded_flows import SKILLS_DIR

        for skill_name_guess in self._skill_name_candidates(task_lower):
            legacy = SKILLS_DIR / f"{skill_name_guess.replace('-', '_')}.md"
            if legacy.exists():
                return legacy
        return None

    @staticmethod
    def _skill_name_candidates(task_lower: str) -> List[str]:
        """Extract likely skill names from task text."""
        candidates = []
        if "linkedin" in task_lower:
            candidates.append("linkedin_apply")
            candidates.append("linkedin-apply")
        if "upwork" in task_lower:
            candidates.append("upwork_proposals")
            candidates.append("upwork-proposals")
        if "google" in task_lower and ("sheet" in task_lower or "spreadsheet" in task_lower):
            candidates.append("google_sheets")
            candidates.append("google-sheets")
        return candidates

    def _load_skill_for_task(self, task: str) -> Optional[str]:
        """Load relevant skill if task matches a known domain."""
        # If SKILLS_V2 is enabled, use the unified skill selector
        if settings.enable_skills_v2:
            logger.info("[BROWSER][SKILLS] mode=v2")
            result = self.initialize_for_task(task, initial_url=None)
            if not result:
                logger.info(
                    "[BROWSER][SKILLS] fallback_no_skill=true reason=no_injected_skill"
                )
            return result

        # Legacy: Simple keyword matching
        logger.info("[BROWSER][SKILLS] mode=legacy")
        task_lower = task.lower()
        if "linkedin" in task_lower:
            return self.skill_registry.load_skill("linkedin_jobs")
        if "upwork" in task_lower:
            return self.skill_registry.load_skill("upwork_proposals")
        if "google sheets" in task_lower or "spreadsheet" in task_lower:
            return self.skill_registry.load_skill("google_sheets")
        return None

    @staticmethod
    def _is_google_drive_sheets_task(task_lower: str) -> bool:
        return (
            "drive.google.com" in task_lower
            or "docs.google.com" in task_lower
            or "google-drive-sheets" in task_lower
            or "google drive" in task_lower
            or (
                "google" in task_lower
                and ("sheet" in task_lower or "spreadsheet" in task_lower)
            )
        )

    @staticmethod
    def _apply_google_defaults(context: Dict[str, Any]) -> None:
        """Ensure deterministic placeholders for Drive/Sheets flows."""
        try:
            from .user_config import USER_PROFILE, WORKFLOW_DEFAULTS

            if not context.get("google_account_email"):
                context["google_account_email"] = USER_PROFILE.get(
                    "google_account_email", ""
                )
            if not context.get("sheet_name"):
                context["sheet_name"] = WORKFLOW_DEFAULTS.get("sheet_name", "")
            if not context.get("sheet_tab"):
                context["sheet_tab"] = WORKFLOW_DEFAULTS.get("sheet_tab", "")
            if not context.get("sheet_url"):
                context["sheet_url"] = WORKFLOW_DEFAULTS.get("sheet_url", "")
        except Exception as exc:
            logger.warning(f"[BROWSER] Failed to apply Google defaults: {exc}")

    @staticmethod
    def _overlay_google_targets_from_task(task: str, context: Dict[str, Any]) -> None:
        """Extract explicit Google targets from task text and overlay context.

        Supports strict-contract style lines such as:
        - choose account: email@example.com
        - open sheet: Gate Depot Reports
        - select tab: February 2026
        """
        task_text = task or ""

        account_match = re.search(
            r"choose\s+account\s*:\s*([^\s\n]+@[^\s\n]+)",
            task_text,
            flags=re.IGNORECASE,
        )
        if account_match:
            context["google_account_email"] = account_match.group(1).strip()

        sheet_match = re.search(
            r"open\s+sheet\s*:\s*([^\n]+)",
            task_text,
            flags=re.IGNORECASE,
        )
        if sheet_match:
            context["sheet_name"] = sheet_match.group(1).strip().strip(".-")

        tab_match = re.search(
            r"select\s+tab\s*:\s*([^\n]+)",
            task_text,
            flags=re.IGNORECASE,
        )
        if tab_match:
            context["sheet_tab"] = tab_match.group(1).strip().strip(".-")

    @staticmethod
    def _with_authuser(url: str, email: str) -> str:
        if not url or not email:
            return url

        parsed = urlparse(url)
        query_items = dict(parse_qsl(parsed.query, keep_blank_values=True))
        query_items["authuser"] = email
        return urlunparse(parsed._replace(query=urlencode(query_items)))

    @staticmethod
    def _extract_url_from_mcp_content(content: Any) -> str:
        if isinstance(content, str):
            match = re.search(r"https?://[^\s\"`]+", content)
            if match:
                return match.group(0).strip()
        return ""

    @staticmethod
    def _normalize_space(value: str) -> str:
        return re.sub(r"\s+", " ", (value or "")).strip().lower()

    async def _get_current_url(self, playwright: Any) -> str:
        try:
            result = await playwright.call_tool(
                "browser_evaluate", {"function": "() => window.location.href"}
            )
            if isinstance(result, dict) and result.get("success"):
                return self._extract_url_from_mcp_content(result.get("content", ""))
        except Exception:
            return ""
        return ""

    async def _is_target_google_account_active(
        self, playwright: Any, target_email: str
    ) -> bool:
        if not target_email:
            return False

        js_template = """
() => {
  const target = __TARGET_EMAIL__.toLowerCase();
  const accountEl = document.querySelector(
    'a[aria-label*="Google Account"], button[aria-label*="Google Account"], [aria-label*="Google Account:"]'
  );
  if (!accountEl) return JSON.stringify({ matched: false });
  const label = (accountEl.getAttribute('aria-label') || '').toLowerCase();
  return JSON.stringify({ matched: label.includes(target), label });
}
"""

        js = js_template.replace("__TARGET_EMAIL__", json.dumps(target_email))
        try:
            result = await playwright.call_tool("browser_evaluate", {"function": js})
            if isinstance(result, dict) and result.get("success"):
                parsed = self._parse_json_from_mcp_content(result.get("content", ""))
                return bool(parsed.get("matched"))
        except Exception:
            return False
        return False

    @staticmethod
    def _parse_json_from_mcp_content(content: Any) -> Dict[str, Any]:
        """Best-effort parser for browser_evaluate MCP content wrappers."""
        if isinstance(content, dict):
            return content

        if isinstance(content, str):
            stripped = content.strip()
            if not stripped:
                return {}

            if "### Result" in stripped:
                section = stripped.split("### Result", 1)[1]
                section = section.split("###", 1)[0].strip()
                if section.startswith("```"):
                    section = "\n".join(section.splitlines()[1:]).strip()
                if section.endswith("```"):
                    section = "\n".join(section.splitlines()[:-1]).strip()
                stripped = section or stripped

            for _ in range(2):
                try:
                    parsed = json.loads(stripped)
                except json.JSONDecodeError:
                    parsed = None

                if isinstance(parsed, dict):
                    return parsed
                if isinstance(parsed, str):
                    stripped = parsed.strip()
                    continue
                break

        return {}

    async def _prime_google_account_context(self, context: Dict[str, Any]) -> bool:
        """Navigate to Google AccountChooser to force deterministic account context.

        This avoids starting on the wrong already-signed-in Google account where
        Drive search can find similarly named sheets in a different tenant.
        """
        target_email = (context.get("google_account_email") or "").strip()
        sheet_name = (context.get("sheet_name") or "").strip()
        sheet_url = (context.get("sheet_url") or "").strip()
        if not target_email:
            return True

        direct_sheet_url = (
            self._with_authuser(sheet_url, target_email) if sheet_url else ""
        )
        target_search_url = (
            self._with_authuser(
                f"https://drive.google.com/drive/search?q={quote(sheet_name)}",
                target_email,
            )
            if sheet_name
            else ""
        )
        continue_url = (
            direct_sheet_url
            or target_search_url
            or self._with_authuser(
                "https://drive.google.com/drive/my-drive", target_email
            )
        )
        chooser_url = (
            "https://accounts.google.com/AccountChooser"
            f"?Email={quote(target_email)}"
            f"&continue={quote(continue_url, safe='')}"
        )

        try:
            playwright = await self._ensure_playwright()

            current_url = await self._get_current_url(playwright)
            if (
                "drive.google.com" in current_url
                or "docs.google.com/spreadsheets" in current_url
            ) and await self._is_target_google_account_active(playwright, target_email):
                logger.info(
                    "[BROWSER] Target Google account already active on current page; skip account chooser"
                )
                return True

            logger.info(
                "[BROWSER] Priming Google account chooser for %s",
                target_email,
            )
            nav_result = await playwright.call_tool(
                "browser_navigate", {"url": chooser_url}
            )
            nav_error = self._extract_playwright_error(nav_result)
            if nav_error:
                logger.warning(
                    "[BROWSER] Account chooser navigate error: %s", nav_error
                )
                if (
                    "No open pages available" in nav_error
                    or "Frame has been detached" in nav_error
                ):
                    await self._ensure_open_browser_page(force_new=True)
                    nav_result = await playwright.call_tool(
                        "browser_navigate", {"url": chooser_url}
                    )
                    nav_error = self._extract_playwright_error(nav_result)
                if nav_error:
                    return False
            await asyncio.sleep(0.5)

            click_js_template = """
() => {
  const target = __ACCOUNT_EMAIL__.toLowerCase();
  const textOf = (el) => {
    const vals = [
      el.getAttribute("data-email") || "",
      el.getAttribute("data-identifier") || "",
      el.getAttribute("aria-label") || "",
      el.getAttribute("title") || "",
      el.innerText || el.textContent || ""
    ];
    return vals.join(" ").toLowerCase();
  };

  const clickables = Array.from(document.querySelectorAll(
    '[data-email], [data-identifier], button, a, [role="button"], [role="link"], [role="option"], li, div, span'
  ));

  let candidate = null;
  for (const el of clickables) {
    const txt = textOf(el);
    if (!txt.includes(target)) continue;
    candidate = el.closest('[data-email], [data-identifier], button, a, [role="button"], [role="link"], [role="option"]') || el;
    break;
  }

  if (!candidate) return JSON.stringify({ clicked: false, reason: "no_target_account" });

  candidate.scrollIntoView({ block: "center", inline: "center" });
  candidate.click();
  return JSON.stringify({ clicked: true, reason: "account_clicked" });
}
"""
            click_js = click_js_template.replace(
                "__ACCOUNT_EMAIL__", json.dumps(target_email)
            )
            click_result = await playwright.call_tool(
                "browser_evaluate", {"function": click_js}
            )
            click_parsed = {}
            if isinstance(click_result, dict) and click_result.get("success"):
                click_parsed = self._parse_json_from_mcp_content(
                    click_result.get("content", "")
                )

            if click_parsed.get("clicked"):
                logger.info(
                    "[BROWSER] Account chooser clicked target account %s", target_email
                )
                await asyncio.sleep(0.9)

            current_url = await self._get_current_url(playwright)
            if (
                "drive.google.com" in current_url
                or "docs.google.com/spreadsheets" in current_url
            ):
                logger.info("[BROWSER] Account prime landed at %s", current_url)
                return True

            # Hard-pin the account context so subsequent Drive/Sheets navigations
            # don't drift to another signed-in Google session.
            continue_result = await playwright.call_tool(
                "browser_navigate", {"url": continue_url}
            )
            continue_error = self._extract_playwright_error(continue_result)
            if continue_error:
                logger.warning(
                    "[BROWSER] Continue navigate error after account prime: %s",
                    continue_error,
                )
                if (
                    "No open pages available" in continue_error
                    or "Frame has been detached" in continue_error
                ):
                    await self._ensure_open_browser_page(force_new=True)
                    continue_result = await playwright.call_tool(
                        "browser_navigate", {"url": continue_url}
                    )
                    continue_error = self._extract_playwright_error(continue_result)
                if continue_error:
                    return False
            await asyncio.sleep(0.7)
            return True
        except Exception as exc:
            logger.warning(
                "[BROWSER] Failed to prime Google account chooser (%s): %s",
                target_email,
                exc,
            )
            return False

    async def _bootstrap_google_spreadsheet_context(
        self, context: Dict[str, Any]
    ) -> bool:
        """Best-effort browser script to open the target spreadsheet early.

        This reduces drift where Drive search opens similarly named files from a
        different account/tenant before recorded flows can stabilize.
        """
        sheet_url = (context.get("sheet_url") or "").strip()
        sheet_name = (context.get("sheet_name") or "").strip()
        target_email = (context.get("google_account_email") or "").strip()

        if not sheet_url and not sheet_name:
            return True

        try:
            playwright = await self._ensure_playwright()
            current_url = await self._get_current_url(playwright)

            if sheet_url:
                sheet_url = self._with_authuser(sheet_url, target_email)
                if not (current_url and current_url.startswith(sheet_url)):
                    logger.info("[BROWSER] Opening target spreadsheet URL directly")
                    nav_result = await playwright.call_tool(
                        "browser_navigate", {"url": sheet_url}
                    )
                    nav_error = self._extract_playwright_error(nav_result)
                    if nav_error:
                        logger.warning(
                            "[BROWSER] Spreadsheet direct navigate error: %s", nav_error
                        )
                        if (
                            "No open pages available" in nav_error
                            or "Frame has been detached" in nav_error
                        ):
                            await self._ensure_open_browser_page(force_new=True)
                            nav_result = await playwright.call_tool(
                                "browser_navigate", {"url": sheet_url}
                            )
                            nav_error = self._extract_playwright_error(nav_result)
                        if nav_error:
                            return False
                    await asyncio.sleep(0.6)
                else:
                    logger.info(
                        "[BROWSER] Already on target spreadsheet URL; skip navigate"
                    )
                return True

            search_url = self._with_authuser(
                f"https://drive.google.com/drive/search?q={quote(sheet_name)}",
                target_email,
            )
            parsed_current = urlparse(current_url) if current_url else None
            current_q = ""
            if parsed_current:
                current_q = dict(
                    parse_qsl(parsed_current.query, keep_blank_values=True)
                ).get("q", "")

            already_on_target_search = (
                bool(parsed_current)
                and parsed_current.netloc == "drive.google.com"
                and "/search" in parsed_current.path
                and self._normalize_space(unquote_plus(current_q))
                == self._normalize_space(sheet_name)
            )

            if not already_on_target_search:
                logger.info(
                    "[BROWSER] Opening Drive search for target sheet: %s", sheet_name
                )
                nav_result = await playwright.call_tool(
                    "browser_navigate", {"url": search_url}
                )
                nav_error = self._extract_playwright_error(nav_result)
                if nav_error:
                    logger.warning(
                        "[BROWSER] Drive search navigate error: %s", nav_error
                    )
                    if (
                        "No open pages available" in nav_error
                        or "Frame has been detached" in nav_error
                    ):
                        await self._ensure_open_browser_page(force_new=True)
                        nav_result = await playwright.call_tool(
                            "browser_navigate", {"url": search_url}
                        )
                        nav_error = self._extract_playwright_error(nav_result)
                    if nav_error:
                        return False
                await asyncio.sleep(0.7)
            else:
                logger.info("[BROWSER] Already on target Drive search; skip navigate")

            js_template = """
() => {
  const targetRaw = __SHEET_NAME__;
  const norm = (s) => (s || "").toLowerCase().replace(/\s+/g, " ").trim();
  const target = norm(targetRaw);
  if (!target) return JSON.stringify({ success: false, reason: "missing_target" });

  const getText = (el) => {
    const aria = el.getAttribute("aria-label") || "";
    const title = el.getAttribute("title") || "";
    const text = (el.innerText || el.textContent || "").trim();
    return [aria, title, text].filter(Boolean).join(" ").trim();
  };

  const clickables = Array.from(document.querySelectorAll('a, [role="link"], [role="button"], div[role="row"] a'));

  let exact = null;
  let partial = null;
  for (const el of clickables) {
    const label = norm(getText(el));
    if (!label) continue;
    if (label === target || label.includes(` ${target} `) || label.startsWith(target + " ") || label.endsWith(" " + target)) {
      exact = el;
      break;
    }
    if (!partial && label.includes(target)) {
      partial = el;
    }
  }

  const candidate = exact || partial;
  if (!candidate) {
    return JSON.stringify({ success: false, reason: "no_match" });
  }

  const clickable = candidate.closest('a, [role="link"], [role="button"]') || candidate;
  clickable.scrollIntoView({ block: "center", inline: "center" });
  clickable.click();
  return JSON.stringify({ success: true, reason: exact ? "exact_match_click" : "partial_match_click", matched: getText(clickable) });
}
"""
            js = js_template.replace("__SHEET_NAME__", json.dumps(sheet_name))
            eval_result = await playwright.call_tool(
                "browser_evaluate", {"function": js}
            )

            parsed = {}
            if isinstance(eval_result, dict) and eval_result.get("success"):
                parsed = self._parse_json_from_mcp_content(
                    eval_result.get("content", "")
                )

            if parsed.get("success"):
                logger.info(
                    "[BROWSER] Spreadsheet bootstrap click succeeded (%s)",
                    parsed.get("reason", "clicked"),
                )
                await asyncio.sleep(0.6)
            else:
                logger.info(
                    "[BROWSER] Spreadsheet bootstrap did not click (%s)",
                    parsed.get("reason", "no_parse_or_no_match"),
                )
            return True
        except Exception as exc:
            logger.warning("[BROWSER] Spreadsheet bootstrap failed: %s", exc)
            return False

    # ─────────────────────────────────────────────────────────────────────────
    # SKILLS-V2: Unified Skill Selection Methods
    # ─────────────────────────────────────────────────────────────────────────

    def _select_skills_for_task(
        self, task: str, url: Optional[str]
    ) -> PartitionedSkills:
        """
        Select skills for a task using the shared partitioned selector.

        Args:
            task: The task description
            url: Optional current URL

        Returns:
            PartitionedSkills with skills split into tiers
        """
        return execute_partitioned_selection(
            task=task,
            url=url,
            agent_type=AgentType.BROWSER,
            budget_tokens=self.skill_budget_tokens,
            runtime="browser",
        )

    def _legacy_load_skill(self, task: str, url: Optional[str]) -> Optional[str]:
        """
        Legacy skill loading wrapper for backwards compatibility.

        Args:
            task: The task description
            url: Optional current URL (unused in legacy)

        Returns:
            Skill content or None
        """
        if "linkedin" in task.lower():
            return self.skill_registry.load_skill("linkedin_jobs")
        return None

    def _build_skill_context(self, partitioned: PartitionedSkills) -> str:
        """
        Build skill context string from partitioned skills.

        Args:
            partitioned: The partitioned skill selection result

        Returns:
            Concatenated skill content with headers
        """
        if not partitioned.has_inject_skills:
            logger.info("[BROWSER][SKILLS] selected=[] selected_count=0")
            return ""

        skill_names = [s.name for s in partitioned.inject]
        total_tokens = sum(s.token_estimate for s in partitioned.inject)
        logger.info(
            f"[BROWSER][SKILLS] selected={skill_names} "
            f"selected_count={len(skill_names)} "
            f"inject_tokens={total_tokens}"
        )

        parts = []
        for skill in partitioned.inject:
            parts.append(f"### Skill: {skill.name}")
            if skill.description:
                parts.append(f"_{skill.description}_")
            parts.append("")
            parts.append(skill.content)
            parts.append("")

        return "\n".join(parts)

    def should_reeval_skills(
        self, current_url: Optional[str], loop_failed: bool = False
    ) -> bool:
        """
        Check if skills should be re-evaluated.

        Args:
            current_url: Current browser URL
            loop_failed: Whether the last loop iteration failed

        Returns:
            True if skills should be re-evaluated
        """
        if not settings.enable_skills_v2:
            return False

        if not self._current_skill_selection:
            return True

        policy = self.skill_reeval_policy

        # Check domain change
        if policy.on_domain_change and current_url:
            current_domain = extract_domain(current_url)
            if current_domain and current_domain != self._last_domain:
                logger.info(
                    f"[BROWSER] Domain changed: {self._last_domain} -> {current_domain}"
                )
                return True

        # Check consecutive failures
        if loop_failed:
            self._consecutive_failures += 1
            if policy.on_consecutive_failures > 0:
                if self._consecutive_failures >= policy.on_consecutive_failures:
                    logger.info(
                        f"[BROWSER] {self._consecutive_failures} consecutive failures, re-evaluating skills"
                    )
                    return True
        else:
            self._consecutive_failures = 0

        return False

    def reeval_skills(self, task: str, url: Optional[str]) -> str:
        """
        Re-evaluate and reload skills.

        Args:
            task: The current task
            url: Current browser URL

        Returns:
            Updated skill context string
        """
        old_skills = (
            self._current_skill_selection.inject_names
            if self._current_skill_selection
            else []
        )

        self._current_skill_selection = self._select_skills_for_task(task, url)
        self._last_domain = extract_domain(url) if url else None
        self._consecutive_failures = 0

        new_skills = self._current_skill_selection.inject_names

        log_skill_reeval(
            reason="domain_change" if url else "consecutive_failures",
            old_skills=old_skills,
            new_skills=new_skills,
            url=url,
        )

        return self._build_skill_context(self._current_skill_selection)

    def _get_allowed_tools(self) -> Optional[Set[str]]:
        """
        Get the set of allowed tools from selected skills.

        Returns:
            Set of allowed tool names, or None if no restrictions
        """
        if (
            not self._current_skill_selection
            or not self._current_skill_selection.has_inject_skills
        ):
            return None

        allowed = set()
        for skill in self._current_skill_selection.inject:
            if skill.allowed_tools:
                allowed.update(skill.allowed_tools)

        return allowed if allowed else None

    def _check_tool_allowed(self, tool_name: str) -> bool:
        """
        Check if a tool is allowed by current skills (permissive mode - log but allow).

        Args:
            tool_name: The tool name to check

        Returns:
            True (always allows, but logs warnings)
        """
        allowed = self._get_allowed_tools()
        if allowed is None:
            return True

        if tool_name not in allowed:
            logger.warning(
                f"[BROWSER] Tool '{tool_name}' not in allowed_tools for current skills. "
                f"Allowing anyway (permissive mode). Allowed: {allowed}"
            )

        return True

    def initialize_for_task(self, task: str, initial_url: Optional[str] = None) -> str:
        """
        Initialize skill selection for a new task.

        Args:
            task: The task description
            initial_url: Optional initial URL

        Returns:
            Skill context string for the system prompt
        """
        if not settings.enable_skills_v2:
            # Fall back to legacy skill loading
            return self._legacy_load_skill(task, initial_url) or ""

        try:
            self._current_skill_selection = self._select_skills_for_task(
                task, initial_url
            )
            self._last_domain = extract_domain(initial_url) if initial_url else None
            self._consecutive_failures = 0

            logger.info(
                "[BROWSER][SKILLS] initialized inject=%s available=%s",
                self._current_skill_selection.inject_names,
                self._current_skill_selection.available_names,
            )

            return self._build_skill_context(self._current_skill_selection)
        except Exception as e:
            logger.error(
                f"[BROWSER][SKILLS] V2 selection failed, continuing without skills: {e}"
            )
            return ""

    def _extract_job_count(self, task: str) -> int:
        """Extract job count from task text like 'apply to one job' or 'apply to 5 jobs'."""
        task_lower = task.lower()

        # Word-to-number mapping
        word_numbers = {
            "one": 1,
            "a": 1,
            "1": 1,
            "two": 2,
            "2": 2,
            "three": 3,
            "3": 3,
            "four": 4,
            "4": 4,
            "five": 5,
            "5": 5,
            "six": 6,
            "6": 6,
            "seven": 7,
            "7": 7,
            "eight": 8,
            "8": 8,
            "nine": 9,
            "9": 9,
            "ten": 10,
            "10": 10,
        }

        # Try patterns like "apply to X job(s)", "X job application(s)"
        # Pattern: "apply to <number> job"
        match = re.search(r"apply to (\w+) jobs?", task_lower)
        if match:
            num_word = match.group(1)
            if num_word in word_numbers:
                return word_numbers[num_word]
            try:
                return int(num_word)
            except ValueError:
                pass

        # Pattern: "<number> job application"
        match = re.search(r"(\w+) job applications?", task_lower)
        if match:
            num_word = match.group(1)
            if num_word in word_numbers:
                return word_numbers[num_word]
            try:
                return int(num_word)
            except ValueError:
                pass

        # Pattern: just a number before "jobs" or "applications"
        match = re.search(r"(\d+)\s*(?:jobs?|applications?)", task_lower)
        if match:
            return int(match.group(1))

        # Default to 1 (safer than 10)
        return 1

    @staticmethod
    def _extract_resume_path_from_task(task: str) -> Optional[str]:
        """Extract a local resume path from natural-language task text."""
        if not task:
            return None

        pattern = re.compile(
            r"(/[^\n]+?\.(?:pdf|docx|doc|rtf|txt))(?=$|[\s,);\]])",
            re.IGNORECASE,
        )

        for match in pattern.finditer(task):
            candidate = match.group(1).strip().rstrip(".,);")
            normalized = os.path.abspath(os.path.expanduser(candidate))
            if os.path.isfile(normalized):
                return normalized

        return None

    async def _create_execution_plan(
        self, task: str, context: Optional[Dict[str, Any]], skill_content: Optional[str]
    ) -> OrchestrationPlan:
        """Use LLM to decompose task into Ralph loops."""
        task_lower = (task or "").lower()

        # For known patterns, use pre-built plans
        if "linkedin" in task_lower and "apply" in task_lower:
            count = 1  # Default to 1 for safety

            # Try to extract count from context first
            if context and context.get("target_count"):
                try:
                    target_count = context.get("target_count")
                    if isinstance(target_count, (int, float, str)):
                        count = int(target_count)
                    else:
                        count = 1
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

            logger.info(
                f"[BROWSER] LinkedIn apply plan: count={count}, query='{job_query}'"
            )
            plan = linkedin_apply_plan(job_query, count)
            return self._harden_auth_loops(plan)

        if "pagespeed" in task_lower and "audit" in task_lower:
            # Need URLs from context or extraction
            # Fallback to LLM creation for generic usage
            pass

        if self._is_google_drive_sheets_task(task_lower):
            plan = self._google_drive_sheets_plan(task, context or {})
            return self._harden_auth_loops(plan)

        # For unknown tasks, have LLM create the plan
        plan = await self._llm_create_plan(task, skill_content)

        # Google Drive/Sheets runs frequently need more iterations for account
        # chooser + Drive load + new-tab Sheet handoff.
        if self._is_google_drive_sheets_task(task_lower):
            for loop in plan.loops:
                loop.max_iterations = max(loop.max_iterations, 20)
                loop.timeout_seconds = max(loop.timeout_seconds, 180)

        return self._harden_auth_loops(plan)

    @staticmethod
    def _is_login_loop_text(loop_text: str) -> bool:
        """Detect login/auth loops that often fail on transient auth walls."""
        if not loop_text:
            return False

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
            "account chooser",
            "2fa",
            "otp",
        )
        normalized = loop_text.lower()
        return any(marker in normalized for marker in markers)

    @classmethod
    def _harden_auth_loops(cls, plan: OrchestrationPlan) -> OrchestrationPlan:
        """Reduce brittle fail-fast behavior for auth/login loops."""
        for loop in plan.loops:
            loop_text = f"{loop.name} {loop.task} {loop.success_criteria}"
            if not cls._is_login_loop_text(loop_text):
                continue

            old_timeout = loop.timeout_seconds
            old_iterations = loop.max_iterations
            was_required = loop.required

            loop.timeout_seconds = max(loop.timeout_seconds, 180)
            loop.max_iterations = max(loop.max_iterations, 10)
            loop.required = False

            logger.info(
                "[BROWSER] Softened auth loop '%s': required %s->%s timeout %ss->%ss iterations %s->%s",
                loop.name,
                was_required,
                loop.required,
                old_timeout,
                loop.timeout_seconds,
                old_iterations,
                loop.max_iterations,
            )

        return plan

    @staticmethod
    def _google_drive_sheets_plan(
        task: str, context: Dict[str, Any]
    ) -> OrchestrationPlan:
        """Deterministic Drive → Sheets plan for PageSpeed writeback workflows."""
        account = (context.get("google_account_email") or "").strip()
        sheet_name = (context.get("sheet_name") or "").strip()
        sheet_tab = (context.get("sheet_tab") or "").strip()

        data_file = ""
        data_file_match = re.search(r"(/tmp/[^\s'\"]+\.json)", task or "")
        if data_file_match:
            data_file = data_file_match.group(1)

        write_instruction = (
            f"Read {data_file} and write rows A2:G6 in '{sheet_name}' / '{sheet_tab}'."
            if data_file
            else f"Write rows A2:G6 in '{sheet_name}' / '{sheet_tab}' from provided JSON context."
        )

        task_lower = (task or "").lower()
        verification_only = any(
            marker in task_lower
            for marker in (
                "verification-only stage",
                "verify only",
                "verification only",
                "do not edit any sheet cells",
                "api writeback already completed",
            )
        )

        loops = [
            LoopTask(
                name="select_account",
                task=(
                    f"Select Google account {account} and land in Drive/Sheets context."
                    if account
                    else "Select the required Google account and land in Drive/Sheets context."
                ),
                success_criteria=(
                    f"Target account {account} is active and Drive or Google Sheets is visible."
                    if account
                    else "Required Google account is active and Drive or Google Sheets is visible."
                ),
                max_iterations=20,
                timeout_seconds=180,
            ),
            LoopTask(
                name="open_sheet",
                task=(
                    f"Open spreadsheet '{sheet_name}' from Google Drive results."
                    if sheet_name
                    else "Open the target spreadsheet from Google Drive results."
                ),
                success_criteria=(
                    f"Google Sheets is open for '{sheet_name}' (docs.google.com/spreadsheets visible)."
                    if sheet_name
                    else "Google Sheets is open for the target spreadsheet (docs.google.com/spreadsheets visible)."
                ),
                max_iterations=20,
                timeout_seconds=180,
            ),
            LoopTask(
                name="select_tab",
                task=(
                    f"Select sheet tab '{sheet_tab}'."
                    if sheet_tab
                    else "Select the requested sheet tab."
                ),
                success_criteria=(
                    f"Sheet tab '{sheet_tab}' is active and grid is editable."
                    if sheet_tab
                    else "Requested sheet tab is active and grid is editable."
                ),
                max_iterations=20,
                timeout_seconds=180,
            ),
        ]

        if not verification_only:
            loops.append(
                LoopTask(
                    name="write_range",
                    task=write_instruction,
                    success_criteria="Rows A2:G6 are written with five records from the JSON payload.",
                    max_iterations=20,
                    timeout_seconds=240,
                )
            )

        loops.append(
            LoopTask(
                name="verify_writeback",
                task=(
                    "Verify formula bar values for the written rows and confirm 'Saved to Drive' status."
                ),
                success_criteria=(
                    "Formula bar checks match written rows and 'Saved to Drive' is visible."
                ),
                max_iterations=15,
                timeout_seconds=180,
            )
        )

        return OrchestrationPlan(
            goal=f"Google Drive/Sheets deterministic writeback for {sheet_name}",
            skill_name="google-drive-sheets",
            repeat_count=1,
            failure_mode=FailureMode.FAIL_FAST,
            loops=loops,
        )

    async def _llm_create_plan(
        self, task: str, skill_content: Optional[str]
    ) -> OrchestrationPlan:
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
                temperature=0.1,
            )

            response_content = response.choices[0].message.content
            if response_content is None:
                raise ValueError("LLM returned empty plan content")

            data = json.loads(str(response_content))

            loops = []
            for l in data.get("loops", []):
                loops.append(
                    LoopTask(
                        name=l.get("name"),
                        task=l.get("task"),
                        success_criteria=l.get("success_criteria"),
                        max_iterations=l.get("max_iterations", 15),
                        timeout_seconds=l.get("timeout_seconds", 120),
                        required=l.get("required", True),
                    )
                )

            return OrchestrationPlan(
                goal=task, loops=loops, repeat_count=data.get("repeat_count", 1)
            )

        except Exception as e:
            logger.error(f"Failed to create plan: {e}")
            # Fallback single loop
            return OrchestrationPlan(
                goal=task,
                loops=[
                    LoopTask(
                        name="main_task",
                        task=task,
                        success_criteria="Task completed successfully",
                        max_iterations=20,
                    )
                ],
            )

    async def _execute_tool(
        self, tool_name: str, params: dict, page_snapshot: str = ""
    ) -> dict:
        """
        Execute a tool - routes to internal tools or Playwright.
        Passed to BrowserOrchestrator/RalphLoop as tool_executor.
        """
        # LOBSTER2-003: Skill capability enforcement
        if (
            self._current_skill_selection
            and self._current_skill_selection.has_inject_skills
        ):
            active_caps = build_active_skill_capabilities(
                inject_skills=self._current_skill_selection.inject,
            )
            if not active_caps.unrestricted:
                policy_mode = settings.skills_policy_mode
                policy_result = evaluate_tool_policy(
                    tool_name, policy_mode, active_caps
                )
                if policy_result.get("reason") == "tool_not_allowed":
                    log_policy_violation(
                        policy_result,
                        runtime="browser",
                        user_id=self.user_id or "",
                    )
                    if policy_result["blocked"]:
                        return {
                            "success": False,
                            "error": "tool_not_allowed",
                            "policy_violation": policy_result,
                            "risk_governor": {
                                "risk_class": policy_result["risk_class"],
                                "policy_mode": policy_result["policy_mode"],
                                "blocked": policy_result["blocked"],
                                "reason": policy_result["reason"],
                            },
                        }

        # Check if internal tool
        if tool_name in self.internal_tool_names:
            file_handler = await self._ensure_file_handler()
            result = await execute_internal_tool(
                tool_name=tool_name,
                params=params,
                skill_registry=self.skill_registry,
                file_handler=file_handler,
                browser_agent=self,  # Pass self for cover letter generator if needed (though we moved logic to tools.py, execute_internal_tool might still use it if we didn't fully decouple)
                page_snapshot=page_snapshot,
                playwright=self.playwright,
            )
            return result

        # Otherwise, it's a Playwright browser tool
        try:
            playwright = await self._ensure_playwright()
            if tool_name == "browser_file_upload":
                params = self._normalize_file_upload_params(params)
                if not params.get("paths"):
                    return {
                        "success": False,
                        "error": (
                            "browser_file_upload requires a valid local file path. "
                            "No usable resume_path was found in the current task/context."
                        ),
                    }

            result = await playwright.call_tool(tool_name, params)
            result_error = self._extract_playwright_error(result)
            if result_error:
                modal_recovery = await self._recover_modal_state_if_needed(
                    playwright=playwright,
                    tool_name=tool_name,
                    params=params,
                    result_error=result_error,
                )
                if modal_recovery:
                    if tool_name == "browser_click":
                        try:
                            retried = await playwright.call_tool(tool_name, params)
                            retried_error = self._extract_playwright_error(retried)
                            if not retried_error:
                                return {
                                    "success": retried.get("success", True),
                                    "result": retried,
                                    "modal_recovery": modal_recovery.get(
                                        "modal_recovery"
                                    ),
                                    "retried_action": True,
                                }
                        except Exception as retry_exc:
                            logger.warning(
                                "[BROWSER] Retry after modal recovery failed: %s",
                                retry_exc,
                            )
                    return modal_recovery

                if (
                    "No open pages available" in result_error
                    or "Frame has been detached" in result_error
                ):
                    await self._ensure_open_browser_page(force_new=True)
                    result = await playwright.call_tool(tool_name, params)
                    result_error = self._extract_playwright_error(result)

                if result_error:
                    return {
                        "success": False,
                        "error": f"Playwright tool error: {result_error}",
                        "result": result,
                    }

            return {"success": result.get("success", True), "result": result}
        except Exception as e:
            error_text = str(e)

            # Recover once from MCP response timeouts by reconnecting and retrying.
            if "Timeout waiting for Playwright MCP response" in error_text:
                recovered = await self._reconnect_playwright("tool timeout")
                if recovered:
                    try:
                        playwright = await self._ensure_playwright()
                        retry_result = await playwright.call_tool(tool_name, params)
                        return {
                            "success": retry_result.get("success", True),
                            "result": retry_result,
                        }
                    except Exception as retry_exc:
                        return {
                            "success": False,
                            "error": f"{error_text}; retry failed: {retry_exc}",
                        }

            return {"success": False, "error": error_text}

    def _normalize_file_upload_params(self, params: Optional[dict]) -> dict:
        """Convert file-upload params into Playwright's expected schema."""
        normalized_paths: List[str] = []

        if isinstance(params, dict):
            raw_paths = params.get("paths")
            if isinstance(raw_paths, list):
                for item in raw_paths:
                    if isinstance(item, str) and item.strip():
                        candidate = os.path.abspath(os.path.expanduser(item.strip()))
                        if os.path.isfile(candidate):
                            normalized_paths.append(candidate)
            elif isinstance(raw_paths, str) and raw_paths.strip():
                candidate = os.path.abspath(os.path.expanduser(raw_paths.strip()))
                if os.path.isfile(candidate):
                    normalized_paths.append(candidate)

        if not normalized_paths:
            inferred = self._resolve_resume_path_for_modal_recovery(params)
            if inferred:
                normalized_paths.append(inferred)

        return {"paths": normalized_paths}

    def _resolve_resume_path_for_modal_recovery(
        self, params: Optional[dict]
    ) -> Optional[str]:
        """Resolve an existing resume path from tool params or run context."""
        candidates: List[str] = []

        if isinstance(params, dict):
            raw_paths = params.get("paths")
            if isinstance(raw_paths, list):
                for item in raw_paths:
                    if isinstance(item, str) and item.strip():
                        candidates.append(item)
            elif isinstance(raw_paths, str) and raw_paths.strip():
                candidates.append(raw_paths)

            for key in ("resume_path", "path", "file_path"):
                value = params.get(key)
                if isinstance(value, str) and value.strip():
                    candidates.append(value)

        if isinstance(self._active_context, dict):
            for key in ("resume_path", "path", "file_path"):
                value = self._active_context.get(key)
                if isinstance(value, str) and value.strip():
                    candidates.append(value)

        for raw_path in candidates:
            normalized = os.path.abspath(os.path.expanduser(raw_path.strip()))
            if os.path.isfile(normalized):
                return normalized

        return None

    async def _recover_modal_state_if_needed(
        self,
        playwright: PlaywrightMCPClient,
        tool_name: str,
        params: dict,
        result_error: str,
    ) -> Optional[dict]:
        """Recover from Playwright modal-state errors during browser actions."""
        error_lower = (result_error or "").lower()
        if "does not handle the modal state" not in error_lower:
            return None

        # File chooser modal recovery for resume upload steps.
        if tool_name == "browser_click":
            resume_path = self._resolve_resume_path_for_modal_recovery(params)
            upload_params = {"paths": [resume_path]} if resume_path else {}
            try:
                upload_result = await playwright.call_tool(
                    "browser_file_upload", upload_params
                )
                upload_error = self._extract_playwright_error(upload_result)
                if upload_error:
                    logger.warning(
                        "[BROWSER] browser_file_upload modal recovery returned error: %s",
                        upload_error,
                    )
                elif upload_result.get("success", True):
                    if resume_path:
                        logger.info(
                            "[BROWSER] Recovered modal state via browser_file_upload (%s)",
                            resume_path,
                        )
                        recovery_mode = "browser_file_upload"
                    else:
                        logger.info(
                            "[BROWSER] Recovered modal state via browser_file_upload cancel"
                        )
                        recovery_mode = "browser_file_upload_cancel"
                    return {
                        "success": True,
                        "result": upload_result,
                        "modal_recovery": recovery_mode,
                    }
            except Exception as exc:
                logger.warning(
                    "[BROWSER] browser_file_upload modal recovery failed: %s",
                    exc,
                )

        # Generic JS dialog recovery (alert/confirm/prompt).
        try:
            dialog_result = await playwright.call_tool(
                "browser_handle_dialog", {"accept": True}
            )
            dialog_error = self._extract_playwright_error(dialog_result)
            if dialog_error:
                logger.warning(
                    "[BROWSER] browser_handle_dialog modal recovery returned error: %s",
                    dialog_error,
                )
                return None
            if dialog_result.get("success", True):
                logger.info("[BROWSER] Recovered modal state via browser_handle_dialog")
                return {
                    "success": True,
                    "result": dialog_result,
                    "modal_recovery": "browser_handle_dialog",
                }
        except Exception as exc:
            logger.warning(
                "[BROWSER] browser_handle_dialog modal recovery failed: %s", exc
            )

        return None


# Convenience function for simple usage
async def browser_control(
    task: str,
    on_step: Optional[Callable] = None,
    context: Optional[dict] = None,
    max_steps: int = 75,
    model: str = "x-ai/grok-4.1-fast",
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
