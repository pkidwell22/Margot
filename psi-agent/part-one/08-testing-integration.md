# Ticket 08: Testing & Gate Depot Dry Run

## Summary

Comprehensive testing of the Scout system with a live dry run against Gate Depot.

## Problem

Before Scout can be used in production, we need to:
1. Look up Gate Depot's GA4 property ID
2. Run a complete end-to-end test
3. Verify all outputs match expected format
4. Fix any issues discovered during testing

## Dependencies

All previous tickets (01-07) must be completed.

## Pre-Implementation Tasks

### 1. Look Up Gate Depot GA4 Property ID

```python
# Query GA4 account summaries to find Gate Depot property
from google.analytics.admin import AnalyticsAdminServiceClient

# Or use the MCP tool:
# result = await mcp_client.call_tool("get_account_summaries")
# Find property for gatedepot.com
```

**Action:** Use `find_ga4_property` tool with query "gatedepot.com" to get property ID.

### 2. Verify OAuth Permissions

Confirm productivity connection has access to:
- [ ] Target spreadsheet: `1QY1jpRyD0UypdjgHLM4ubwVVIk7s8OD0tmC9p89hrXk`
- [ ] Target folder: `12ucvIGXipEjExRzaUUjwtySRQBKoKFF0`
- [ ] Gmail send capability

### 3. Test PageSpeed on Gate Depot

Run a quick PSI test to see baseline scores:
```bash
curl "https://www.googleapis.com/pagespeedonline/v5/runPagespeed?url=https://gatedepot.com&strategy=mobile"
```

## Integration Test Plan

### Test 1: GA4 Page Discovery

```python
@pytest.mark.integration
async def test_ga4_page_discovery():
    """Test GA4 returns valid pages for Gate Depot."""
    config = GATE_DEPOT_CONFIG
    mcp_client = await get_mcp_client()
    service = ScoutService(config, mcp_client)
    
    pages = await service.discover_top_pages()
    
    assert len(pages) > 0
    assert len(pages) <= 10
    
    # Should not include excluded paths
    for page in pages:
        assert "/cart" not in page.lower()
        assert "/checkout" not in page.lower()
        assert "/account" not in page.lower()
    
    print(f"Discovered pages: {pages}")
```

### Test 2: PageSpeed Analysis

```python
@pytest.mark.integration
async def test_pagespeed_analysis():
    """Test PSI returns valid scores for Gate Depot."""
    config = GATE_DEPOT_CONFIG
    mcp_client = await get_mcp_client()
    service = ScoutService(config, mcp_client)
    
    # Test single page
    await service.analyze_pages(["/"])
    
    assert len(service.page_scores) >= 2  # mobile + desktop
    
    for key, data in service.page_scores.items():
        assert "categories" in data
        assert "PERFORMANCE" in data["categories"]
        assert 0 <= data["categories"]["PERFORMANCE"] <= 100
    
    print(f"Page scores: {service.page_scores}")
```

### Test 3: Task Generation

```python
@pytest.mark.integration
async def test_task_generation():
    """Test task generation produces valid tasks."""
    config = GATE_DEPOT_CONFIG
    mcp_client = await get_mcp_client()
    service = ScoutService(config, mcp_client)
    
    await service.analyze_pages(["/"])
    tasks = service.generate_tasks()
    
    assert len(tasks) > 0
    
    for task in tasks:
        assert task.task_name
        assert task.priority in [Priority.HIGH, Priority.MEDIUM, Priority.LOW]
        assert len(task.affected_pages) > 0
    
    print(f"Generated {len(tasks)} tasks")
    for task in tasks[:5]:
        print(f"  [{task.priority.value}] {task.task_name}")
```

### Test 4: Spreadsheet Creation

```python
@pytest.mark.integration
async def test_spreadsheet_creation():
    """Test spreadsheet output matches expected format."""
    config = GATE_DEPOT_CONFIG
    mcp_client = await get_mcp_client()
    
    # Create test sheet
    formatter = SheetsFormatter(config.spreadsheet_id)
    sheet_name = "TEST-" + generate_sheet_name()
    
    # Create sheet tab
    create_request = formatter.build_create_sheet_request(sheet_name)
    result = await mcp_client.call_tool(
        "sheets_batch_update",
        spreadsheet_id=config.spreadsheet_id,
        requests=[create_request]
    )
    
    sheet_id = result["replies"][0]["addSheet"]["properties"]["sheetId"]
    
    # Apply formatting
    format_requests = formatter.build_all_formatting_requests(sheet_id, task_count=5)
    await mcp_client.call_tool(
        "sheets_batch_update",
        spreadsheet_id=config.spreadsheet_id,
        requests=format_requests
    )
    
    # Write test data
    test_rows = [
        formatter.get_headers(),
        formatter.task_to_row("Test task 1", "High", "Test comment"),
        formatter.task_to_row("Test task 2", "Medium", "Another comment"),
    ]
    
    await mcp_client.call_tool(
        "sheets_update_values",
        spreadsheet_id=config.spreadsheet_id,
        range=f"'{sheet_name}'!A1",
        values=test_rows,
        value_input_option="RAW"
    )
    
    print(f"Created test sheet: {sheet_name}")
    print(f"URL: https://docs.google.com/spreadsheets/d/{config.spreadsheet_id}")
    
    # Manual verification required:
    # - Check dropdowns work
    # - Check column widths
    # - Check header formatting
    # - Check priority colors
```

### Test 5: Google Doc Creation

```python
@pytest.mark.integration
async def test_google_doc_creation():
    """Test Google Doc report creation."""
    config = GATE_DEPOT_CONFIG
    mcp_client = await get_mcp_client()
    service = ScoutService(config, mcp_client)
    
    # Add mock data
    service.page_scores = {
        "/:mobile": {
            "page": "/",
            "url": "https://gatedepot.com/",
            "strategy": "mobile",
            "categories": {"PERFORMANCE": 65, "SEO": 85, "ACCESSIBILITY": 78, "BEST_PRACTICES": 92}
        }
    }
    service.tasks = [
        Task(
            task_name="Test optimization task",
            priority=Priority.HIGH,
            comment="Test comment",
            source_audit="test",
            affected_pages=["/"],
            category="PERFORMANCE"
        )
    ]
    
    result = await service.create_report_document()
    
    assert result["id"]
    assert result["webViewLink"]
    
    print(f"Created doc: {result['webViewLink']}")
    
    # Manual verification:
    # - Check formatting renders correctly
    # - Check tables look good
    # - Check links work
```

### Test 6: Email with Attachment

```python
@pytest.mark.integration
async def test_email_with_attachment():
    """Test email sending with PDF attachment."""
    config = GATE_DEPOT_CONFIG
    mcp_client = await get_mcp_client()
    service = ScoutService(config, mcp_client)
    
    # Create a test doc first
    service.page_scores = {"/:mobile": {"page": "/", "strategy": "mobile", "categories": {}}}
    service.tasks = []
    
    doc_result = await service.create_report_document()
    
    # Send email
    email_result = await service.send_summary_email(
        doc_id=doc_result["id"],
        doc_name=doc_result["name"]
    )
    
    assert email_result["id"]
    
    print(f"Sent email: {email_result['id']}")
    
    # Manual verification:
    # - Check email arrived
    # - Check PDF attachment opens
    # - Check links work
```

### Test 7: Full End-to-End

```python
@pytest.mark.integration
async def test_full_audit():
    """Full end-to-end test of Scout audit."""
    config = GATE_DEPOT_CONFIG
    mcp_client = await get_mcp_client()
    service = ScoutService(config, mcp_client)
    
    result = await service.run_monthly_audit()
    
    assert result["success"] == True
    assert result["pages_analyzed"] > 0
    assert result["tasks_generated"] >= 0
    assert result["spreadsheet_url"]
    assert result["report_url"]
    assert result["email_id"]
    
    print("=== FULL AUDIT RESULTS ===")
    print(f"Client: {result['client']}")
    print(f"Pages analyzed: {result['pages_analyzed']}")
    print(f"Tasks generated: {result['tasks_generated']}")
    print(f"  High: {result['high_priority']}")
    print(f"  Medium: {result['medium_priority']}")
    print(f"  Low: {result['low_priority']}")
    print(f"Spreadsheet: {result['spreadsheet_url']}")
    print(f"Report: {result['report_url']}")
    print(f"Sheet: {result['sheet_name']}")
```

## Verification Checklist

### Spreadsheet Output
- [ ] New sheet tab created with name `MM-YYYY PSI Audit`
- [ ] Header row: Approval | Status | Priority | Est. Hours | Task name | Owner | Comment
- [ ] Header row is bold with gray background
- [ ] Header row is frozen
- [ ] Column A (Approval): Dropdown with "Approved", "Not Approved"
- [ ] Column B (Status): Dropdown with "Done", "Not Started", "In Progress"
- [ ] Column C (Priority): Dropdown with "High", "Medium", "Low"
- [ ] Column C has conditional formatting (red/yellow/green)
- [ ] Column D (Est. Hours): Empty for all rows
- [ ] Column E (Task name): Has text wrapping
- [ ] Column F (Owner): Empty for all rows
- [ ] Column G (Comment): Has text wrapping
- [ ] Column widths: A=100, B=100, C=80, D=80, E=450, F=80, G=300

### Google Doc Report
- [ ] Created in folder `12ucvIGXipEjExRzaUUjwtySRQBKoKFF0`
- [ ] Named `{Client} PSI Report — {Month} {Year}`
- [ ] Has executive summary with metrics
- [ ] Has scores table with all pages
- [ ] Has high priority issues list
- [ ] Has link to spreadsheet (clickable)
- [ ] Has Mountain Meadow Systems footer
- [ ] Renders properly (no HTML artifacts)

### Email
- [ ] Sent to [REDACTED_EMAIL]
- [ ] Subject: `[Scout] Gate Depot PSI Audit — {Month} {Year}`
- [ ] Has stats summary (pages, issues, high priority)
- [ ] Has link to doc (clickable)
- [ ] Has link to spreadsheet (clickable)
- [ ] Has PDF attachment
- [ ] PDF opens correctly
- [ ] PDF matches Google Doc content

### Error Handling
- [ ] Handles missing GA4 data gracefully
- [ ] Handles PSI API errors gracefully
- [ ] Handles OAuth errors gracefully
- [ ] Job status reflects failures accurately

## Bug Fixes & Adjustments

Document any issues found during testing and fixes applied:

### Issue Log

| # | Issue | Severity | Fix Applied | Status |
|---|-------|----------|-------------|--------|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |

## Performance Metrics

Record timing for optimization:

| Step | Duration | Notes |
|------|----------|-------|
| GA4 query | | |
| PSI per page | | |
| Total PSI (10 pages × 2 strategies) | | |
| Sheet creation | | |
| Doc creation | | |
| PDF export | | |
| Email send | | |
| **Total** | | |

## Acceptance Criteria

- [ ] Gate Depot GA4 property ID identified and configured
- [ ] All integration tests pass
- [ ] Spreadsheet output matches screenshot exactly
- [ ] Google Doc renders professionally
- [ ] Email delivered with working attachment
- [ ] No critical bugs remaining
- [ ] Performance acceptable (<5 min total)

## Post-Testing Cleanup

After successful testing:
1. Delete test sheet tabs (any starting with "TEST-")
2. Delete test documents from Drive folder
3. Update `GATE_DEPOT_CONFIG` with correct GA4 property ID
4. Document any configuration changes needed

## Estimated Effort

3 hours

## Notes

- Run tests during off-peak hours to avoid API rate limits
- PageSpeed API has 25 queries/100 seconds limit
- Full audit with 10 pages × 2 strategies = 20 PSI calls
- Budget ~2 minutes for PSI analysis phase
