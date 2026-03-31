"""Deterministic mock tool results for certification fixtures (AGNOSTIC-401).

get_mock_result(tool_name, arguments) returns a consistent dict regardless
of when or how many times it is called. No randomness.
"""

from __future__ import annotations

import json
from typing import Any


_RESULTS: dict[str, Any] = {
    "web_search": {
        "results": [
            {
                "title": "Python 3.13.2 Release",
                "url": "https://www.python.org/downloads/release/python-3132/",
                "snippet": "Python 3.13.2 is the latest stable release. Released on 2025-12-04.",
            },
            {
                "title": "Node.js v22.5.0 LTS",
                "url": "https://nodejs.org/en/blog/release/v22.5.0",
                "snippet": "Node.js v22.5.0 LTS is the latest long-term support release.",
            },
        ]
    },
    "read_file": {
        "content": '{"database": "postgresql", "host": "localhost", "port": 5432, "name": "margot_db"}',
        "path": "/tmp/config.json",
        "encoding": "utf-8",
    },
    "gmail_search": {
        "messages": [
            {
                "id": "msg_001",
                "subject": "Weekly Analytics Summary",
                "from": "analytics@gatedepot.com",
                "date": "2026-03-15",
                "snippet": "Gate Depot weekly summary: 12,450 sessions, $34,200 revenue.",
            }
        ],
        "total": 1,
    },
    "run_ga4_report": {
        "rows": [
            {
                "dimensions": {"date": "2026-03-11", "sessionDefaultChannelGroup": "Organic Search"},
                "metrics": {"sessions": 1850, "totalRevenue": 5200.00, "conversions": 42},
            },
            {
                "dimensions": {"date": "2026-03-11", "sessionDefaultChannelGroup": "Paid Search"},
                "metrics": {"sessions": 920, "totalRevenue": 3100.00, "conversions": 28},
            },
            {
                "dimensions": {"date": "2026-03-11", "sessionDefaultChannelGroup": "Direct"},
                "metrics": {"sessions": 680, "totalRevenue": 1800.00, "conversions": 15},
            },
            {
                "dimensions": {"date": "2026-03-12", "sessionDefaultChannelGroup": "Organic Search"},
                "metrics": {"sessions": 1920, "totalRevenue": 5400.00, "conversions": 45},
            },
            {
                "dimensions": {"date": "2026-03-12", "sessionDefaultChannelGroup": "Paid Search"},
                "metrics": {"sessions": 880, "totalRevenue": 2900.00, "conversions": 25},
            },
        ],
        "property_id": "[CLIENT_PROPERTY_ID]",
        "date_range": "2026-03-11 to 2026-03-17",
        "totals": {"sessions": 12450, "totalRevenue": 34200.00, "conversions": 285},
    },
    "write_file": {
        "success": True,
        "path": "/Users/patrick/Projects/Margot/margot/scripts/cleanup.sh",
        "bytes_written": 95,
    },
    "list_directory": {
        "entries": [
            {"name": "app", "type": "directory"},
            {"name": "tests", "type": "directory"},
            {"name": "prompts", "type": "directory"},
            {"name": "requirements.txt", "type": "file"},
            {"name": "main.py", "type": "file"},
        ],
        "path": "/Users/patrick/Projects/Margot/margot/margot-backend",
    },
}

# GMC-specific result for C011 / C018 queries about Merchant Center
_GMC_RESULT = {
    "run_ga4_report": {
        "rows": [
            {
                "dimensions": {"date": "2026-03-11", "sessionDefaultChannelGroup": "Organic Search"},
                "metrics": {"sessions": 1850, "totalRevenue": 5200.00, "conversions": 42},
            },
        ],
        "property_id": "[CLIENT_PROPERTY_ID]",
        "date_range": "2026-03-11 to 2026-03-17",
        "totals": {"sessions": 12450, "totalRevenue": 34200.00, "conversions": 285},
        "merchant_center": {
            "active_products": 1247,
            "disapproved_products": 23,
            "pending_products": 15,
            "account_issues": [
                {"severity": "warning", "issue": "Missing shipping info for 3 products"},
            ],
        },
    },
}


def get_mock_result(tool_name: str, arguments: dict[str, Any] | str | None = None) -> dict[str, Any]:
    """Return a deterministic mock result for the given tool call.

    Args:
        tool_name: The function name of the tool.
        arguments: The arguments dict (or JSON string) — used for routing
                   but results are deterministic regardless of arg values.

    Returns:
        A dict representing the tool's output.
    """
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except (json.JSONDecodeError, TypeError):
            arguments = {}

    if tool_name in _RESULTS:
        return _RESULTS[tool_name]

    # Fallback for unknown tools
    return {"error": f"Unknown tool: {tool_name}", "success": False}


def get_error_result(message: str = "Could not parse tool arguments as JSON") -> dict[str, Any]:
    """Return a standard error result for malformed tool calls."""
    return {"error": message, "success": False}
