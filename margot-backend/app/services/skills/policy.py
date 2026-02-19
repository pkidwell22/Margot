"""
Skills Policy Enforcement — Shared, deterministic policy helpers.

LOBSTER2-003: Skill Capability Enforcement

Provides build_active_skill_capabilities, evaluate_tool_policy, and
log_policy_violation for use by coordinator and browser execution paths.

Policy modes:
  - monitor: log + annotate violation, allow execution
  - enforce: block execution, return structured policy error
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Active Capability Scope
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ActiveCapability:
    """A single active skill's capability scope."""
    skill_name: str
    allowed_tools: List[str]


@dataclass
class ActiveCapabilities:
    """Aggregate capability scope across all active skills."""
    capabilities: List[ActiveCapability] = field(default_factory=list)
    unrestricted: bool = False

    @property
    def effective_allowed_tools(self) -> List[str]:
        """Union of allowed_tools across all active skills, sorted deterministically."""
        if self.unrestricted:
            return []
        tools: set = set()
        for cap in self.capabilities:
            tools.update(cap.allowed_tools)
        return sorted(tools)

    @property
    def first_skill_name(self) -> str:
        """Deterministic first active skill name (sorted order)."""
        if not self.capabilities:
            return ""
        names = sorted(c.skill_name for c in self.capabilities)
        return names[0]


def build_active_skill_capabilities(
    inject_skills: Optional[List[Any]] = None,
    read_skills_meta: Optional[List[Dict[str, Any]]] = None,
) -> ActiveCapabilities:
    """
    Build the active capability scope from injected and loaded skill metadata.

    Args:
        inject_skills: List of SelectedSkill (or dicts with name/allowed_tools)
            from partitioned_skills.inject
        read_skills_meta: List of skill metadata dicts (with name/allowed_tools)
            for skills loaded via read_skill

    Returns:
        ActiveCapabilities with deterministic tool union.
        If no active skills or no non-empty allowed_tools, returns unrestricted.
    """
    capabilities: List[ActiveCapability] = []

    for source in (inject_skills or [], read_skills_meta or []):
        for skill in source:
            name = _get_attr(skill, "name", "")
            tools = _get_attr(skill, "allowed_tools", None)
            if name and tools and len(tools) > 0:
                capabilities.append(
                    ActiveCapability(
                        skill_name=name,
                        allowed_tools=sorted(set(tools)),
                    )
                )

    if not capabilities:
        return ActiveCapabilities(unrestricted=True)

    return ActiveCapabilities(capabilities=capabilities)


# ─────────────────────────────────────────────────────────────────────────────
# Policy Evaluation
# ─────────────────────────────────────────────────────────────────────────────

# Infrastructure tools always allowed regardless of policy
EXEMPT_TOOLS = frozenset({"read_skill"})


def evaluate_tool_policy(
    tool_name: str,
    mode: Literal["monitor", "enforce"],
    active_capabilities: ActiveCapabilities,
    override: bool = False,
) -> Dict[str, Any]:
    """
    Evaluate whether a tool call is allowed under the active skill policy.

    Args:
        tool_name: The tool being invoked.
        mode: Current policy mode (monitor or enforce).
        active_capabilities: The active capability scope.
        override: Future-proof explicit override flag (default False).

    Returns:
        Dict with policy evaluation result. Keys:
          - tool_name, skill_name, mode, blocked, allowed_tools
          - risk_class (low|medium|high), policy_mode, reason
    """
    # Unrestricted: no active skill capabilities restrict tools
    if active_capabilities.unrestricted:
        return _allowed_result(tool_name, mode)

    # Infrastructure tools are always exempt
    if tool_name in EXEMPT_TOOLS:
        return _allowed_result(tool_name, mode)

    # Explicit override bypasses policy
    if override:
        return _allowed_result(tool_name, mode)

    effective_tools = active_capabilities.effective_allowed_tools

    # No effective tools means unrestricted
    if not effective_tools:
        return _allowed_result(tool_name, mode)

    # Check if tool is in the allowed set
    if tool_name in effective_tools:
        return _allowed_result(tool_name, mode)

    # Violation detected
    blocked = mode == "enforce"
    risk_class = "high" if blocked else "medium"

    return {
        "tool_name": tool_name,
        "skill_name": active_capabilities.first_skill_name,
        "mode": mode,
        "blocked": blocked,
        "allowed_tools": effective_tools,
        "risk_class": risk_class,
        "policy_mode": mode,
        "reason": "tool_not_allowed",
    }


def _allowed_result(tool_name: str, mode: str) -> Dict[str, Any]:
    """Build a non-violation (allowed) policy result."""
    return {
        "tool_name": tool_name,
        "skill_name": "",
        "mode": mode,
        "blocked": False,
        "allowed_tools": [],
        "risk_class": "low",
        "policy_mode": mode,
        "reason": "",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Telemetry / Logging
# ─────────────────────────────────────────────────────────────────────────────

def log_policy_violation(
    payload: Dict[str, Any],
    runtime: str = "",
    domain: str = "",
    user_id: str = "",
) -> None:
    """
    Emit structured JSON log for a policy violation.

    Event name: skills.tool_policy_violation
    """
    event = {
        "event": "skills.tool_policy_violation",
        "tool_name": payload.get("tool_name", ""),
        "skill_name": payload.get("skill_name", ""),
        "mode": payload.get("mode", ""),
        "blocked": payload.get("blocked", False),
        "allowed_tools": payload.get("allowed_tools", []),
        "risk_class": payload.get("risk_class", ""),
        "policy_mode": payload.get("policy_mode", ""),
        "reason": payload.get("reason", ""),
    }
    if runtime:
        event["runtime"] = runtime
    if domain:
        event["domain"] = domain
    if user_id:
        event["user_id"] = user_id

    logger.warning("[SKILLS_POLICY] %s", json.dumps(event))


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_attr(obj: Any, key: str, default: Any = None) -> Any:
    """Get attribute or dict key from an object or dict."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)
