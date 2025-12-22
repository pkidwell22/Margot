#!/usr/bin/env python3
"""
Deduplicate tasks across pages.

Input (stdin): JSON array of task objects
Output (stdout): JSON array of deduplicated tasks

Task object format:
{
    "audit_id": "unused-css-rules",
    "task_name": "Remove unused CSS",
    "page": "/products",
    "score": 0.3,
    "savings_bytes": 102400
}
"""

import json
import sys
from collections import defaultdict


def deduplicate_tasks(tasks: list) -> list:
    """Merge identical tasks, aggregating pages and finding worst score."""

    # Group by audit_id
    grouped = defaultdict(lambda: {
        "pages": [],
        "worst_score": 1.0,
        "total_savings_bytes": 0,
        "total_savings_ms": 0
    })

    for task in tasks:
        audit_id = task["audit_id"]
        grouped[audit_id]["task_name"] = task.get("task_name", audit_id)
        grouped[audit_id]["pages"].append(task["page"])
        grouped[audit_id]["worst_score"] = min(
            grouped[audit_id]["worst_score"],
            task.get("score", 1.0)
        )
        grouped[audit_id]["total_savings_bytes"] += task.get("savings_bytes", 0)
        grouped[audit_id]["total_savings_ms"] += task.get("savings_ms", 0)

    # Convert to output format
    result = []
    for audit_id, data in grouped.items():
        result.append({
            "audit_id": audit_id,
            "task_name": data["task_name"],
            "affected_pages": list(set(data["pages"])),
            "page_count": len(set(data["pages"])),
            "worst_score": data["worst_score"],
            "total_savings_bytes": data["total_savings_bytes"],
            "total_savings_ms": data["total_savings_ms"]
        })

    # Sort by worst score (lowest first = highest priority)
    result.sort(key=lambda x: x["worst_score"])

    return result


if __name__ == "__main__":
    try:
        input_data = json.load(sys.stdin)
        output_data = deduplicate_tasks(input_data)
        json.dump(output_data, sys.stdout, indent=2)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON input: {e}", file=sys.stderr)
        sys.exit(1)
