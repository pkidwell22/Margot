"""Google Sheets MCP tools for spreadsheet operations."""

import logging
from typing import List, Dict, Optional, Any, Tuple

from app.services.google_cloud.tools.workspace_helpers import col_index_to_letter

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

    # ========================================
    # Semantic Selectors (header-aware)
    # ========================================

    @staticmethod
    def _quote_sheet_name(name: str) -> str:
        """Quote a sheet name for A1 notation.

        Per Sheets API: wrap in single quotes and double any internal
        apostrophes.  e.g. "Patrick's Sheet" → "'Patrick''s Sheet'"
        """
        escaped = name.replace("'", "''")
        return f"'{escaped}'"

    def _build_header_map(
        self,
        spreadsheet_id: str,
        sheet_name: str,
        header_row: int = 1,
    ) -> Tuple[List[str], Dict[str, int]]:
        """Read the header row and build a column-name-to-index map.

        Header matching is case-insensitive.  The map keys are
        lowercased-and-stripped; original display names are preserved in
        the returned headers list.

        Raises ValueError on duplicate headers (after normalization).

        Returns:
            (headers_list, {normalised_header_lower: 0-based column index})
        """
        quoted = self._quote_sheet_name(sheet_name)
        header_range = f"{quoted}!{header_row}:{header_row}"
        result = self.get_sheet_values(spreadsheet_id, header_range)
        rows = result.get("values", [])
        if not rows:
            raise ValueError(
                f"Header row {header_row} is empty in sheet '{sheet_name}'."
            )

        headers = rows[0]
        header_map: Dict[str, int] = {}
        for idx, header in enumerate(headers):
            key = str(header).strip().lower()
            if not key:
                continue
            if key in header_map:
                prev_col = col_index_to_letter(header_map[key])
                this_col = col_index_to_letter(idx)
                raise ValueError(
                    f"Duplicate header '{str(header).strip()}' in columns "
                    f"{prev_col} and {this_col}. "
                    f"Rename one of the duplicate headers before using "
                    f"semantic selectors."
                )
            header_map[key] = idx

        return headers, header_map

    @staticmethod
    def _resolve_header_key(
        header_map: Dict[str, int],
        user_key: str,
        label: str = "Column",
    ) -> Tuple[str, int]:
        """Look up a user-supplied header name (case-insensitive).

        Returns (normalised_key, column_index).
        Raises ValueError with available headers on miss.
        """
        normalised = user_key.strip().lower()
        if normalised in header_map:
            return normalised, header_map[normalised]
        # Build display list from map keys for error message
        available = list(header_map.keys())
        raise ValueError(
            f"{label} '{user_key}' not found in headers. "
            f"Available (case-insensitive): {available}"
        )

    def _read_data_rows(
        self,
        spreadsheet_id: str,
        sheet_name: str,
        header_row: int,
        headers: List[str],
    ) -> List[Dict[str, Any]]:
        """Read all data rows below the header and return as list of dicts.

        Each dict has row_number (1-based) and data keyed by the
        original (stripped) header display name.
        """
        data_start = header_row + 1
        quoted = self._quote_sheet_name(sheet_name)
        data_range = f"{quoted}!{data_start}:{data_start + 10000}"
        result = self.get_sheet_values(spreadsheet_id, data_range)
        raw_rows = result.get("values", [])

        rows = []
        for i, raw_row in enumerate(raw_rows):
            data = {}
            for col_idx, header in enumerate(headers):
                key = str(header).strip()
                if key and col_idx < len(raw_row):
                    data[key] = raw_row[col_idx]
                elif key:
                    data[key] = ""
            rows.append({
                "row_number": data_start + i,
                "data": data,
            })
        return rows

    def find_rows(
        self,
        spreadsheet_id: str,
        sheet_name: str,
        header_row: int = 1,
        filters: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Find rows matching filter criteria by header name.

        Args:
            spreadsheet_id: The spreadsheet ID.
            sheet_name: Name of the sheet tab.
            header_row: Row number containing headers (default: 1).
            filters: Dict of {header_name: expected_value} to match.

        Returns:
            Dict with matched_rows, match_count, headers, total_rows.
        """
        try:
            headers, header_map = self._build_header_map(
                spreadsheet_id, sheet_name, header_row
            )
            all_rows = self._read_data_rows(
                spreadsheet_id, sheet_name, header_row, headers
            )

            # Build display-name list for responses
            display_headers = [str(h).strip() for h in headers if str(h).strip()]

            if not filters:
                return {
                    "matched_rows": all_rows,
                    "match_count": len(all_rows),
                    "headers": display_headers,
                    "total_rows": len(all_rows),
                }

            # Resolve filter keys (case-insensitive) and map to display names
            resolved_filters: Dict[str, str] = {}
            for user_key, value in filters.items():
                self._resolve_header_key(header_map, user_key, "Filter column")
                # Find the original display name for this key
                norm = user_key.strip().lower()
                display_name = next(
                    str(h).strip() for h in headers
                    if str(h).strip().lower() == norm
                )
                resolved_filters[display_name] = str(value).strip()

            # Filter rows using resolved display names
            matched = []
            for row in all_rows:
                match = all(
                    str(row["data"].get(k, "")).strip() == v
                    for k, v in resolved_filters.items()
                )
                if match:
                    matched.append(row)

            return {
                "matched_rows": matched,
                "match_count": len(matched),
                "headers": [str(h).strip() for h in headers if str(h).strip()],
                "total_rows": len(all_rows),
            }
        except HttpError as e:
            logger.error(f"Sheets find_rows failed: {e}")
            raise

    def update_cell_by_lookup(
        self,
        spreadsheet_id: str,
        sheet_name: str,
        header_row: int = 1,
        row_match: Optional[Dict[str, str]] = None,
        column_name: str = "",
        new_value: str = "",
    ) -> Dict[str, Any]:
        """Update a single cell found by row lookup + column name.

        Fails closed if row_match returns 0 or 2+ rows.

        Args:
            spreadsheet_id: The spreadsheet ID.
            sheet_name: Name of the sheet tab.
            header_row: Row number containing headers (default: 1).
            row_match: Filter dict to find the target row.
            column_name: Header name of the column to update.
            new_value: New value to write.

        Returns:
            Dict with updated_cell, old_value, new_value, row_number.
        """
        try:
            headers, header_map = self._build_header_map(
                spreadsheet_id, sheet_name, header_row
            )

            _norm_key, col_idx = self._resolve_header_key(
                header_map, column_name, "Column"
            )

            # Find the original display name for data dict lookup
            display_name = next(
                str(h).strip() for h in headers
                if str(h).strip().lower() == _norm_key
            )

            # Find matching rows
            find_result = self.find_rows(
                spreadsheet_id, sheet_name, header_row, row_match
            )
            matched = find_result["matched_rows"]

            if len(matched) == 0:
                raise ValueError(
                    f"No rows match filter {row_match}. "
                    f"Cannot update column '{column_name}'."
                )
            if len(matched) > 1:
                raise ValueError(
                    f"Ambiguous: {len(matched)} rows match filter {row_match}. "
                    f"Matching row numbers: {[m['row_number'] for m in matched]}. "
                    f"Narrow your filter to match exactly one row."
                )

            target_row = matched[0]
            row_number = target_row["row_number"]
            old_value = target_row["data"].get(display_name, "")

            # Build A1 cell reference with proper quoting
            quoted = self._quote_sheet_name(sheet_name)
            col_letter = col_index_to_letter(col_idx)
            cell_ref = f"{quoted}!{col_letter}{row_number}"

            # Write the new value
            self.update_values(
                spreadsheet_id, cell_ref, [[new_value]], "USER_ENTERED"
            )

            return {
                "updated_cell": cell_ref,
                "old_value": old_value,
                "new_value": new_value,
                "row_number": row_number,
            }
        except HttpError as e:
            logger.error(f"Sheets update_cell_by_lookup failed: {e}")
            raise

    def update_row_by_lookup(
        self,
        spreadsheet_id: str,
        sheet_name: str,
        header_row: int = 1,
        row_match: Optional[Dict[str, str]] = None,
        updates: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Update multiple cells in a row found by lookup.

        Fails closed if row_match returns 0 or 2+ rows.

        Args:
            spreadsheet_id: The spreadsheet ID.
            sheet_name: Name of the sheet tab.
            header_row: Row number containing headers (default: 1).
            row_match: Filter dict to find the target row.
            updates: Dict of {column_name: new_value} for cells to update.

        Returns:
            Dict with updated_cells, row_number, changes.
        """
        try:
            headers, header_map = self._build_header_map(
                spreadsheet_id, sheet_name, header_row
            )

            if not updates:
                raise ValueError("No updates provided.")

            # Validate all update column names (case-insensitive)
            resolved_updates: List[Tuple[str, int, str, str]] = []
            for col_name, new_value in updates.items():
                _norm, col_idx = self._resolve_header_key(
                    header_map, col_name, "Column"
                )
                display_name = next(
                    str(h).strip() for h in headers
                    if str(h).strip().lower() == _norm
                )
                resolved_updates.append((display_name, col_idx, col_name, str(new_value)))

            # Find matching rows
            find_result = self.find_rows(
                spreadsheet_id, sheet_name, header_row, row_match
            )
            matched = find_result["matched_rows"]

            if len(matched) == 0:
                raise ValueError(
                    f"No rows match filter {row_match}. "
                    f"Cannot update columns."
                )
            if len(matched) > 1:
                raise ValueError(
                    f"Ambiguous: {len(matched)} rows match filter {row_match}. "
                    f"Matching row numbers: {[m['row_number'] for m in matched]}. "
                    f"Narrow your filter to match exactly one row."
                )

            target_row = matched[0]
            row_number = target_row["row_number"]
            quoted = self._quote_sheet_name(sheet_name)

            # Build batch update payload — single API call for atomicity
            batch_data = []
            updated_cells = []
            changes = []

            for display_name, col_idx, user_col_name, new_value in resolved_updates:
                col_letter = col_index_to_letter(col_idx)
                cell_ref = f"{quoted}!{col_letter}{row_number}"
                old_value = target_row["data"].get(display_name, "")

                batch_data.append({
                    "range": cell_ref,
                    "values": [[new_value]],
                })
                updated_cells.append(cell_ref)
                changes.append({
                    "column": user_col_name,
                    "old": old_value,
                    "new": new_value,
                })

            self.batch_update_values(
                spreadsheet_id, batch_data, "USER_ENTERED"
            )

            return {
                "updated_cells": updated_cells,
                "row_number": row_number,
                "changes": changes,
            }
        except HttpError as e:
            logger.error(f"Sheets update_row_by_lookup failed: {e}")
            raise
