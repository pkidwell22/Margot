"""
API-first audit workflow contracts for Browser Agent v2.

Defines data structures for PageSpeed + GA4 metrics and a mapping
into sheet cell updates. This does not perform API calls or browser
edits yet; it produces a deterministic payload that can be executed
by Sheets API or browser control.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime


@dataclass
class PageSpeedMetrics:
    performance: Optional[float] = None
    fcp: Optional[float] = None
    lcp: Optional[float] = None
    cls: Optional[float] = None
    tbt: Optional[float] = None


@dataclass
class GA4Metrics:
    sessions: Optional[int] = None
    users: Optional[int] = None
    conversions: Optional[int] = None
    revenue: Optional[float] = None


@dataclass
class AuditPayload:
    url: Optional[str] = None
    property_id: Optional[str] = None
    pagespeed: Optional[PageSpeedMetrics] = None
    ga4: Optional[GA4Metrics] = None
    collected_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")


@dataclass
class SheetCellUpdate:
    cell: str
    value: str


@dataclass
class SheetUpdatePayload:
    spreadsheet_id: Optional[str]
    sheet_name: Optional[str]
    updates: List[SheetCellUpdate]
    dry_run: bool = False
    source: str = "audit_workflow"
    metadata: Dict[str, str] = field(default_factory=dict)


DEFAULT_MAPPING = {
    "pagespeed.performance": "B2",
    "pagespeed.fcp": "B3",
    "pagespeed.lcp": "B4",
    "pagespeed.cls": "B5",
    "pagespeed.tbt": "B6",
    "ga4.sessions": "D2",
    "ga4.users": "D3",
    "ga4.conversions": "D4",
    "ga4.revenue": "D5",
}


def build_sheet_payload(
    audit: AuditPayload,
    mapping: Optional[Dict[str, str]] = None,
    spreadsheet_id: Optional[str] = None,
    sheet_name: Optional[str] = None,
    dry_run: bool = False,
) -> SheetUpdatePayload:
    """Build a deterministic sheet update payload from audit data.

    Args:
        audit: AuditPayload with pagespeed/ga4 data.
        mapping: Metric-to-cell mapping (defaults to DEFAULT_MAPPING).
        spreadsheet_id: Target spreadsheet ID.
        sheet_name: Optional sheet/tab name.
        dry_run: If True, payload is informational only.
    """
    mapping = mapping or DEFAULT_MAPPING
    updates: List[SheetCellUpdate] = []

    def add(metric_key: str, value: Optional[object]):
        if value is None:
            return
        cell = mapping.get(metric_key)
        if not cell:
            return
        updates.append(SheetCellUpdate(cell=cell, value=str(value)))

    if audit.pagespeed:
        add("pagespeed.performance", audit.pagespeed.performance)
        add("pagespeed.fcp", audit.pagespeed.fcp)
        add("pagespeed.lcp", audit.pagespeed.lcp)
        add("pagespeed.cls", audit.pagespeed.cls)
        add("pagespeed.tbt", audit.pagespeed.tbt)

    if audit.ga4:
        add("ga4.sessions", audit.ga4.sessions)
        add("ga4.users", audit.ga4.users)
        add("ga4.conversions", audit.ga4.conversions)
        add("ga4.revenue", audit.ga4.revenue)

    metadata = {
        "collected_at": audit.collected_at,
    }
    if audit.url:
        metadata["url"] = audit.url
    if audit.property_id:
        metadata["property_id"] = audit.property_id

    return SheetUpdatePayload(
        spreadsheet_id=spreadsheet_id,
        sheet_name=sheet_name,
        updates=updates,
        dry_run=dry_run,
        metadata=metadata,
    )
