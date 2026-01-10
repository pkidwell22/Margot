"""
Sheets Formatter Service

Generates batch update requests for formatting Scout spreadsheet output.
Includes enhanced formatting with conditional colors, hyperlinks, and summary rows.
"""

import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


# Color definitions (RGB 0-1 scale for Google Sheets API)
COLORS = {
    "red_bg": {"red": 0.957, "green": 0.8, "blue": 0.8},        # #F4CCCC - High priority
    "red_row": {"red": 0.98, "green": 0.92, "blue": 0.92},      # Lighter red for row
    "yellow_bg": {"red": 1.0, "green": 0.949, "blue": 0.8},     # #FFF2CC - Medium priority
    "yellow_row": {"red": 1.0, "green": 0.97, "blue": 0.9},     # Lighter yellow for row
    "green_bg": {"red": 0.851, "green": 0.918, "blue": 0.827},  # #D9EAD3 - Low priority
    "green_row": {"red": 0.92, "green": 0.95, "blue": 0.9},     # Lighter green for row
    "header_bg": {"red": 0.267, "green": 0.267, "blue": 0.267}, # #444444 - Header
    "header_text": {"red": 1.0, "green": 1.0, "blue": 1.0},     # White text
    "summary_bg": {"red": 0.933, "green": 0.933, "blue": 0.933}, # #EEEEEE - Summary row
    "link_text": {"red": 0.067, "green": 0.333, "blue": 0.8},   # #1155CC - Link blue
}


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
    ColumnConfig(header="Task name", width=400, wrap_text=True),
    ColumnConfig(header="Owner", width=80),
    ColumnConfig(header="Comment", width=350, wrap_text=True),
    ColumnConfig(header="Hint", width=300, wrap_text=True),
    ColumnConfig(header="Link", width=60),  # Hyperlink to PSI section
]


@dataclass
class SpreadsheetConfig:
    """Configuration for enhanced spreadsheet formatting."""
    spreadsheet_id: str
    sheet_name: str

    # Column indices (0-indexed)
    col_approval: int = 0       # A
    col_status: int = 1         # B
    col_priority: int = 2       # C
    col_est_hours: int = 3      # D
    col_task_name: int = 4      # E
    col_owner: int = 5          # F
    col_comment: int = 6        # G
    col_hint: int = 7           # H
    col_link: int = 8           # I

    # Row indices (0-indexed)
    row_header: int = 0
    row_summary: int = 1        # Summary row below header
    row_data_start: int = 2     # Data starts after summary

    @property
    def total_columns(self) -> int:
        """Total number of columns."""
        return 9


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
        column_count: int = 9,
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
        hint: str = "",
        columns: List[ColumnConfig] = None
    ) -> List[str]:
        """
        Convert a task to a spreadsheet row.

        Args:
            task_name: Task description
            priority: "High", "Medium", or "Low"
            comment: Additional context
            hint: Implementation hint for the task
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
            comment,         # Comment
            hint,            # Hint (implementation guidance)
            ""               # Link (blank for basic task_to_row)
        ]

    def task_detail_to_row(self, task) -> List[str]:
        """
        Convert a TaskDetail object to a spreadsheet row.

        Args:
            task: TaskDetail object with rich information

        Returns:
            List of cell values matching column order (9 columns)
        """
        # Use format_task_name if available (includes recurring indicator)
        task_name = task.format_task_name() if hasattr(task, 'format_task_name') else task.task_name

        return [
            task.approval,              # A: Approval dropdown
            task.status,                # B: Status dropdown
            task.priority.value,        # C: Priority dropdown
            task.est_hours,             # D: Est. Hours (blank)
            task_name,                  # E: Task name with recurring indicator
            task.owner,                 # F: Owner (blank)
            task.format_comment(),      # G: Rich comment with files/savings/pages
            task.implementation_hint,   # H: Implementation hint
            "View"                      # I: Link text (hyperlink added separately)
        ]


def generate_sheet_name(include_day: bool = True, include_time: bool = True) -> str:
    """Generate sheet name for current month.

    Args:
        include_day: If True, include day for unique names (useful for multiple runs per month)
        include_time: If True, include hour:minute for unique names per run

    Returns:
        Sheet name like "12-2025 PSI Audit" or "12-15-2025 10:30 PSI Audit"
    """
    from datetime import datetime
    now = datetime.now()
    if include_day and include_time:
        return f"{now.month:02d}-{now.day:02d}-{now.year} {now.hour:02d}:{now.minute:02d} PSI Audit"
    elif include_day:
        return f"{now.month:02d}-{now.day:02d}-{now.year} PSI Audit"
    return f"{now.month:02d}-{now.year} PSI Audit"


class EnhancedSheetsFormatter:
    """
    Enhanced formatter for Scout spreadsheets with visual polish.

    Features:
    - Conditional formatting by priority (red/yellow/green rows)
    - Hyperlinks to PSI audit sections
    - Auto-filter and frozen header
    - Summary row with counts and scores
    """

    def __init__(self, mcp_client: Any, config: SpreadsheetConfig):
        """
        Initialize enhanced formatter.

        Args:
            mcp_client: MCP client for Sheets API calls
            config: Spreadsheet configuration
        """
        self.mcp_client = mcp_client
        self.config = config

    async def format_complete_sheet(
        self,
        tasks: List[Any],
        summary_stats: Dict[str, Any],
        sheet_id: int
    ) -> None:
        """
        Apply all enhanced formatting to the sheet.

        Args:
            tasks: List of tasks to format
            summary_stats: Summary statistics for header
            sheet_id: Numeric sheet ID (not name)
        """
        requests = []
        task_count = len(tasks)
        data_end_row = self.config.row_data_start + task_count

        # 1. Freeze header + summary rows
        requests.append(self._freeze_rows_request(sheet_id, 2))

        # 2. Format header row (dark background, white text)
        requests.append(self._enhanced_header_format_request(sheet_id))

        # 3. Add summary row
        requests.extend(self._summary_row_requests(sheet_id, summary_stats, task_count))

        # 4. Conditional formatting for priority column
        requests.extend(self._priority_column_formatting(sheet_id, data_end_row))

        # 5. Row-level conditional formatting (entire row colored)
        requests.extend(self._row_conditional_formatting(sheet_id, data_end_row))

        # 6. Auto-filter
        requests.append(self._auto_filter_request(sheet_id, data_end_row))

        # 7. Column widths
        requests.extend(self._enhanced_column_widths(sheet_id))

        # 8. Link column formatting (blue, underlined)
        requests.append(self._link_column_format(sheet_id, data_end_row))

        # Execute batch update
        await self.mcp_client.call_tool(
            "sheets_spreadsheet_batch_update",
            spreadsheet_id=self.config.spreadsheet_id,
            requests=requests
        )

        logger.info(f"[SCOUT] Applied enhanced formatting to sheet ({len(requests)} requests)")

    def _freeze_rows_request(self, sheet_id: int, num_rows: int) -> Dict:
        """Create request to freeze rows."""
        return {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet_id,
                    "gridProperties": {
                        "frozenRowCount": num_rows
                    }
                },
                "fields": "gridProperties.frozenRowCount"
            }
        }

    def _enhanced_header_format_request(self, sheet_id: int) -> Dict:
        """Create request for enhanced header formatting (dark with white text)."""
        return {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": self.config.total_columns
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": COLORS["header_bg"],
                        "textFormat": {
                            "foregroundColor": COLORS["header_text"],
                            "bold": True,
                            "fontSize": 11
                        },
                        "horizontalAlignment": "CENTER",
                        "verticalAlignment": "MIDDLE"
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment)"
            }
        }

    def _summary_row_requests(
        self,
        sheet_id: int,
        stats: Dict,
        task_count: int
    ) -> List[Dict]:
        """Create requests for summary row with counts and scores."""
        high = stats.get("high_priority", 0)
        medium = stats.get("medium_priority", 0)
        low = stats.get("low_priority", 0)
        perf = stats.get("avg_performance", 0)
        recurring = stats.get("recurring_tasks", 0)

        # Build summary text
        parts = [f"{task_count} tasks"]
        parts.append(f"High: {high}")
        parts.append(f"Medium: {medium}")
        parts.append(f"Low: {low}")
        if recurring > 0:
            parts.append(f"Recurring: {recurring}")
        parts.append(f"Avg Perf: {perf}")

        summary_text = " | ".join(parts)

        return [
            # Merge cells for summary
            {
                "mergeCells": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 1,
                        "endRowIndex": 2,
                        "startColumnIndex": 0,
                        "endColumnIndex": self.config.total_columns
                    },
                    "mergeType": "MERGE_ALL"
                }
            },
            # Set summary text and format
            {
                "updateCells": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 1,
                        "endRowIndex": 2,
                        "startColumnIndex": 0,
                        "endColumnIndex": 1
                    },
                    "rows": [{
                        "values": [{
                            "userEnteredValue": {"stringValue": summary_text},
                            "userEnteredFormat": {
                                "backgroundColor": COLORS["summary_bg"],
                                "textFormat": {
                                    "bold": True,
                                    "fontSize": 10
                                },
                                "horizontalAlignment": "LEFT",
                                "verticalAlignment": "MIDDLE"
                            }
                        }]
                    }],
                    "fields": "userEnteredValue,userEnteredFormat"
                }
            }
        ]

    def _priority_column_formatting(self, sheet_id: int, data_end_row: int) -> List[Dict]:
        """Create conditional formatting rules for priority column (cell only)."""
        return [
            # High priority = Red background, bold
            {
                "addConditionalFormatRule": {
                    "rule": {
                        "ranges": [{
                            "sheetId": sheet_id,
                            "startRowIndex": self.config.row_data_start,
                            "endRowIndex": data_end_row,
                            "startColumnIndex": self.config.col_priority,
                            "endColumnIndex": self.config.col_priority + 1
                        }],
                        "booleanRule": {
                            "condition": {
                                "type": "TEXT_EQ",
                                "values": [{"userEnteredValue": "High"}]
                            },
                            "format": {
                                "backgroundColor": COLORS["red_bg"],
                                "textFormat": {"bold": True}
                            }
                        }
                    },
                    "index": 0
                }
            },
            # Medium priority = Yellow background
            {
                "addConditionalFormatRule": {
                    "rule": {
                        "ranges": [{
                            "sheetId": sheet_id,
                            "startRowIndex": self.config.row_data_start,
                            "endRowIndex": data_end_row,
                            "startColumnIndex": self.config.col_priority,
                            "endColumnIndex": self.config.col_priority + 1
                        }],
                        "booleanRule": {
                            "condition": {
                                "type": "TEXT_EQ",
                                "values": [{"userEnteredValue": "Medium"}]
                            },
                            "format": {
                                "backgroundColor": COLORS["yellow_bg"]
                            }
                        }
                    },
                    "index": 1
                }
            },
            # Low priority = Green background
            {
                "addConditionalFormatRule": {
                    "rule": {
                        "ranges": [{
                            "sheetId": sheet_id,
                            "startRowIndex": self.config.row_data_start,
                            "endRowIndex": data_end_row,
                            "startColumnIndex": self.config.col_priority,
                            "endColumnIndex": self.config.col_priority + 1
                        }],
                        "booleanRule": {
                            "condition": {
                                "type": "TEXT_EQ",
                                "values": [{"userEnteredValue": "Low"}]
                            },
                            "format": {
                                "backgroundColor": COLORS["green_bg"]
                            }
                        }
                    },
                    "index": 2
                }
            }
        ]

    def _row_conditional_formatting(self, sheet_id: int, data_end_row: int) -> List[Dict]:
        """Create conditional formatting for entire rows based on priority."""
        data_start = self.config.row_data_start + 1  # 1-indexed for formula

        return [
            # High priority rows = Light red
            {
                "addConditionalFormatRule": {
                    "rule": {
                        "ranges": [{
                            "sheetId": sheet_id,
                            "startRowIndex": self.config.row_data_start,
                            "endRowIndex": data_end_row,
                            "startColumnIndex": 0,
                            "endColumnIndex": self.config.total_columns
                        }],
                        "booleanRule": {
                            "condition": {
                                "type": "CUSTOM_FORMULA",
                                "values": [{"userEnteredValue": f"=$C{data_start}=\"High\""}]
                            },
                            "format": {
                                "backgroundColor": COLORS["red_row"]
                            }
                        }
                    },
                    "index": 3
                }
            },
            # Medium priority rows = Light yellow
            {
                "addConditionalFormatRule": {
                    "rule": {
                        "ranges": [{
                            "sheetId": sheet_id,
                            "startRowIndex": self.config.row_data_start,
                            "endRowIndex": data_end_row,
                            "startColumnIndex": 0,
                            "endColumnIndex": self.config.total_columns
                        }],
                        "booleanRule": {
                            "condition": {
                                "type": "CUSTOM_FORMULA",
                                "values": [{"userEnteredValue": f"=$C{data_start}=\"Medium\""}]
                            },
                            "format": {
                                "backgroundColor": COLORS["yellow_row"]
                            }
                        }
                    },
                    "index": 4
                }
            },
            # Low priority rows = Light green
            {
                "addConditionalFormatRule": {
                    "rule": {
                        "ranges": [{
                            "sheetId": sheet_id,
                            "startRowIndex": self.config.row_data_start,
                            "endRowIndex": data_end_row,
                            "startColumnIndex": 0,
                            "endColumnIndex": self.config.total_columns
                        }],
                        "booleanRule": {
                            "condition": {
                                "type": "CUSTOM_FORMULA",
                                "values": [{"userEnteredValue": f"=$C{data_start}=\"Low\""}]
                            },
                            "format": {
                                "backgroundColor": COLORS["green_row"]
                            }
                        }
                    },
                    "index": 5
                }
            }
        ]

    def _auto_filter_request(self, sheet_id: int, data_end_row: int) -> Dict:
        """Create request to enable auto-filter on all columns."""
        return {
            "setBasicFilter": {
                "filter": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 0,
                        "endRowIndex": data_end_row,
                        "startColumnIndex": 0,
                        "endColumnIndex": self.config.total_columns
                    }
                }
            }
        }

    def _enhanced_column_widths(self, sheet_id: int) -> List[Dict]:
        """Create requests to set optimal column widths."""
        widths = [
            (0, 100),   # A: Approval
            (1, 100),   # B: Status
            (2, 80),    # C: Priority
            (3, 80),    # D: Est. Hours
            (4, 400),   # E: Task name
            (5, 80),    # F: Owner
            (6, 350),   # G: Comment
            (7, 300),   # H: Hint
            (8, 60),    # I: Link
        ]

        return [
            {
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "COLUMNS",
                        "startIndex": col,
                        "endIndex": col + 1
                    },
                    "properties": {"pixelSize": width},
                    "fields": "pixelSize"
                }
            }
            for col, width in widths
        ]

    def _link_column_format(self, sheet_id: int, data_end_row: int) -> Dict:
        """Format link column with blue underlined text."""
        return {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": self.config.row_data_start,
                    "endRowIndex": data_end_row,
                    "startColumnIndex": self.config.col_link,
                    "endColumnIndex": self.config.col_link + 1
                },
                "cell": {
                    "userEnteredFormat": {
                        "textFormat": {
                            "foregroundColor": COLORS["link_text"],
                            "underline": True
                        },
                        "horizontalAlignment": "CENTER"
                    }
                },
                "fields": "userEnteredFormat(textFormat,horizontalAlignment)"
            }
        }

    def build_hyperlink_requests(
        self,
        sheet_id: int,
        tasks: List[Any]
    ) -> List[Dict]:
        """
        Build requests to add hyperlinks to the Link column.

        Args:
            sheet_id: The sheet ID
            tasks: List of TaskDetail objects with psi_link attribute

        Returns:
            List of updateCells requests for hyperlinks
        """
        requests = []

        for i, task in enumerate(tasks):
            row_index = self.config.row_data_start + i
            psi_link = getattr(task, 'psi_link', '') or ''

            if psi_link:
                requests.append({
                    "updateCells": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row_index,
                            "endRowIndex": row_index + 1,
                            "startColumnIndex": self.config.col_link,
                            "endColumnIndex": self.config.col_link + 1
                        },
                        "rows": [{
                            "values": [{
                                "userEnteredValue": {"formulaValue": f'=HYPERLINK("{psi_link}", "View")'},
                                "userEnteredFormat": {
                                    "textFormat": {
                                        "foregroundColor": COLORS["link_text"],
                                        "underline": True
                                    }
                                }
                            }]
                        }],
                        "fields": "userEnteredValue,userEnteredFormat"
                    }
                })

        return requests


async def apply_enhanced_formatting(
    mcp_client: Any,
    spreadsheet_id: str,
    sheet_name: str,
    sheet_id: int,
    tasks: List[Any],
    summary_stats: Dict
) -> None:
    """
    Convenience function to apply all enhanced formatting.

    Args:
        mcp_client: MCP client
        spreadsheet_id: Target spreadsheet
        sheet_name: Target sheet name
        sheet_id: Numeric sheet ID
        tasks: Tasks in the sheet
        summary_stats: Summary statistics
    """
    config = SpreadsheetConfig(
        spreadsheet_id=spreadsheet_id,
        sheet_name=sheet_name
    )

    formatter = EnhancedSheetsFormatter(mcp_client, config)
    await formatter.format_complete_sheet(tasks, summary_stats, sheet_id)
