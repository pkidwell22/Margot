# Ticket 05: Historical Data Tracking

## Summary

Store audit results to enable month-over-month comparisons, trend tracking, and issue persistence detection.

## Problem

Each monthly audit is isolated — no memory of previous runs. This means:
- No score trends ("Performance improved 54 → 62")
- No recurring issue detection ("This has been flagged for 3 months")
- No regression alerts ("SEO score dropped from 100 → 92")
- No resolution tracking ("5 issues fixed since last month")

## Solution

Store historical audit data in JSON files per client:
- Scores for each page/category over time
- Issues found in each audit
- Resolution status (when issues disappear)

Use this data to enrich tasks and reports with historical context.

## Implementation

### New File: `app/services/scout_history.py`

```python
"""
Scout History — Store and compare audit data over time.

Enables month-over-month comparisons, trend tracking, and recurring issue detection.
"""

import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
from enum import Enum

logger = logging.getLogger(__name__)


class TrendDirection(Enum):
    """Direction of score change."""
    UP = "up"
    DOWN = "down"
    STABLE = "stable"
    NEW = "new"  # No previous data


@dataclass
class ScoreSnapshot:
    """Score data at a point in time."""
    date: str  # YYYY-MM
    performance: int
    seo: int
    accessibility: int
    best_practices: int
    
    def average(self) -> float:
        """Calculate average score across categories."""
        return (self.performance + self.seo + self.accessibility + self.best_practices) / 4


@dataclass
class IssueRecord:
    """Record of an issue across audits."""
    audit_id: str
    first_seen: str  # YYYY-MM
    last_seen: str  # YYYY-MM
    occurrences: int
    resolved: bool = False
    resolved_date: Optional[str] = None
    
    @property
    def is_recurring(self) -> bool:
        """Check if issue has appeared in multiple audits."""
        return self.occurrences >= 2
    
    @property
    def months_open(self) -> int:
        """Calculate how many months this issue has been open."""
        first = datetime.strptime(self.first_seen, "%Y-%m")
        last = datetime.strptime(self.last_seen, "%Y-%m")
        return ((last.year - first.year) * 12) + (last.month - first.month) + 1


@dataclass
class ScoreTrend:
    """Score comparison between two periods."""
    category: str
    current: int
    previous: int
    direction: TrendDirection
    delta: int
    
    @property
    def arrow(self) -> str:
        """Get arrow symbol for trend direction."""
        if self.direction == TrendDirection.UP:
            return "↑"
        elif self.direction == TrendDirection.DOWN:
            return "↓"
        else:
            return "→"
    
    def format(self) -> str:
        """Format as human-readable string."""
        if self.direction == TrendDirection.NEW:
            return f"{self.current} (new)"
        return f"{self.previous} → {self.current} ({self.arrow}{abs(self.delta)})"


@dataclass
class HistoricalComparison:
    """Comparison between current and previous audit."""
    has_previous: bool
    previous_date: Optional[str] = None
    score_trends: List[ScoreTrend] = field(default_factory=list)
    new_issues: List[str] = field(default_factory=list)
    resolved_issues: List[str] = field(default_factory=list)
    recurring_issues: List[str] = field(default_factory=list)
    
    def summary(self) -> str:
        """Generate summary string."""
        if not self.has_previous:
            return "First audit — no historical comparison available"
        
        lines = [f"Compared to {self.previous_date}:"]
        
        for trend in self.score_trends:
            lines.append(f"  {trend.category}: {trend.format()}")
        
        if self.new_issues:
            lines.append(f"  New issues: {len(self.new_issues)}")
        if self.resolved_issues:
            lines.append(f"  Resolved: {len(self.resolved_issues)}")
        if self.recurring_issues:
            lines.append(f"  Recurring: {len(self.recurring_issues)}")
        
        return "\n".join(lines)


class ScoutHistoryManager:
    """
    Manages historical audit data for trend tracking.
    
    Data is stored in JSON files per client.
    """
    
    def __init__(self, history_dir: str = "data/scout/history"):
        """
        Initialize history manager.
        
        Args:
            history_dir: Directory for history files
        """
        self.history_dir = Path(history_dir)
        self.history_dir.mkdir(parents=True, exist_ok=True)
    
    def _get_history_path(self, client_name: str) -> Path:
        """Get path to history file for a client."""
        safe_name = client_name.lower().replace(" ", "-")
        return self.history_dir / f"{safe_name}.json"
    
    def _load_history(self, client_name: str) -> Dict:
        """Load history data for a client."""
        path = self._get_history_path(client_name)
        
        if not path.exists():
            return {
                "client_name": client_name,
                "audits": [],
                "issues": {},
                "scores": []
            }
        
        with open(path) as f:
            return json.load(f)
    
    def _save_history(self, client_name: str, data: Dict) -> None:
        """Save history data for a client."""
        path = self._get_history_path(client_name)
        
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
    
    def record_audit(
        self,
        client_name: str,
        audit_date: str,
        avg_scores: Dict[str, int],
        issue_ids: List[str]
    ) -> None:
        """
        Record an audit's results to history.
        
        Args:
            client_name: Client identifier
            audit_date: Date of audit (YYYY-MM)
            avg_scores: Average scores by category
            issue_ids: List of audit IDs found as issues
        """
        history = self._load_history(client_name)
        
        # Add score snapshot
        snapshot = {
            "date": audit_date,
            "performance": avg_scores.get("PERFORMANCE", 0),
            "seo": avg_scores.get("SEO", 0),
            "accessibility": avg_scores.get("ACCESSIBILITY", 0),
            "best_practices": avg_scores.get("BEST_PRACTICES", 0)
        }
        history["scores"].append(snapshot)
        
        # Keep last 24 months
        history["scores"] = history["scores"][-24:]
        
        # Update issue records
        current_issues = set(issue_ids)
        previous_issues = set(history["issues"].keys())
        
        # Mark resolved issues
        for issue_id in previous_issues - current_issues:
            if not history["issues"][issue_id].get("resolved"):
                history["issues"][issue_id]["resolved"] = True
                history["issues"][issue_id]["resolved_date"] = audit_date
        
        # Update or create issue records
        for issue_id in current_issues:
            if issue_id in history["issues"]:
                # Existing issue — update last_seen and increment count
                record = history["issues"][issue_id]
                record["last_seen"] = audit_date
                record["occurrences"] += 1
                # Unmark resolved if it came back
                record["resolved"] = False
                record["resolved_date"] = None
            else:
                # New issue
                history["issues"][issue_id] = {
                    "audit_id": issue_id,
                    "first_seen": audit_date,
                    "last_seen": audit_date,
                    "occurrences": 1,
                    "resolved": False,
                    "resolved_date": None
                }
        
        # Record audit metadata
        history["audits"].append({
            "date": audit_date,
            "issue_count": len(current_issues),
            "avg_performance": avg_scores.get("PERFORMANCE", 0)
        })
        history["audits"] = history["audits"][-24:]
        
        self._save_history(client_name, history)
        logger.info(f"[SCOUT] Recorded audit history for {client_name} ({audit_date})")
    
    def get_comparison(
        self,
        client_name: str,
        current_scores: Dict[str, int],
        current_issues: List[str]
    ) -> HistoricalComparison:
        """
        Compare current audit against previous history.
        
        Args:
            client_name: Client identifier
            current_scores: Current average scores by category
            current_issues: Current issue audit IDs
        
        Returns:
            HistoricalComparison with trends and issue analysis
        """
        history = self._load_history(client_name)
        
        # Check if we have previous data
        if not history["scores"]:
            return HistoricalComparison(has_previous=False)
        
        # Get most recent previous score
        previous = history["scores"][-1]
        
        # Build score trends
        trends = []
        categories = [
            ("Performance", "PERFORMANCE", "performance"),
            ("SEO", "SEO", "seo"),
            ("Accessibility", "ACCESSIBILITY", "accessibility"),
            ("Best Practices", "BEST_PRACTICES", "best_practices")
        ]
        
        for display_name, current_key, prev_key in categories:
            current_val = current_scores.get(current_key, 0)
            prev_val = previous.get(prev_key, 0)
            delta = current_val - prev_val
            
            if delta > 2:
                direction = TrendDirection.UP
            elif delta < -2:
                direction = TrendDirection.DOWN
            else:
                direction = TrendDirection.STABLE
            
            trends.append(ScoreTrend(
                category=display_name,
                current=current_val,
                previous=prev_val,
                direction=direction,
                delta=delta
            ))
        
        # Analyze issues
        current_set = set(current_issues)
        previous_issues = set(
            issue_id for issue_id, data in history["issues"].items()
            if not data.get("resolved")
        )
        
        new_issues = list(current_set - previous_issues)
        resolved_issues = list(previous_issues - current_set)
        
        # Find recurring issues (appeared in 2+ audits)
        recurring = [
            issue_id for issue_id in current_issues
            if history["issues"].get(issue_id, {}).get("occurrences", 0) >= 2
        ]
        
        return HistoricalComparison(
            has_previous=True,
            previous_date=previous["date"],
            score_trends=trends,
            new_issues=new_issues,
            resolved_issues=resolved_issues,
            recurring_issues=recurring
        )
    
    def get_issue_history(self, client_name: str, audit_id: str) -> Optional[IssueRecord]:
        """
        Get history for a specific issue.
        
        Args:
            client_name: Client identifier
            audit_id: PSI audit ID
        
        Returns:
            IssueRecord if exists, None otherwise
        """
        history = self._load_history(client_name)
        data = history["issues"].get(audit_id)
        
        if not data:
            return None
        
        return IssueRecord(**data)
    
    def get_score_trend(
        self,
        client_name: str,
        months: int = 6
    ) -> List[ScoreSnapshot]:
        """
        Get score history for trend visualization.
        
        Args:
            client_name: Client identifier
            months: Number of months to include
        
        Returns:
            List of ScoreSnapshot objects
        """
        history = self._load_history(client_name)
        scores = history["scores"][-months:]
        
        return [
            ScoreSnapshot(
                date=s["date"],
                performance=s["performance"],
                seo=s["seo"],
                accessibility=s["accessibility"],
                best_practices=s["best_practices"]
            )
            for s in scores
        ]
```

### Update: `app/services/scout_service.py`

```python
from app.services.scout_history import ScoutHistoryManager, HistoricalComparison


class ScoutService:
    """PageSpeed Insights audit service with historical tracking."""
    
    def __init__(self, config: ScoutConfig, mcp_client: Any):
        # ... existing init ...
        self.history_manager = ScoutHistoryManager()
        self.comparison: Optional[HistoricalComparison] = None
    
    def generate_tasks(self) -> List[TaskDetail]:
        """Generate tasks with historical context."""
        # ... existing task generation ...
        
        # Load historical comparison
        current_issues = list(self.audit_findings.keys())
        avg_scores = self._calculate_avg_scores()
        
        self.comparison = self.history_manager.get_comparison(
            self.config.client_name,
            avg_scores,
            current_issues
        )
        
        # Add recurring flag to tasks
        for task in self.tasks:
            issue_history = self.history_manager.get_issue_history(
                self.config.client_name,
                task.source_audit
            )
            if issue_history and issue_history.is_recurring:
                task.is_recurring = True
                task.months_open = issue_history.months_open
        
        return self.tasks
    
    async def _finalize_audit(self) -> None:
        """Record audit to history after successful completion."""
        audit_date = datetime.now().strftime("%Y-%m")
        avg_scores = self._calculate_avg_scores()
        issue_ids = list(self.audit_findings.keys())
        
        self.history_manager.record_audit(
            self.config.client_name,
            audit_date,
            avg_scores,
            issue_ids
        )
    
    def _calculate_avg_scores(self) -> Dict[str, int]:
        """Calculate average scores across mobile pages."""
        mobile_scores = [
            data["categories"]
            for key, data in self.page_scores.items()
            if data["strategy"] == "mobile"
        ]
        
        if not mobile_scores:
            return {}
        
        return {
            "PERFORMANCE": round(sum(s.get("PERFORMANCE", 0) for s in mobile_scores) / len(mobile_scores)),
            "SEO": round(sum(s.get("SEO", 0) for s in mobile_scores) / len(mobile_scores)),
            "ACCESSIBILITY": round(sum(s.get("ACCESSIBILITY", 0) for s in mobile_scores) / len(mobile_scores)),
            "BEST_PRACTICES": round(sum(s.get("BEST_PRACTICES", 0) for s in mobile_scores) / len(mobile_scores))
        }
    
    def get_summary_stats(self) -> Dict:
        """Get summary with historical comparison."""
        stats = {
            # ... existing stats ...
        }
        
        # Add historical comparison
        if self.comparison and self.comparison.has_previous:
            stats["comparison"] = {
                "previous_date": self.comparison.previous_date,
                "score_trends": [
                    {
                        "category": t.category,
                        "current": t.current,
                        "previous": t.previous,
                        "delta": t.delta,
                        "direction": t.direction.value,
                        "display": t.format()
                    }
                    for t in self.comparison.score_trends
                ],
                "new_issues": len(self.comparison.new_issues),
                "resolved_issues": len(self.comparison.resolved_issues),
                "recurring_issues": len(self.comparison.recurring_issues)
            }
        
        return stats
```

### Update TaskDetail to include recurring flag

```python
@dataclass
class TaskDetail:
    """Rich details extracted from PSI audit."""
    # ... existing fields ...
    
    # Historical context
    is_recurring: bool = False
    months_open: int = 0
    
    def format_task_name(self) -> str:
        """Format task name with recurring indicator."""
        name = self.task_name
        if self.is_recurring:
            name = f"🔄 {name}"
            if self.months_open > 1:
                name = f"{name} ({self.months_open} months)"
        return name
```

## Testing

```python
# tests/test_scout_history.py

import pytest
import tempfile
import shutil
from pathlib import Path
from app.services.scout_history import (
    ScoutHistoryManager, HistoricalComparison, ScoreTrend,
    TrendDirection, IssueRecord
)


class TestScoutHistoryManager:
    
    @pytest.fixture
    def manager(self):
        temp_dir = tempfile.mkdtemp()
        mgr = ScoutHistoryManager(history_dir=temp_dir)
        yield mgr
        shutil.rmtree(temp_dir)
    
    def test_first_audit_has_no_comparison(self, manager):
        comparison = manager.get_comparison(
            "Test Client",
            {"PERFORMANCE": 62},
            ["unused-css-rules"]
        )
        
        assert comparison.has_previous == False
    
    def test_records_and_retrieves_audit(self, manager):
        manager.record_audit(
            "Test Client",
            "2025-12",
            {"PERFORMANCE": 62, "SEO": 97},
            ["unused-css-rules", "color-contrast"]
        )
        
        # Second audit should have comparison
        comparison = manager.get_comparison(
            "Test Client",
            {"PERFORMANCE": 70, "SEO": 95},
            ["unused-css-rules"]
        )
        
        assert comparison.has_previous == True
        assert comparison.previous_date == "2025-12"
    
    def test_detects_score_improvement(self, manager):
        manager.record_audit("Test", "2025-11", {"PERFORMANCE": 50}, [])
        
        comparison = manager.get_comparison("Test", {"PERFORMANCE": 70}, [])
        
        perf_trend = next(t for t in comparison.score_trends if t.category == "Performance")
        assert perf_trend.direction == TrendDirection.UP
        assert perf_trend.delta == 20
    
    def test_detects_score_regression(self, manager):
        manager.record_audit("Test", "2025-11", {"SEO": 100}, [])
        
        comparison = manager.get_comparison("Test", {"SEO": 85}, [])
        
        seo_trend = next(t for t in comparison.score_trends if t.category == "SEO")
        assert seo_trend.direction == TrendDirection.DOWN
        assert seo_trend.delta == -15
    
    def test_tracks_recurring_issues(self, manager):
        # First audit
        manager.record_audit("Test", "2025-10", {}, ["issue-a"])
        # Second audit
        manager.record_audit("Test", "2025-11", {}, ["issue-a"])
        
        comparison = manager.get_comparison("Test", {}, ["issue-a"])
        
        assert "issue-a" in comparison.recurring_issues
    
    def test_detects_new_issues(self, manager):
        manager.record_audit("Test", "2025-11", {}, ["issue-a"])
        
        comparison = manager.get_comparison("Test", {}, ["issue-a", "issue-b"])
        
        assert "issue-b" in comparison.new_issues
    
    def test_detects_resolved_issues(self, manager):
        manager.record_audit("Test", "2025-11", {}, ["issue-a", "issue-b"])
        
        comparison = manager.get_comparison("Test", {}, ["issue-a"])
        
        assert "issue-b" in comparison.resolved_issues
    
    def test_issue_history_tracks_occurrences(self, manager):
        manager.record_audit("Test", "2025-10", {}, ["issue-a"])
        manager.record_audit("Test", "2025-11", {}, ["issue-a"])
        manager.record_audit("Test", "2025-12", {}, ["issue-a"])
        
        record = manager.get_issue_history("Test", "issue-a")
        
        assert record.occurrences == 3
        assert record.first_seen == "2025-10"
        assert record.last_seen == "2025-12"
        assert record.is_recurring == True


class TestScoreTrend:
    
    def test_format_improvement(self):
        trend = ScoreTrend("Performance", 70, 50, TrendDirection.UP, 20)
        assert "50 → 70" in trend.format()
        assert "↑" in trend.format()
    
    def test_format_regression(self):
        trend = ScoreTrend("SEO", 85, 100, TrendDirection.DOWN, -15)
        assert "100 → 85" in trend.format()
        assert "↓" in trend.format()
    
    def test_format_new(self):
        trend = ScoreTrend("Performance", 70, 0, TrendDirection.NEW, 0)
        assert "new" in trend.format().lower()
```

## Acceptance Criteria

- [ ] Audit scores stored per client per month
- [ ] Issue records track first_seen, last_seen, occurrences
- [ ] Score trends calculated (up/down/stable) with delta
- [ ] New vs resolved vs recurring issues identified
- [ ] Tasks flagged as recurring with months_open count
- [ ] Data retained for 24 months
- [ ] History persists across application restarts

## Dependencies

- Ticket 01: Rich Task Details
- Ticket 02: Checkpoint-Based Execution

## Estimated Effort

4 hours
