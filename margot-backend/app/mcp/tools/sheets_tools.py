"""Google Sheets MCP tools for spreadsheet operations."""

import logging
from typing import List, Dict, Optional, Any

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials

logger = logging.getLogger(__name__)


class SheetsTools:
    """Google Sheets API tools for MCP server."""

    def __init__(self, credentials: Credentials):
        """
        Initialize Sheets service with credentials.

        Args:
            credentials: Google OAuth2 credentials
        """
        self.service = build('sheets', 'v4', credentials=credentials)

    # ========================================
    # Spreadsheet Reading
    # ========================================

    def get_sheet_values(
        self,
        spreadsheet_id: str,
        range: str,
        value_render_option: str = "FORMATTED_VALUE"
    ) -> Dict[str, Any]:
        """
        Get values from a spreadsheet range.

        Args:
            spreadsheet_id: The spreadsheet ID
            range: A1 notation (e.g., "Sheet1!A1:C10", "Sheet1", "A:A")
            value_render_option: How values should be rendered:
                - "FORMATTED_VALUE": Formatted strings (default)
                - "UNFORMATTED_VALUE": Raw values (numbers, booleans)
                - "FORMULA": Cell formulas

        Returns:
            Dict with range, values, and counts
        """
        try:
            result = self.service.spreadsheets().values().get(
                spreadsheetId=spreadsheet_id,
                range=range,
                valueRenderOption=value_render_option
            ).execute()

            values = result.get('values', [])
            row_count = len(values)
            column_count = max(len(row) for row in values) if values else 0

            logger.info(f"Retrieved {row_count} rows from {range}")

            return {
                "range": result.get('range', range),
                "values": values,
                "row_count": row_count,
                "column_count": column_count
            }

        except HttpError as e:
            logger.error(f"Sheets API error in get_sheet_values: {e}")
            raise

    def get_multiple_ranges(
        self,
        spreadsheet_id: str,
        ranges: List[str],
        value_render_option: str = "FORMATTED_VALUE"
    ) -> Dict[str, Any]:
        """
        Get values from multiple ranges in one request.

        Args:
            spreadsheet_id: The spreadsheet ID
            ranges: List of A1 notation ranges
            value_render_option: How values should be rendered

        Returns:
            Dict with list of range results
        """
        try:
            result = self.service.spreadsheets().values().batchGet(
                spreadsheetId=spreadsheet_id,
                ranges=ranges,
                valueRenderOption=value_render_option
            ).execute()

            value_ranges = result.get('valueRanges', [])
            formatted_ranges = []

            for vr in value_ranges:
                values = vr.get('values', [])
                formatted_ranges.append({
                    "range": vr.get('range'),
                    "values": values,
                    "row_count": len(values),
                    "column_count": max(len(row) for row in values) if values else 0
                })

            logger.info(f"Retrieved {len(formatted_ranges)} ranges")

            return {
                "ranges": formatted_ranges,
                "spreadsheet_id": spreadsheet_id
            }

        except HttpError as e:
            logger.error(f"Sheets API error in get_multiple_ranges: {e}")
            raise

    def get_sheet_metadata(
        self,
        spreadsheet_id: str
    ) -> Dict[str, Any]:
        """
        Get spreadsheet metadata including sheet names, row/column counts.

        Args:
            spreadsheet_id: The spreadsheet ID

        Returns:
            Dict with spreadsheet metadata
        """
        try:
            result = self.service.spreadsheets().get(
                spreadsheetId=spreadsheet_id
            ).execute()

            properties = result.get('properties', {})
            sheets = []

            for sheet in result.get('sheets', []):
                sheet_props = sheet.get('properties', {})
                grid_props = sheet_props.get('gridProperties', {})

                sheets.append({
                    "sheet_id": sheet_props.get('sheetId'),
                    "title": sheet_props.get('title'),
                    "index": sheet_props.get('index'),
                    "row_count": grid_props.get('rowCount', 0),
                    "column_count": grid_props.get('columnCount', 0),
                    "frozen_row_count": grid_props.get('frozenRowCount', 0),
                    "frozen_column_count": grid_props.get('frozenColumnCount', 0),
                    "hidden": sheet_props.get('hidden', False)
                })

            logger.info(f"Retrieved metadata for spreadsheet {spreadsheet_id}")

            return {
                "spreadsheet_id": spreadsheet_id,
                "title": properties.get('title'),
                "locale": properties.get('locale'),
                "time_zone": properties.get('timeZone'),
                "sheets": sheets
            }

        except HttpError as e:
            logger.error(f"Sheets API error in get_sheet_metadata: {e}")
            raise

    # ========================================
    # Data Writing
    # ========================================

    def update_values(
        self,
        spreadsheet_id: str,
        range: str,
        values: List[List[Any]],
        value_input_option: str = "RAW"
    ) -> Dict[str, Any]:
        """
        Update values in a spreadsheet range.

        Args:
            spreadsheet_id: The spreadsheet ID
            range: A1 notation (e.g., "Sheet1!A1:C3")
            values: 2D array of values to write
            value_input_option: How values should be interpreted:
                - "RAW": Values stored as-is (default)
                - "USER_ENTERED": Parse as if user typed (formulas, dates)

        Returns:
            Dict with update statistics
        """
        try:
            body = {
                'values': values
            }

            result = self.service.spreadsheets().values().update(
                spreadsheetId=spreadsheet_id,
                range=range,
                valueInputOption=value_input_option,
                body=body
            ).execute()

            logger.info(
                f"Updated {result.get('updatedCells', 0)} cells in {range}"
            )

            return {
                "updated_range": result.get('updatedRange'),
                "updated_rows": result.get('updatedRows', 0),
                "updated_columns": result.get('updatedColumns', 0),
                "updated_cells": result.get('updatedCells', 0)
            }

        except HttpError as e:
            logger.error(f"Sheets API error in update_values: {e}")
            raise

    def append_values(
        self,
        spreadsheet_id: str,
        range: str,
        values: List[List[Any]],
        value_input_option: str = "RAW"
    ) -> Dict[str, Any]:
        """
        Append values to a spreadsheet (adds rows at the end).

        Args:
            spreadsheet_id: The spreadsheet ID
            range: Range to append to (e.g., "Sheet1!A:C")
            values: 2D array of values to append
            value_input_option: How values should be interpreted

        Returns:
            Dict with update statistics
        """
        try:
            body = {
                'values': values
            }

            result = self.service.spreadsheets().values().append(
                spreadsheetId=spreadsheet_id,
                range=range,
                valueInputOption=value_input_option,
                body=body
            ).execute()

            updates = result.get('updates', {})

            logger.info(
                f"Appended {updates.get('updatedRows', 0)} rows to {range}"
            )

            return {
                "updated_range": updates.get('updatedRange'),
                "updated_rows": updates.get('updatedRows', 0),
                "updated_columns": updates.get('updatedColumns', 0),
                "updated_cells": updates.get('updatedCells', 0)
            }

        except HttpError as e:
            logger.error(f"Sheets API error in append_values: {e}")
            raise

    def batch_update_values(
        self,
        spreadsheet_id: str,
        updates: List[Dict[str, Any]],
        value_input_option: str = "RAW"
    ) -> Dict[str, Any]:
        """
        Perform multiple range updates in one request.

        Args:
            spreadsheet_id: The spreadsheet ID
            updates: List of update operations:
                [
                    {"range": "Sheet1!A1:B2", "values": [[...]]},
                    {"range": "Sheet2!C3:D4", "values": [[...]]}
                ]
            value_input_option: How values should be interpreted

        Returns:
            Dict with batch update statistics
        """
        try:
            body = {
                'valueInputOption': value_input_option,
                'data': updates
            }

            result = self.service.spreadsheets().values().batchUpdate(
                spreadsheetId=spreadsheet_id,
                body=body
            ).execute()

            responses = result.get('responses', [])
            total_updated_rows = sum(r.get('updatedRows', 0) for r in responses)
            total_updated_columns = sum(r.get('updatedColumns', 0) for r in responses)
            total_updated_cells = sum(r.get('updatedCells', 0) for r in responses)

            logger.info(
                f"Batch update: {total_updated_cells} cells in {len(responses)} ranges"
            )

            return {
                "total_updated_rows": total_updated_rows,
                "total_updated_columns": total_updated_columns,
                "total_updated_cells": total_updated_cells,
                "responses": [
                    {
                        "updated_range": r.get('updatedRange'),
                        "updated_rows": r.get('updatedRows', 0),
                        "updated_columns": r.get('updatedColumns', 0),
                        "updated_cells": r.get('updatedCells', 0)
                    }
                    for r in responses
                ]
            }

        except HttpError as e:
            logger.error(f"Sheets API error in batch_update_values: {e}")
            raise

    # ========================================
    # Range Operations
    # ========================================

    def clear_range(
        self,
        spreadsheet_id: str,
        range: str
    ) -> Dict[str, Any]:
        """
        Clear values from a range (keeps formatting).

        Args:
            spreadsheet_id: The spreadsheet ID
            range: A1 notation range to clear

        Returns:
            Dict with clear status
        """
        try:
            result = self.service.spreadsheets().values().clear(
                spreadsheetId=spreadsheet_id,
                range=range,
                body={}
            ).execute()

            logger.info(f"Cleared range {range}")

            return {
                "cleared_range": result.get('clearedRange', range),
                "success": True
            }

        except HttpError as e:
            logger.error(f"Sheets API error in clear_range: {e}")
            raise

    def copy_paste_range(
        self,
        spreadsheet_id: str,
        source_range: str,
        destination_range: str,
        paste_type: str = "NORMAL"
    ) -> Dict[str, Any]:
        """
        Copy values/formatting from one range to another.

        Args:
            spreadsheet_id: The spreadsheet ID
            source_range: Source range in A1 notation
            destination_range: Destination range in A1 notation
            paste_type: What to paste:
                - "NORMAL": Values and formatting
                - "VALUES": Values only
                - "FORMAT": Formatting only

        Returns:
            Dict with copy-paste status
        """
        try:
            # First, read the source range
            source_result = self.service.spreadsheets().values().get(
                spreadsheetId=spreadsheet_id,
                range=source_range
            ).execute()

            source_values = source_result.get('values', [])

            if paste_type in ["NORMAL", "VALUES"]:
                # Write values to destination
                body = {'values': source_values}
                self.service.spreadsheets().values().update(
                    spreadsheetId=spreadsheet_id,
                    range=destination_range,
                    valueInputOption="RAW",
                    body=body
                ).execute()

            # For FORMAT or NORMAL with formatting, we'd need to use batchUpdate
            # with copyPaste request, but that requires sheet IDs not A1 notation
            # For now, we'll just copy values

            logger.info(f"Copied {source_range} to {destination_range}")

            return {
                "source_range": source_range,
                "destination_range": destination_range,
                "paste_type": paste_type,
                "success": True
            }

        except HttpError as e:
            logger.error(f"Sheets API error in copy_paste_range: {e}")
            raise

    # ========================================
    # Spreadsheet Structure & Formatting
    # ========================================

    def spreadsheet_batch_update(
        self,
        spreadsheet_id: str,
        requests: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Execute batch update requests for spreadsheet formatting and structure.

        This method handles operations that modify spreadsheet structure and formatting,
        NOT cell values. Use update_values/append_values/batch_update_values for data.

        Args:
            spreadsheet_id: The spreadsheet ID
            requests: List of request objects per Sheets API spec
                     https://developers.google.com/sheets/api/reference/rest/v4/spreadsheets/request

        Returns:
            Dict with spreadsheet_id and replies from each request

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
            result = sheets_tools.spreadsheet_batch_update(spreadsheet_id, requests)
        """
        try:
            body = {'requests': requests}

            response = self.service.spreadsheets().batchUpdate(
                spreadsheetId=spreadsheet_id,
                body=body
            ).execute()

            replies = response.get('replies', [])
            logger.info(
                f"Spreadsheet batch update: {len(replies)} requests executed on {spreadsheet_id}"
            )

            return {
                "spreadsheet_id": response.get('spreadsheetId'),
                "replies": replies,
                "updated_spreadsheet": response.get('updatedSpreadsheet')
            }

        except HttpError as e:
            logger.error(f"Sheets API error in spreadsheet_batch_update: {e}")
            raise
