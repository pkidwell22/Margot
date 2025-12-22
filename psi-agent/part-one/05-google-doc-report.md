# Ticket 05: Google Doc Report Generation

## Summary

Create a report generator that produces professional Google Doc reports from Scout audit results, saved to the client's Drive folder.

## Problem

Scout needs to produce a professional, branded report document that:
- Summarizes audit findings
- Includes score tables and metrics
- Lists high-priority issues
- Links to the detailed spreadsheet
- Is stored in the client's Drive folder

## Solution

Create report generation methods in `ScoutService` that:
1. Build HTML content with professional styling
2. Upload HTML to Drive with Google Docs MIME type (auto-converts)
3. Store in the configured `report_folder_id`

## Implementation

### Add to: `app/services/scout_service.py`

```python
class ScoutService:
    # ... existing methods ...
    
    async def create_report_document(self) -> Dict[str, Any]:
        """
        Create Google Doc report in client folder.
        
        Returns:
            Dict with id, name, webViewLink
        """
        from datetime import datetime
        import tempfile
        import os
        
        now = datetime.now()
        doc_name = f"{self.config.client_name} PSI Report — {now.strftime('%B %Y')}"
        
        logger.info(f"[SCOUT] Creating report document: {doc_name}")
        
        # Build HTML content
        html_content = self._build_report_html()
        
        # Save to temp file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as f:
            f.write(html_content)
            temp_path = f.name
        
        try:
            # Upload with Google Docs MIME type → auto-converts
            result = await self.mcp_client.call_tool(
                "drive_upload_file",
                file_path=temp_path,
                name=doc_name,
                parent_folder_id=self.config.report_folder_id,
                mime_type="application/vnd.google-apps.document"
            )
            
            logger.info(f"[SCOUT] Report created: {result.get('webViewLink')}")
            
            return {
                "id": result["id"],
                "name": result["name"],
                "webViewLink": result["webViewLink"]
            }
        finally:
            # Clean up temp file
            os.unlink(temp_path)
    
    def _build_report_html(self) -> str:
        """
        Build HTML content for Google Doc report.
        
        Returns:
            HTML string with professional styling
        """
        from datetime import datetime
        
        now = datetime.now()
        stats = self.get_summary_stats()
        
        # Build scores table rows
        score_rows = self._build_score_table_rows()
        
        # Build high priority list
        high_priority_html = self._build_high_priority_list()
        
        # Build category breakdown
        category_breakdown = self._build_category_breakdown()
        
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {{
            font-family: 'Google Sans', Arial, sans-serif;
            max-width: 800px;
            margin: 0 auto;
            padding: 40px;
            color: #202124;
            line-height: 1.6;
        }}
        
        .header {{
            border-bottom: 3px solid #1a73e8;
            padding-bottom: 20px;
            margin-bottom: 30px;
        }}
        
        .client-name {{
            font-size: 32px;
            font-weight: 500;
            color: #202124;
            margin: 0;
        }}
        
        .report-title {{
            font-size: 18px;
            color: #5f6368;
            margin: 5px 0 0 0;
        }}
        
        .summary-box {{
            background: linear-gradient(135deg, #e8f0fe 0%, #f1f3f4 100%);
            padding: 25px;
            border-radius: 12px;
            margin: 25px 0;
            display: flex;
            flex-wrap: wrap;
            gap: 20px;
        }}
        
        .metric {{
            flex: 1;
            min-width: 120px;
            text-align: center;
        }}
        
        .metric-value {{
            font-size: 36px;
            font-weight: 500;
            color: #1a73e8;
        }}
        
        .metric-value.high {{
            color: #d93025;
        }}
        
        .metric-value.medium {{
            color: #f9ab00;
        }}
        
        .metric-value.low {{
            color: #1e8e3e;
        }}
        
        .metric-label {{
            font-size: 12px;
            color: #5f6368;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        
        h2 {{
            color: #202124;
            font-size: 20px;
            font-weight: 500;
            margin: 35px 0 15px 0;
            padding-bottom: 8px;
            border-bottom: 1px solid #e8eaed;
        }}
        
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 15px 0;
            font-size: 14px;
        }}
        
        th {{
            background-color: #f8f9fa;
            font-weight: 500;
            text-align: left;
            padding: 12px;
            border-bottom: 2px solid #e8eaed;
        }}
        
        td {{
            padding: 12px;
            border-bottom: 1px solid #e8eaed;
        }}
        
        tr:hover {{
            background-color: #f8f9fa;
        }}
        
        .score {{
            font-weight: 500;
            text-align: center;
        }}
        
        .score-good {{
            color: #1e8e3e;
        }}
        
        .score-needs-improvement {{
            color: #f9ab00;
        }}
        
        .score-poor {{
            color: #d93025;
        }}
        
        .priority-list {{
            list-style: none;
            padding: 0;
        }}
        
        .priority-list li {{
            padding: 12px 15px;
            margin: 8px 0;
            background: #fce8e6;
            border-left: 4px solid #d93025;
            border-radius: 4px;
        }}
        
        .priority-list li strong {{
            color: #c5221f;
        }}
        
        .category-pills {{
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            margin: 15px 0;
        }}
        
        .category-pill {{
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 13px;
            font-weight: 500;
        }}
        
        .category-pill.performance {{
            background: #e8f0fe;
            color: #1967d2;
        }}
        
        .category-pill.accessibility {{
            background: #fef7e0;
            color: #e37400;
        }}
        
        .category-pill.seo {{
            background: #e6f4ea;
            color: #137333;
        }}
        
        .category-pill.best-practices {{
            background: #f3e8fd;
            color: #8430ce;
        }}
        
        .cta-box {{
            background: #1a73e8;
            color: white;
            padding: 20px;
            border-radius: 8px;
            margin: 25px 0;
            text-align: center;
        }}
        
        .cta-box a {{
            color: white;
            text-decoration: underline;
        }}
        
        .methodology {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            margin: 25px 0;
        }}
        
        .methodology ul {{
            margin: 10px 0;
            padding-left: 20px;
        }}
        
        .methodology li {{
            margin: 5px 0;
        }}
        
        .footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #e8eaed;
            color: #5f6368;
            font-size: 12px;
            text-align: center;
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1 class="client-name">{self.config.client_name}</h1>
        <p class="report-title">PageSpeed Insights Audit Report — {now.strftime('%B %Y')}</p>
    </div>
    
    <div class="summary-box">
        <div class="metric">
            <div class="metric-value">{stats['pages_analyzed']}</div>
            <div class="metric-label">Pages Analyzed</div>
        </div>
        <div class="metric">
            <div class="metric-value">{stats['total_tasks']}</div>
            <div class="metric-label">Issues Found</div>
        </div>
        <div class="metric">
            <div class="metric-value high">{stats['high_priority']}</div>
            <div class="metric-label">High Priority</div>
        </div>
        <div class="metric">
            <div class="metric-value medium">{stats['medium_priority']}</div>
            <div class="metric-label">Medium Priority</div>
        </div>
        <div class="metric">
            <div class="metric-value low">{stats['low_priority']}</div>
            <div class="metric-label">Low Priority</div>
        </div>
    </div>
    
    <h2>Overall Scores (Mobile)</h2>
    <table>
        <thead>
            <tr>
                <th>Page</th>
                <th>Performance</th>
                <th>SEO</th>
                <th>Accessibility</th>
                <th>Best Practices</th>
            </tr>
        </thead>
        <tbody>
            {score_rows}
        </tbody>
    </table>
    
    <h2>Average Scores</h2>
    <div class="category-pills">
        <span class="category-pill performance">Performance: {stats['avg_performance']}</span>
        <span class="category-pill seo">SEO: {stats['avg_seo']}</span>
        <span class="category-pill accessibility">Accessibility: {stats['avg_accessibility']}</span>
        <span class="category-pill best-practices">Best Practices: {stats['avg_best_practices']}</span>
    </div>
    
    <h2>High Priority Issues</h2>
    {high_priority_html}
    
    <h2>Issues by Category</h2>
    {category_breakdown}
    
    <div class="cta-box">
        <strong>View Full Task List</strong><br>
        <a href="https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}">Open in Google Sheets →</a>
    </div>
    
    <div class="methodology">
        <strong>Methodology</strong>
        <ul>
            <li><strong>Data Source:</strong> Google Analytics 4 (last 30 days)</li>
            <li><strong>Analysis:</strong> Google PageSpeed Insights API v5</li>
            <li><strong>Strategies:</strong> Mobile + Desktop</li>
            <li><strong>Categories:</strong> Performance, SEO, Accessibility, Best Practices</li>
        </ul>
    </div>
    
    <div class="footer">
        Report generated by Scout | Mountain Meadow Systems<br>
        {now.strftime('%Y-%m-%d %H:%M:%S')}
    </div>
</body>
</html>"""
        
        return html
    
    def _build_score_table_rows(self) -> str:
        """Build HTML table rows for page scores."""
        rows = []
        
        for key, data in self.page_scores.items():
            if data["strategy"] != "mobile":
                continue
            
            cats = data.get("categories", {})
            page = data["page"]
            if len(page) > 40:
                page = page[:37] + "..."
            
            perf = cats.get("PERFORMANCE", "N/A")
            seo = cats.get("SEO", "N/A")
            a11y = cats.get("ACCESSIBILITY", "N/A")
            bp = cats.get("BEST_PRACTICES", "N/A")
            
            rows.append(f"""
            <tr>
                <td>{page}</td>
                <td class="score {self._score_class(perf)}">{perf}</td>
                <td class="score {self._score_class(seo)}">{seo}</td>
                <td class="score {self._score_class(a11y)}">{a11y}</td>
                <td class="score {self._score_class(bp)}">{bp}</td>
            </tr>
            """)
        
        return "\n".join(rows)
    
    def _score_class(self, score) -> str:
        """Get CSS class for score value."""
        if score == "N/A":
            return ""
        if score >= 90:
            return "score-good"
        elif score >= 50:
            return "score-needs-improvement"
        else:
            return "score-poor"
    
    def _build_high_priority_list(self) -> str:
        """Build HTML list of high priority issues."""
        high_tasks = [t for t in self.tasks if t.priority == Priority.HIGH][:5]
        
        if not high_tasks:
            return "<p>No high priority issues found. Great job!</p>"
        
        items = []
        for task in high_tasks:
            items.append(f"<li><strong>{task.task_name}</strong></li>")
        
        return f'<ol class="priority-list">{"".join(items)}</ol>'
    
    def _build_category_breakdown(self) -> str:
        """Build category breakdown summary."""
        categories = {"PERFORMANCE": 0, "ACCESSIBILITY": 0, "SEO": 0, "BEST_PRACTICES": 0}
        
        for task in self.tasks:
            if task.category in categories:
                categories[task.category] += 1
        
        items = []
        for cat, count in categories.items():
            if count > 0:
                cat_name = cat.replace("_", " ").title()
                items.append(f"<li>{cat_name}: {count} issue(s)</li>")
        
        return f"<ul>{''.join(items)}</ul>" if items else "<p>No issues categorized.</p>"
```

## Testing

### Add to: `tests/test_scout_service.py`

```python
class TestReportGeneration:
    
    def test_build_report_html_structure(self):
        config = ScoutConfig(
            client_name="Test Client",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        service = ScoutService(config, Mock())
        
        # Add some mock data
        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "url": "https://example.com/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            }
        }
        service.tasks = [
            Task(
                task_name="Test task",
                priority=Priority.HIGH,
                comment="Test comment",
                source_audit="test-audit",
                affected_pages=["/"],
                category="PERFORMANCE"
            )
        ]
        
        html = service._build_report_html()
        
        # Check structure
        assert "Test Client" in html
        assert "PageSpeed Insights Audit Report" in html
        assert "Pages Analyzed" in html
        assert "High Priority" in html
        assert "sheet_id" in html  # Spreadsheet link
        assert "Mountain Meadow Systems" in html  # Footer
    
    def test_score_class_good(self):
        service = ScoutService(Mock(), Mock())
        assert service._score_class(95) == "score-good"
        assert service._score_class(90) == "score-good"
    
    def test_score_class_needs_improvement(self):
        service = ScoutService(Mock(), Mock())
        assert service._score_class(75) == "score-needs-improvement"
        assert service._score_class(50) == "score-needs-improvement"
    
    def test_score_class_poor(self):
        service = ScoutService(Mock(), Mock())
        assert service._score_class(49) == "score-poor"
        assert service._score_class(0) == "score-poor"
    
    @pytest.mark.asyncio
    @patch('app.services.scout_service.ScoutService._build_report_html')
    async def test_create_report_document(self, mock_build_html):
        mock_build_html.return_value = "<html>Test</html>"
        
        mock_client = AsyncMock()
        mock_client.call_tool.return_value = {
            "id": "doc123",
            "name": "Test Report",
            "webViewLink": "https://docs.google.com/document/d/doc123"
        }
        
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        service = ScoutService(config, mock_client)
        
        result = await service.create_report_document()
        
        assert result["id"] == "doc123"
        mock_client.call_tool.assert_called_once()
        call_args = mock_client.call_tool.call_args
        assert call_args[0][0] == "drive_upload_file"
        assert call_args[1]["parent_folder_id"] == "folder_id"
        assert call_args[1]["mime_type"] == "application/vnd.google-apps.document"
```

## Acceptance Criteria

- [ ] `create_report_document()` creates Google Doc in configured folder
- [ ] Report includes executive summary with metrics
- [ ] Report includes scores table for all analyzed pages
- [ ] Report includes high priority issues list
- [ ] Report includes category breakdown
- [ ] Report links to spreadsheet
- [ ] Professional styling renders correctly in Google Docs
- [ ] Footer includes "Mountain Meadow Systems" branding
- [ ] Unit tests pass with >80% coverage

## Dependencies

None — uses existing `drive_upload_file` tool.

## Notes

- HTML → Google Docs conversion works well but some CSS features may not translate perfectly
- Keep styling simple: Google Docs converts basic CSS well
- Tables, lists, colors, and fonts work reliably
- Flexbox/grid layouts may not convert properly

## Estimated Effort

3 hours
