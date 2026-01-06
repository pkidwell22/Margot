"""
Mac Control Service

Enables Margot to control native Mac applications through screen capture and mouse/keyboard automation.
Uses Claude Computer Use (Sonnet 4.5) for vision understanding and PyAutoGUI for action execution.
"""

from .agent import MacAgent, mac_control
from .executor import MacExecutor
from .vision import ClaudeComputerUse

__all__ = [
    "MacAgent",
    "mac_control",
    "MacExecutor",
    "ClaudeComputerUse",
]
