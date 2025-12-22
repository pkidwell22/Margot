# Ticket 01: Sheets Batch Update Tool

## Summary

Add a `sheets_batch_update` method to `SheetsTools` class to support spreadsheet formatting operations including creating sheets, data validation (dropdowns), column widths, and cell formatting.

## Problem

Current `SheetsTools` only supports value operations (`update_values`, `append_values`, `batch_update_values`). Scout needs to:
- Create new monthly sheet tabs
- Add dropdown data validation for Approval/Status/Priority columns
- Set specific column widths
- Apply header formatting (bold, background color)
- Freeze the header row

The Sheets API separates these into two endpoint types:
- `spreadsheets.values.*` — For reading/writing cell values (✅ implemented)
- `spreadsheets.batchUpdate` — For formatting, structure, validation (❌ missing)

## Solution

Add `sheets_batch_update()` method that wraps the `spreadsheets().batchUpdate()` API endpoint.

## Implementation

### File: `app/mcp/tools/sheets_tools.py`

```python
from typing import List, Dict, Any, Optional
from googleapiclient.discovery import build

class SheetsTools:
    # ... existing methods ...
    
    def sheets_batch_update(
        self,
        spreadsheet_id: str,
        requests: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Execute batch update requests for spreadsheet formatting and structure.
        
        This method handles operations that modify spreadsheet structure and formatting,
        NOT cell values. Use update_values/append_values for data operations.
        
        Args:
            spreadsheet_id: The spreadsheet ID
            requests: List of request objects per Sheets API spec
                     https://developers.google.com/sheets/api/reference/rest/v4/spreadsheets/request
        
        Returns:
            Dict with replies from each request
            
        Common Request Types:
            - addSheet: Create new sheet tab
            - deleteSheet: Delete sheet tab
            - updateSheetProperties: Rename, freeze rows/cols, hide
            - setDataValidation: Add dropdowns, validation rules
            - updateDimensionProperties: Column widths, row heights
            - repeatCell: Apply formatting to cell ranges
            - mergeCells: Merge cell ranges
            - updateBorders: Add cell borders
            - autoResizeDimensions: Auto-fit column widths
        
        Example - Create sheet with dropdown:
            requests = [
                {
                    "addSheet": {
                        "properties": {
                            "title": "12-2025 PSI Audit",
                            "gridProperties": {"frozenRowCount": 1}
                        }
                    }
                },
                {
                    "setDataValidation": {
                        "range": {
                            "sheetId": 0,
                            "startRowIndex": 1,
                            "startColumnIndex": 0,
                            "endColumnIndex": 1
                        },
                        "rule": {
                            "condition": {
                                "type": "ONE_OF_LIST",
                                "values": [
                                    {"userEnteredValue": "Approved"},
                                    {"userEnteredValue": "Not Approved"}
                                ]
                            },
                            "showCustomUi": True,
                            "strict": True
                        }
                    }
                }
            ]
            result = sheets_tools.sheets_batch_update(spreadsheet_id, requests)
        """
        service = build('sheets', 'v4', credentials=self.credentials)
        
        body = {'requests': requests}
        
        response = service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body=body
        ).execute()
        
        return {
            "spreadsheet_id": response.get('spreadsheetId'),
            "replies": response.get('replies', []),
            "updated_spreadsheet": response.get('updatedSpreadsheet')
        }
```

### File: `app/mcp/google_cloud_mcp_server.py`

Add tool definition and wrapper:

```python
# In TOOL_DEFINITIONS list
{
    "name": "sheets_batch_update",
    "description": "Execute batch update requests for spreadsheet formatting, structure, and validation. Use for creating sheets, adding dropdowns, setting column widths, formatting cells. NOT for writing values - use sheets_update_values instead.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "spreadsheet_id": {
                "type": "string",
                "description": "The spreadsheet ID"
            },
            "requests": {
                "type": "array",
                "description": "List of request objects per Sheets API batchUpdate spec",
                "items": {"type": "object"}
            }
        },
        "required": ["spreadsheet_id", "requests"]
    }
}

# In TOOL_FUNCTIONS dict
"sheets_batch_update": lambda args: get_sheets_tools().sheets_batch_update(
    spreadsheet_id=args["spreadsheet_id"],
    requests=args["requests"]
)
```

## Request Type Reference

### 1. Create New Sheet Tab
```python
{
    "addSheet": {
        "properties": {
            "title": "12-2025 PSI Audit",
            "gridProperties": {
                "frozenRowCount": 1,
                "rowCount": 100,
                "columnCount": 7
            }
        }
    }
}
```

### 2. Set Column Width
```python
{
    "updateDimensionProperties": {
        "range": {
            "sheetId": SHEET_ID,
            "dimension": "COLUMNS",
            "startIndex": 0,  # Column A
            "endIndex": 1
        },
        "properties": {
            "pixelSize": 100
        },
        "fields": "pixelSize"
    }
}
```

### 3. Add Dropdown Data Validation
```python
{
    "setDataValidation": {
        "range": {
            "sheetId": SHEET_ID,
            "startRowIndex": 1,      # Skip header
            "endRowIndex": 100,
            "startColumnIndex": 0,   # Column A
            "endColumnIndex": 1
        },
        "rule": {
            "condition": {
                "type": "ONE_OF_LIST",
                "values": [
                    {"userEnteredValue": "Approved"},
                    {"userEnteredValue": "Not Approved"}
                ]
            },
            "showCustomUi": True,
            "strict": True
        }
    }
}
```

### 4. Format Header Row (Bold + Background)
```python
{
    "repeatCell": {
        "range": {
            "sheetId": SHEET_ID,
            "startRowIndex": 0,
            "endRowIndex": 1
        },
        "cell": {
            "userEnteredFormat": {
                "textFormat": {"bold": True},
                "backgroundColor": {
                    "red": 0.9,
                    "green": 0.9,
                    "blue": 0.9
                }
            }
        },
        "fields": "userEnteredFormat(textFormat,backgroundColor)"
    }
}
```

### 5. Enable Text Wrap
```python
{
    "repeatCell": {
        "range": {
            "sheetId": SHEET_ID,
            "startColumnIndex": 4,  # Column E (Task name)
            "endColumnIndex": 5
        },
        "cell": {
            "userEnteredFormat": {
                "wrapStrategy": "WRAP"
            }
        },
        "fields": "userEnteredFormat.wrapStrategy"
    }
}
```

## Testing

### Unit Tests: `tests/test_sheets_tools.py`

```python
import pytest
from unittest.mock import Mock, patch
from app.mcp.tools.sheets_tools import SheetsTools

class TestSheetsBatchUpdate:
    
    @patch('app.mcp.tools.sheets_tools.build')
    def test_batch_update_create_sheet(self, mock_build):
        """Test creating a new sheet tab."""
        mock_service = Mock()
        mock_build.return_value = mock_service
        mock_service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [{'addSheet': {'properties': {'sheetId': 123, 'title': 'New Sheet'}}}]
        }
        
        tools = SheetsTools(credentials=Mock())
        result = tools.sheets_batch_update(
            spreadsheet_id='test_id',
            requests=[{
                'addSheet': {
                    'properties': {'title': 'New Sheet'}
                }
            }]
        )
        
        assert result['spreadsheet_id'] == 'test_id'
        assert len(result['replies']) == 1
        assert result['replies'][0]['addSheet']['properties']['title'] == 'New Sheet'
    
    @patch('app.mcp.tools.sheets_tools.build')
    def test_batch_update_data_validation(self, mock_build):
        """Test adding dropdown validation."""
        mock_service = Mock()
        mock_build.return_value = mock_service
        mock_service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [{}]
        }
        
        tools = SheetsTools(credentials=Mock())
        result = tools.sheets_batch_update(
            spreadsheet_id='test_id',
            requests=[{
                'setDataValidation': {
                    'range': {'sheetId': 0, 'startRowIndex': 1, 'startColumnIndex': 0, 'endColumnIndex': 1},
                    'rule': {
                        'condition': {
                            'type': 'ONE_OF_LIST',
                            'values': [{'userEnteredValue': 'Yes'}, {'userEnteredValue': 'No'}]
                        },
                        'showCustomUi': True
                    }
                }
            }]
        )
        
        assert result['spreadsheet_id'] == 'test_id'
    
    @patch('app.mcp.tools.sheets_tools.build')
    def test_batch_update_multiple_requests(self, mock_build):
        """Test executing multiple requests in one call."""
        mock_service = Mock()
        mock_build.return_value = mock_service
        mock_service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [{}, {}, {}]
        }
        
        tools = SheetsTools(credentials=Mock())
        result = tools.sheets_batch_update(
            spreadsheet_id='test_id',
            requests=[
                {'addSheet': {'properties': {'title': 'Test'}}},
                {'updateDimensionProperties': {'range': {'sheetId': 0}, 'properties': {'pixelSize': 100}}},
                {'setDataValidation': {'range': {'sheetId': 0}, 'rule': {}}}
            ]
        )
        
        assert len(result['replies']) == 3
```

## Acceptance Criteria

- [ ] `sheets_batch_update` method added to `SheetsTools` class
- [ ] Method accepts list of request objects per Sheets API spec
- [ ] Returns spreadsheet_id and replies array
- [ ] Tool definition added to MCP server
- [ ] Tool wrapper function registered in TOOL_FUNCTIONS
- [ ] Unit tests pass with >80% coverage
- [ ] Integration test: Create sheet, add dropdown, verify in real spreadsheet

## Notes

- OAuth scope `https://www.googleapis.com/auth/spreadsheets` already includes batchUpdate permissions
- No new scopes needed
- Rate limit: 100 requests per 100 seconds (same as other Sheets operations)
- batchUpdate is atomic — all requests succeed or all fail

## Dependencies

None — this is a foundational tool that other tickets depend on.

## Estimated Effort

3 hours
