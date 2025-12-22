#!/usr/bin/env python3
"""
Calculate task priority from PSI scores.

Usage:
    python calculate_priority.py <score>

Args:
    score: Float between 0.0 and 1.0

Output:
    Priority string: "High", "Medium", or "Low"
"""

import sys


def calculate_priority(score: float) -> str:
    """Map PSI score to priority level."""
    if score < 0.5:
        return "High"
    elif score < 0.75:
        return "Medium"
    else:
        return "Low"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: calculate_priority.py <score>", file=sys.stderr)
        sys.exit(1)

    try:
        score = float(sys.argv[1])
        if not 0.0 <= score <= 1.0:
            raise ValueError("Score must be between 0.0 and 1.0")

        priority = calculate_priority(score)
        print(priority)

    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
