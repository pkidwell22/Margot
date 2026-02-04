"""
Lightweight test harness for Browser Agent v2.

This harness is designed to run deterministic task definitions and
produce a JSON report with success rate and failure reasons.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from app.services.browser_v2.core.plan import TaskPlan
from app.services.browser_v2.executor.loop import BrowserExecutor
from app.services.browser_v2.telemetry.tracer import BrowserTraceLogger, default_trace_config


@dataclass
class TestCase:
    name: str
    plan: TaskPlan


@dataclass
class TestResult:
    name: str
    success: bool
    completed_steps: int
    total_steps: int
    failure_reason: Optional[str] = None
    trace_path: Optional[str] = None


@dataclass
class TestReport:
    started_at: int
    duration_ms: int
    total: int
    passed: int
    failed: int
    failure_reasons: List[str]
    results: List[TestResult] = field(default_factory=list)


class BrowserTestHarness:
    def __init__(self, executor: BrowserExecutor):
        self.executor = executor

    async def run(self, cases: List[TestCase], output_path: Path) -> TestReport:
        start = time.time()
        results: List[TestResult] = []
        failure_reasons: List[str] = []

        for case in cases:
            tracer = BrowserTraceLogger(default_trace_config())
            self.executor.tracer = tracer
            result = await self.executor.execute_plan(case.plan)
            trace_path = None
            if result.message and "Trace:" in result.message:
                trace_path = result.message.split("Trace:")[-1].strip()

            if not result.success and result.failure_reason:
                failure_reasons.append(result.failure_reason.value)

            results.append(
                TestResult(
                    name=case.name,
                    success=result.success,
                    completed_steps=result.completed_steps,
                    total_steps=result.total_steps,
                    failure_reason=result.failure_reason.value if result.failure_reason else None,
                    trace_path=trace_path,
                )
            )

        duration_ms = int((time.time() - start) * 1000)
        passed = sum(1 for r in results if r.success)
        failed = len(results) - passed

        report = TestReport(
            started_at=int(start * 1000),
            duration_ms=duration_ms,
            total=len(results),
            passed=passed,
            failed=failed,
            failure_reasons=failure_reasons,
            results=results,
        )

        output_path.write_text(json.dumps(report, default=lambda o: o.__dict__, indent=2))
        return report
