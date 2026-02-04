"""
Sample test cases for Browser Agent v2.

Note: These are placeholders. They should be adapted to real tasks
with dedicated test accounts before running live.
"""

from __future__ import annotations

from app.services.browser_v2.core.plan import TaskPlan, PlanStep


def linkedin_search_plan() -> TaskPlan:
    return TaskPlan(
        goal="LinkedIn job search",
        steps=[
            PlanStep(
                step_id="navigate_jobs",
                action="navigate",
                params={"url": "https://www.linkedin.com/jobs/"},
                success_criteria="jobs",
            ),
        ],
    )


def drive_sheet_update_plan() -> TaskPlan:
    return TaskPlan(
        goal="Open Drive",
        steps=[
            PlanStep(
                step_id="navigate_drive",
                action="navigate",
                params={"url": "https://drive.google.com/drive/my-drive"},
                success_criteria="Drive",
            ),
        ],
    )


def pagespeed_to_sheet_plan() -> TaskPlan:
    return TaskPlan(
        goal="Open PageSpeed",
        steps=[
            PlanStep(
                step_id="navigate_pagespeed",
                action="navigate",
                params={"url": "https://pagespeed.web.dev"},
                success_criteria="PageSpeed",
            ),
        ],
    )
