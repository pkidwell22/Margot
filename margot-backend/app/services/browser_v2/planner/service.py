"""
Planner service for Browser Agent v2.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
import logging
from typing import Any, Dict, List, Optional, Tuple

from pydantic import ValidationError

from app.config import settings
from app.services.llm_service import get_llm_service
from app.services.browser_v2.core.plan import TaskPlan, PlanStep
from app.services.browser_v2.core.types import Selector
from app.services.browser_v2.core.state import BrowserState
from app.services.browser_v2.planner.schema import PlannerOutput, planner_json_schema
from app.services.browser_v2.telemetry.tracer import BrowserTraceLogger

logger = logging.getLogger(__name__)


@dataclass
class PlannerConfig:
    model: str = settings.browser_model
    temperature: float = 0.1
    max_steps: int = 10
    max_tokens: int = 900


class BrowserPlanner:
    """LLM-based planner for browser tasks."""

    def __init__(
        self,
        config: Optional[PlannerConfig] = None,
        model_router=None,
        domain: Optional[str] = None,
        tracer: Optional[BrowserTraceLogger] = None,
    ):
        self.config = config or PlannerConfig()
        self.llm = get_llm_service()
        self.model_router = model_router
        self.domain = domain
        self.tracer = tracer

    async def create_plan(
        self,
        task: str,
        state: Optional[BrowserState] = None,
        skill_context: Optional[str] = None,
        blocking_reason: Optional[str] = None,
        context_keys: Optional[List[str]] = None,
    ) -> TaskPlan:
        """Create a TaskPlan for a given browser task.

        Args:
            task: User task description.
            state: Current browser state if available.
            skill_context: Skill content relevant to the task.
            blocking_reason: Optional reason for replanning (login wall, consent, etc).
        """
        prompt = self._build_prompt(
            task, state, skill_context, blocking_reason, context_keys
        )

        model = self.config.model
        if self.model_router:
            model = self.model_router.resolve("planner", self.domain)

        response_format = self._build_response_format()
        content = ""
        repair_output = None
        parse_error = None
        tool_call_args = None

        tool_schema = self._build_tool_schema()
        try:
            tool_response = await self._complete_with_fallback(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                tools=[tool_schema],
                tool_choice="required",
            )
            content = (
                tool_response.get("content", "")
                if isinstance(tool_response, dict)
                else str(tool_response)
            )
            tool_call_args = self._extract_tool_call_args(
                tool_response.get("tool_calls")
            )
            if tool_call_args is not None:
                validated = PlannerOutput.model_validate(tool_call_args)
                self._record_planner_debug(
                    model=model,
                    raw_output=content,
                    repair_output=None,
                    parse_error=None,
                    tool_call_args=tool_call_args,
                )
                return self._plan_from_json(task, validated.model_dump())
            parse_error = "Tool call missing or invalid"
        except Exception as exc:  # noqa: BLE001
            parse_error = str(exc)

        try:
            response = await self._complete_with_fallback(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                response_format=response_format,
            )
        except RuntimeError as exc:
            logger.warning(
                "[BROWSER_PLANNER] response_format rejected, retrying without JSON mode"
            )
            parse_error = str(exc)
            response_format = None
            response = await self._complete_with_fallback(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )

        content = (
            response.get("content", "") if isinstance(response, dict) else str(response)
        )
        try:
            data = self._parse_json(content)
            validated = PlannerOutput.model_validate(data)
            self._record_planner_debug(
                model=model,
                raw_output=content,
                repair_output=None,
                parse_error=parse_error,
                tool_call_args=tool_call_args,
            )
            return self._plan_from_json(task, validated.model_dump())
        except Exception as exc:  # noqa: BLE001
            parse_error = str(exc)
            logger.warning(
                "[BROWSER_PLANNER] Invalid JSON from planner, attempting repair"
            )
            logger.debug(f"[BROWSER_PLANNER] Raw output (truncated): {content[:800]}")
            repaired, repair_output = await self._repair_plan_json(
                content, response_format, model
            )
            if repaired is not None:
                try:
                    validated = PlannerOutput.model_validate(repaired)
                    self._record_planner_debug(
                        model=model,
                        raw_output=content,
                        repair_output=repair_output,
                        parse_error=parse_error,
                        tool_call_args=tool_call_args,
                    )
                    return self._plan_from_json(task, validated.model_dump())
                except ValidationError as repair_exc:
                    parse_error = f"Repair validation failed: {repair_exc}"
            self._record_planner_debug(
                model=model,
                raw_output=content,
                repair_output=repair_output,
                parse_error=parse_error,
                tool_call_args=tool_call_args,
            )
            logger.error(f"[BROWSER_PLANNER] Planner repair failed: {parse_error}")
            raise ValueError("Planner output was not valid JSON after repair") from exc

    def _build_prompt(
        self,
        task: str,
        state: Optional[BrowserState],
        skill_context: Optional[str],
        blocking_reason: Optional[str],
        context_keys: Optional[List[str]],
    ) -> str:
        """Build the planner prompt."""
        state_section = ""
        if state:
            state_section = (
                f"\nCURRENT STATE:\nURL: {state.url}\nTabs: {state.tab_count()}\n"
            )

        blocking_section = ""
        if blocking_reason:
            blocking_section = (
                "\nBLOCKING CONDITION:\n"
                f"{blocking_reason}\n"
                "You may add steps required for success (login/consent/permission).\n"
            )

        skill_section = ""
        if skill_context:
            snippet = skill_context[:2000]
            skill_section = f"\nSKILL CONTEXT:\n{snippet}\n"

        context_section = ""
        if context_keys:
            context_section = (
                "\nCONTEXT KEYS:\n"
                f"{', '.join(context_keys)}\n"
                "Use placeholders like {{user_name}} or params.context_key for user data.\n"
            )

        return f"""You are a browser task planner.

Create a short plan (3-10 steps) to complete the task. Each step must include explicit success criteria.
Do NOT add unrequested extras. If already on the target page, skip navigation.
If a blocking condition is present, add only the minimal steps required to unblock.
Do NOT include long free-text (cover letters or multi-line text).
Use placeholders or params.context_key for user data.
Limit any string param to <120 chars.

TASK: {task}
{state_section}{blocking_section}{skill_section}{context_section}

Return JSON only with this shape:
{{
  "steps": [
    {{
      "id": "step-1",
      "action": "navigate|click|type|press_key|wait|verify|select_option",
      "params": {{ }},
      "selector": {{"ref": "e5"}} ,
      "success_criteria": "How to verify this step worked",
      "required": true,
      "retries": 2
    }}
  ]
}}

Selector rules:
- Prefer "ref" if available.
- Otherwise use role+name ("role": "button", "name": "Search")
- Use css only as a last resort.

Return JSON only.
"""

    async def _complete_with_fallback(self, model: str, **kwargs):
        """Call completion with configured browser fallback model."""
        try:
            return await self.llm.get_completion(model=model, **kwargs)
        except Exception as primary_exc:
            fallback_model = settings.browser_model_fallback
            if fallback_model and fallback_model != model:
                logger.warning(
                    "[BROWSER_PLANNER] Primary model failed (%s): %s. Retrying with fallback %s",
                    model,
                    primary_exc,
                    fallback_model,
                )
                return await self.llm.get_completion(model=fallback_model, **kwargs)
            raise

    async def _repair_plan_json(
        self,
        raw_output: str,
        response_format: Optional[dict],
        model: Optional[str] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Attempt to repair invalid JSON planner output using the LLM."""
        prompt = f"""Rewrite the following output into VALID JSON only.

The JSON must match this shape:
{{
  "steps": [
    {{
      "id": "step-1",
      "action": "navigate|click|type|press_key|wait|verify|select_option",
      "params": {{}},
      "selector": {{"ref": "e5"}},
      "success_criteria": "How to verify this step worked",
      "required": true,
      "retries": 2
    }}
  ]
}}

Output ONLY valid JSON, no commentary.

RAW OUTPUT:
{raw_output}
"""
        try:
            response = await self._complete_with_fallback(
                messages=[{"role": "user", "content": prompt}],
                model=model or self.config.model,
                temperature=0.0,
                max_tokens=self.config.max_tokens,
                response_format=response_format,
            )
            content = (
                response.get("content", "")
                if isinstance(response, dict)
                else str(response)
            )
            return self._parse_json(content), content
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"[BROWSER_PLANNER] Repair failed: {exc}")
            return None, None

    def _fallback_plan(self, task: str) -> TaskPlan:
        """Fallback plan when parsing fails."""
        task_lower = task.lower()
        if "linkedin" in task_lower:
            url = "https://www.linkedin.com/jobs/"
            success = "jobs"
        elif "drive" in task_lower or "sheets" in task_lower:
            url = "https://drive.google.com/drive/my-drive"
            success = "Drive"
        else:
            url = "https://www.google.com/"
            success = "Google"

        step = PlanStep(
            step_id="fallback_navigate",
            action="navigate",
            params={"url": url},
            success_criteria=success,
            required=True,
        )
        return TaskPlan(goal=task, steps=[step])

    def _parse_json(self, content: str) -> Dict[str, Any]:
        """Parse JSON from LLM output with fallback extraction."""
        last_error = None
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            last_error = exc

        stripped = self._strip_markdown(content)
        try:
            return json.loads(stripped)
        except json.JSONDecodeError as exc:
            last_error = exc

        extracted = self._extract_balanced_json(stripped)
        if extracted:
            try:
                return json.loads(extracted)
            except json.JSONDecodeError as exc:
                last_error = exc

        if last_error:
            raise ValueError(
                f"Planner output was not valid JSON (line {last_error.lineno} column {last_error.colno})"
            )
        raise ValueError("Planner output was not valid JSON")

    @staticmethod
    def _strip_markdown(content: str) -> str:
        if "```" not in content:
            return content.strip()
        parts = content.split("```")
        if len(parts) >= 2:
            candidate = parts[1].strip()
            if candidate.lower().startswith("json"):
                candidate = candidate[4:].strip()
            return candidate
        return content.strip()

    @staticmethod
    def _extract_balanced_json(content: str) -> Optional[str]:
        start = content.find("{")
        if start == -1:
            return None
        depth = 0
        in_string = False
        escape = False
        for idx in range(start, len(content)):
            ch = content[idx]
            if in_string:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_string = False
                continue

            if ch == '"':
                in_string = True
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return content[start : idx + 1]
        return None

    @staticmethod
    def _build_response_format() -> Dict[str, Any]:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": "browser_plan",
                "schema": planner_json_schema(),
            },
        }

    @staticmethod
    def _build_tool_schema() -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": "browser_plan",
                "description": "Return the browser task plan.",
                "parameters": planner_json_schema(),
            },
        }

    def _extract_tool_call_args(
        self, tool_calls: Optional[list]
    ) -> Optional[Dict[str, Any]]:
        if not tool_calls:
            return None
        first = tool_calls[0]
        function = (
            first.function if hasattr(first, "function") else first.get("function")
        )
        if not function:
            return None
        name = function.name if hasattr(function, "name") else function.get("name")
        if name != "browser_plan":
            return None
        arguments = (
            function.arguments
            if hasattr(function, "arguments")
            else function.get("arguments")
        )
        if arguments is None:
            return None
        if isinstance(arguments, dict):
            return arguments
        if isinstance(arguments, str):
            try:
                return json.loads(arguments)
            except json.JSONDecodeError:
                return self._parse_json(arguments)
        return None

    def _record_planner_debug(
        self,
        model: str,
        raw_output: Optional[str],
        repair_output: Optional[str],
        parse_error: Optional[str],
        tool_call_args: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not self.tracer:
            return
        self.tracer.set_planner_debug(
            {
                "model": model,
                "temperature": self.config.temperature,
                "max_tokens": self.config.max_tokens,
                "raw_output": raw_output or "",
                "repair_output": repair_output or "",
                "parse_error": parse_error or "",
                "tool_call_args": tool_call_args or {},
            }
        )

    def _plan_from_json(self, task: str, data: Dict[str, Any]) -> TaskPlan:
        steps_raw = data.get("steps") or []
        if not isinstance(steps_raw, list) or not steps_raw:
            raise ValueError("Planner returned no steps")

        steps: List[PlanStep] = []
        for raw in steps_raw[: self.config.max_steps]:
            if not isinstance(raw, dict):
                continue

            action = raw.get("action") or raw.get("type")
            if not action:
                continue

            selector = None
            selector_data = raw.get("selector")
            if isinstance(selector_data, dict):
                selector = Selector(
                    ref=selector_data.get("ref"),
                    role=selector_data.get("role"),
                    name=selector_data.get("name"),
                    css=selector_data.get("css"),
                )
            else:
                if (
                    raw.get("ref")
                    or raw.get("role")
                    or raw.get("name")
                    or raw.get("css")
                ):
                    selector = Selector(
                        ref=raw.get("ref"),
                        role=raw.get("role"),
                        name=raw.get("name"),
                        css=raw.get("css"),
                    )

            required = bool(raw.get("required", True))
            if "required_for_success" in raw:
                required = bool(raw.get("required_for_success"))

            step = PlanStep(
                step_id=raw.get("id") or f"step-{uuid.uuid4().hex[:8]}",
                action=action,
                params=raw.get("params") or {},
                selector=selector,
                expected_state=raw.get("expected_state"),
                success_criteria=raw.get("success_criteria"),
                retries=int(raw.get("retries", 2)),
                required=required,
                gated=bool(raw.get("gated", False)),
                description=raw.get("description"),
            )
            steps.append(step)

        if not steps:
            raise ValueError("Planner produced no usable steps")

        return TaskPlan(goal=task, steps=steps)
