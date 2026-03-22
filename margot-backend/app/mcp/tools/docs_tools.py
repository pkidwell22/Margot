"""Google Docs API tools for document creation, reading, and anchored editing."""

import logging
from typing import Any, Dict, List, Optional

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials

from app.mcp.tools.workspace_helpers import (
    AnchorResolutionError,
    ExpectedTextMismatchError,
    normalize_text,
    resolve_docs_anchor,
    verify_expected_text,
)

logger = logging.getLogger(__name__)


class DocsTools:
    """Google Docs API tools for MCP server."""

    def __init__(self, credentials: Credentials):
        """Initialize Docs service with credentials.

        Args:
            credentials: Google OAuth2 credentials with 'documents' scope.
        """
        self.service = build("docs", "v1", credentials=credentials)
        self.drive_service = build("drive", "v3", credentials=credentials)

    # ========================================
    # Create
    # ========================================

    def create_document(
        self,
        title: str,
        content: str = "",
        parent_folder_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a native Google Doc, optionally seed it with text, and move it."""
        try:
            doc = self.service.documents().create(body={"title": title}).execute()
            document_id = doc["documentId"]

            if content:
                self.service.documents().batchUpdate(
                    documentId=document_id,
                    body={
                        "requests": [
                            {
                                "insertText": {
                                    "location": {"index": 1},
                                    "text": content,
                                }
                            }
                        ]
                    },
                ).execute()

            drive_file = (
                self.drive_service.files()
                .get(
                    fileId=document_id,
                    fields="id,name,parents,webViewLink,mimeType",
                )
                .execute()
            )

            if parent_folder_id:
                existing_parents = ",".join(drive_file.get("parents", []))
                update_kwargs = {
                    "fileId": document_id,
                    "addParents": parent_folder_id,
                    "fields": "id,name,parents,webViewLink,mimeType",
                }
                if existing_parents:
                    update_kwargs["removeParents"] = existing_parents
                drive_file = (
                    self.drive_service.files().update(**update_kwargs).execute()
                )

            refreshed = self.service.documents().get(documentId=document_id).execute()

            return {
                "document_id": document_id,
                "title": refreshed.get("title", title),
                "revision_id": refreshed.get("revisionId", ""),
                "web_view_link": drive_file.get(
                    "webViewLink",
                    f"https://docs.google.com/document/d/{document_id}/edit",
                ),
                "parent_folder_id": parent_folder_id,
                "mime_type": drive_file.get("mimeType"),
            }
        except HttpError as e:
            logger.error("Docs create_document failed: %s", e)
            raise

    # ========================================
    # Structure / Read
    # ========================================

    def get_document_structure(self, document_id: str) -> Dict[str, Any]:
        """Get the block-level structure of a Google Doc.

        Returns a flat list of blocks (paragraphs, headings, list items, table
        cells) with synthetic block_index ordinals, concatenated visible text,
        and character-index ranges suitable for anchored editing.

        Args:
            document_id: The Google Docs document ID.

        Returns:
            Dict with document_id, title, revision_id, blocks[], block_count.
        """
        try:
            doc = self.service.documents().get(documentId=document_id).execute()

            title = doc.get("title", "")
            revision_id = doc.get("revisionId", "")
            body = doc.get("body", {})
            content = body.get("content", [])

            blocks = self._extract_blocks(content)

            return {
                "document_id": document_id,
                "title": title,
                "revision_id": revision_id,
                "blocks": blocks,
                "block_count": len(blocks),
            }
        except HttpError as e:
            logger.error("Docs get_document_structure failed: %s", e)
            raise

    def _extract_blocks(self, content: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Walk the document body content and extract a flat block inventory.

        Each structural element (paragraph, table cell, etc.) becomes one
        block entry with a synthetic block_index.
        """
        blocks: List[Dict[str, Any]] = []
        block_index = 0

        for element in content:
            if "paragraph" in element:
                para = element["paragraph"]
                start_index = element.get("startIndex", 0)
                end_index = element.get("endIndex", 0)

                # Concatenate text runs
                text = self._concatenate_text_runs(para.get("elements", []))

                # Skip empty paragraphs (spacer lines, blank separators)
                # to keep block_index stable and reduce noise
                normalized = normalize_text(text)
                if not normalized:
                    continue

                # Determine type and heading level
                style = para.get("paragraphStyle", {})
                named_style = style.get("namedStyleType", "NORMAL_TEXT")
                block_type, heading_level = self._classify_paragraph(named_style, para)

                # Extract dominant formatting from first text run
                formatting = self._extract_formatting(para.get("elements", []))

                blocks.append(
                    {
                        "block_index": block_index,
                        "type": block_type,
                        "heading_level": heading_level,
                        "text": normalized,
                        "start_index": start_index,
                        "end_index": end_index,
                        "style": formatting,
                    }
                )
                block_index += 1

            elif "table" in element:
                # Extract text from each table cell as a separate block
                table = element["table"]
                for row in table.get("tableRows", []):
                    for cell in row.get("tableCells", []):
                        cell_content = cell.get("content", [])
                        cell_text_parts = []
                        cell_start = None
                        cell_end = None
                        for cell_elem in cell_content:
                            if "paragraph" in cell_elem:
                                para = cell_elem["paragraph"]
                                text = self._concatenate_text_runs(
                                    para.get("elements", [])
                                )
                                cell_text_parts.append(text)
                                s = cell_elem.get("startIndex", 0)
                                e = cell_elem.get("endIndex", 0)
                                if cell_start is None or s < cell_start:
                                    cell_start = s
                                if cell_end is None or e > cell_end:
                                    cell_end = e

                        blocks.append(
                            {
                                "block_index": block_index,
                                "type": "table_cell",
                                "heading_level": None,
                                "text": normalize_text("\n".join(cell_text_parts)),
                                "start_index": cell_start or 0,
                                "end_index": cell_end or 0,
                                "style": {"bold": False, "italic": False},
                            }
                        )
                        block_index += 1

        return blocks

    @staticmethod
    def _concatenate_text_runs(elements: List[Dict[str, Any]]) -> str:
        """Concatenate text from paragraph elements (TextRun, AutoText, etc.)."""
        parts = []
        for elem in elements:
            if "textRun" in elem:
                parts.append(elem["textRun"].get("content", ""))
            elif "autoText" in elem:
                parts.append(elem["autoText"].get("content", ""))
        return "".join(parts)

    @staticmethod
    def _classify_paragraph(named_style: str, para: Dict[str, Any]) -> tuple:
        """Classify a paragraph into (block_type, heading_level)."""
        heading_map = {
            "HEADING_1": ("heading", 1),
            "HEADING_2": ("heading", 2),
            "HEADING_3": ("heading", 3),
            "HEADING_4": ("heading", 4),
            "HEADING_5": ("heading", 5),
            "HEADING_6": ("heading", 6),
            "TITLE": ("heading", 1),
            "SUBTITLE": ("heading", 2),
        }
        if named_style in heading_map:
            return heading_map[named_style]

        # Check for list items
        if para.get("bullet"):
            return ("list_item", None)

        return ("paragraph", None)

    @staticmethod
    def _extract_formatting(elements: List[Dict[str, Any]]) -> Dict[str, bool]:
        """Extract dominant formatting from the first text run."""
        for elem in elements:
            if "textRun" in elem:
                style = elem["textRun"].get("textStyle", {})
                return {
                    "bold": style.get("bold", False),
                    "italic": style.get("italic", False),
                }
        return {"bold": False, "italic": False}

    # ========================================
    # Global Replace
    # ========================================

    def replace_text(
        self,
        document_id: str,
        old_text: str,
        new_text: str,
        match_case: bool = True,
    ) -> Dict[str, Any]:
        """Global find-and-replace across the entire document.

        Uses the Docs API ReplaceAllText batchUpdate request.

        Args:
            document_id: The Google Docs document ID.
            old_text: Text to find.
            new_text: Replacement text.
            match_case: Whether the search is case-sensitive.

        Returns:
            Dict with document_id, replacements_made, revision_id.
        """
        try:
            request = {
                "requests": [
                    {
                        "replaceAllText": {
                            "containsText": {
                                "text": old_text,
                                "matchCase": match_case,
                            },
                            "replaceText": new_text,
                        }
                    }
                ]
            }

            result = (
                self.service.documents()
                .batchUpdate(documentId=document_id, body=request)
                .execute()
            )

            # Count replacements from reply
            replies = result.get("replies", [])
            replacements = 0
            if replies:
                replacements = (
                    replies[0].get("replaceAllText", {}).get("occurrencesChanged", 0)
                )

            # Get updated revision
            doc = self.service.documents().get(documentId=document_id).execute()
            revision_id = doc.get("revisionId", "")

            return {
                "document_id": document_id,
                "replacements_made": replacements,
                "revision_id": revision_id,
            }
        except HttpError as e:
            logger.error("Docs replace_text failed: %s", e)
            raise

    # ========================================
    # Anchored Block Edit
    # ========================================

    def edit_block(
        self,
        document_id: str,
        anchor: Dict[str, Any],
        expected_text: str,
        new_text: str,
    ) -> Dict[str, Any]:
        """Edit a single block identified by anchor with expected_text safety.

        Flow:
        1. Fetch fresh document structure
        2. Resolve anchor to (block_index, start_index, end_index)
        3. Verify expected_text matches current content
        4. Delete old content range and insert new text via batchUpdate
        5. Return result with resolved anchor info

        Args:
            document_id: The Google Docs document ID.
            anchor: Block selector — {block_index: N} or {contains_text: "..."}.
            expected_text: Text expected at the anchor (safety check).
            new_text: Replacement text.

        Returns:
            Dict with document_id, anchor_resolved, old_text, new_text, revision_id.

        Raises:
            AnchorResolutionError: If anchor matches 0 or 2+ blocks.
            ExpectedTextMismatchError: If current text doesn't match expected.
        """
        try:
            # Step 1: Always fetch fresh structure right before mutation
            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content = body.get("content", [])
            blocks = self._extract_blocks(content)

            # Step 2: Resolve anchor
            block_idx, start_index, end_index, matched_text = resolve_docs_anchor(
                blocks, anchor
            )

            # Step 2b: Refuse table_cell edits in v1 — flat delete+insert
            # is not table-cell-aware and may corrupt cell structure
            resolved_block = next(
                (b for b in blocks if b["block_index"] == block_idx), None
            )
            if resolved_block and resolved_block["type"] == "table_cell":
                raise AnchorResolutionError(
                    f"Table cell editing is not supported in v1. "
                    f"Block at block_index={block_idx} is a table_cell. "
                    f"Use docs_replace_text for table content changes.",
                    matches=1,
                    detail="Table cells are read-only in edit_block. "
                    "Use docs_replace_text as a workaround.",
                )

            # Step 3: Verify expected_text
            if not verify_expected_text(matched_text, expected_text):
                raise ExpectedTextMismatchError(
                    f"Content at block_index={block_idx} does not match expected_text",
                    expected=expected_text,
                    actual=matched_text,
                )

            # Step 4: Build batchUpdate — delete old content, insert new
            # Docs API requires reverse-index ordering for batch operations.
            # We delete the content range first, then insert at the start position.
            requests = []

            # Only delete if there's actual content (end > start + 1 for the newline)
            if end_index > start_index + 1:
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "startIndex": start_index,
                                # Don't delete the trailing newline (paragraph marker)
                                "endIndex": end_index - 1,
                            }
                        }
                    }
                )

            # Insert new text at the start position
            if new_text:
                requests.append(
                    {
                        "insertText": {
                            "location": {"index": start_index},
                            "text": new_text,
                        }
                    }
                )

            if requests:
                self.service.documents().batchUpdate(
                    documentId=document_id, body={"requests": requests}
                ).execute()

            # Step 5: Get updated revision
            updated_doc = self.service.documents().get(documentId=document_id).execute()
            revision_id = updated_doc.get("revisionId", "")

            return {
                "document_id": document_id,
                "anchor_resolved": {
                    "block_index": block_idx,
                    "start_index": start_index,
                    "end_index": end_index,
                },
                "old_text": matched_text,
                "new_text": new_text,
                "revision_id": revision_id,
            }
        except (AnchorResolutionError, ExpectedTextMismatchError):
            raise
        except HttpError as e:
            logger.error("Docs edit_block failed: %s", e)
            raise
