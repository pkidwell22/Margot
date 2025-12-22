# Ticket 04: Sheets Formatter Service

## Summary

Create a `SheetsFormatter` helper service that builds the batch update requests needed to format Scout's spreadsheet output with dropdowns, column widths, and styling.

## Problem

Scout's spreadsheet output must match the client's exact format:
- Dropdowns for Approval (Approved/Not Approved)
- Dropdowns for Status (Done/Not Started/In Progress)
- Dropdowns for Priority (High/Medium/Low)
- Specific column widths
- Header row formatting (bold, gray background)
- Frozen header row
- Text wrapping for Task name and Comment columns

Building these Sheets API requests manually is complex and error-prone.

## Solution

Create `app/services/sheets_formatter.py` with helper methods to generate properly formatted batch update requests.

## Dependencies

- **Ticket 01**: `sheets_batch_update` tool must be implemented first

## Implementation

### File: `app/services/sheets_formatter.py`

```python
"""
Sheets Formatter Service

Generates batch update requests for formatting Scout spreadsheet output.
"""

from typing import Dict, List, Any, Optional
from dataclasses import dataclass


@dataclass
class ColumnConfig:
    """Configuration for a spreadsheet column."""
    header: str
    width: int
    validation: Optional[List[str]] = None  # Dropdown values
    wrap_text: bool = False
    default_value: Optional[str] = None


# Scout spreadsheet column configuration
SCOUT_COLUMNS: List[ColumnConfig] = [
    ColumnConfig(header="Approval", width=100, validation=["Approved", "Not Approved"], default_value="Not Approved"),
    ColumnConfig(header="Status", width=100, validation=["Done", "Not Started", "In Progress"], default_value="Not Started"),
    ColumnConfig(header="Priority", width=80, validation=["High", "Medium", "Low"]),
    ColumnConfig(header="Est. Hours", width=80),
    ColumnConfig(header="Task name", width=450, wrap_text=True),
    ColumnConfig(header="Owner", width=80),
    ColumnConfig(header="Comment", width=300, wrap_text=True),
]


class SheetsFormatter:
    """
    Helper service for generating Sheets API batch update requests.
    
    Provides methods to create properly formatted requests for:
    - Creating new sheets with frozen headers
    - Setting column widths
    - Adding dropdown data validation
    - Applying cell formatting (bold, background, text wrap)
    """
    
    def __init__(self, spreadsheet_id: str):
        """
        Initialize formatter for a specific spreadsheet.
        
        Args:
            spreadsheet_id: Target spreadsheet ID
        """
        self.spreadsheet_id = spreadsheet_id
    
    def build_create_sheet_request(
        self,
        title: str,
        row_count: int = 100,
        column_count: int = 7,
        freeze_rows: int = 1
    ) -> Dict[str, Any]:
        """
        Build request to create a new sheet tab.
        
        Args:
            title: Sheet tab name (e.g., "12-2025 PSI Audit")
            row_count: Initial number of rows
            column_count: Number of columns
            freeze_rows: Number of rows to freeze (header)
            
        Returns:
            addSheet request object
        """
        return {
            "addSheet": {
                "properties": {
                    "title": title,
                    "gridProperties": {
                        "rowCount": row_count,
                        "columnCount": column_count,
                        "frozenRowCount": freeze_rows
                    }
                }
            }
        }
    
    def build_column_width_requests(
        self,
        sheet_id: int,
        columns: List[ColumnConfig] = None
    ) -> List[Dict[str, Any]]:
        """
        Build requests to set column widths.
        
        Args:
            sheet_id: The sheet ID (from addSheet response)
            columns: Column configurations (defaults to SCOUT_COLUMNS)
            
        Returns:
            List of updateDimensionProperties requests
        """
        columns = columns or SCOUT_COLUMNS
        requests = []
        
        for i, col in enumerate(columns):
            requests.append({
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "COLUMNS",
                        "startIndex": i,
                        "endIndex": i + 1
                    },
                    "properties": {
                        "pixelSize": col.width
                    },
                    "fields": "pixelSize"
                }
            })
        
        return requests
    
    def build_data_validation_requests(
        self,
        sheet_id: int,
        columns: List[ColumnConfig] = None,
        max_rows: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Build requests to add dropdown data validation.
        
        Args:
            sheet_id: The sheet ID
            columns: Column configurations (defaults to SCOUT_COLUMNS)
            max_rows: Number of rows to apply validation to
            
        Returns:
            List of setDataValidation requests
        """
        columns = columns or SCOUT_COLUMNS
        requests = []
        
        for i, col in enumerate(columns):
            if col.validation:
                requests.append({
                    "setDataValidation": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": 1,  # Skip header
                            "endRowIndex": max_rows,
                            "startColumnIndex": i,
                            "endColumnIndex": i + 1
                        },
                        "rule": {
                            "condition": {
                                "type": "ONE_OF_LIST",
                                "values": [{"userEnteredValue": v} for v in col.validation]
                            },
                            "showCustomUi": True,
                            "strict": True
                        }
                    }
                })
        
        return requests
    
    def build_header_format_request(
        self,
        sheet_id: int,
        columns: List[ColumnConfig] = None
    ) -> Dict[str, Any]:
        """
        Build request to format header row (bold, gray background).
        
        Args:
            sheet_id: The sheet ID
            columns: Column configurations (for column count)
            
        Returns:
            repeatCell request for header formatting
        """
        columns = columns or SCOUT_COLUMNS
        
        return {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": len(columns)
                },
                "cell": {
                    "userEnteredFormat": {
                        "textFormat": {
                            "bold": True
                        },
                        "backgroundColor": {
                            "red": 0.9,
                            "green": 0.9,
                            "blue": 0.9
                        },
                        "horizontalAlignment": "CENTER",
                        "verticalAlignment": "MIDDLE"
                    }
                },
                "fields": "userEnteredFormat(textFormat,backgroundColor,horizontalAlignment,verticalAlignment)"
            }
        }
    
    def build_text_wrap_requests(
        self,
        sheet_id: int,
        columns: List[ColumnConfig] = None,
        max_rows: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Build requests to enable text wrapping for specified columns.
        
        Args:
            sheet_id: The sheet ID
            columns: Column configurations
            max_rows: Number of rows to apply wrapping to
            
        Returns:
            List of repeatCell requests for text wrapping
        """
        columns = columns or SCOUT_COLUMNS
        requests = []
        
        for i, col in enumerate(columns):
            if col.wrap_text:
                requests.append({
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": 1,  # Skip header
                            "endRowIndex": max_rows,
                            "startColumnIndex": i,
                            "endColumnIndex": i + 1
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "wrapStrategy": "WRAP"
                            }
                        },
                        "fields": "userEnteredFormat.wrapStrategy"
                    }
                })
        
        return requests
    
    def build_priority_conditional_format_requests(
        self,
        sheet_id: int,
        priority_column: int = 2,  # Column C
        max_rows: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Build requests for conditional formatting on Priority column.
        
        Colors:
        - High: Red background
        - Medium: Yellow background
        - Low: Green background
        
        Args:
            sheet_id: The sheet ID
            priority_column: Column index for Priority (0-based)
            max_rows: Number of rows to apply formatting to
            
        Returns:
            List of addConditionalFormatRule requests
        """
        rules = [
            {
                "value": "High",
                "background": {"red": 0.96, "green": 0.80, "blue": 0.80}  # Light red
            },
            {
                "value": "Medium",
                "background": {"red": 1.0, "green": 0.95, "blue": 0.80}  # Light yellow
            },
            {
                "value": "Low",
                "background": {"red": 0.85, "green": 0.92, "blue": 0.83}  # Light green
            }
        ]
        
        requests = []
        for i, rule in enumerate(rules):
            requests.append({
                "addConditionalFormatRule": {
                    "rule": {
                        "ranges": [{
                            "sheetId": sheet_id,
                            "startRowIndex": 1,
                            "endRowIndex": max_rows,
                            "startColumnIndex": priority_column,
                            "endColumnIndex": priority_column + 1
                        }],
                        "booleanRule": {
                            "condition": {
                                "type": "TEXT_EQ",
                                "values": [{"userEnteredValue": rule["value"]}]
                            },
                            "format": {
                                "backgroundColor": rule["background"]
                            }
                        }
                    },
                    "index": i
                }
            })
        
        return requests
    
    def build_all_formatting_requests(
        self,
        sheet_id: int,
        task_count: int,
        columns: List[ColumnConfig] = None
    ) -> List[Dict[str, Any]]:
        """
        Build all formatting requests for a Scout spreadsheet.
        
        Combines:
        - Column widths
        - Data validation (dropdowns)
        - Header formatting
        - Text wrapping
        - Priority conditional formatting
        
        Args:
            sheet_id: The sheet ID
            task_count: Number of tasks (for row count)
            columns: Column configurations
            
        Returns:
            Complete list of formatting requests
        """
        max_rows = task_count + 10  # Buffer for additional entries
        
        requests = []
        
        # Column widths
        requests.extend(self.build_column_width_requests(sheet_id, columns))
        
        # Data validation
        requests.extend(self.build_data_validation_requests(sheet_id, columns, max_rows))
        
        # Header formatting
        requests.append(self.build_header_format_request(sheet_id, columns))
        
        # Text wrapping
        requests.extend(self.build_text_wrap_requests(sheet_id, columns, max_rows))
        
        # Priority conditional formatting
        requests.extend(self.build_priority_conditional_format_requests(sheet_id, max_rows=max_rows))
        
        return requests
    
    def get_headers(self, columns: List[ColumnConfig] = None) -> List[str]:
        """Get header row values."""
        columns = columns or SCOUT_COLUMNS
        return [col.header for col in columns]
    
    def task_to_row(
        self,
        task_name: str,
        priority: str,
        comment: str,
        columns: List[ColumnConfig] = None
    ) -> List[str]:
        """
        Convert a task to a spreadsheet row.
        
        Args:
            task_name: Task description
            priority: "High", "Medium", or "Low"
            comment: Additional context
            columns: Column configurations for default values
            
        Returns:
            List of cell values matching column order
        """
        columns = columns or SCOUT_COLUMNS
        
        return [
            "Not Approved",  # Approval (default)
            "Not Started",   # Status (default)
            priority,        # Priority
            "",              # Est. Hours (blank)
            task_name,       # Task name
            "",              # Owner (blank)
            comment          # Comment
        ]


def generate_sheet_name() -> str:
    """Generate sheet name for current month."""
    from datetime import datetime
    now = datetime.now()
    return f"{now.month:02d}-{now.year} PSI Audit"
```

## Usage Example

```python
from app.services.sheets_formatter import SheetsFormatter, generate_sheet_name
from app.services.scout_service import ScoutService, Task

async def create_scout_spreadsheet(
    mcp_client,
    spreadsheet_id: str,
    tasks: List[Task]
):
    """Create formatted Scout spreadsheet tab."""
    formatter = SheetsFormatter(spreadsheet_id)
    sheet_name = generate_sheet_name()
    
    # Step 1: Create new sheet tab
    create_request = formatter.build_create_sheet_request(
        title=sheet_name,
        row_count=len(tasks) + 10
    )
    
    result = await mcp_client.call_tool(
        "sheets_batch_update",
        spreadsheet_id=spreadsheet_id,
        requests=[create_request]
    )
    
    # Get sheet ID from response
    sheet_id = result["replies"][0]["addSheet"]["properties"]["sheetId"]
    
    # Step 2: Apply all formatting
    format_requests = formatter.build_all_formatting_requests(
        sheet_id=sheet_id,
        task_count=len(tasks)
    )
    
    await mcp_client.call_tool(
        "sheets_batch_update",
        spreadsheet_id=spreadsheet_id,
        requests=format_requests
    )
    
    # Step 3: Write data
    headers = formatter.get_headers()
    rows = [headers]
    
    for task in tasks:
        rows.append(formatter.task_to_row(
            task_name=task.task_name,
            priority=task.priority.value,
            comment=task.comment
        ))
    
    await mcp_client.call_tool(
        "sheets_update_values",
        spreadsheet_id=spreadsheet_id,
        range=f"'{sheet_name}'!A1",
        values=rows,
        value_input_option="RAW"
    )
    
    return sheet_name
```

## Testing

### File: `tests/test_sheets_formatter.py`

```python
import pytest
from app.services.sheets_formatter import (
    SheetsFormatter, ColumnConfig, SCOUT_COLUMNS, generate_sheet_name
)


class TestColumnConfig:
    def test_scout_columns_count(self):
        assert len(SCOUT_COLUMNS) == 7
    
    def test_scout_columns_have_required_fields(self):
        for col in SCOUT_COLUMNS:
            assert col.header is not None
            assert col.width > 0
    
    def test_validation_columns(self):
        validation_cols = [c for c in SCOUT_COLUMNS if c.validation]
        assert len(validation_cols) == 3  # Approval, Status, Priority
    
    def test_wrap_text_columns(self):
        wrap_cols = [c for c in SCOUT_COLUMNS if c.wrap_text]
        assert len(wrap_cols) == 2  # Task name, Comment


class TestSheetsFormatter:
    def test_create_sheet_request(self):
        formatter = SheetsFormatter("test_id")
        request = formatter.build_create_sheet_request("Test Sheet")
        
        assert "addSheet" in request
        assert request["addSheet"]["properties"]["title"] == "Test Sheet"
        assert request["addSheet"]["properties"]["gridProperties"]["frozenRowCount"] == 1
    
    def test_column_width_requests(self):
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_column_width_requests(sheet_id=123)
        
        assert len(requests) == 7
        assert all("updateDimensionProperties" in r for r in requests)
        
        # Check first column (Approval, 100px)
        first = requests[0]["updateDimensionProperties"]
        assert first["properties"]["pixelSize"] == 100
    
    def test_data_validation_requests(self):
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_data_validation_requests(sheet_id=123)
        
        assert len(requests) == 3  # Approval, Status, Priority
        
        # Check Approval dropdown
        approval = requests[0]["setDataValidation"]
        values = [v["userEnteredValue"] for v in approval["rule"]["condition"]["values"]]
        assert "Approved" in values
        assert "Not Approved" in values
    
    def test_header_format_request(self):
        formatter = SheetsFormatter("test_id")
        request = formatter.build_header_format_request(sheet_id=123)
        
        assert "repeatCell" in request
        cell_format = request["repeatCell"]["cell"]["userEnteredFormat"]
        assert cell_format["textFormat"]["bold"] == True
        assert cell_format["backgroundColor"]["red"] == 0.9
    
    def test_text_wrap_requests(self):
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_text_wrap_requests(sheet_id=123)
        
        assert len(requests) == 2  # Task name, Comment
        
        for req in requests:
            wrap = req["repeatCell"]["cell"]["userEnteredFormat"]["wrapStrategy"]
            assert wrap == "WRAP"
    
    def test_priority_conditional_format(self):
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_priority_conditional_format_requests(sheet_id=123)
        
        assert len(requests) == 3  # High, Medium, Low
    
    def test_all_formatting_requests(self):
        formatter = SheetsFormatter("test_id")
        requests = formatter.build_all_formatting_requests(sheet_id=123, task_count=20)
        
        # Should have: 7 widths + 3 validations + 1 header + 2 wraps + 3 conditionals
        assert len(requests) == 16
    
    def test_task_to_row(self):
        formatter = SheetsFormatter("test_id")
        row = formatter.task_to_row(
            task_name="Fix images",
            priority="High",
            comment="Affects 3 pages"
        )
        
        assert len(row) == 7
        assert row[0] == "Not Approved"  # Default approval
        assert row[1] == "Not Started"   # Default status
        assert row[2] == "High"          # Priority
        assert row[3] == ""              # Est. Hours blank
        assert row[4] == "Fix images"    # Task name
        assert row[5] == ""              # Owner blank
        assert row[6] == "Affects 3 pages"  # Comment


class TestGenerateSheetName:
    def test_format(self):
        name = generate_sheet_name()
        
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
```

## Acceptance Criteria

- [ ] `SheetsFormatter` class with all helper methods
- [ ] `SCOUT_COLUMNS` configuration matches client format exactly
- [ ] Column widths: A=100, B=100, C=80, D=80, E=450, F=80, G=300
- [ ] Dropdowns for Approval, Status, Priority columns
- [ ] Header row: bold, gray background, centered
- [ ] Text wrapping on Task name and Comment columns
- [ ] Priority conditional formatting (red/yellow/green)
- [ ] `task_to_row()` produces correct default values
- [ ] Unit tests pass with >80% coverage

## Dependencies

- **Ticket 01**: `sheets_batch_update` tool

## Estimated Effort

4 hours
