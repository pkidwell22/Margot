"""
LOBSTER2-008: Upwork Adapter v1 — Deterministic state machine.

Six fixed checkpoints executed in order with structured blocker
detection mapped to the canonical 004 failure taxonomy. Gated behind
``settings.enable_upwork_adapter`` (default off).
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from app.services.browser_control.failure_taxonomy import (
    FailureCode,
    FailureOrigin,
    RetryClass,
    FailureEnvelope,
    detect_form_validation_in_snapshot,
    _MESSAGES,
)
from app.services.browser_control.trace_collector import (
    Lobster2TraceCollector,
    TraceStep,
    TraceVerification,
)

logger = logging.getLogger(__name__)


# ── Checkpoint enum & ordering ───────────────────────────────────────────────


class UpworkCheckpoint(str, Enum):
    open_search_results = "open_search_results"
    open_job_detail = "open_job_detail"
    verify_apply_cta = "verify_apply_cta"
    open_proposal_form = "open_proposal_form"
    fill_required_fields = "fill_required_fields"
    submit_or_block = "submit_or_block"


CHECKPOINT_ORDER: List[UpworkCheckpoint] = [
    UpworkCheckpoint.open_search_results,
    UpworkCheckpoint.open_job_detail,
    UpworkCheckpoint.verify_apply_cta,
    UpworkCheckpoint.open_proposal_form,
    UpworkCheckpoint.fill_required_fields,
    UpworkCheckpoint.submit_or_block,
]


# ── Dataclasses ──────────────────────────────────────────────────────────────


@dataclass
class CheckpointResult:
    adapter: str
    checkpoint: str
    status: str  # "passed" | "failed"
    timestamp: str
    details: str
    # Internal-only fields (not in to_dict)
    url: str = ""
    failure_envelope: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Return exactly the 5 canonical keys per contract."""
        return {
            "adapter": self.adapter,
            "checkpoint": self.checkpoint,
            "status": self.status,
            "timestamp": self.timestamp,
            "details": self.details,
        }


@dataclass
class UpworkAdapterResult:
    success: bool
    completed_checkpoints: List[str]
    total_checkpoints: int
    elapsed_seconds: float
    summary: str
    details: List[Dict[str, Any]]
    failure_reason: Optional[str] = None
    failure_envelope: Optional[Dict[str, Any]] = None


# ── Blocker detection (module-level, unit-testable) ──────────────────────────

_AUTH_WALL_PATTERN = re.compile(
    r"log\s*in|sign\s*in|sign\s*up|create.?account|password|forgot.?password|join.?upwork",
    re.IGNORECASE,
)

_CAPTCHA_PATTERN = re.compile(
    r"captcha|recaptcha|verify.?you.?are.?human|security.?check|unusual.?activity|cloudflare",
    re.IGNORECASE,
)

_PERMISSION_PATTERN = re.compile(
    r"connects.?required|not.?enough.?connects|buy.?connects|"
    r"you.?need.?\d+.?connects|insufficient.?connects|reached.?your.?limit",
    re.IGNORECASE,
)


def _now_iso() -> str:
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _build_envelope(
    code: FailureCode,
    retriable: bool,
    retry_class: RetryClass,
    origin: FailureOrigin,
    checkpoint: str,
    raw_reason: Optional[str] = None,
) -> Dict[str, Any]:
    return FailureEnvelope(
        code=code,
        retriable=retriable,
        retry_class=retry_class,
        failure_origin=origin,
        message=_MESSAGES[code],
        checkpoint=checkpoint,
        raw_reason=raw_reason,
    ).to_dict()


def detect_upwork_auth_wall(snapshot: str, url: str) -> Optional[Dict[str, Any]]:
    """Detect login/auth wall in page snapshot or URL."""
    url_lower = (url or "").lower()
    if "/login" in url_lower or "/account-security" in url_lower:
        return _build_envelope(
            FailureCode.auth_required,
            False,
            RetryClass.no_retry,
            FailureOrigin.site_ui,
            checkpoint="",
            raw_reason="auth_url_detected",
        )
    if _AUTH_WALL_PATTERN.search(snapshot or ""):
        return _build_envelope(
            FailureCode.auth_required,
            False,
            RetryClass.no_retry,
            FailureOrigin.site_ui,
            checkpoint="",
            raw_reason="auth_wall_snapshot",
        )
    return None


def detect_upwork_captcha(snapshot: str, url: str) -> Optional[Dict[str, Any]]:
    """Detect captcha/bot challenge in page snapshot."""
    if _CAPTCHA_PATTERN.search(snapshot or ""):
        return _build_envelope(
            FailureCode.captcha_blocked,
            False,
            RetryClass.no_retry,
            FailureOrigin.site_ui,
            checkpoint="",
            raw_reason="captcha_detected",
        )
    return None


def detect_upwork_permission_block(
    snapshot: str,
) -> Optional[Dict[str, Any]]:
    """Detect insufficient Connects or account limit."""
    if _PERMISSION_PATTERN.search(snapshot or ""):
        return _build_envelope(
            FailureCode.permission_blocked,
            False,
            RetryClass.no_retry,
            FailureOrigin.site_ui,
            checkpoint="",
            raw_reason="connects_insufficient",
        )
    return None


def detect_upwork_blocker(snapshot: str, url: str) -> Optional[Dict[str, Any]]:
    """Run all blocker detectors in priority order: auth → captcha → permission."""
    return (
        detect_upwork_auth_wall(snapshot, url)
        or detect_upwork_captcha(snapshot, url)
        or detect_upwork_permission_block(snapshot)
    )


# ── UpworkAdapter ────────────────────────────────────────────────────────────


class UpworkAdapter:
    """Deterministic state machine for Upwork proposal submission."""

    ADAPTER_NAME = "upwork_v1"

    def __init__(
        self,
        playwright: Any,
        trace_collector: Optional[Lobster2TraceCollector] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        self.playwright = playwright
        self.trace_collector = trace_collector
        self.context = context or {}
        self.checkpoint_results: List[CheckpointResult] = []
        self.start_time: float = 0.0
        self._current_url: str = ""
        self._current_snapshot: str = ""
        self._direct_job_mode: bool = False

    # ── Page helpers ─────────────────────────────────────────────────────

    async def _capture_state(self) -> Dict[str, Any]:
        """Capture current page snapshot and URL."""
        snapshot_result = {}
        tab_result = {}
        try:
            snapshot_result = await self.playwright.call_tool("browser_snapshot", {})
        except Exception as exc:
            logger.warning("[UPWORK] Snapshot capture failed: %s", exc)

        try:
            tab_result = await self.playwright.call_tool("browser_tab_list", {})
        except Exception as exc:
            logger.warning("[UPWORK] Tab list capture failed: %s", exc)

        # Newer Playwright MCP deployments expose browser_tabs(action=list)
        if not (
            isinstance(tab_result, dict)
            and tab_result.get("success", True)
            and tab_result.get("content")
        ):
            try:
                tab_result = await self.playwright.call_tool(
                    "browser_tabs", {"action": "list"}
                )
            except Exception:
                pass

        self._current_snapshot = ""
        if isinstance(snapshot_result, dict):
            self._current_snapshot = snapshot_result.get("content", "")

        self._current_url = ""
        if isinstance(tab_result, dict):
            tab_content = tab_result.get("content", "")
            urls = re.findall(r"https?://[^\s'\"\]>]+", tab_content)
            if urls:
                upwork_urls = [u for u in urls if "upwork.com" in u.lower()]
                self._current_url = upwork_urls[0] if upwork_urls else urls[0]

        return {"snapshot": self._current_snapshot, "url": self._current_url}

    async def _navigate(self, url: str) -> bool:
        """Navigate to URL. Returns True on success."""
        try:
            result = await self.playwright.call_tool("browser_navigate", {"url": url})
            if isinstance(result, dict) and result.get("success", True):
                return True
            return False
        except Exception as exc:
            logger.warning("[UPWORK] Navigate failed: %s", exc)
            return False

    async def _click_by_text(self, text: str) -> bool:
        """Find element by text in snapshot and click it."""
        try:
            snapshot_result = await self.playwright.call_tool("browser_snapshot", {})
            snapshot = ""
            if isinstance(snapshot_result, dict):
                snapshot = snapshot_result.get("content", "")

            ref_match = re.search(
                rf"\[ref=(\w+)\][^[]*{re.escape(text)}",
                snapshot,
                re.IGNORECASE,
            )
            if not ref_match:
                # Try looser match: text anywhere near a ref
                lines = snapshot.split("\n")
                for line in lines:
                    if text.lower() in line.lower():
                        ref_in_line = re.search(r"\[ref=(\w+)\]", line)
                        if ref_in_line:
                            ref_match = ref_in_line
                            break

            if not ref_match:
                return False

            ref = ref_match.group(1)
            click_result = await self.playwright.call_tool(
                "browser_click", {"ref": ref}
            )
            return isinstance(click_result, dict) and click_result.get("success", True)
        except Exception as exc:
            logger.warning("[UPWORK] Click by text failed: %s", exc)
            return False

    async def _type_into(self, ref: str, text: str) -> bool:
        """Type text into element by ref."""
        try:
            result = await self.playwright.call_tool(
                "browser_type", {"ref": ref, "text": text}
            )
            return isinstance(result, dict) and result.get("success", True)
        except Exception as exc:
            logger.warning("[UPWORK] Type into failed: %s", exc)
            return False

    async def _evaluate_js(self, script: str) -> Any:
        """Evaluate JavaScript on page."""
        try:
            result = await self.playwright.call_tool(
                "browser_evaluate", {"function": script}
            )
            return result
        except Exception as exc:
            logger.warning("[UPWORK] JS evaluate failed: %s", exc)
            return None

    async def _wait_for_condition(
        self,
        check_fn,
        timeout: float = 10.0,
        interval: float = 0.5,
    ) -> bool:
        """Poll until check_fn returns True or timeout."""
        import asyncio

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if await check_fn():
                return True
            await asyncio.sleep(interval)
        return False

    # ── Blocker check ────────────────────────────────────────────────────

    async def _check_blockers(
        self, checkpoint: UpworkCheckpoint
    ) -> Optional[Dict[str, Any]]:
        """Run blocker detection on current state. Patches checkpoint into envelope."""
        envelope = detect_upwork_blocker(self._current_snapshot, self._current_url)
        if envelope:
            envelope["checkpoint"] = f"upwork:{checkpoint.value}"
        return envelope

    # ── Telemetry ────────────────────────────────────────────────────────

    def _emit_checkpoint_event(self, result: CheckpointResult, elapsed_ms: int) -> None:
        """Emit structured checkpoint log event."""
        event = {
            "event": "browser.upwork.checkpoint",
            **result.to_dict(),
            "elapsed_ms": elapsed_ms,
            "url": result.url,
            "domain": "upwork.com",
        }
        logger.info("[UPWORK_CHECKPOINT] %s", json.dumps(event))

    def _emit_blocker_event(
        self,
        checkpoint: UpworkCheckpoint,
        envelope: Dict[str, Any],
    ) -> None:
        """Emit structured blocker log event."""
        blocker_type = envelope.get("code", "unknown")
        event = {
            "event": "browser.upwork.blocker",
            "adapter": self.ADAPTER_NAME,
            "checkpoint": checkpoint.value,
            "blocker_type": blocker_type,
            "handoff": blocker_type == "captcha_blocked",
            "timestamp": _now_iso(),
            "details": envelope.get("message", ""),
            "failure_envelope": envelope,
        }
        logger.info("[UPWORK_BLOCKER] %s", json.dumps(event))

    # ── Trace integration ────────────────────────────────────────────────

    def _record_checkpoint_trace(
        self,
        checkpoint: UpworkCheckpoint,
        result: CheckpointResult,
        elapsed_ms: int,
    ) -> None:
        """Record TraceStep + TraceVerification for this checkpoint."""
        if self.trace_collector is None:
            return

        iteration = len(self.checkpoint_results)
        self.trace_collector.record_step(
            TraceStep(
                iteration=iteration,
                loop_name=f"upwork:{checkpoint.value}",
                cycle=0,
                action="checkpoint_verify",
                params={"checkpoint": checkpoint.value},
                recorded_flow_active="",
                result_success=result.status == "passed",
                result_detail=result.details,
                url=result.url,
                timestamp=result.timestamp,
                elapsed_ms=elapsed_ms,
            )
        )
        self.trace_collector.record_verification(
            TraceVerification(
                iteration=iteration,
                loop_name=f"upwork:{checkpoint.value}",
                check_type=f"upwork:{checkpoint.value}",
                passed=result.status == "passed",
                detail=result.details,
                timestamp=result.timestamp,
            )
        )

    # ── Search query extraction ──────────────────────────────────────────

    @staticmethod
    def _extract_search_query(task: str) -> str:
        """Extract search query from task text."""
        task_lower = (task or "").lower()
        # "apply to <query> jobs on upwork"
        match = re.search(
            r"(?:apply to|search for|find)\s+(.+?)\s+(?:jobs?|positions?|roles?)\s+(?:on\s+)?upwork",
            task_lower,
        )
        if match:
            return match.group(1).strip()
        # "upwork ... <query> jobs"
        match = re.search(
            r"upwork\s+.*?(?:for|find|search|apply)\s+(.+?)(?:\s+jobs?|\s*$)",
            task_lower,
        )
        if match:
            return match.group(1).strip()
        return "developer"

    @staticmethod
    def _extract_direct_job_url(
        task: str, context: Optional[Dict[str, Any]]
    ) -> Optional[str]:
        """Extract a direct Upwork job/proposal URL from context or task text."""
        if isinstance(context, dict):
            for key in ("job_url", "apply_url", "upwork_job_url", "url"):
                value = context.get(key)
                if isinstance(value, str) and "upwork.com" in value.lower():
                    return value.strip()

        text = task or ""
        matches = re.findall(r"https?://[^\s'\"\]>]+", text)
        for url in matches:
            lowered = url.lower()
            if "upwork.com" not in lowered:
                continue
            if any(
                seg in lowered for seg in ("/jobs/~", "/job/", "/ab/proposals/job/")
            ):
                return url.strip()
        return None

    @staticmethod
    def _looks_like_job_detail(url: str, snapshot: str) -> bool:
        """Best-effort check for Upwork job detail/proposal context."""
        url_lower = (url or "").lower()
        if any(seg in url_lower for seg in ("/jobs/~", "/job/", "/ab/proposals/job/")):
            return True

        snapshot_lower = (snapshot or "").lower()
        return any(
            marker in snapshot_lower
            for marker in (
                "submit a proposal",
                "apply now",
                "about the client",
                "job details",
                "proposal",
            )
        )

    # ── Checkpoint implementations ───────────────────────────────────────

    async def _checkpoint_open_search_results(
        self, query: str, direct_job_url: Optional[str] = None
    ) -> CheckpointResult:
        """Navigate to Upwork job search and verify listings present."""
        from urllib.parse import quote

        target_url = (
            direct_job_url
            or f"https://www.upwork.com/nx/search/jobs/?q={quote(query)}&sort=recency"
        )
        nav_ok = await self._navigate(target_url)
        if not nav_ok:
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.open_search_results.value,
                status="failed",
                timestamp=_now_iso(),
                details="Navigation to target Upwork page failed",
                url=self._current_url,
            )

        await self._capture_state()
        if direct_job_url:
            if self._looks_like_job_detail(self._current_url, self._current_snapshot):
                self._direct_job_mode = True
                return CheckpointResult(
                    adapter=self.ADAPTER_NAME,
                    checkpoint=UpworkCheckpoint.open_search_results.value,
                    status="passed",
                    timestamp=_now_iso(),
                    details="Direct Upwork job URL loaded",
                    url=self._current_url,
                )

            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.open_search_results.value,
                status="failed",
                timestamp=_now_iso(),
                details="Direct job URL did not load expected Upwork job page",
                url=self._current_url,
                failure_envelope=_build_envelope(
                    FailureCode.ui_not_found,
                    True,
                    RetryClass.bounded_retry,
                    FailureOrigin.site_ui,
                    checkpoint=f"upwork:{UpworkCheckpoint.open_search_results.value}",
                    raw_reason="direct_job_url_not_loaded",
                ),
            )

        snapshot_lower = self._current_snapshot.lower()
        has_results = (
            "results found" in snapshot_lower
            or "job" in snapshot_lower
            or "/jobs/" in self._current_url.lower()
        )
        url_ok = "upwork.com" in self._current_url.lower()

        if has_results and url_ok:
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.open_search_results.value,
                status="passed",
                timestamp=_now_iso(),
                details="Search results page loaded with job listings",
                url=self._current_url,
            )

        return CheckpointResult(
            adapter=self.ADAPTER_NAME,
            checkpoint=UpworkCheckpoint.open_search_results.value,
            status="failed",
            timestamp=_now_iso(),
            details="Search results not found or URL mismatch",
            url=self._current_url,
            failure_envelope=_build_envelope(
                FailureCode.ui_not_found,
                True,
                RetryClass.bounded_retry,
                FailureOrigin.site_ui,
                checkpoint=f"upwork:{UpworkCheckpoint.open_search_results.value}",
                raw_reason="search_results_not_found",
            ),
        )

    async def _checkpoint_open_job_detail(self) -> CheckpointResult:
        """Click first job tile and verify job detail page."""
        await self._capture_state()
        if self._direct_job_mode and self._looks_like_job_detail(
            self._current_url, self._current_snapshot
        ):
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.open_job_detail.value,
                status="passed",
                timestamp=_now_iso(),
                details="Direct job detail already open",
                url=self._current_url,
            )

        clicked = await self._click_by_text("job")
        if not clicked:
            # Try broader click on first listing
            clicked = await self._click_by_text("hourly")
            if not clicked:
                clicked = await self._click_by_text("Fixed-price")

        await self._capture_state()
        url_lower = self._current_url.lower()
        has_detail = "/jobs/~" in url_lower or "/job/" in url_lower
        snapshot_has_desc = any(
            kw in self._current_snapshot.lower()
            for kw in ("description", "budget", "hourly", "skills", "about the client")
        )

        if has_detail or snapshot_has_desc:
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.open_job_detail.value,
                status="passed",
                timestamp=_now_iso(),
                details="Job detail page loaded with description visible",
                url=self._current_url,
            )

        return CheckpointResult(
            adapter=self.ADAPTER_NAME,
            checkpoint=UpworkCheckpoint.open_job_detail.value,
            status="failed",
            timestamp=_now_iso(),
            details="Job detail page not found",
            url=self._current_url,
            failure_envelope=_build_envelope(
                FailureCode.ui_not_found,
                True,
                RetryClass.bounded_retry,
                FailureOrigin.site_ui,
                checkpoint=f"upwork:{UpworkCheckpoint.open_job_detail.value}",
                raw_reason="job_detail_not_found",
            ),
        )

    async def _checkpoint_verify_apply_cta(self) -> CheckpointResult:
        """Check snapshot for Submit a Proposal or Apply Now text."""
        await self._capture_state()
        snapshot_lower = self._current_snapshot.lower()
        has_cta = "submit a proposal" in snapshot_lower or "apply now" in snapshot_lower

        if has_cta:
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.verify_apply_cta.value,
                status="passed",
                timestamp=_now_iso(),
                details="Apply CTA found on page",
                url=self._current_url,
            )

        return CheckpointResult(
            adapter=self.ADAPTER_NAME,
            checkpoint=UpworkCheckpoint.verify_apply_cta.value,
            status="failed",
            timestamp=_now_iso(),
            details="CTA not found",
            url=self._current_url,
            failure_envelope=_build_envelope(
                FailureCode.ui_not_found,
                True,
                RetryClass.bounded_retry,
                FailureOrigin.site_ui,
                checkpoint=f"upwork:{UpworkCheckpoint.verify_apply_cta.value}",
                raw_reason="cta_not_found",
            ),
        )

    async def _checkpoint_open_proposal_form(self) -> CheckpointResult:
        """Click CTA and verify proposal form is visible."""
        clicked = await self._click_by_text("Submit a Proposal")
        if not clicked:
            clicked = await self._click_by_text("Apply Now")

        await self._capture_state()

        # Post-click blocker check (CTA click may redirect to login/captcha)
        blocker = detect_upwork_blocker(self._current_snapshot, self._current_url)
        if blocker:
            blocker["checkpoint"] = (
                f"upwork:{UpworkCheckpoint.open_proposal_form.value}"
            )
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.open_proposal_form.value,
                status="failed",
                timestamp=_now_iso(),
                details="Blocker detected after clicking CTA",
                url=self._current_url,
                failure_envelope=blocker,
            )

        snapshot_lower = self._current_snapshot.lower()
        has_form = (
            "cover letter" in snapshot_lower or "proposal" in snapshot_lower
        ) and (
            "rate" in snapshot_lower
            or "amount" in snapshot_lower
            or "bid" in snapshot_lower
        )

        if has_form:
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.open_proposal_form.value,
                status="passed",
                timestamp=_now_iso(),
                details="Proposal form loaded with cover letter and rate fields visible",
                url=self._current_url,
            )

        return CheckpointResult(
            adapter=self.ADAPTER_NAME,
            checkpoint=UpworkCheckpoint.open_proposal_form.value,
            status="failed",
            timestamp=_now_iso(),
            details="Proposal form not found after clicking CTA",
            url=self._current_url,
            failure_envelope=_build_envelope(
                FailureCode.ui_not_found,
                True,
                RetryClass.bounded_retry,
                FailureOrigin.site_ui,
                checkpoint=f"upwork:{UpworkCheckpoint.open_proposal_form.value}",
                raw_reason="proposal_form_not_found",
            ),
        )

    async def _checkpoint_fill_required_fields(self) -> CheckpointResult:
        """Fill cover letter and rate fields."""
        cover_letter = self.context.get("cover_letter", "")
        hourly_rate = self.context.get("hourly_rate", "")

        # Find and fill cover letter
        snapshot_result = await self.playwright.call_tool("browser_snapshot", {})
        snapshot = ""
        if isinstance(snapshot_result, dict):
            snapshot = snapshot_result.get("content", "")

        # Find cover letter textarea ref
        cl_ref = None
        for pattern in [
            r"\[ref=(\w+)\][^[]*(?:cover letter|textarea)",
            r"\[ref=(\w+)\][^[]*(?:proposal|message)",
        ]:
            match = re.search(pattern, snapshot, re.IGNORECASE)
            if match:
                cl_ref = match.group(1)
                break

        if cl_ref and cover_letter:
            await self._type_into(cl_ref, cover_letter)

        # Find rate input ref
        rate_ref = None
        for pattern in [
            r"\[ref=(\w+)\][^[]*(?:rate|amount|bid|hour)",
            r"\[ref=(\w+)\][^[]*(?:\$|per hour)",
        ]:
            match = re.search(pattern, snapshot, re.IGNORECASE)
            if match:
                rate_ref = match.group(1)
                break

        if rate_ref and hourly_rate:
            await self._type_into(rate_ref, str(hourly_rate))

        # Guard: fail if nothing was actually filled
        filled_cover = bool(cl_ref and cover_letter)
        filled_rate = bool(rate_ref and hourly_rate)
        if not filled_cover and not filled_rate:
            reason_parts = []
            if not cl_ref:
                reason_parts.append("cover_letter_ref_not_found")
            elif not cover_letter:
                reason_parts.append("cover_letter_empty_in_context")
            if not rate_ref:
                reason_parts.append("rate_ref_not_found")
            elif not hourly_rate:
                reason_parts.append("hourly_rate_empty_in_context")
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.fill_required_fields.value,
                status="failed",
                timestamp=_now_iso(),
                details=f"No fields were filled: {', '.join(reason_parts)}",
                url=self._current_url,
                failure_envelope=_build_envelope(
                    FailureCode.ui_not_found,
                    True,
                    RetryClass.bounded_retry,
                    FailureOrigin.site_ui,
                    checkpoint=f"upwork:{UpworkCheckpoint.fill_required_fields.value}",
                    raw_reason=";".join(reason_parts),
                ),
            )

        # Re-capture and check for validation errors
        await self._capture_state()
        if detect_form_validation_in_snapshot(self._current_snapshot):
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.fill_required_fields.value,
                status="failed",
                timestamp=_now_iso(),
                details="Form validation error detected after filling fields",
                url=self._current_url,
                failure_envelope=_build_envelope(
                    FailureCode.form_validation_blocked,
                    True,
                    RetryClass.bounded_retry,
                    FailureOrigin.site_ui,
                    checkpoint=f"upwork:{UpworkCheckpoint.fill_required_fields.value}",
                    raw_reason="form_validation_error",
                ),
            )

        return CheckpointResult(
            adapter=self.ADAPTER_NAME,
            checkpoint=UpworkCheckpoint.fill_required_fields.value,
            status="passed",
            timestamp=_now_iso(),
            details="Required fields filled successfully",
            url=self._current_url,
        )

    async def _checkpoint_submit_or_block(self) -> CheckpointResult:
        """Click submit and verify confirmation."""
        clicked = await self._click_by_text("Submit")
        if not clicked:
            clicked = await self._click_by_text("Send")

        await self._capture_state()
        snapshot_lower = self._current_snapshot.lower()

        # Check for confirmation
        confirmed = (
            "proposal submitted" in snapshot_lower
            or "your proposal was submitted" in snapshot_lower
            or "successfully submitted" in snapshot_lower
        )

        if confirmed:
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.submit_or_block.value,
                status="passed",
                timestamp=_now_iso(),
                details="Proposal submitted successfully",
                url=self._current_url,
            )

        # Check for form validation
        if detect_form_validation_in_snapshot(self._current_snapshot):
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.submit_or_block.value,
                status="failed",
                timestamp=_now_iso(),
                details="Form validation blocked submission",
                url=self._current_url,
                failure_envelope=_build_envelope(
                    FailureCode.form_validation_blocked,
                    True,
                    RetryClass.bounded_retry,
                    FailureOrigin.site_ui,
                    checkpoint=f"upwork:{UpworkCheckpoint.submit_or_block.value}",
                    raw_reason="form_validation_at_submit",
                ),
            )

        # Check for captcha / connects modal (blocker at submit time)
        blocker = detect_upwork_blocker(self._current_snapshot, self._current_url)
        if blocker:
            blocker["checkpoint"] = f"upwork:{UpworkCheckpoint.submit_or_block.value}"
            return CheckpointResult(
                adapter=self.ADAPTER_NAME,
                checkpoint=UpworkCheckpoint.submit_or_block.value,
                status="failed",
                timestamp=_now_iso(),
                details="Blocker detected at submission",
                url=self._current_url,
                failure_envelope=blocker,
            )

        return CheckpointResult(
            adapter=self.ADAPTER_NAME,
            checkpoint=UpworkCheckpoint.submit_or_block.value,
            status="failed",
            timestamp=_now_iso(),
            details="Submission confirmation not detected",
            url=self._current_url,
            failure_envelope=_build_envelope(
                FailureCode.ui_not_found,
                True,
                RetryClass.bounded_retry,
                FailureOrigin.site_ui,
                checkpoint=f"upwork:{UpworkCheckpoint.submit_or_block.value}",
                raw_reason="submit_confirmation_not_found",
            ),
        )

    # ── Main run loop ────────────────────────────────────────────────────

    async def run(self, task: str) -> UpworkAdapterResult:
        """Execute all 6 checkpoints in order."""
        self.start_time = time.monotonic()
        query = self._extract_search_query(task)
        direct_job_url = self._extract_direct_job_url(task, self.context)
        completed: List[str] = []

        checkpoint_funcs = {
            UpworkCheckpoint.open_search_results: lambda: self._checkpoint_open_search_results(
                query, direct_job_url
            ),
            UpworkCheckpoint.open_job_detail: lambda: self._checkpoint_open_job_detail(),
            UpworkCheckpoint.verify_apply_cta: lambda: self._checkpoint_verify_apply_cta(),
            UpworkCheckpoint.open_proposal_form: lambda: self._checkpoint_open_proposal_form(),
            UpworkCheckpoint.fill_required_fields: lambda: self._checkpoint_fill_required_fields(),
            UpworkCheckpoint.submit_or_block: lambda: self._checkpoint_submit_or_block(),
        }

        for checkpoint_enum in CHECKPOINT_ORDER:
            cp_start = time.monotonic()

            # Capture state before checkpoint
            await self._capture_state()

            # Check for blockers before executing checkpoint
            blocker = await self._check_blockers(checkpoint_enum)
            if blocker:
                self._emit_blocker_event(checkpoint_enum, blocker)
                if self.trace_collector is not None:
                    self.trace_collector.set_failure(blocker)
                elapsed = time.monotonic() - self.start_time
                return UpworkAdapterResult(
                    success=False,
                    completed_checkpoints=completed,
                    total_checkpoints=len(CHECKPOINT_ORDER),
                    elapsed_seconds=round(elapsed, 2),
                    summary=f"Upwork adapter failed at checkpoint {checkpoint_enum.value}",
                    details=[cr.to_dict() for cr in self.checkpoint_results],
                    failure_reason=blocker.get("message", "Blocker detected"),
                    failure_envelope=blocker,
                )

            # Execute checkpoint
            try:
                result = await checkpoint_funcs[checkpoint_enum]()
            except Exception as exc:
                logger.error(
                    "[UPWORK] Checkpoint %s raised: %s",
                    checkpoint_enum.value,
                    exc,
                )
                result = CheckpointResult(
                    adapter=self.ADAPTER_NAME,
                    checkpoint=checkpoint_enum.value,
                    status="failed",
                    timestamp=_now_iso(),
                    details=f"Exception: {exc}",
                    url=self._current_url,
                    failure_envelope=_build_envelope(
                        FailureCode.ui_not_found,
                        True,
                        RetryClass.bounded_retry,
                        FailureOrigin.browser_tool,
                        checkpoint=f"upwork:{checkpoint_enum.value}",
                        raw_reason=str(exc),
                    ),
                )

            cp_elapsed_ms = int((time.monotonic() - cp_start) * 1000)
            result.url = result.url or self._current_url

            self.checkpoint_results.append(result)
            self._record_checkpoint_trace(checkpoint_enum, result, cp_elapsed_ms)
            self._emit_checkpoint_event(result, cp_elapsed_ms)

            if result.status == "failed":
                envelope = result.failure_envelope or _build_envelope(
                    FailureCode.ui_not_found,
                    True,
                    RetryClass.bounded_retry,
                    FailureOrigin.site_ui,
                    checkpoint=f"upwork:{checkpoint_enum.value}",
                    raw_reason="checkpoint_failed",
                )
                self._emit_blocker_event(checkpoint_enum, envelope)
                elapsed = time.monotonic() - self.start_time
                return UpworkAdapterResult(
                    success=False,
                    completed_checkpoints=completed,
                    total_checkpoints=len(CHECKPOINT_ORDER),
                    elapsed_seconds=round(elapsed, 2),
                    summary=f"Upwork adapter failed at checkpoint {checkpoint_enum.value}",
                    details=[cr.to_dict() for cr in self.checkpoint_results],
                    failure_reason=result.details,
                    failure_envelope=envelope,
                )

            completed.append(checkpoint_enum.value)

        elapsed = time.monotonic() - self.start_time
        return UpworkAdapterResult(
            success=True,
            completed_checkpoints=completed,
            total_checkpoints=len(CHECKPOINT_ORDER),
            elapsed_seconds=round(elapsed, 2),
            summary=f"Upwork proposal submitted successfully ({len(completed)}/{len(CHECKPOINT_ORDER)} checkpoints passed)",
            details=[cr.to_dict() for cr in self.checkpoint_results],
        )


# ── Public entry point ───────────────────────────────────────────────────────


async def run_upwork_adapter(
    playwright: Any,
    task: str,
    trace_collector: Optional[Lobster2TraceCollector] = None,
    context: Optional[Dict[str, Any]] = None,
) -> UpworkAdapterResult:
    """Run the Upwork adapter state machine."""
    adapter = UpworkAdapter(
        playwright=playwright,
        trace_collector=trace_collector,
        context=context,
    )
    return await adapter.run(task)
