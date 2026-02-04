"""
Pydantic schema for Browser Agent v2 planner outputs.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class PlannerSelector(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: Optional[str] = None
    role: Optional[str] = None
    name: Optional[str] = None
    css: Optional[str] = None


class PlannerStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Optional[str] = None
    action: str
    params: Dict[str, Any] = Field(default_factory=dict)
    selector: Optional[PlannerSelector] = None
    success_criteria: Optional[str] = None
    required: bool = True
    retries: int = 2
    expected_state: Optional[str] = None
    gated: bool = False
    description: Optional[str] = None


class PlannerOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    steps: List[PlannerStep]


def planner_json_schema() -> Dict[str, Any]:
    """Return JSON schema for planner output."""
    return PlannerOutput.model_json_schema()
