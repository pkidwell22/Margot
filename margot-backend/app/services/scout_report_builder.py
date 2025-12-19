"""
Enhanced Report Builder — Rich visual reports for Scout audits.

Generates professional HTML reports with visual score indicators,
trend comparisons, and prioritized action recommendations.
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


def score_color(score: int) -> str:
    """Get color for a score value.

    Args:
        score: Score value (0-100)

    Returns:
        Hex color string
    """
    if score >= 90:
        return "#0cce6b"  # Green
    elif score >= 50:
        return "#ffa400"  # Orange
    else:
        return "#ff4e42"  # Red


def score_label(score: int) -> str:
    """Get label for a score value.

    Args:
        score: Score value (0-100)

    Returns:
        Label string (Good, Needs Improvement, Poor)
    """
    if score >= 90:
        return "Good"
    elif score >= 50:
        return "Needs Improvement"
    else:
        return "Poor"


def trend_arrow(delta: int) -> str:
    """Get arrow HTML for a trend delta.

    Args:
        delta: Score change value

    Returns:
        HTML span with colored arrow
    """
    if delta > 2:
        return '<span style="color: #0cce6b;">↑</span>'
    elif delta < -2:
        return '<span style="color: #ff4e42;">↓</span>'
    else:
        return '<span style="color: #888;">→</span>'


def trend_arrow_text(delta: int) -> tuple:
    """Get arrow text and color for a trend delta.

    Args:
        delta: Score change value

    Returns:
        Tuple of (arrow, color)
    """
    if delta > 2:
        return ("↑", "#0cce6b")
    elif delta < -2:
        return ("↓", "#ff4e42")
    else:
        return ("→", "#888888")


class EnhancedReportBuilder:
    """
    Builds enhanced HTML reports for Scout audits.

    Features:
    - Color-coded score cards
    - Month-over-month trend comparison
    - Top 3 priority actions
    - Per-page score breakdown
    - Recurring issue badges
    - Professional Google-style design
    """

    def __init__(
        self,
        client_name: str,
        summary_stats: Dict,
        tasks: List[Any],
        comparison: Optional[Any] = None,
        page_scores: Optional[Dict] = None
    ):
        """
        Initialize the report builder.

        Args:
            client_name: Client/company name
            summary_stats: Summary statistics dict
            tasks: List of TaskDetail objects
            comparison: Optional HistoricalComparison object
            page_scores: Optional dict of page score data
        """
        self.client_name = client_name
        self.stats = summary_stats
        self.tasks = tasks
        self.comparison = comparison
        self.page_scores = page_scores or {}

    def build_html(self) -> str:
        """Build complete HTML report.

        Returns:
            Complete HTML document string
        """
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

        html = f"""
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

        logger.debug(f"[SCOUT] Built enhanced report HTML ({len(html)} bytes)")
        return html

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
            .header .subtitle {
                color: #5f6368;
                font-size: 14px;
                margin-top: 5px;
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
            h2 {
                color: #202124;
                font-size: 20px;
                margin-top: 30px;
                margin-bottom: 15px;
            }
        """

    def _build_header(self) -> str:
        """Build report header."""
        date_str = datetime.now().strftime("%B %Y")

        return f"""
        <div class="header">
            <h1>{self.client_name}</h1>
            <div class="subtitle">PageSpeed Insights Audit Report — {date_str}</div>
        </div>
        """

    def _build_executive_summary(self) -> str:
        """Build executive summary box."""
        recurring = self.stats.get('recurring_tasks', 0)
        recurring_html = ""
        if recurring > 0:
            recurring_html = f"""
            <div class="summary-stat">
                <div class="number" style="color: #1967d2;">{recurring}</div>
                <div class="label">Recurring</div>
            </div>
            """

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
            {recurring_html}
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
            return """
            <div class="action-box" style="background: linear-gradient(135deg, #34a853 0%, #0f9d58 100%);">
                <h3>Great Job!</h3>
                <p>No high priority issues found. The site is performing well.</p>
            </div>
            """

        items = []
        for task in high_priority:
            # Try to get savings info
            savings = ""
            if hasattr(task, 'format_savings'):
                savings = task.format_savings()
            elif hasattr(task, 'potential_savings') and task.potential_savings:
                savings = task.potential_savings

            impact = f"Potential savings: {savings}" if savings else "Improves user experience"

            # Add recurring indicator
            recurring_note = ""
            if getattr(task, 'is_recurring', False):
                months = getattr(task, 'months_open', 0)
                if months > 1:
                    recurring_note = f" (recurring for {months} months)"
                else:
                    recurring_note = " (recurring)"

            items.append(f"""
            <div class="action-item">
                <div class="title">{task.task_name}{recurring_note}</div>
                <div class="impact">{impact}</div>
            </div>
            """)

        return f"""
        <div class="action-box">
            <h3>Focus on These First</h3>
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
        for page, scores in sorted(pages.items()):
            # Truncate long paths
            display_page = page if len(page) <= 40 else page[:37] + "..."

            perf = scores.get('PERFORMANCE', 0)
            seo = scores.get('SEO', 0)
            a11y = scores.get('ACCESSIBILITY', 0)
            bp = scores.get('BEST_PRACTICES', 0)

            rows.append(f"""
            <tr>
                <td title="{page}">{display_page}</td>
                <td style="color: {score_color(perf)}">{perf}</td>
                <td style="color: {score_color(seo)}">{seo}</td>
                <td style="color: {score_color(a11y)}">{a11y}</td>
                <td style="color: {score_color(bp)}">{bp}</td>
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
        if not self.tasks:
            return """
            <h2>All Issues</h2>
            <p>No issues found. Great job!</p>
            """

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
        <h2>All Issues ({len(self.tasks)})</h2>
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
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        return f"""
        <div class="footer">
            <p>Report generated by Scout | Mountain Meadow Systems</p>
            <p>{timestamp}</p>
        </div>
        """


class EnhancedEmailBuilder:
    """
    Builds enhanced HTML emails for Scout audit summaries.

    Features:
    - Visual score summary
    - Trend indicators
    - Action buttons for report and spreadsheet
    - Professional styling
    """

    def __init__(
        self,
        client_name: str,
        summary_stats: Dict,
        comparison: Optional[Any] = None,
        doc_url: str = "",
        sheet_url: str = ""
    ):
        """
        Initialize the email builder.

        Args:
            client_name: Client/company name
            summary_stats: Summary statistics dict
            comparison: Optional HistoricalComparison object
            doc_url: URL to the Google Doc report
            sheet_url: URL to the Google Sheet task list
        """
        self.client_name = client_name
        self.stats = summary_stats
        self.comparison = comparison
        self.doc_url = doc_url
        self.sheet_url = sheet_url

    def build_html(self) -> str:
        """Build complete email HTML.

        Returns:
            HTML string for email body
        """
        perf = self.stats.get("avg_performance", 0)
        perf_color = score_color(perf)

        # Build trend section
        trend_html = self._build_trend_section()

        # Build high priority section
        high_priority_html = self._build_high_priority_section()

        date_str = datetime.now().strftime("%B %Y")

        return f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #1a73e8; margin-bottom: 5px;">
                {self.client_name} PageSpeed Audit — {date_str}
            </h2>

            <div style="background: #f8f9fa; border-radius: 8px; padding: 20px; margin: 20px 0; text-align: center;">
                <div style="display: inline-block; margin: 0 20px;">
                    <div style="font-size: 32px; font-weight: bold; color: {perf_color};">{perf}</div>
                    <div style="font-size: 11px; color: #666; text-transform: uppercase;">Performance</div>
                </div>
                <div style="display: inline-block; margin: 0 20px;">
                    <div style="font-size: 32px; font-weight: bold; color: #1a73e8;">{self.stats.get('total_tasks', 0)}</div>
                    <div style="font-size: 11px; color: #666; text-transform: uppercase;">Issues Found</div>
                </div>
                <div style="display: inline-block; margin: 0 20px;">
                    <div style="font-size: 32px; font-weight: bold; color: #c5221f;">{self.stats.get('high_priority', 0)}</div>
                    <div style="font-size: 11px; color: #666; text-transform: uppercase;">High Priority</div>
                </div>
            </div>

            {trend_html}

            {high_priority_html}

            <p style="margin-top: 25px;">
                <a href="{self.doc_url}" style="display: inline-block; background: #1a73e8; color: white; padding: 10px 20px; text-decoration: none; border-radius: 4px; margin-right: 10px;">View Full Report</a>
                <a href="{self.sheet_url}" style="display: inline-block; background: #fff; color: #1a73e8; padding: 10px 20px; text-decoration: none; border-radius: 4px; border: 1px solid #1a73e8;">View Task List</a>
            </p>

            <p style="font-size: 12px; color: #666; margin-top: 30px;">
                PDF report attached for offline reference
            </p>

            <hr style="border: none; border-top: 1px solid #ddd; margin: 30px 0;">

            <p style="font-size: 11px; color: #888;">
                Report generated by Scout | Mountain Meadow Systems
            </p>
        </div>
        """

    def _build_trend_section(self) -> str:
        """Build trend comparison section for email."""
        if not self.comparison or not self.comparison.has_previous:
            return ""

        trends = []
        for t in self.comparison.score_trends:
            arrow, color = trend_arrow_text(t.delta)
            delta_str = f"+{abs(t.delta)}" if t.delta > 0 else f"-{abs(t.delta)}" if t.delta < 0 else "0"
            trends.append(f'{t.category}: <span style="color: {color};">{arrow}{delta_str}</span>')

        # Issue summary
        new_count = len(self.comparison.new_issues)
        resolved_count = len(self.comparison.resolved_issues)
        recurring_count = len(self.comparison.recurring_issues)

        issue_parts = []
        if new_count > 0:
            issue_parts.append(f'<span style="color: #c5221f;">{new_count} new</span>')
        if resolved_count > 0:
            issue_parts.append(f'<span style="color: #0cce6b;">{resolved_count} resolved</span>')
        if recurring_count > 0:
            issue_parts.append(f'<span style="color: #1967d2;">{recurring_count} recurring</span>')

        issue_html = f" | Issues: {', '.join(issue_parts)}" if issue_parts else ""

        return f"""
        <p style="font-size: 12px; color: #666; background: #f8f9fa; padding: 10px; border-radius: 4px;">
            <strong>vs {self.comparison.previous_date}:</strong> {" | ".join(trends)}{issue_html}
        </p>
        """

    def _build_high_priority_section(self) -> str:
        """Build high priority items section for email."""
        high_count = self.stats.get('high_priority', 0)

        if high_count == 0:
            return """
            <div style="background: #e6f4ea; border-radius: 8px; padding: 15px; margin: 15px 0;">
                <strong style="color: #137333;">Great Job!</strong>
                <p style="margin: 5px 0 0 0; color: #137333; font-size: 13px;">
                    No high priority issues found. The site is performing well.
                </p>
            </div>
            """

        return f"""
        <div style="background: #fce8e6; border-radius: 8px; padding: 15px; margin: 15px 0;">
            <strong style="color: #c5221f;">Action Required</strong>
            <p style="margin: 5px 0 0 0; color: #c5221f; font-size: 13px;">
                {high_count} high priority issue{'s' if high_count > 1 else ''} need{'s' if high_count == 1 else ''} attention.
                See the full report for details.
            </p>
        </div>
        """


def build_enhanced_report(
    client_name: str,
    summary_stats: Dict,
    tasks: List[Any],
    comparison: Optional[Any] = None,
    page_scores: Optional[Dict] = None
) -> str:
    """
    Convenience function to build enhanced report HTML.

    Args:
        client_name: Client/company name
        summary_stats: Summary statistics dict
        tasks: List of TaskDetail objects
        comparison: Optional HistoricalComparison object
        page_scores: Optional dict of page score data

    Returns:
        Complete HTML report string
    """
    builder = EnhancedReportBuilder(
        client_name=client_name,
        summary_stats=summary_stats,
        tasks=tasks,
        comparison=comparison,
        page_scores=page_scores
    )
    return builder.build_html()


def build_enhanced_email(
    client_name: str,
    summary_stats: Dict,
    comparison: Optional[Any] = None,
    doc_url: str = "",
    sheet_url: str = ""
) -> str:
    """
    Convenience function to build enhanced email HTML.

    Args:
        client_name: Client/company name
        summary_stats: Summary statistics dict
        comparison: Optional HistoricalComparison object
        doc_url: URL to the Google Doc report
        sheet_url: URL to the Google Sheet task list

    Returns:
        HTML string for email body
    """
    builder = EnhancedEmailBuilder(
        client_name=client_name,
        summary_stats=summary_stats,
        comparison=comparison,
        doc_url=doc_url,
        sheet_url=sheet_url
    )
    return builder.build_html()
