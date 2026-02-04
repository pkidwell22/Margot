"""Core types for Browser Agent v2."""

from .types import Selector, ActionResult
from .state import BrowserState, BrowserTab, ModalState, FormField
from .plan import TaskPlan, PlanStep
from .failures import FailureReason

__all__ = [
    "Selector",
    "ActionResult",
    "BrowserState",
    "BrowserTab",
    "ModalState",
    "FormField",
    "TaskPlan",
    "PlanStep",
    "FailureReason",
]
