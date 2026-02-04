"""
Planning types for Browser Agent v2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .types import Selector


@dataclass
class PlanStep:
    """Single step in a task plan."""

    step_id: str
    action: str
    params: Dict[str, object] = field(default_factory=dict)
    selector: Optional[Selector] = None
    expected_state: Optional[str] = None
    success_criteria: Optional[str] = None
    retries: int = 2
    required: bool = True
    gated: bool = False
    description: Optional[str] = None

    def validate(self) -> None:
        if self.selector:
            self.selector.validate()


@dataclass
class TaskPlan:
    """Plan for completing a browser task."""

    goal: str
    steps: List[PlanStep]
    success_criteria: Optional[str] = None
    metadata: Dict[str, object] = field(default_factory=dict)

    def required_steps(self) -> List[PlanStep]:
        return [step for step in self.steps if step.required]
