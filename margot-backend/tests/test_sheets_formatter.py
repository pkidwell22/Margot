"""Unit tests for Sheets Formatter Service."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.sheets_formatter import (
    SheetsFormatter, ColumnConfig, SCOUT_COLUMNS, generate_sheet_name,
    SpreadsheetConfig, EnhancedSheetsFormatter, COLORS,
    apply_enhanced_formatting
)


class TestColors:
    """Tests for COLORS dictionary."""

    def test_all_colors_defined(self):
        """Test that all expected colors are defined."""
        expected = [
            "red_bg", "red_row", "yellow_bg", "yellow_row",
            "green_bg", "green_row", "header_bg", "header_text",
            "summary_bg", "link_text"
        ]
        for color in expected:
            assert color in COLORS

    def test_colors_have_rgb_values(self):
        """Test that all colors have red, green, blue values."""
        for name, color in COLORS.items():
            assert "red" in color, f"{name} missing red"
            assert "green" in color, f"{name} missing green"
            assert "blue" in color, f"{name} missing blue"

    def test_colors_in_valid_range(self):
        """Test that all RGB values are between 0 and 1."""
        for name, color in COLORS.items():
            for channel in ["red", "green", "blue"]:
                assert 0 <= color[channel] <= 1, f"{name}.{channel} out of range"


class TestSpreadsheetConfig:
    """Tests for SpreadsheetConfig dataclass."""

    def test_default_column_indices(self):
        """Test default column index values."""
        config = SpreadsheetConfig(spreadsheet_id="test", sheet_name="Sheet1")
        assert config.col_approval == 0
        assert config.col_status == 1
        assert config.col_priority == 2
        assert config.col_est_hours == 3
        assert config.col_task_name == 4
        assert config.col_owner == 5
        assert config.col_comment == 6
        assert config.col_hint == 7
        assert config.col_link == 8

    def test_default_row_indices(self):
        """Test default row index values."""
        config = SpreadsheetConfig(spreadsheet_id="test", sheet_name="Sheet1")
        assert config.row_header == 0
        assert config.row_summary == 1
        assert config.row_data_start == 2

    def test_total_columns(self):
        """Test total_columns property returns 9."""
        config = SpreadsheetConfig(spreadsheet_id="test", sheet_name="Sheet1")
        assert config.total_columns == 9


class TestColumnConfig:
    """Tests for ColumnConfig and SCOUT_COLUMNS."""

    def test_scout_columns_count(self):
        """Test that SCOUT_COLUMNS has 9 columns (including Link)."""
        assert len(SCOUT_COLUMNS) == 9

    def test_scout_columns_have_required_fields(self):
        """Test that all columns have header and width."""
        for col in SCOUT_COLUMNS:
            assert col.header is not None
            assert col.width > 0

    def test_validation_columns(self):
        """Test that 3 columns have dropdown validation."""
        validation_cols = [c for c in SCOUT_COLUMNS if c.validation]
        assert len(validation_cols) == 3  # Approval, Status, Priority

    def test_wrap_text_columns(self):
        """Test that 3 columns have text wrapping."""
        wrap_cols = [c for c in SCOUT_COLUMNS if c.wrap_text]
        assert len(wrap_cols) == 3  # Task name, Comment, Hint

    def test_column_widths(self):
        """Test specific column widths match requirements."""
        widths = {col.header: col.width for col in SCOUT_COLUMNS}
        assert widths["Approval"] == 100
        assert widths["Status"] == 100
        assert widths["Priority"] == 80
        assert widths["Est. Hours"] == 80
        assert widths["Task name"] == 400
        assert widths["Owner"] == 80
        assert widths["Comment"] == 350
        assert widths["Hint"] == 300
        assert widths["Link"] == 60

    def test_approval_validation_values(self):
        """Test Approval column has correct dropdown values."""
        approval_col = next(c for c in SCOUT_COLUMNS if c.header == "Approval")
        assert "Approved" in approval_col.validation
        assert "Not Approved" in approval_col.validation

    def test_status_validation_values(self):
        """Test Status column has correct dropdown values."""
        status_col = next(c for c in SCOUT_COLUMNS if c.header == "Status")
        assert "Done" in status_col.validation
        assert "Not Started" in status_col.validation
        assert "In Progress" in status_col.validation

    def test_priority_validation_values(self):
        """Test Priority column has correct dropdown values."""
        priority_col = next(c for c in SCOUT_COLUMNS if c.header == "Priority")
        assert "High" in priority_col.validation
        assert "Medium" in priority_col.validation
        assert "Low" in priority_col.validation

    def test_link_column_exists(self):
        """Test Link column is present."""
        link_col = next((c for c in SCOUT_COLUMNS if c.header == "Link"), None)
        assert link_col is not None
        assert link_col.width == 60


class TestSheetsFormatter:
    """Tests for SheetsFormatter class."""

    def test_init(self):
        """Test formatter initialization."""
        formatter = SheetsFormatter("test_spreadsheet_id")
        assert formatter.spreadsheet_id == "test_spreadsheet_id"

    def test_create_sheet_request(self):
        """Test create sheet request generation."""
        formatter = SheetsFormatter("test_id")
        request = formatter.build_create_sheet_request("Test Sheet")

        assert "addSheet" in request
        assert request["addSheet"]["properties"]["title"] == "Test Sheet"
        assert request["addSheet"]["properties"]["gridProperties"]["frozenRowCount"] == 1
        assert request["addSheet"]["properties"]["gridProperties"]["rowCount"] == 100
        assert request["addSheet"]["properties"]["gridProperties"]["columnCount"] == 9

    def test_create_sheet_request_custom_params(self):
        """Test create sheet request with custom parameters."""
        formatter = SheetsFormatter("test_id")
        request = formatter.build_create_sheet_request(
            "Custom Sheet",
            row_count=200,
            column_count=10,
            freeze_rows=2
        )

        props = request["addSheet"]["properties"]["gridProperties"]
        assert props["rowCount"] == 200
        assert props["columnCount"] == 10
        assert props["frozenRowCount"] == 2

    def test_column_width_requests(self):
        """Test column width requests generation."""
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_column_width_requests(sheet_id=123)

        assert len(requests) == 9  # Updated to 9 columns
        assert all("updateDimensionProperties" in r for r in requests)

        # Check first column (Approval, 100px)
        first = requests[0]["updateDimensionProperties"]
        assert first["range"]["sheetId"] == 123
        assert first["range"]["dimension"] == "COLUMNS"
        assert first["range"]["startIndex"] == 0
        assert first["range"]["endIndex"] == 1
        assert first["properties"]["pixelSize"] == 100

    def test_data_validation_requests(self):
        """Test data validation requests generation."""
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_data_validation_requests(sheet_id=123)

        assert len(requests) == 3  # Approval, Status, Priority

        # Check Approval dropdown
        approval = requests[0]["setDataValidation"]
        assert approval["range"]["sheetId"] == 123
        assert approval["range"]["startRowIndex"] == 1  # Skips header
        values = [v["userEnteredValue"] for v in approval["rule"]["condition"]["values"]]
        assert "Approved" in values
        assert "Not Approved" in values

    def test_data_validation_skips_header(self):
        """Test that validation starts at row 1 (skipping header)."""
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_data_validation_requests(sheet_id=123, max_rows=50)

        for req in requests:
            validation = req["setDataValidation"]
            assert validation["range"]["startRowIndex"] == 1
            assert validation["range"]["endRowIndex"] == 50

    def test_header_format_request(self):
        """Test header format request generation."""
        formatter = SheetsFormatter("test_id")
        request = formatter.build_header_format_request(sheet_id=123)

        assert "repeatCell" in request
        repeat_cell = request["repeatCell"]

        # Check range covers header row only
        assert repeat_cell["range"]["startRowIndex"] == 0
        assert repeat_cell["range"]["endRowIndex"] == 1
        assert repeat_cell["range"]["startColumnIndex"] == 0
        assert repeat_cell["range"]["endColumnIndex"] == 9  # Updated to 9 columns

        # Check formatting
        cell_format = repeat_cell["cell"]["userEnteredFormat"]
        assert cell_format["textFormat"]["bold"] == True
        assert cell_format["backgroundColor"]["red"] == 0.9
        assert cell_format["backgroundColor"]["green"] == 0.9
        assert cell_format["backgroundColor"]["blue"] == 0.9
        assert cell_format["horizontalAlignment"] == "CENTER"
        assert cell_format["verticalAlignment"] == "MIDDLE"

    def test_text_wrap_requests(self):
        """Test text wrap requests generation."""
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_text_wrap_requests(sheet_id=123)

        assert len(requests) == 3  # Task name, Comment, Hint

        for req in requests:
            wrap = req["repeatCell"]["cell"]["userEnteredFormat"]["wrapStrategy"]
            assert wrap == "WRAP"
            # Should skip header row
            assert req["repeatCell"]["range"]["startRowIndex"] == 1

    def test_priority_conditional_format(self):
        """Test priority conditional formatting requests."""
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_priority_conditional_format_requests(sheet_id=123)

        assert len(requests) == 3  # High, Medium, Low

        # Check each rule
        values = []
        for req in requests:
            rule = req["addConditionalFormatRule"]["rule"]
            value = rule["booleanRule"]["condition"]["values"][0]["userEnteredValue"]
            values.append(value)

        assert "High" in values
        assert "Medium" in values
        assert "Low" in values

    def test_priority_conditional_format_colors(self):
        """Test that priority colors are red/yellow/green."""
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_priority_conditional_format_requests(sheet_id=123)

        colors = {}
        for req in requests:
            rule = req["addConditionalFormatRule"]["rule"]
            value = rule["booleanRule"]["condition"]["values"][0]["userEnteredValue"]
            bg = rule["booleanRule"]["format"]["backgroundColor"]
            colors[value] = bg

        # High should be reddish (red > green)
        assert colors["High"]["red"] > colors["High"]["green"]

        # Low should be greenish (green > red)
        assert colors["Low"]["green"] > colors["Low"]["red"]

    def test_all_formatting_requests(self):
        """Test combined formatting requests."""
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_all_formatting_requests(sheet_id=123, task_count=20)

        # Should have: 9 widths + 3 validations + 1 header + 3 wraps + 3 conditionals = 19
        assert len(requests) == 19

    def test_all_formatting_requests_max_rows(self):
        """Test that max_rows is task_count + 10 buffer."""
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_all_formatting_requests(sheet_id=123, task_count=20)

        # Find a validation request and check max_rows
        validation_req = next(r for r in requests if "setDataValidation" in r)
        assert validation_req["setDataValidation"]["range"]["endRowIndex"] == 30  # 20 + 10

    def test_get_headers(self):
        """Test header row generation."""
        formatter = SheetsFormatter("test_id")
        headers = formatter.get_headers()

        assert len(headers) == 9
        assert headers[0] == "Approval"
        assert headers[1] == "Status"
        assert headers[2] == "Priority"
        assert headers[3] == "Est. Hours"
        assert headers[4] == "Task name"
        assert headers[5] == "Owner"
        assert headers[6] == "Comment"
        assert headers[7] == "Hint"
        assert headers[8] == "Link"

    def test_task_to_row(self):
        """Test task to row conversion."""
        formatter = SheetsFormatter("test_id")
        row = formatter.task_to_row(
            task_name="Fix images",
            priority="High",
            comment="Affects 3 pages"
        )

        assert len(row) == 9  # 9 columns including Link
        assert row[0] == "Not Approved"  # Default approval
        assert row[1] == "Not Started"   # Default status
        assert row[2] == "High"          # Priority
        assert row[3] == ""              # Est. Hours blank
        assert row[4] == "Fix images"    # Task name
        assert row[5] == ""              # Owner blank
        assert row[6] == "Affects 3 pages"  # Comment
        assert row[7] == ""              # Hint (empty by default)
        assert row[8] == ""              # Link (empty by default)

    def test_task_to_row_different_priority(self):
        """Test task to row with different priority values."""
        formatter = SheetsFormatter("test_id")

        row_high = formatter.task_to_row("Task 1", "High", "Comment 1")
        row_medium = formatter.task_to_row("Task 2", "Medium", "Comment 2")
        row_low = formatter.task_to_row("Task 3", "Low", "Comment 3")

        assert row_high[2] == "High"
        assert row_medium[2] == "Medium"
        assert row_low[2] == "Low"

    def test_task_detail_to_row(self):
        """Test TaskDetail to row conversion (9 columns)."""
        formatter = SheetsFormatter("test_id")

        # Create a mock TaskDetail
        from enum import Enum

        class MockPriority(Enum):
            HIGH = "High"
            MEDIUM = "Medium"
            LOW = "Low"

        mock_task = MagicMock()
        mock_task.approval = "Not Approved"
        mock_task.status = "Not Started"
        mock_task.priority = MockPriority.HIGH
        mock_task.est_hours = ""
        mock_task.task_name = "Optimize images"
        mock_task.owner = ""
        mock_task.format_comment.return_value = "3 pages affected"
        mock_task.implementation_hint = "Use WebP format"
        mock_task.format_task_name.return_value = "[Recurring 3mo] Optimize images"

        row = formatter.task_detail_to_row(mock_task)

        assert len(row) == 9
        assert row[0] == "Not Approved"
        assert row[1] == "Not Started"
        assert row[2] == "High"
        assert row[3] == ""
        assert row[4] == "[Recurring 3mo] Optimize images"
        assert row[5] == ""
        assert row[6] == "3 pages affected"
        assert row[7] == "Use WebP format"
        assert row[8] == "View"

    def test_task_detail_to_row_without_format_task_name(self):
        """Test TaskDetail to row when format_task_name is not available."""
        formatter = SheetsFormatter("test_id")

        from enum import Enum

        class MockPriority(Enum):
            LOW = "Low"

        mock_task = MagicMock()
        mock_task.approval = "Approved"
        mock_task.status = "Done"
        mock_task.priority = MockPriority.LOW
        mock_task.est_hours = "2"
        mock_task.task_name = "Simple task"
        mock_task.owner = "Dev"
        mock_task.format_comment.return_value = "Comment"
        mock_task.implementation_hint = "Hint"
        # Remove format_task_name to test fallback
        del mock_task.format_task_name

        row = formatter.task_detail_to_row(mock_task)

        assert row[4] == "Simple task"  # Falls back to task_name


class TestEnhancedSheetsFormatter:
    """Tests for EnhancedSheetsFormatter class."""

    @pytest.fixture
    def mock_mcp_client(self):
        """Create a mock MCP client."""
        client = MagicMock()
        client.call_tool = AsyncMock()
        return client

    @pytest.fixture
    def config(self):
        """Create a test config."""
        return SpreadsheetConfig(
            spreadsheet_id="test_spreadsheet",
            sheet_name="Test Sheet"
        )

    def test_init(self, mock_mcp_client, config):
        """Test formatter initialization."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        assert formatter.mcp_client == mock_mcp_client
        assert formatter.config == config

    def test_freeze_rows_request(self, mock_mcp_client, config):
        """Test freeze rows request generation."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        request = formatter._freeze_rows_request(123, 2)

        assert "updateSheetProperties" in request
        props = request["updateSheetProperties"]
        assert props["properties"]["sheetId"] == 123
        assert props["properties"]["gridProperties"]["frozenRowCount"] == 2

    def test_enhanced_header_format_request(self, mock_mcp_client, config):
        """Test enhanced header format request."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        request = formatter._enhanced_header_format_request(123)

        assert "repeatCell" in request
        cell = request["repeatCell"]
        assert cell["range"]["startRowIndex"] == 0
        assert cell["range"]["endRowIndex"] == 1
        assert cell["range"]["endColumnIndex"] == 9  # total_columns

        format = cell["cell"]["userEnteredFormat"]
        assert format["backgroundColor"] == COLORS["header_bg"]
        assert format["textFormat"]["foregroundColor"] == COLORS["header_text"]
        assert format["textFormat"]["bold"] == True

    def test_summary_row_requests(self, mock_mcp_client, config):
        """Test summary row requests generation."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        stats = {
            "high_priority": 5,
            "medium_priority": 10,
            "low_priority": 3,
            "avg_performance": 75,
            "recurring_tasks": 2
        }

        requests = formatter._summary_row_requests(123, stats, 18)

        assert len(requests) == 2  # merge + updateCells
        assert "mergeCells" in requests[0]
        assert "updateCells" in requests[1]

        # Check summary contains expected info
        update = requests[1]["updateCells"]
        value = update["rows"][0]["values"][0]["userEnteredValue"]["stringValue"]
        assert "18 tasks" in value
        assert "High: 5" in value
        assert "Medium: 10" in value
        assert "Low: 3" in value
        assert "Recurring: 2" in value
        assert "Avg Perf: 75" in value

    def test_summary_row_without_recurring(self, mock_mcp_client, config):
        """Test summary row without recurring tasks."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        stats = {
            "high_priority": 5,
            "medium_priority": 10,
            "low_priority": 3,
            "avg_performance": 75,
            "recurring_tasks": 0
        }

        requests = formatter._summary_row_requests(123, stats, 18)
        update = requests[1]["updateCells"]
        value = update["rows"][0]["values"][0]["userEnteredValue"]["stringValue"]

        assert "Recurring" not in value

    def test_priority_column_formatting(self, mock_mcp_client, config):
        """Test priority column conditional formatting."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        requests = formatter._priority_column_formatting(123, 20)

        assert len(requests) == 3  # High, Medium, Low

        # Check all use priority column
        for req in requests:
            rule = req["addConditionalFormatRule"]["rule"]
            ranges = rule["ranges"][0]
            assert ranges["startColumnIndex"] == config.col_priority
            assert ranges["endColumnIndex"] == config.col_priority + 1

    def test_row_conditional_formatting(self, mock_mcp_client, config):
        """Test row-level conditional formatting."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        requests = formatter._row_conditional_formatting(123, 20)

        assert len(requests) == 3  # High, Medium, Low rows

        # Check all use custom formula
        for req in requests:
            rule = req["addConditionalFormatRule"]["rule"]
            assert rule["booleanRule"]["condition"]["type"] == "CUSTOM_FORMULA"
            # Check full row range
            ranges = rule["ranges"][0]
            assert ranges["startColumnIndex"] == 0
            assert ranges["endColumnIndex"] == config.total_columns

    def test_auto_filter_request(self, mock_mcp_client, config):
        """Test auto-filter request generation."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        request = formatter._auto_filter_request(123, 20)

        assert "setBasicFilter" in request
        filter = request["setBasicFilter"]["filter"]
        assert filter["range"]["startRowIndex"] == 0
        assert filter["range"]["endRowIndex"] == 20
        assert filter["range"]["startColumnIndex"] == 0
        assert filter["range"]["endColumnIndex"] == config.total_columns

    def test_enhanced_column_widths(self, mock_mcp_client, config):
        """Test enhanced column width requests."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        requests = formatter._enhanced_column_widths(123)

        assert len(requests) == 9  # 9 columns

        # Check specific widths
        widths = {}
        for req in requests:
            dim = req["updateDimensionProperties"]
            col = dim["range"]["startIndex"]
            width = dim["properties"]["pixelSize"]
            widths[col] = width

        assert widths[0] == 100   # Approval
        assert widths[4] == 400   # Task name
        assert widths[8] == 60    # Link

    def test_link_column_format(self, mock_mcp_client, config):
        """Test link column formatting."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)
        request = formatter._link_column_format(123, 20)

        assert "repeatCell" in request
        cell = request["repeatCell"]
        assert cell["range"]["startColumnIndex"] == config.col_link
        assert cell["range"]["endColumnIndex"] == config.col_link + 1

        format = cell["cell"]["userEnteredFormat"]
        assert format["textFormat"]["foregroundColor"] == COLORS["link_text"]
        assert format["textFormat"]["underline"] == True

    def test_build_hyperlink_requests(self, mock_mcp_client, config):
        """Test hyperlink requests generation."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)

        # Mock tasks with psi_link
        task1 = MagicMock()
        task1.psi_link = "https://pagespeed.web.dev/report?url=example.com"
        task2 = MagicMock()
        task2.psi_link = ""  # No link
        task3 = MagicMock()
        task3.psi_link = "https://pagespeed.web.dev/report?url=other.com"

        requests = formatter.build_hyperlink_requests(123, [task1, task2, task3])

        # Only tasks with links should have requests
        assert len(requests) == 2

        # Check first hyperlink
        first = requests[0]["updateCells"]
        assert first["range"]["startRowIndex"] == config.row_data_start
        formula = first["rows"][0]["values"][0]["userEnteredValue"]["formulaValue"]
        assert "HYPERLINK" in formula
        assert task1.psi_link in formula

    def test_build_hyperlink_requests_no_attribute(self, mock_mcp_client, config):
        """Test hyperlink requests when task has no psi_link attribute."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)

        task = MagicMock(spec=[])  # No psi_link attribute

        requests = formatter.build_hyperlink_requests(123, [task])

        assert len(requests) == 0

    @pytest.mark.asyncio
    async def test_format_complete_sheet(self, mock_mcp_client, config):
        """Test complete sheet formatting."""
        formatter = EnhancedSheetsFormatter(mock_mcp_client, config)

        tasks = [MagicMock() for _ in range(5)]
        stats = {
            "high_priority": 2,
            "medium_priority": 2,
            "low_priority": 1,
            "avg_performance": 80,
            "recurring_tasks": 1
        }

        await formatter.format_complete_sheet(tasks, stats, 123)

        # Verify call_tool was called with batch update
        mock_mcp_client.call_tool.assert_called_once()
        call_args = mock_mcp_client.call_tool.call_args
        assert call_args[0][0] == "sheets_spreadsheet_batch_update"
        assert call_args[1]["spreadsheet_id"] == config.spreadsheet_id

        # Check requests list has expected number
        requests = call_args[1]["requests"]
        # 1 freeze + 1 header + 2 summary + 3 priority + 3 row + 1 filter + 9 widths + 1 link = 21
        assert len(requests) == 21


class TestApplyEnhancedFormatting:
    """Tests for apply_enhanced_formatting convenience function."""

    @pytest.mark.asyncio
    async def test_apply_enhanced_formatting(self):
        """Test the convenience function."""
        mock_client = MagicMock()
        mock_client.call_tool = AsyncMock()

        tasks = [MagicMock() for _ in range(3)]
        stats = {
            "high_priority": 1,
            "medium_priority": 1,
            "low_priority": 1,
            "avg_performance": 90,
            "recurring_tasks": 0
        }

        await apply_enhanced_formatting(
            mcp_client=mock_client,
            spreadsheet_id="test_id",
            sheet_name="Test Sheet",
            sheet_id=456,
            tasks=tasks,
            summary_stats=stats
        )

        mock_client.call_tool.assert_called_once()


class TestGenerateSheetName:
    """Tests for generate_sheet_name function."""

    def test_format(self):
        """Test sheet name format with default options (includes day and time)."""
        name = generate_sheet_name()

        # Should be "MM-DD-YYYY HH:MM PSI Audit"
        assert "PSI Audit" in name
        parts = name.split(" ")
        assert len(parts) == 4  # Date, Time, PSI, Audit
        assert parts[2] == "PSI"
        assert parts[3] == "Audit"

    def test_format_without_time(self):
        """Test sheet name format without time."""
        name = generate_sheet_name(include_time=False)

        # Should be "MM-DD-YYYY PSI Audit"
        parts = name.split(" ")
        assert len(parts) == 3  # Date, PSI, Audit
        assert parts[1] == "PSI"
        assert parts[2] == "Audit"

    def test_format_without_day_or_time(self):
        """Test sheet name format without day or time."""
        name = generate_sheet_name(include_day=False)

        # Should be "MM-YYYY PSI Audit"
        parts = name.split(" ")
        assert len(parts) == 3
        assert parts[1] == "PSI"
        assert parts[2] == "Audit"

        # Month-year format
        date_part = parts[0]
        assert "-" in date_part
        month, year = date_part.split("-")
        assert len(month) == 2
        assert len(year) == 4

    def test_month_is_zero_padded(self):
        """Test that month is zero-padded."""
        name = generate_sheet_name()
        month_str = name.split("-")[0]
        assert len(month_str) == 2

    def test_year_is_four_digits(self):
        """Test that year is four digits."""
        name = generate_sheet_name()
        # With new format: MM-DD-YYYY HH:MM PSI Audit
        # Year is the 3rd element after splitting by "-"
        date_part = name.split(" ")[0]  # Get "MM-DD-YYYY"
        year_str = date_part.split("-")[2]  # Get "YYYY"
        assert len(year_str) == 4
        assert year_str.isdigit()

    def test_contains_psi_audit(self):
        """Test that name contains 'PSI Audit'."""
        name = generate_sheet_name()
        assert "PSI Audit" in name
