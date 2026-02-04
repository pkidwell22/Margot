"""
Browser state types for Browser Agent v2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class BrowserTab:
    """Represents a single browser tab."""

    index: int
    title: str
    url: str


@dataclass
class ModalState:
    """Represents modal or dialog state on the page."""

    active: bool
    title: Optional[str] = None
    blocking: bool = False


@dataclass
class FormField:
    """Represents a form field snapshot."""

    label: str
    value: Optional[str] = None
    required: bool = False
    ref: Optional[str] = None


@dataclass
class BrowserState:
    """Current browser state snapshot."""

    url: str
    tabs: List[BrowserTab] = field(default_factory=list)
    snapshot_hash: Optional[str] = None
    modal: Optional[ModalState] = None
    form_fields: List[FormField] = field(default_factory=list)
    timestamp_ms: Optional[int] = None

    def tab_count(self) -> int:
        return len(self.tabs)

    def to_dict(self) -> Dict[str, object]:
        return {
            "url": self.url,
            "tabs": [tab.__dict__ for tab in self.tabs],
            "snapshot_hash": self.snapshot_hash,
            "modal": self.modal.__dict__ if self.modal else None,
            "form_fields": [field.__dict__ for field in self.form_fields],
            "timestamp_ms": self.timestamp_ms,
        }
