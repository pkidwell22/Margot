"""Unit tests for Google Sheets MCP tools."""

import pytest
from unittest.mock import Mock, MagicMock, patch
from app.services.google_cloud.tools.sheets_tools import SheetsTools


@pytest.fixture
def mock_credentials():
    """Create mock OAuth credentials."""
    creds = Mock()
    creds.valid = True
    return creds


@pytest.fixture
def sheets_tools(mock_credentials):
    """Create SheetsTools instance with mocked credentials."""
    with patch('app.services.google_cloud.tools.sheets_tools.build') as mock_build:
        mock_service = MagicMock()
        mock_build.return_value = mock_service
        tools = SheetsTools(credentials=mock_credentials)
        tools.service = mock_service
        yield tools


class TestSpreadsheetReading:
    """Tests for spreadsheet reading operations."""

    def test_get_sheet_values(self, sheets_tools):
        """Test getting values from a range."""
        # Mock Sheets API response
        sheets_tools.service.spreadsheets().values().get().execute.return_value = {
            'range': 'Sheet1!A1:C3',
            'values': [
                ['Name', 'Age', 'City'],
                ['Alice', '30', 'NYC'],
                ['Bob', '25', 'LA']
            ]
        }

        result = sheets_tools.get_sheet_values('spreadsheet_123', 'Sheet1!A1:C3')

        assert result['row_count'] == 3
        assert result['column_count'] == 3
        assert result['values'][0] == ['Name', 'Age', 'City']
        assert result['range'] == 'Sheet1!A1:C3'

    def test_get_sheet_values_empty(self, sheets_tools):
        """Test getting values from empty range."""
        sheets_tools.service.spreadsheets().values().get().execute.return_value = {
            'range': 'Sheet1!A1:C3',
            'values': []
        }

        result = sheets_tools.get_sheet_values('spreadsheet_123', 'Sheet1!A1:C3')

        assert result['row_count'] == 0
        assert result['column_count'] == 0
        assert result['values'] == []

    def test_get_sheet_values_with_formula_option(self, sheets_tools):
        """Test getting formulas from range."""
        sheets_tools.service.spreadsheets().values().get().execute.return_value = {
            'range': 'Sheet1!A1:B2',
            'values': [
                ['=SUM(C1:C10)', '=AVERAGE(D1:D10)'],
                ['100', '50']
            ]
        }

        # Reset mock after chain setup so we can assert on the production call
        get_mock = sheets_tools.service.spreadsheets().values().get
        get_mock.reset_mock()

        result = sheets_tools.get_sheet_values(
            'spreadsheet_123',
            'Sheet1!A1:B2',
            value_render_option="FORMULA"
        )

        assert result['values'][0][0] == '=SUM(C1:C10)'
        get_mock.assert_called_once()
        call_args = get_mock.call_args
        assert call_args[1]['valueRenderOption'] == 'FORMULA'

    def test_get_multiple_ranges(self, sheets_tools):
        """Test getting values from multiple ranges."""
        sheets_tools.service.spreadsheets().values().batchGet().execute.return_value = {
            'valueRanges': [
                {
                    'range': 'Sheet1!A1:B2',
                    'values': [['A1', 'B1'], ['A2', 'B2']]
                },
                {
                    'range': 'Sheet2!C3:D4',
                    'values': [['C3', 'D3'], ['C4', 'D4']]
                }
            ]
        }

        result = sheets_tools.get_multiple_ranges(
            'spreadsheet_123',
            ['Sheet1!A1:B2', 'Sheet2!C3:D4']
        )

        assert len(result['ranges']) == 2
        assert result['ranges'][0]['range'] == 'Sheet1!A1:B2'
        assert result['ranges'][0]['row_count'] == 2
        assert result['ranges'][1]['range'] == 'Sheet2!C3:D4'

    def test_get_sheet_metadata(self, sheets_tools):
        """Test getting spreadsheet metadata."""
        sheets_tools.service.spreadsheets().get().execute.return_value = {
            'spreadsheetId': 'abc123',
            'properties': {
                'title': 'My Spreadsheet',
                'locale': 'en_US',
                'timeZone': 'America/New_York'
            },
            'sheets': [
                {
                    'properties': {
                        'sheetId': 0,
                        'title': 'Sheet1',
                        'index': 0,
                        'gridProperties': {
                            'rowCount': 1000,
                            'columnCount': 26,
                            'frozenRowCount': 1,
                            'frozenColumnCount': 0
                        },
                        'hidden': False
                    }
                },
                {
                    'properties': {
                        'sheetId': 1,
                        'title': 'Sheet2',
                        'index': 1,
                        'gridProperties': {
                            'rowCount': 500,
                            'columnCount': 10
                        },
                        'hidden': True
                    }
                }
            ]
        }

        result = sheets_tools.get_sheet_metadata('abc123')

        assert result['spreadsheet_id'] == 'abc123'
        assert result['title'] == 'My Spreadsheet'
        assert result['locale'] == 'en_US'
        assert result['time_zone'] == 'America/New_York'
        assert len(result['sheets']) == 2
        assert result['sheets'][0]['title'] == 'Sheet1'
        assert result['sheets'][0]['row_count'] == 1000
        assert result['sheets'][0]['column_count'] == 26
        assert result['sheets'][0]['frozen_row_count'] == 1
        assert result['sheets'][0]['hidden'] is False
        assert result['sheets'][1]['hidden'] is True


class TestDataWriting:
    """Tests for data writing operations."""

    def test_update_values(self, sheets_tools):
        """Test updating values in a range."""
        sheets_tools.service.spreadsheets().values().update().execute.return_value = {
            'updatedRange': 'Sheet1!A1:B2',
            'updatedRows': 2,
            'updatedColumns': 2,
            'updatedCells': 4
        }

        values = [['New', 'Data'], ['Row', 'Two']]
        result = sheets_tools.update_values('spreadsheet_123', 'Sheet1!A1:B2', values)

        assert result['updated_rows'] == 2
        assert result['updated_columns'] == 2
        assert result['updated_cells'] == 4
        assert result['updated_range'] == 'Sheet1!A1:B2'

    def test_update_values_with_user_entered(self, sheets_tools):
        """Test updating values with USER_ENTERED option (formulas)."""
        sheets_tools.service.spreadsheets().values().update().execute.return_value = {
            'updatedRange': 'Sheet1!A1:A2',
            'updatedRows': 2,
            'updatedColumns': 1,
            'updatedCells': 2
        }

        values = [['=SUM(B1:B10)'], ['=AVERAGE(C1:C10)']]
        result = sheets_tools.update_values(
            'spreadsheet_123',
            'Sheet1!A1:A2',
            values,
            value_input_option="USER_ENTERED"
        )

        assert result['updated_cells'] == 2
        call_args = sheets_tools.service.spreadsheets().values().update.call_args
        assert call_args[1]['valueInputOption'] == 'USER_ENTERED'

    def test_append_values(self, sheets_tools):
        """Test appending values to a sheet."""
        sheets_tools.service.spreadsheets().values().append().execute.return_value = {
            'updates': {
                'updatedRange': 'Sheet1!A5:B6',
                'updatedRows': 2,
                'updatedColumns': 2,
                'updatedCells': 4
            }
        }

        values = [['Alice', '30'], ['Bob', '25']]
        result = sheets_tools.append_values('spreadsheet_123', 'Sheet1!A:B', values)

        assert result['updated_rows'] == 2
        assert result['updated_cells'] == 4
        assert 'A5:B6' in result['updated_range']

    def test_batch_update_values(self, sheets_tools):
        """Test batch updating multiple ranges."""
        sheets_tools.service.spreadsheets().values().batchUpdate().execute.return_value = {
            'totalUpdatedRows': 4,
            'totalUpdatedCells': 8,
            'responses': [
                {
                    'updatedRange': 'Sheet1!A1:B2',
                    'updatedRows': 2,
                    'updatedColumns': 2,
                    'updatedCells': 4
                },
                {
                    'updatedRange': 'Sheet2!C3:D4',
                    'updatedRows': 2,
                    'updatedColumns': 2,
                    'updatedCells': 4
                }
            ]
        }

        updates = [
            {'range': 'Sheet1!A1:B2', 'values': [[1, 2], [3, 4]]},
            {'range': 'Sheet2!C3:D4', 'values': [[5, 6], [7, 8]]}
        ]
        result = sheets_tools.batch_update_values('spreadsheet_123', updates)

        assert result['total_updated_rows'] == 4
        assert result['total_updated_cells'] == 8
        assert len(result['responses']) == 2
        assert result['responses'][0]['updated_range'] == 'Sheet1!A1:B2'


class TestRangeOperations:
    """Tests for range operations."""

    def test_clear_range(self, sheets_tools):
        """Test clearing a range."""
        sheets_tools.service.spreadsheets().values().clear().execute.return_value = {
            'clearedRange': 'Sheet1!A1:C10'
        }

        result = sheets_tools.clear_range('spreadsheet_123', 'Sheet1!A1:C10')

        assert result['success'] is True
        assert result['cleared_range'] == 'Sheet1!A1:C10'

    def test_copy_paste_range(self, sheets_tools):
        """Test copying and pasting a range."""
        # Mock reading source range
        sheets_tools.service.spreadsheets().values().get().execute.return_value = {
            'range': 'Sheet1!A1:B2',
            'values': [['Data1', 'Data2'], ['Data3', 'Data4']]
        }

        # Mock writing to destination
        sheets_tools.service.spreadsheets().values().update().execute.return_value = {
            'updatedRange': 'Sheet2!C3:D4'
        }

        result = sheets_tools.copy_paste_range(
            'spreadsheet_123',
            'Sheet1!A1:B2',
            'Sheet2!C3:D4'
        )

        assert result['success'] is True
        assert result['source_range'] == 'Sheet1!A1:B2'
        assert result['destination_range'] == 'Sheet2!C3:D4'

    def test_copy_paste_values_only(self, sheets_tools):
        """Test copying values only."""
        sheets_tools.service.spreadsheets().values().get().execute.return_value = {
            'range': 'Sheet1!A1:A2',
            'values': [['Value1'], ['Value2']]
        }

        sheets_tools.service.spreadsheets().values().update().execute.return_value = {
            'updatedRange': 'Sheet2!B1:B2'
        }

        result = sheets_tools.copy_paste_range(
            'spreadsheet_123',
            'Sheet1!A1:A2',
            'Sheet2!B1:B2',
            paste_type="VALUES"
        )

        assert result['success'] is True
        assert result['paste_type'] == 'VALUES'


class TestErrorHandling:
    """Tests for error handling."""

    def test_get_values_api_error(self, sheets_tools):
        """Test handling of Sheets API errors."""
        from googleapiclient.errors import HttpError

        mock_resp = Mock()
        mock_resp.status = 403
        mock_resp.reason = 'Forbidden'

        sheets_tools.service.spreadsheets().values().get().execute.side_effect = HttpError(
            mock_resp, b'Forbidden'
        )

        with pytest.raises(HttpError):
            sheets_tools.get_sheet_values('spreadsheet_123', 'Sheet1!A1:C10')

    def test_update_values_api_error(self, sheets_tools):
        """Test handling update errors."""
        from googleapiclient.errors import HttpError

        mock_resp = Mock()
        mock_resp.status = 400
        mock_resp.reason = 'Bad Request'

        sheets_tools.service.spreadsheets().values().update().execute.side_effect = HttpError(
            mock_resp, b'Invalid range'
        )

        with pytest.raises(HttpError):
            sheets_tools.update_values('spreadsheet_123', 'InvalidRange', [[]])

    def test_spreadsheet_not_found(self, sheets_tools):
        """Test handling spreadsheet not found error."""
        from googleapiclient.errors import HttpError

        mock_resp = Mock()
        mock_resp.status = 404

        sheets_tools.service.spreadsheets().get().execute.side_effect = HttpError(
            mock_resp, b'Spreadsheet not found'
        )

        with pytest.raises(HttpError):
            sheets_tools.get_sheet_metadata('nonexistent_id')


class TestA1Notation:
    """Tests for various A1 notation formats."""

    def test_single_cell(self, sheets_tools):
        """Test reading a single cell."""
        sheets_tools.service.spreadsheets().values().get().execute.return_value = {
            'range': 'Sheet1!A1',
            'values': [['Single Cell']]
        }

        result = sheets_tools.get_sheet_values('spreadsheet_123', 'Sheet1!A1')

        assert result['row_count'] == 1
        assert result['column_count'] == 1
        assert result['values'][0][0] == 'Single Cell'

    def test_entire_column(self, sheets_tools):
        """Test reading an entire column."""
        sheets_tools.service.spreadsheets().values().get().execute.return_value = {
            'range': 'Sheet1!A:A',
            'values': [['A1'], ['A2'], ['A3'], ['A4'], ['A5']]
        }

        result = sheets_tools.get_sheet_values('spreadsheet_123', 'Sheet1!A:A')

        assert result['row_count'] == 5
        assert result['column_count'] == 1

    def test_entire_row(self, sheets_tools):
        """Test reading an entire row."""
        sheets_tools.service.spreadsheets().values().get().execute.return_value = {
            'range': 'Sheet1!1:1',
            'values': [['A1', 'B1', 'C1', 'D1', 'E1']]
        }

        result = sheets_tools.get_sheet_values('spreadsheet_123', 'Sheet1!1:1')

        assert result['row_count'] == 1
        assert result['column_count'] == 5

    def test_entire_sheet(self, sheets_tools):
        """Test reading an entire sheet."""
        sheets_tools.service.spreadsheets().values().get().execute.return_value = {
            'range': 'Sheet1!A1:Z100',
            'values': [['Data'] * 26] * 100
        }

        result = sheets_tools.get_sheet_values('spreadsheet_123', 'Sheet1')

        assert result['row_count'] == 100
        assert result['column_count'] == 26


class TestSpreadsheetBatchUpdate:
    """Tests for spreadsheet structure and formatting operations."""

    def test_create_new_sheet(self, sheets_tools):
        """Test creating a new sheet tab."""
        sheets_tools.service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [
                {
                    'addSheet': {
                        'properties': {
                            'sheetId': 123456,
                            'title': '12-2025 PSI Audit',
                            'index': 1
                        }
                    }
                }
            ]
        }

        result = sheets_tools.spreadsheet_batch_update(
            spreadsheet_id='test_id',
            requests=[{
                'addSheet': {
                    'properties': {
                        'title': '12-2025 PSI Audit',
                        'gridProperties': {'frozenRowCount': 1}
                    }
                }
            }]
        )

        assert result['spreadsheet_id'] == 'test_id'
        assert len(result['replies']) == 1
        assert result['replies'][0]['addSheet']['properties']['title'] == '12-2025 PSI Audit'

    def test_add_dropdown_validation(self, sheets_tools):
        """Test adding dropdown data validation."""
        sheets_tools.service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [{}]
        }

        result = sheets_tools.spreadsheet_batch_update(
            spreadsheet_id='test_id',
            requests=[{
                'setDataValidation': {
                    'range': {
                        'sheetId': 0,
                        'startRowIndex': 1,
                        'startColumnIndex': 0,
                        'endColumnIndex': 1
                    },
                    'rule': {
                        'condition': {
                            'type': 'ONE_OF_LIST',
                            'values': [
                                {'userEnteredValue': 'Approved'},
                                {'userEnteredValue': 'Not Approved'}
                            ]
                        },
                        'showCustomUi': True,
                        'strict': True
                    }
                }
            }]
        )

        assert result['spreadsheet_id'] == 'test_id'
        assert len(result['replies']) == 1

    def test_set_column_width(self, sheets_tools):
        """Test setting column width."""
        sheets_tools.service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [{}]
        }

        result = sheets_tools.spreadsheet_batch_update(
            spreadsheet_id='test_id',
            requests=[{
                'updateDimensionProperties': {
                    'range': {
                        'sheetId': 0,
                        'dimension': 'COLUMNS',
                        'startIndex': 0,
                        'endIndex': 1
                    },
                    'properties': {
                        'pixelSize': 150
                    },
                    'fields': 'pixelSize'
                }
            }]
        )

        assert result['spreadsheet_id'] == 'test_id'

    def test_format_header_row(self, sheets_tools):
        """Test applying header formatting (bold, background color)."""
        sheets_tools.service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [{}]
        }

        result = sheets_tools.spreadsheet_batch_update(
            spreadsheet_id='test_id',
            requests=[{
                'repeatCell': {
                    'range': {
                        'sheetId': 0,
                        'startRowIndex': 0,
                        'endRowIndex': 1
                    },
                    'cell': {
                        'userEnteredFormat': {
                            'textFormat': {'bold': True},
                            'backgroundColor': {
                                'red': 0.9,
                                'green': 0.9,
                                'blue': 0.9
                            }
                        }
                    },
                    'fields': 'userEnteredFormat(textFormat,backgroundColor)'
                }
            }]
        )

        assert result['spreadsheet_id'] == 'test_id'

    def test_multiple_requests_in_batch(self, sheets_tools):
        """Test executing multiple requests in one batch call."""
        sheets_tools.service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [
                {'addSheet': {'properties': {'sheetId': 123, 'title': 'New Tab'}}},
                {},  # updateDimensionProperties reply
                {},  # setDataValidation reply
                {}   # repeatCell reply
            ]
        }

        requests = [
            {
                'addSheet': {
                    'properties': {'title': 'New Tab', 'gridProperties': {'frozenRowCount': 1}}
                }
            },
            {
                'updateDimensionProperties': {
                    'range': {'sheetId': 123, 'dimension': 'COLUMNS', 'startIndex': 0, 'endIndex': 1},
                    'properties': {'pixelSize': 100},
                    'fields': 'pixelSize'
                }
            },
            {
                'setDataValidation': {
                    'range': {'sheetId': 123, 'startRowIndex': 1, 'startColumnIndex': 0, 'endColumnIndex': 1},
                    'rule': {
                        'condition': {'type': 'ONE_OF_LIST', 'values': [{'userEnteredValue': 'Yes'}]},
                        'showCustomUi': True
                    }
                }
            },
            {
                'repeatCell': {
                    'range': {'sheetId': 123, 'startRowIndex': 0, 'endRowIndex': 1},
                    'cell': {'userEnteredFormat': {'textFormat': {'bold': True}}},
                    'fields': 'userEnteredFormat.textFormat.bold'
                }
            }
        ]

        result = sheets_tools.spreadsheet_batch_update('test_id', requests)

        assert result['spreadsheet_id'] == 'test_id'
        assert len(result['replies']) == 4
        assert result['replies'][0]['addSheet']['properties']['title'] == 'New Tab'

    def test_freeze_rows_and_columns(self, sheets_tools):
        """Test freezing rows and columns."""
        sheets_tools.service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [{}]
        }

        result = sheets_tools.spreadsheet_batch_update(
            spreadsheet_id='test_id',
            requests=[{
                'updateSheetProperties': {
                    'properties': {
                        'sheetId': 0,
                        'gridProperties': {
                            'frozenRowCount': 1,
                            'frozenColumnCount': 2
                        }
                    },
                    'fields': 'gridProperties.frozenRowCount,gridProperties.frozenColumnCount'
                }
            }]
        )

        assert result['spreadsheet_id'] == 'test_id'

    def test_delete_sheet(self, sheets_tools):
        """Test deleting a sheet tab."""
        sheets_tools.service.spreadsheets().batchUpdate().execute.return_value = {
            'spreadsheetId': 'test_id',
            'replies': [{}]
        }

        result = sheets_tools.spreadsheet_batch_update(
            spreadsheet_id='test_id',
            requests=[{
                'deleteSheet': {
                    'sheetId': 123456
                }
            }]
        )

        assert result['spreadsheet_id'] == 'test_id'

    def test_batch_update_api_error(self, sheets_tools):
        """Test handling batch update API errors."""
        from googleapiclient.errors import HttpError

        mock_resp = Mock()
        mock_resp.status = 400
        mock_resp.reason = 'Bad Request'

        sheets_tools.service.spreadsheets().batchUpdate().execute.side_effect = HttpError(
            mock_resp, b'Invalid request'
        )

        with pytest.raises(HttpError):
            sheets_tools.spreadsheet_batch_update('test_id', [{'invalidRequest': {}}])


# ============================================================
# Semantic Selectors
# ============================================================


class TestFindRows:
    """Tests for header-aware row lookup."""

    def _mock_get_values(self, sheets_tools, call_responses):
        """Set up sequential return values for get().execute()."""
        sheets_tools.service.spreadsheets().values().get().execute.side_effect = call_responses

    def test_find_rows_single_match(self, sheets_tools):
        """Single row matches the filter."""
        self._mock_get_values(sheets_tools, [
            # Header row read
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status", "Owner"]]},
            # Data rows read
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Not Started", "Patrick"],
                ["Add alt text", "Done", "Web Team"],
                ["Audit images", "Not Started", "Web Team"],
            ]},
        ])

        result = sheets_tools.find_rows(
            "sheet_123", "Sheet1", 1, {"Task": "Fix LCP"}
        )

        assert result["match_count"] == 1
        assert result["matched_rows"][0]["row_number"] == 2
        assert result["matched_rows"][0]["data"]["Task"] == "Fix LCP"
        assert result["matched_rows"][0]["data"]["Status"] == "Not Started"
        assert result["total_rows"] == 3
        assert result["headers"] == ["Task", "Status", "Owner"]

    def test_find_rows_multiple_matches(self, sheets_tools):
        """Multiple rows match the filter."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status", "Owner"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Not Started", "Patrick"],
                ["Add alt text", "Not Started", "Web Team"],
            ]},
        ])

        result = sheets_tools.find_rows(
            "sheet_123", "Sheet1", 1, {"Status": "Not Started"}
        )

        assert result["match_count"] == 2

    def test_find_rows_no_match(self, sheets_tools):
        """No rows match the filter."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Done"],
            ]},
        ])

        result = sheets_tools.find_rows(
            "sheet_123", "Sheet1", 1, {"Status": "In Progress"}
        )

        assert result["match_count"] == 0
        assert result["matched_rows"] == []

    def test_find_rows_no_filters(self, sheets_tools):
        """No filters returns all rows."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["A", "Done"],
                ["B", "Open"],
            ]},
        ])

        result = sheets_tools.find_rows("sheet_123", "Sheet1", 1)

        assert result["match_count"] == 2
        assert result["total_rows"] == 2

    def test_find_rows_invalid_filter_column(self, sheets_tools):
        """Filter on a column that doesn't exist in headers."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["A", "Done"],
            ]},
        ])

        with pytest.raises(ValueError, match="not found in headers"):
            sheets_tools.find_rows(
                "sheet_123", "Sheet1", 1, {"BadColumn": "value"}
            )

    def test_find_rows_multi_filter(self, sheets_tools):
        """AND logic: both filter conditions must match."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status", "Owner"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Not Started", "Patrick"],
                ["Add alt", "Not Started", "Web Team"],
            ]},
        ])

        result = sheets_tools.find_rows(
            "sheet_123", "Sheet1", 1,
            {"Status": "Not Started", "Owner": "Patrick"}
        )

        assert result["match_count"] == 1
        assert result["matched_rows"][0]["data"]["Task"] == "Fix LCP"


class TestUpdateCellByLookup:
    """Tests for single-cell update via semantic lookup."""

    def _mock_get_values(self, sheets_tools, call_responses):
        sheets_tools.service.spreadsheets().values().get().execute.side_effect = call_responses

    def test_update_cell_happy_path(self, sheets_tools):
        """Update a single cell by row match + column name."""
        self._mock_get_values(sheets_tools, [
            # _build_header_map call
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status", "Owner"]]},
            # find_rows header read (called internally)
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status", "Owner"]]},
            # find_rows data read
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Not Started", "Patrick"],
                ["Add alt", "Done", "Web Team"],
            ]},
        ])
        sheets_tools.service.spreadsheets().values().update().execute.return_value = {
            "updatedRange": "'Sheet1'!B2",
            "updatedRows": 1,
            "updatedColumns": 1,
            "updatedCells": 1,
        }

        result = sheets_tools.update_cell_by_lookup(
            "sheet_123", "Sheet1", 1,
            row_match={"Task": "Fix LCP"},
            column_name="Status",
            new_value="In Progress",
        )

        assert result["updated_cell"] == "'Sheet1'!B2"
        assert result["old_value"] == "Not Started"
        assert result["new_value"] == "In Progress"
        assert result["row_number"] == 2

    def test_update_cell_ambiguous_rows(self, sheets_tools):
        """Fails when 2+ rows match the filter."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Not Started"],
                ["Fix LCP", "Not Started"],
            ]},
        ])

        with pytest.raises(ValueError, match="Ambiguous"):
            sheets_tools.update_cell_by_lookup(
                "sheet_123", "Sheet1", 1,
                row_match={"Task": "Fix LCP"},
                column_name="Status",
                new_value="Done",
            )

    def test_update_cell_no_match(self, sheets_tools):
        """Fails when no rows match the filter."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Done"],
            ]},
        ])

        with pytest.raises(ValueError, match="No rows match"):
            sheets_tools.update_cell_by_lookup(
                "sheet_123", "Sheet1", 1,
                row_match={"Task": "MISSING"},
                column_name="Status",
                new_value="Done",
            )

    def test_update_cell_invalid_column(self, sheets_tools):
        """Fails when column_name doesn't exist in headers."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
        ])

        with pytest.raises(ValueError, match="not found in headers"):
            sheets_tools.update_cell_by_lookup(
                "sheet_123", "Sheet1", 1,
                row_match={"Task": "X"},
                column_name="BadCol",
                new_value="val",
            )


class TestUpdateRowByLookup:
    """Tests for multi-cell row update via semantic lookup."""

    def _mock_get_values(self, sheets_tools, call_responses):
        sheets_tools.service.spreadsheets().values().get().execute.side_effect = call_responses

    def test_update_row_happy_path(self, sheets_tools):
        """Update multiple cells in a row via batch_update_values."""
        self._mock_get_values(sheets_tools, [
            # _build_header_map
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status", "Owner"]]},
            # find_rows header
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status", "Owner"]]},
            # find_rows data
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Not Started", "Web Team"],
            ]},
        ])
        # batch_update_values uses values().batchUpdate()
        sheets_tools.service.spreadsheets().values().batchUpdate().execute.return_value = {
            "responses": [
                {"updatedCells": 1, "updatedRows": 1, "updatedColumns": 1},
                {"updatedCells": 1, "updatedRows": 1, "updatedColumns": 1},
            ],
        }

        result = sheets_tools.update_row_by_lookup(
            "sheet_123", "Sheet1", 1,
            row_match={"Task": "Fix LCP"},
            updates={"Status": "Done", "Owner": "Patrick"},
        )

        assert result["row_number"] == 2
        assert len(result["updated_cells"]) == 2
        assert len(result["changes"]) == 2
        status_change = next(c for c in result["changes"] if c["column"] == "Status")
        assert status_change["old"] == "Not Started"
        assert status_change["new"] == "Done"

    def test_update_row_ambiguous(self, sheets_tools):
        """Fails when 2+ rows match."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["X", "A"],
                ["X", "B"],
            ]},
        ])

        with pytest.raises(ValueError, match="Ambiguous"):
            sheets_tools.update_row_by_lookup(
                "sheet_123", "Sheet1", 1,
                row_match={"Task": "X"},
                updates={"Status": "Done"},
            )

    def test_update_row_no_match(self, sheets_tools):
        """Fails when no rows match."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["A", "Done"],
            ]},
        ])

        with pytest.raises(ValueError, match="No rows match"):
            sheets_tools.update_row_by_lookup(
                "sheet_123", "Sheet1", 1,
                row_match={"Task": "MISSING"},
                updates={"Status": "Done"},
            )

    def test_update_row_invalid_column(self, sheets_tools):
        """Fails when update column doesn't exist."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
        ])

        with pytest.raises(ValueError, match="not found in headers"):
            sheets_tools.update_row_by_lookup(
                "sheet_123", "Sheet1", 1,
                row_match={"Task": "A"},
                updates={"BadCol": "val"},
            )


# ============================================================
# Edge Cases — headers, quoting, case sensitivity
# ============================================================


class TestSemanticEdgeCases:

    def _mock_get_values(self, sheets_tools, call_responses):
        sheets_tools.service.spreadsheets().values().get().execute.side_effect = call_responses

    def test_header_row_not_1(self, sheets_tools):
        """Use header_row=3 to skip decorative rows."""
        self._mock_get_values(sheets_tools, [
            # Header read at row 3
            {"range": "'Sheet1'!3:3", "values": [["Task", "Status"]]},
            # Data rows starting at row 4
            {"range": "'Sheet1'!4:10004", "values": [
                ["Fix LCP", "Not Started"],
            ]},
        ])

        result = sheets_tools.find_rows(
            "sheet_123", "Sheet1", header_row=3, filters={"Task": "Fix LCP"}
        )

        assert result["match_count"] == 1
        assert result["matched_rows"][0]["row_number"] == 4

    def test_case_insensitive_filter(self, sheets_tools):
        """Filter key 'status' matches header 'Status'."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Not Started"],
            ]},
        ])

        result = sheets_tools.find_rows(
            "sheet_123", "Sheet1", 1, {"status": "Not Started"}
        )

        assert result["match_count"] == 1

    def test_case_insensitive_column_name(self, sheets_tools):
        """column_name='status' matches header 'Status'."""
        self._mock_get_values(sheets_tools, [
            # _build_header_map
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            # find_rows header
            {"range": "'Sheet1'!1:1", "values": [["Task", "Status"]]},
            # find_rows data
            {"range": "'Sheet1'!2:10002", "values": [
                ["Fix LCP", "Not Started"],
            ]},
        ])
        sheets_tools.service.spreadsheets().values().update().execute.return_value = {
            "updatedCells": 1,
        }

        result = sheets_tools.update_cell_by_lookup(
            "sheet_123", "Sheet1", 1,
            row_match={"task": "Fix LCP"},
            column_name="status",
            new_value="Done",
        )

        assert result["row_number"] == 2

    def test_duplicate_header_refused(self, sheets_tools):
        """Duplicate headers after normalization raise ValueError."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Sheet1'!1:1", "values": [["Status", "Task", "status"]]},
        ])

        with pytest.raises(ValueError, match="Duplicate header"):
            sheets_tools.find_rows("sheet_123", "Sheet1", 1)

    def test_sheet_name_with_apostrophe(self, sheets_tools):
        """Sheet names containing apostrophes are properly escaped."""
        self._mock_get_values(sheets_tools, [
            {"range": "'Patrick''s Sheet'!1:1", "values": [["Task", "Status"]]},
            {"range": "'Patrick''s Sheet'!2:10002", "values": [
                ["Fix LCP", "Done"],
            ]},
        ])

        result = sheets_tools.find_rows(
            "sheet_123", "Patrick's Sheet", 1, {"Task": "Fix LCP"}
        )

        assert result["match_count"] == 1

    def test_quote_sheet_name_static(self):
        """Unit test for the _quote_sheet_name helper."""
        from app.services.google_cloud.tools.sheets_tools import SheetsTools
        assert SheetsTools._quote_sheet_name("Sheet1") == "'Sheet1'"
        assert SheetsTools._quote_sheet_name("Patrick's Sheet") == "'Patrick''s Sheet'"
        assert SheetsTools._quote_sheet_name("It's a 'test'") == "'It''s a ''test'''"
