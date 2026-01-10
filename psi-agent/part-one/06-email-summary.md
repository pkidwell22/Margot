# Ticket 06: Email with PDF Attachment

## Summary

Add email sending functionality to Scout that exports the Google Doc report as PDF and sends a summary email with the PDF attached.

## Problem

Scout needs to notify the client when an audit is complete by:
1. Exporting the Google Doc report as PDF
2. Composing a summary email with key findings
3. Attaching the PDF for offline reference
4. Including links to the full doc and spreadsheet

## Dependencies

- **Ticket 02**: Gmail attachments support
- **Ticket 05**: Google Doc report generation

## Solution

Add `send_summary_email()` method to `ScoutService` that:
1. Exports the report doc as PDF using `export_google_doc`
2. Builds a concise summary email
3. Sends via Gmail with PDF attachment

## Implementation

### Add to: `app/services/scout_service.py`

```python
class ScoutService:
    # ... existing methods ...
    
    async def send_summary_email(self, doc_id: str, doc_name: str) -> Dict[str, Any]:
        """
        Send summary email with PDF attachment.
        
        Args:
            doc_id: Google Doc ID for PDF export
            doc_name: Document name for attachment filename
            
        Returns:
            Dict with email id and thread id
        """
        from datetime import datetime
        import tempfile
        import base64
        import os
        
        now = datetime.now()
        logger.info(f"[SCOUT] Sending summary email to {self.config.email_recipient}")
        
        # Step 1: Export Google Doc as PDF
        pdf_result = await self.mcp_client.call_tool(
            "drive_export_google_doc",
            file_id=doc_id,
            format="pdf"
        )
        
        # PDF content is base64 encoded
        pdf_content = pdf_result.get("content")
        
        # Save to temp file
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', delete=False) as f:
            f.write(base64.b64decode(pdf_content))
            pdf_path = f.name
        
        try:
            # Step 2: Build email content
            html_body = self._build_email_html(doc_id)
            
            # Step 3: Send email with attachment
            subject = f"[Scout] {self.config.client_name} PSI Audit — {now.strftime('%B %Y')}"
            
            result = await self.mcp_client.call_tool(
                "gmail_send_message",
                to=self.config.email_recipient,
                subject=subject,
                body=html_body,
                is_html=True,
                attachments=[{
                    "path": pdf_path,
                    "filename": f"{doc_name}.pdf"
                }]
            )
            
            logger.info(f"[SCOUT] Email sent: {result.get('id')}")
            
            return result
            
        finally:
            # Clean up temp file
            os.unlink(pdf_path)
    
    def _build_email_html(self, doc_id: str) -> str:
        """
        Build HTML email body with summary.
        
        Args:
            doc_id: Google Doc ID for link
            
        Returns:
            HTML string
        """
        from datetime import datetime
        
        now = datetime.now()
        stats = self.get_summary_stats()
        
        # Build high priority list
        high_tasks = [t for t in self.tasks if t.priority == Priority.HIGH][:3]
        high_priority_items = ""
        if high_tasks:
            for task in high_tasks:
                high_priority_items += f"<li>{task.task_name}</li>"
        else:
            high_priority_items = "<li>No high priority issues found</li>"
        
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
        }}
        
        h1 {{
            color: #1a73e8;
            font-size: 24px;
            margin-bottom: 20px;
        }}
        
        .stats-grid {{
            display: table;
            width: 100%;
            margin: 20px 0;
            border-collapse: collapse;
        }}
        
        .stat-row {{
            display: table-row;
        }}
        
        .stat-cell {{
            display: table-cell;
            padding: 15px;
            text-align: center;
            border: 1px solid #e0e0e0;
            width: 33%;
        }}
        
        .stat-value {{
            font-size: 28px;
            font-weight: bold;
            color: #1a73e8;
        }}
        
        .stat-value.high {{
            color: #d93025;
        }}
        
        .stat-label {{
            font-size: 12px;
            color: #666;
            text-transform: uppercase;
        }}
        
        h2 {{
            color: #333;
            font-size: 18px;
            margin-top: 25px;
            margin-bottom: 10px;
        }}
        
        .key-findings {{
            background: #f5f5f5;
            padding: 15px;
            border-radius: 8px;
            margin: 15px 0;
        }}
        
        .key-findings ul {{
            margin: 10px 0;
            padding-left: 20px;
        }}
        
        .key-findings li {{
            margin: 5px 0;
        }}
        
        .cta-button {{
            display: inline-block;
            background: #1a73e8;
            color: white !important;
            padding: 12px 24px;
            text-decoration: none;
            border-radius: 4px;
            margin: 5px 10px 5px 0;
            font-weight: 500;
        }}
        
        .cta-secondary {{
            background: #f1f3f4;
            color: #333 !important;
        }}
        
        .footer {{
            margin-top: 30px;
            padding-top: 15px;
            border-top: 1px solid #e0e0e0;
            font-size: 12px;
            color: #666;
        }}
        
        .attachment-note {{
            background: #e8f0fe;
            padding: 10px 15px;
            border-radius: 4px;
            margin: 15px 0;
            font-size: 14px;
        }}
    </style>
</head>
<body>
    <h1>{self.config.client_name} PageSpeed Audit — {now.strftime('%B %Y')}</h1>
    
    <p>Hi,</p>
    
    <p>The monthly PageSpeed Insights audit for <strong>{self.config.client_name}</strong> is complete.</p>
    
    <div class="stats-grid">
        <div class="stat-row">
            <div class="stat-cell">
                <div class="stat-value">{stats['pages_analyzed']}</div>
                <div class="stat-label">Pages Analyzed</div>
            </div>
            <div class="stat-cell">
                <div class="stat-value">{stats['total_tasks']}</div>
                <div class="stat-label">Issues Found</div>
            </div>
            <div class="stat-cell">
                <div class="stat-value high">{stats['high_priority']}</div>
                <div class="stat-label">High Priority</div>
            </div>
        </div>
    </div>
    
    <div class="key-findings">
        <h2 style="margin-top: 0;">Key Findings</h2>
        <ul>
            <li><strong>Performance:</strong> Average score of {stats['avg_performance']} (mobile)</li>
            <li><strong>SEO:</strong> Average score of {stats['avg_seo']}</li>
            <li><strong>Accessibility:</strong> Average score of {stats['avg_accessibility']}</li>
        </ul>
    </div>
    
    <h2>Top Priority Issues</h2>
    <ol>
        {high_priority_items}
    </ol>
    
    <p style="margin-top: 25px;">
        <a href="https://docs.google.com/document/d/{doc_id}" class="cta-button">View Full Report</a>
        <a href="https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}" class="cta-button cta-secondary">View Task List</a>
    </p>
    
    <div class="attachment-note">
        📎 PDF report attached for offline reference
    </div>
    
    <div class="footer">
        Report generated by Scout | Mountain Meadow Systems<br>
        {now.strftime('%Y-%m-%d %H:%M:%S')}
    </div>
</body>
</html>"""
        
        return html
```

## Integration with Main Workflow

### Update `run_monthly_audit()` in `scout_service.py`:

```python
async def run_monthly_audit(self) -> Dict:
    """Execute complete monthly audit workflow."""
    logger.info(f"[SCOUT] Starting monthly audit for {self.config.client_name}")
    
    try:
        # 1. Discover top pages from GA4
        top_pages = await self.discover_top_pages()
        logger.info(f"[SCOUT] Found {len(top_pages)} pages to analyze")
        
        # 2. Run PageSpeed on each page
        await self.analyze_pages(top_pages)
        
        # 3. Generate tasks from findings
        self.generate_tasks()
        logger.info(f"[SCOUT] Generated {len(self.tasks)} tasks")
        
        # 4. Update Google Sheet
        sheet_result = await self._update_spreadsheet()
        
        # 5. Create Google Doc report
        doc_result = await self.create_report_document()
        logger.info(f"[SCOUT] Created report: {doc_result['webViewLink']}")
        
        # 6. Send email with PDF attachment
        email_result = await self.send_summary_email(
            doc_id=doc_result["id"],
            doc_name=doc_result["name"]
        )
        
        stats = self.get_summary_stats()
        
        return {
            "success": True,
            "client": self.config.client_name,
            "pages_analyzed": stats["pages_analyzed"],
            "tasks_generated": stats["total_tasks"],
            "high_priority": stats["high_priority"],
            "medium_priority": stats["medium_priority"],
            "low_priority": stats["low_priority"],
            "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}",
            "report_url": doc_result["webViewLink"],
            "sheet_name": sheet_result.get("sheet_name"),
            "email_id": email_result.get("id")
        }
        
    except Exception as e:
        logger.error(f"[SCOUT] Audit failed: {e}")
        raise
```

## Testing

### Add to: `tests/test_scout_service.py`

```python
class TestEmailSummary:
    
    def test_build_email_html_structure(self):
        config = ScoutConfig(
            client_name="Test Client",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        service = ScoutService(config, Mock())
        
        # Add mock data
        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            }
        }
        service.tasks = [
            Task(
                task_name="Fix images",
                priority=Priority.HIGH,
                comment="Test",
                source_audit="test",
                affected_pages=["/"],
                category="PERFORMANCE"
            )
        ]
        
        html = service._build_email_html("doc123")
        
        assert "Test Client" in html
        assert "PageSpeed Audit" in html
        assert "doc123" in html  # Doc link
        assert "sheet_id" in html  # Sheet link
        assert "PDF report attached" in html
        assert "Mountain Meadow Systems" in html
    
    def test_email_includes_stats(self):
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        service = ScoutService(config, Mock())
        
        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            }
        }
        service.tasks = []
        
        html = service._build_email_html("doc123")
        
        assert "Pages Analyzed" in html
        assert "Issues Found" in html
        assert "High Priority" in html
    
    @pytest.mark.asyncio
    async def test_send_summary_email(self):
        mock_client = AsyncMock()
        
        # Mock PDF export
        mock_client.call_tool.side_effect = [
            # First call: export PDF
            {"content": base64.b64encode(b"fake pdf content").decode()},
            # Second call: send email
            {"id": "email123", "threadId": "thread456"}
        ]
        
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        service = ScoutService(config, mock_client)
        service.page_scores = {}
        service.tasks = []
        
        result = await service.send_summary_email("doc123", "Test Report")
        
        assert result["id"] == "email123"
        
        # Verify PDF export was called
        export_call = mock_client.call_tool.call_args_list[0]
        assert export_call[0][0] == "drive_export_google_doc"
        assert export_call[1]["file_id"] == "doc123"
        assert export_call[1]["format"] == "pdf"
        
        # Verify email was sent with attachment
        email_call = mock_client.call_tool.call_args_list[1]
        assert email_call[0][0] == "gmail_send_message"
        assert email_call[1]["to"] == "test@example.com"
        assert email_call[1]["is_html"] == True
        assert "attachments" in email_call[1]
        assert email_call[1]["attachments"][0]["filename"] == "Test Report.pdf"
```

## Acceptance Criteria

- [ ] `send_summary_email()` exports doc as PDF
- [ ] Email subject follows format: `[Scout] {Client} PSI Audit — {Month} {Year}`
- [ ] Email body includes key stats (pages, issues, high priority)
- [ ] Email includes links to doc and spreadsheet
- [ ] PDF attachment included with proper filename
- [ ] Email styling renders correctly in Gmail/Outlook
- [ ] Unit tests pass with >80% coverage

## Dependencies

- **Ticket 02**: Gmail attachments support
- **Ticket 05**: Google Doc report generation

## Estimated Effort

2 hours
