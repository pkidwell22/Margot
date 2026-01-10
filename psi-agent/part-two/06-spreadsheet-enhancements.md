# Ticket 06: Spreadsheet Enhancements

## Summary

Add visual polish to the spreadsheet output: conditional formatting by priority, hyperlinks to PSI sections, auto-filter, frozen header, and summary row.

## Problem

Current spreadsheet is functional but visually plain:
- No color coding to quickly spot high-priority items
- No clickable links to dig deeper
- No filtering capability
- No summary overview

## Solution

Enhance the spreadsheet with:
1. **Conditional formatting** — Red/Yellow/Green by priority
2. **Hyperlinks** — Link each task to its PSI audit section
3. **Auto-filter** — Enable filtering on all columns
4. **Frozen header** — Keep header visible when scrolling
5. **Summary row** — Total issues by priority, average scores

## Implementation

### Update: `app/services/sheets_formatter.py`

```python
"""
Enhanced Sheets Formatter — Visual formatting for Scout spreadsheets.

Adds conditional formatting, hyperlinks, filters, and summary sections.
"""

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


# Color definitions (RGB 0-1 scale for Google Sheets API)
COLORS = {
    "red_bg": {"red": 0.957, "green": 0.8, "blue": 0.8},        # #F4CCCC - High priority
    "yellow_bg": {"red": 1.0, "green": 0.949, "blue": 0.8},     # #FFF2CC - Medium priority  
    "green_bg": {"red": 0.851, "green": 0.918, "blue": 0.827},  # #D9EAD3 - Low priority
    "header_bg": {"red": 0.267, "green": 0.267, "blue": 0.267}, # #444444 - Header
    "header_text": {"red": 1.0, "green": 1.0, "blue": 1.0},     # White text
    "summary_bg": {"red": 0.933, "green": 0.933, "blue": 0.933}, # #EEEEEE - Summary row
    "link_text": {"red": 0.067, "green": 0.333, "blue": 0.8},   # #1155CC - Link blue
}


@dataclass
class SpreadsheetConfig:
    """Configuration for spreadsheet formatting."""
    spreadsheet_id: str
    sheet_name: str
    
    # Column configuration (0-indexed)
    col_approval: int = 0       # A
    col_status: int = 1         # B
    col_priority: int = 2       # C
    col_est_hours: int = 3      # D
    col_task_name: int = 4      # E
    col_owner: int = 5          # F
    col_comment: int = 6        # G
    col_hint: int = 7           # H (new)
    col_link: int = 8           # I (new - hyperlink)
    
    # Row configuration (0-indexed)
    row_header: int = 0
    row_summary: int = 1        # Summary row below header
    row_data_start: int = 2     # Data starts after summary


class EnhancedSheetsFormatter:
    """
    Formats Scout spreadsheets with visual enhancements.
    
    Features:
    - Conditional formatting by priority
    - Hyperlinks to PSI audit sections
    - Auto-filter and frozen header
    - Summary row with counts
    """
    
    def __init__(self, mcp_client: Any, config: SpreadsheetConfig):
        """
        Initialize formatter.
        
        Args:
            mcp_client: MCP client for Sheets API calls
            config: Spreadsheet configuration
        """
        self.mcp_client = mcp_client
        self.config = config
    
    async def format_complete_sheet(
        self,
        tasks: List["TaskDetail"],
        summary_stats: Dict[str, Any],
        sheet_id: int
    ) -> None:
        """
        Apply all formatting to the sheet.
        
        Args:
            tasks: List of tasks to format
            summary_stats: Summary statistics for header
            sheet_id: Numeric sheet ID (not name)
        """
        requests = []
        
        # 1. Freeze header row
        requests.append(self._freeze_rows_request(sheet_id, 2))  # Freeze header + summary
        
        # 2. Format header row
        requests.extend(self._header_format_requests(sheet_id))
        
        # 3. Add summary row
        requests.extend(self._summary_row_requests(sheet_id, summary_stats, len(tasks)))
        
        # 4. Conditional formatting for priority column
        requests.extend(self._priority_conditional_formatting(sheet_id, len(tasks)))
        
        # 5. Auto-filter
        requests.append(self._auto_filter_request(sheet_id, len(tasks)))
        
        # 6. Column widths
        requests.extend(self._column_width_requests(sheet_id))
        
        # Execute batch update
        await self.mcp_client.call_tool(
            "sheets_batch_update",
            spreadsheet_id=self.config.spreadsheet_id,
            requests=requests
        )
        
        logger.info(f"[SCOUT] Applied enhanced formatting to sheet")
    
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
    
    def _header_format_requests(self, sheet_id: int) -> List[Dict]:
        """Create requests for header formatting."""
        return [
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 0,
                        "endRowIndex": 1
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
        ]
    
    def _summary_row_requests(
        self,
        sheet_id: int,
        stats: Dict,
        task_count: int
    ) -> List[Dict]:
        """Create requests for summary row."""
        high = stats.get("high_priority", 0)
        medium = stats.get("medium_priority", 0)
        low = stats.get("low_priority", 0)
        perf = stats.get("avg_performance", 0)
        
        summary_text = (
            f"Summary: {task_count} tasks | "
            f"🔴 {high} High | 🟡 {medium} Medium | 🟢 {low} Low | "
            f"Avg Performance: {perf}"
        )
        
        return [
            # Merge cells for summary
            {
                "mergeCells": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 1,
                        "endRowIndex": 2,
                        "startColumnIndex": 0,
                        "endColumnIndex": 9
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
    
    def _priority_conditional_formatting(
        self,
        sheet_id: int,
        task_count: int
    ) -> List[Dict]:
        """Create conditional formatting rules for priority column."""
        data_end_row = self.config.row_data_start + task_count
        
        return [
            # High priority = Red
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
            # Medium priority = Yellow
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
            # Low priority = Green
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
            },
            # Extend row highlighting (entire row colored by priority)
            {
                "addConditionalFormatRule": {
                    "rule": {
                        "ranges": [{
                            "sheetId": sheet_id,
                            "startRowIndex": self.config.row_data_start,
                            "endRowIndex": data_end_row,
                            "startColumnIndex": 0,
                            "endColumnIndex": 9
                        }],
                        "booleanRule": {
                            "condition": {
                                "type": "CUSTOM_FORMULA",
                                "values": [{"userEnteredValue": f"=$C{self.config.row_data_start + 1}=\"High\""}]
                            },
                            "format": {
                                "backgroundColor": {"red": 0.98, "green": 0.92, "blue": 0.92}
                            }
                        }
                    },
                    "index": 3
                }
            }
        ]
    
    def _auto_filter_request(self, sheet_id: int, task_count: int) -> Dict:
        """Create request to enable auto-filter."""
        return {
            "setBasicFilter": {
                "filter": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 0,
                        "endRowIndex": self.config.row_data_start + task_count,
                        "startColumnIndex": 0,
                        "endColumnIndex": 9
                    }
                }
            }
        }
    
    def _column_width_requests(self, sheet_id: int) -> List[Dict]:
        """Create requests to set column widths."""
        widths = [
            (0, 100),   # A: Approval
            (1, 100),   # B: Status
            (2, 80),    # C: Priority
            (3, 80),    # D: Est. Hours
            (4, 350),   # E: Task name
            (5, 100),   # F: Owner
            (6, 400),   # G: Comment
            (7, 300),   # H: Hint
            (8, 80),    # I: Link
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
    
    def format_task_row_with_link(
        self,
        task: "TaskDetail",
        row_index: int
    ) -> List[Dict]:
        """
        Format a single task row with hyperlink.
        
        Args:
            task: Task to format
            row_index: Row index (0-indexed)
        
        Returns:
            List of cell values for the row
        """
        # Task name with recurring indicator
        task_name = task.format_task_name() if hasattr(task, 'format_task_name') else task.task_name
        
        return [
            {"userEnteredValue": {"stringValue": task.approval}},
            {"userEnteredValue": {"stringValue": task.status}},
            {"userEnteredValue": {"stringValue": task.priority.value}},
            {"userEnteredValue": {"stringValue": task.est_hours}},
            {"userEnteredValue": {"stringValue": task_name}},
            {"userEnteredValue": {"stringValue": task.owner}},
            {"userEnteredValue": {"stringValue": task.format_comment()}},
            {"userEnteredValue": {"stringValue": task.implementation_hint or ""}},
            # Hyperlink to PSI
            {
                "userEnteredValue": {"stringValue": "View"},
                "userEnteredFormat": {
                    "textFormat": {
                        "foregroundColor": COLORS["link_text"],
                        "underline": True
                    }
                },
                "hyperlink": task.psi_link if hasattr(task, 'psi_link') else ""
            }
        ]


async def apply_enhanced_formatting(
    mcp_client: Any,
    spreadsheet_id: str,
    sheet_name: str,
    sheet_id: int,
    tasks: List["TaskDetail"],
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
```

## Updated Headers

The new spreadsheet layout:

| A | B | C | D | E | F | G | H | I |
|---|---|---|---|---|---|---|---|---|
| Approval | Status | Priority | Est. Hours | Task name | Owner | Comment | Hint | Link |
| Summary: 8 tasks \| 🔴 5 High \| 🟡 2 Medium \| 🟢 1 Low \| Avg Performance: 62 |||||||||
| Not Approved | Not Started | High | | Remove unused CSS (124 KB) | | Files: ... | Consider PurgeCSS... | View |

## Testing

```python
# tests/test_sheets_formatter.py

import pytest
from unittest.mock import AsyncMock
from app.services.sheets_formatter import (
    EnhancedSheetsFormatter, SpreadsheetConfig, COLORS
)


class TestEnhancedSheetsFormatter:
    
    @pytest.fixture
    def formatter(self):
        config = SpreadsheetConfig(
            spreadsheet_id="test_id",
            sheet_name="Test Sheet"
        )
        return EnhancedSheetsFormatter(AsyncMock(), config)
    
    def test_freeze_rows_request(self, formatter):
        request = formatter._freeze_rows_request(0, 2)
        
        assert request["updateSheetProperties"]["properties"]["gridProperties"]["frozenRowCount"] == 2
    
    def test_priority_conditional_formatting_has_three_rules(self, formatter):
        rules = formatter._priority_conditional_formatting(0, 10)
        
        # Should have rules for High, Medium, Low, plus row highlight
        assert len(rules) >= 3
        
        # Check High priority rule
        high_rule = rules[0]["addConditionalFormatRule"]["rule"]
        assert high_rule["booleanRule"]["condition"]["values"][0]["userEnteredValue"] == "High"
    
    def test_column_widths_set_for_all_columns(self, formatter):
        requests = formatter._column_width_requests(0)
        
        # Should have width request for each column
        assert len(requests) == 9
    
    def test_summary_row_contains_counts(self, formatter):
        stats = {
            "high_priority": 5,
            "medium_priority": 2,
            "low_priority": 1,
            "avg_performance": 62
        }
        
        requests = formatter._summary_row_requests(0, stats, 8)
        
        # Find the update with summary text
        update_request = next(r for r in requests if "updateCells" in r)
        text = update_request["updateCells"]["rows"][0]["values"][0]["userEnteredValue"]["stringValue"]
        
        assert "5 High" in text
        assert "2 Medium" in text
        assert "62" in text
```

## Acceptance Criteria

- [ ] Header row frozen when scrolling
- [ ] Summary row shows total counts and scores
- [ ] High priority rows highlighted red
- [ ] Medium priority rows highlighted yellow
- [ ] Low priority rows highlighted green
- [ ] Auto-filter enabled on all columns
- [ ] "Link" column contains clickable hyperlinks to PSI
- [ ] Column widths appropriate for content
- [ ] Recurring tasks have 🔄 indicator

## Dependencies

- Part One Ticket 04: Sheets Formatter Service

## Estimated Effort

3 hours
