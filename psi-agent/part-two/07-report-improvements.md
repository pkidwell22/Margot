# Ticket 07: Report Quality Improvements

## Summary

Enhance the Google Doc and email reports with visual score indicators, month-over-month comparisons, and prioritized action recommendations.

## Problem

Current reports are text-heavy with no visual hierarchy:
- Scores are just numbers without context
- No comparison to previous months
- No clear "what to do first" guidance
- Email doesn't show trends at a glance

## Solution

Enhance reports with:
1. **Visual score indicators** — Color-coded progress bars or circles
2. **Trend comparison table** — Previous vs current with arrows
3. **Top 3 action list** — "Focus on these first for maximum impact"
4. **Impact estimates** — "Could improve performance by ~15 points"

## Implementation

### Update: Report HTML Generation

```python
"""
Enhanced Report Builder — Rich visual reports for Scout audits.

Generates professional HTML reports with visual score indicators,
trend comparisons, and prioritized action recommendations.
"""

from typing import Dict, List, Optional, Any
from dataclasses import dataclass


def score_color(score: int) -> str:
    """Get color for a score value."""
    if score >= 90:
        return "#0cce6b"  # Green
    elif score >= 50:
        return "#ffa400"  # Orange
    else:
        return "#ff4e42"  # Red


def score_label(score: int) -> str:
    """Get label for a score value."""
    if score >= 90:
        return "Good"
    elif score >= 50:
        return "Needs Improvement"
    else:
        return "Poor"


def trend_arrow(delta: int) -> str:
    """Get arrow HTML for a trend delta."""
    if delta > 2:
        return '<span style="color: #0cce6b;">↑</span>'
    elif delta < -2:
        return '<span style="color: #ff4e42;">↓</span>'
    else:
        return '<span style="color: #888;">→</span>'


class EnhancedReportBuilder:
    """
    Builds enhanced HTML reports for Scout audits.
    """
    
    def __init__(
        self,
        client_name: str,
        summary_stats: Dict,
        tasks: List["TaskDetail"],
        comparison: Optional["HistoricalComparison"] = None,
        page_scores: Optional[Dict] = None
    ):
        self.client_name = client_name
        self.stats = summary_stats
        self.tasks = tasks
        self.comparison = comparison
        self.page_scores = page_scores or {}
    
    def build_html(self) -> str:
        """Build complete HTML report."""
        sections = [
            self._build_header(),
            self._build_executive_summary(),
            self._build_score_cards(),
            self._build_trend_comparison() if self.comparison and self.comparison.has_previous else "",
            self._build_top_actions(),
            self._build_page_breakdown(),
            self._build_full_task_list(),
            self._build_footer()
        ]
        
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                {self._get_styles()}
            </style>
        </head>
        <body>
            <div class="container">
                {"".join(sections)}
            </div>
        </body>
        </html>
        """
    
    def _get_styles(self) -> str:
        """Get CSS styles for the report."""
        return """
            body {
                font-family: 'Google Sans', Arial, sans-serif;
                line-height: 1.6;
                color: #202124;
                max-width: 800px;
                margin: 0 auto;
                padding: 20px;
            }
            .container {
                background: #fff;
            }
            .header {
                border-bottom: 3px solid #1a73e8;
                padding-bottom: 20px;
                margin-bottom: 30px;
            }
            .header h1 {
                color: #1a73e8;
                margin: 0;
                font-size: 28px;
            }
            .header .date {
                color: #5f6368;
                font-size: 14px;
            }
            .summary-box {
                background: #f8f9fa;
                border-radius: 8px;
                padding: 20px;
                margin: 20px 0;
                display: flex;
                justify-content: space-around;
                text-align: center;
            }
            .summary-stat {
                flex: 1;
            }
            .summary-stat .number {
                font-size: 36px;
                font-weight: bold;
                color: #1a73e8;
            }
            .summary-stat .label {
                font-size: 12px;
                color: #5f6368;
                text-transform: uppercase;
            }
            .score-cards {
                display: flex;
                gap: 15px;
                margin: 20px 0;
            }
            .score-card {
                flex: 1;
                background: #fff;
                border: 1px solid #dadce0;
                border-radius: 8px;
                padding: 15px;
                text-align: center;
            }
            .score-card .score {
                font-size: 42px;
                font-weight: bold;
            }
            .score-card .category {
                font-size: 12px;
                color: #5f6368;
                text-transform: uppercase;
            }
            .score-card .label {
                font-size: 11px;
                padding: 2px 8px;
                border-radius: 4px;
                display: inline-block;
                margin-top: 5px;
            }
            .score-good { color: #0cce6b; }
            .score-ok { color: #ffa400; }
            .score-poor { color: #ff4e42; }
            .label-good { background: #e6f4ea; color: #137333; }
            .label-ok { background: #fef7e0; color: #b06000; }
            .label-poor { background: #fce8e6; color: #c5221f; }
            .trend-table {
                width: 100%;
                border-collapse: collapse;
                margin: 20px 0;
            }
            .trend-table th, .trend-table td {
                padding: 12px;
                text-align: left;
                border-bottom: 1px solid #dadce0;
            }
            .trend-table th {
                background: #f8f9fa;
                font-weight: 500;
            }
            .action-box {
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
                border-radius: 8px;
                padding: 20px;
                margin: 20px 0;
            }
            .action-box h3 {
                margin-top: 0;
            }
            .action-item {
                background: rgba(255,255,255,0.15);
                border-radius: 6px;
                padding: 12px;
                margin: 10px 0;
            }
            .action-item .title {
                font-weight: bold;
            }
            .action-item .impact {
                font-size: 12px;
                opacity: 0.9;
            }
            .task-table {
                width: 100%;
                border-collapse: collapse;
                margin: 20px 0;
                font-size: 13px;
            }
            .task-table th, .task-table td {
                padding: 10px;
                text-align: left;
                border-bottom: 1px solid #dadce0;
            }
            .task-table th {
                background: #f8f9fa;
            }
            .priority-high { color: #c5221f; font-weight: bold; }
            .priority-medium { color: #b06000; }
            .priority-low { color: #137333; }
            .recurring-badge {
                background: #e8f0fe;
                color: #1967d2;
                font-size: 10px;
                padding: 2px 6px;
                border-radius: 4px;
                margin-left: 5px;
            }
            .footer {
                margin-top: 40px;
                padding-top: 20px;
                border-top: 1px solid #dadce0;
                color: #5f6368;
                font-size: 12px;
            }
            .page-table {
                width: 100%;
                border-collapse: collapse;
                margin: 20px 0;
            }
            .page-table th, .page-table td {
                padding: 10px;
                text-align: center;
                border-bottom: 1px solid #dadce0;
            }
            .page-table th {
                background: #f8f9fa;
            }
            .page-table td:first-child {
                text-align: left;
            }
        """
    
    def _build_header(self) -> str:
        """Build report header."""
        from datetime import datetime
        date_str = datetime.now().strftime("%B %Y")
        
        return f"""
        <div class="header">
            <h1>{self.client_name}</h1>
            <div class="subtitle">PageSpeed Insights Audit Report — {date_str}</div>
        </div>
        """
    
    def _build_executive_summary(self) -> str:
        """Build executive summary box."""
        return f"""
        <div class="summary-box">
            <div class="summary-stat">
                <div class="number">{self.stats.get('pages_analyzed', 0)}</div>
                <div class="label">Pages Analyzed</div>
            </div>
            <div class="summary-stat">
                <div class="number">{self.stats.get('total_tasks', 0)}</div>
                <div class="label">Issues Found</div>
            </div>
            <div class="summary-stat">
                <div class="number" style="color: #c5221f;">{self.stats.get('high_priority', 0)}</div>
                <div class="label">High Priority</div>
            </div>
        </div>
        """
    
    def _build_score_cards(self) -> str:
        """Build score cards for each category."""
        categories = [
            ("Performance", self.stats.get("avg_performance", 0)),
            ("SEO", self.stats.get("avg_seo", 0)),
            ("Accessibility", self.stats.get("avg_accessibility", 0)),
            ("Best Practices", self.stats.get("avg_best_practices", 0))
        ]
        
        cards = []
        for name, score in categories:
            color_class = "score-good" if score >= 90 else "score-ok" if score >= 50 else "score-poor"
            label_class = "label-good" if score >= 90 else "label-ok" if score >= 50 else "label-poor"
            label_text = score_label(score)
            
            cards.append(f"""
            <div class="score-card">
                <div class="score {color_class}">{score}</div>
                <div class="category">{name}</div>
                <div class="label {label_class}">{label_text}</div>
            </div>
            """)
        
        return f"""
        <h2>Overall Scores (Mobile)</h2>
        <div class="score-cards">
            {"".join(cards)}
        </div>
        """
    
    def _build_trend_comparison(self) -> str:
        """Build month-over-month comparison table."""
        if not self.comparison or not self.comparison.has_previous:
            return ""
        
        rows = []
        for trend in self.comparison.score_trends:
            arrow = trend_arrow(trend.delta)
            delta_str = f"+{trend.delta}" if trend.delta > 0 else str(trend.delta)
            
            rows.append(f"""
            <tr>
                <td>{trend.category}</td>
                <td>{trend.previous}</td>
                <td>{trend.current}</td>
                <td>{arrow} {delta_str}</td>
            </tr>
            """)
        
        # Issue changes
        new_count = len(self.comparison.new_issues)
        resolved_count = len(self.comparison.resolved_issues)
        recurring_count = len(self.comparison.recurring_issues)
        
        return f"""
        <h2>Month-over-Month Comparison</h2>
        <p>Compared to {self.comparison.previous_date}:</p>
        <table class="trend-table">
            <tr>
                <th>Category</th>
                <th>Previous</th>
                <th>Current</th>
                <th>Change</th>
            </tr>
            {"".join(rows)}
        </table>
        <p>
            <strong>Issues:</strong> 
            {new_count} new | 
            {resolved_count} resolved | 
            {recurring_count} recurring
        </p>
        """
    
    def _build_top_actions(self) -> str:
        """Build prioritized action recommendations."""
        # Get top 3 high-priority tasks
        high_priority = [t for t in self.tasks if t.priority.value == "High"][:3]
        
        if not high_priority:
            return ""
        
        items = []
        for task in high_priority:
            savings = task.format_savings() if hasattr(task, 'format_savings') else ""
            impact = f"Potential savings: {savings}" if savings else "Improves user experience"
            
            items.append(f"""
            <div class="action-item">
                <div class="title">{task.task_name}</div>
                <div class="impact">{impact}</div>
            </div>
            """)
        
        return f"""
        <div class="action-box">
            <h3>🎯 Focus on These First</h3>
            <p>Addressing these high-impact issues will provide the most significant improvements:</p>
            {"".join(items)}
        </div>
        """
    
    def _build_page_breakdown(self) -> str:
        """Build per-page score breakdown table."""
        if not self.page_scores:
            return ""
        
        # Get unique pages (mobile only for simplicity)
        pages = {}
        for key, data in self.page_scores.items():
            if data.get("strategy") == "mobile":
                pages[data["page"]] = data["categories"]
        
        if not pages:
            return ""
        
        rows = []
        for page, scores in pages.items():
            rows.append(f"""
            <tr>
                <td>{page}</td>
                <td style="color: {score_color(scores.get('PERFORMANCE', 0))}">{scores.get('PERFORMANCE', 0)}</td>
                <td style="color: {score_color(scores.get('SEO', 0))}">{scores.get('SEO', 0)}</td>
                <td style="color: {score_color(scores.get('ACCESSIBILITY', 0))}">{scores.get('ACCESSIBILITY', 0)}</td>
                <td style="color: {score_color(scores.get('BEST_PRACTICES', 0))}">{scores.get('BEST_PRACTICES', 0)}</td>
            </tr>
            """)
        
        return f"""
        <h2>Page Breakdown</h2>
        <table class="page-table">
            <tr>
                <th>Page</th>
                <th>Performance</th>
                <th>SEO</th>
                <th>Accessibility</th>
                <th>Best Practices</th>
            </tr>
            {"".join(rows)}
        </table>
        """
    
    def _build_full_task_list(self) -> str:
        """Build complete task list table."""
        rows = []
        for task in self.tasks:
            priority_class = f"priority-{task.priority.value.lower()}"
            recurring_badge = '<span class="recurring-badge">Recurring</span>' if getattr(task, 'is_recurring', False) else ""
            
            rows.append(f"""
            <tr>
                <td class="{priority_class}">{task.priority.value}</td>
                <td>{task.task_name}{recurring_badge}</td>
                <td>{task.category}</td>
            </tr>
            """)
        
        return f"""
        <h2>All Issues</h2>
        <table class="task-table">
            <tr>
                <th>Priority</th>
                <th>Issue</th>
                <th>Category</th>
            </tr>
            {"".join(rows)}
        </table>
        """
    
    def _build_footer(self) -> str:
        """Build report footer."""
        from datetime import datetime
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        return f"""
        <div class="footer">
            <p>Report generated by Scout | Mountain Meadow Systems</p>
            <p>{timestamp}</p>
        </div>
        """


def build_enhanced_report(
    client_name: str,
    summary_stats: Dict,
    tasks: List,
    comparison: Optional[Any] = None,
    page_scores: Optional[Dict] = None
) -> str:
    """
    Convenience function to build enhanced report HTML.
    """
    builder = EnhancedReportBuilder(
        client_name=client_name,
        summary_stats=summary_stats,
        tasks=tasks,
        comparison=comparison,
        page_scores=page_scores
    )
    return builder.build_html()
```

### Enhanced Email Template

```python
def build_enhanced_email(
    client_name: str,
    summary_stats: Dict,
    comparison: Optional["HistoricalComparison"],
    doc_url: str,
    sheet_url: str
) -> str:
    """
    Build enhanced email HTML with visual summary.
    """
    perf = summary_stats.get("avg_performance", 0)
    perf_color = score_color(perf)
    
    # Trend arrows for email
    trend_html = ""
    if comparison and comparison.has_previous:
        trends = []
        for t in comparison.score_trends:
            arrow = "↑" if t.delta > 2 else "↓" if t.delta < -2 else "→"
            color = "#0cce6b" if t.delta > 2 else "#ff4e42" if t.delta < -2 else "#888"
            trends.append(f'{t.category}: <span style="color: {color};">{arrow}{abs(t.delta)}</span>')
        
        trend_html = f"""
        <p style="font-size: 12px; color: #666;">
            vs {comparison.previous_date}: {" | ".join(trends)}
        </p>
        """
    
    return f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
        <h2 style="color: #1a73e8; margin-bottom: 5px;">
            {client_name} PageSpeed Audit — {datetime.now().strftime("%B %Y")}
        </h2>
        
        <div style="background: #f8f9fa; border-radius: 8px; padding: 20px; margin: 20px 0; text-align: center;">
            <div style="display: inline-block; margin: 0 20px;">
                <div style="font-size: 32px; font-weight: bold; color: {perf_color};">{perf}</div>
                <div style="font-size: 11px; color: #666; text-transform: uppercase;">Performance</div>
            </div>
            <div style="display: inline-block; margin: 0 20px;">
                <div style="font-size: 32px; font-weight: bold; color: #1a73e8;">{summary_stats.get('total_tasks', 0)}</div>
                <div style="font-size: 11px; color: #666; text-transform: uppercase;">Issues Found</div>
            </div>
            <div style="display: inline-block; margin: 0 20px;">
                <div style="font-size: 32px; font-weight: bold; color: #c5221f;">{summary_stats.get('high_priority', 0)}</div>
                <div style="font-size: 11px; color: #666; text-transform: uppercase;">High Priority</div>
            </div>
        </div>
        
        {trend_html}
        
        <p>
            <a href="{doc_url}" style="display: inline-block; background: #1a73e8; color: white; padding: 10px 20px; text-decoration: none; border-radius: 4px; margin-right: 10px;">View Full Report</a>
            <a href="{sheet_url}" style="display: inline-block; background: #fff; color: #1a73e8; padding: 10px 20px; text-decoration: none; border-radius: 4px; border: 1px solid #1a73e8;">View Task List</a>
        </p>
        
        <p style="font-size: 12px; color: #666; margin-top: 30px;">
            PDF report attached for offline reference
        </p>
    </div>
    """
```

## Acceptance Criteria

- [ ] Score cards show color-coded values (red/orange/green)
- [ ] Month-over-month comparison table with trend arrows
- [ ] "Focus on These First" section with top 3 actions
- [ ] Per-page breakdown table with scores
- [ ] Recurring issues flagged with badge
- [ ] Email shows visual summary with trend indicators
- [ ] Professional styling matches Google design language

## Dependencies

- Ticket 05: Historical Data Tracking

## Estimated Effort

3 hours
