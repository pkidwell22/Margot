"""
Core shared types for Browser Agent v2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class Selector:
    """
    Canonical selector schema used by planner and executor.

    Priority order:
    1) ref
    2) role + name
    3) css
    """

    ref: Optional[str] = None
    role: Optional[str] = None
    name: Optional[str] = None
    css: Optional[str] = None

    def validate(self) -> None:
        """Validate selector consistency.

        Raises:
            ValueError: if selector is ambiguous or empty.
        """
        if self.ref:
            if self.role or self.name or self.css:
                raise ValueError("Selector with ref cannot include role/name/css")
            return

        if self.role or self.name:
            if not (self.role and self.name):
                raise ValueError("Selector requires both role and name when using role targeting")
            if self.css:
                raise ValueError("Selector with role+name cannot include css")
            return

        if self.css:
            return

        raise ValueError("Selector must include ref, role+name, or css")

    def to_dict(self) -> Dict[str, Any]:
        """Serialize selector to a JSON-compatible dict."""
        data = {}
        if self.ref:
            data["ref"] = self.ref
        if self.role:
            data["role"] = self.role
        if self.name:
            data["name"] = self.name
        if self.css:
            data["css"] = self.css
        return data


@dataclass
class ActionResult:
    """
    Result of a single executed action.
    """

    success: bool
    changed: bool
    error: Optional[str] = None
    telemetry: Dict[str, Any] = field(default_factory=dict)
    failure_reason: Optional[str] = None
    assumed: bool = False
