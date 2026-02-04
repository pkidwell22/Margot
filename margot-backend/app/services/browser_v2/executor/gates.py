"""
Confirmation gate handling for Browser Agent v2.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from app.services.browser_v2.core.plan import PlanStep


class GateDecision(str, Enum):
    APPROVED = "approved"
    DENIED = "denied"
    TIMEOUT = "timeout"


@dataclass
class GateRequest:
    step: PlanStep
    reason: str
    timeout_seconds: int = 300


@dataclass
class GateResponse:
    decision: GateDecision
    message: Optional[str] = None
