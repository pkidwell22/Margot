"""Google Docs API tools for document creation, reading, anchored editing, and formatting.

Runtime-agnostic: shared by both DirectGoogleRuntime (via productivity_tools.py)
and the subprocess MCP server.
"""

import logging
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials

from app.services.google_cloud.tools.workspace_helpers import (
    AnchorResolutionError,
    ExpectedTextMismatchError,
    normalize_text,
    resolve_docs_anchor,
    resolve_formatting_target,
    verify_expected_text,
)
from app.services.google_cloud.tools.report_style import (
    ANCHOR_PATTERN,
    MARKDOWN_REMNANT_PATTERNS,
    SECTION_TYPES,
    anchor,
    build_bold_requests,
    build_bullet_list_requests,
    build_heading_style_requests,
    build_metric_table_formatting,
    build_numbered_list_requests,
    build_provenance_requests,
    build_subtitle_requests,
    build_title_requests,
    validate_heading_hierarchy,
    validate_sections,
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
    # Share
    # ========================================

    def share_document(
        self,
        document_id: str,
        email: str,
        role: str = "reader",
        notify: bool = True,
    ) -> Dict[str, Any]:
        """Share a Google Doc with a specific collaborator via Drive permissions.

        Args:
            document_id: The Google Docs document ID.
            email: Collaborator email address.
            role: Permission role — "reader", "commenter", or "writer".
            notify: Whether to send a notification email (default True).

        Returns:
            Dict with document_id, email, role, notify, permission_id,
            web_view_link, and shared status.
        """
        # -- Input validation --------------------------------------------------
        valid_roles = {"reader", "commenter", "writer"}
        if role not in valid_roles:
            raise ValueError(
                f"Unsupported role '{role}'. Must be one of: {', '.join(sorted(valid_roles))}"
            )

        if not email or "@" not in email:
            raise ValueError(
                f"Invalid email address: '{email}'. "
                "Must be a non-empty string containing '@'."
            )

        try:
            permission = (
                self.drive_service.permissions()
                .create(
                    fileId=document_id,
                    body={
                        "type": "user",
                        "role": role,
                        "emailAddress": email,
                    },
                    sendNotificationEmail=notify,
                    fields="id,role,emailAddress",
                )
                .execute()
            )

            file_info = (
                self.drive_service.files()
                .get(fileId=document_id, fields="webViewLink")
                .execute()
            )

            logger.info(
                "Shared document %s with %s as %s", document_id, email, role
            )

            return {
                "document_id": document_id,
                "email": email,
                "role": role,
                "notify": notify,
                "permission_id": permission.get("id", ""),
                "web_view_link": file_info.get("webViewLink", ""),
                "shared": True,
            }
        except HttpError as e:
            logger.error("Docs share_document failed: %s", e)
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

            # Build compact sections inventory (real report sections only,
            # excluding TITLE and SUBTITLE doc chrome).
            sections = [
                {
                    "heading": b["text"],
                    "level": b["heading_level"],
                    "block_index": b["block_index"],
                }
                for b in blocks
                if b["type"] == "heading"
                and b.get("heading_level", 0) >= 2
                and b.get("named_style") not in ("TITLE", "SUBTITLE")
            ]

            return {
                "document_id": document_id,
                "title": title,
                "revision_id": revision_id,
                "sections": sections,
                "blocks": blocks,
                "block_count": len(blocks),
            }
        except HttpError as e:
            logger.error("Docs get_document_structure failed: %s", e)
            raise

    def qa_check(
        self,
        document_id: str,
        expected_sections: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Run quality assurance checks on a Google Doc.

        Checks for markdown remnants, escaped newlines, residual composer
        anchors, heading hierarchy issues, missing sections, empty sections,
        and style compliance (advisory).

        Args:
            document_id: The Google Docs document ID.
            expected_sections: Optional list of section heading texts that
                should be present in the document.

        Returns:
            Dict with document_id, passed, checks, summary.
        """
        try:
            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content = body.get("content", [])
            blocks = self._extract_blocks(content)

            checks: Dict[str, Any] = {}

            # --- Check 1: Markdown remnants ---
            md_findings: List[Dict[str, Any]] = []
            for block in blocks:
                text = block.get("text", "")
                if not text:
                    continue
                for pattern in MARKDOWN_REMNANT_PATTERNS:
                    matches = pattern.findall(text)
                    if matches:
                        md_findings.append({
                            "block_index": block["block_index"],
                            "pattern": pattern.pattern,
                            "matches": matches[:3],
                        })
            checks["markdown_remnants"] = {
                "passed": len(md_findings) == 0,
                "findings": md_findings,
            }

            # --- Check 2: Escaped newlines ---
            newline_findings: List[Dict[str, Any]] = []
            for block in blocks:
                text = block.get("text", "")
                if "\\n" in text:
                    newline_findings.append({
                        "block_index": block["block_index"],
                        "text_snippet": text[:80],
                    })
            checks["escaped_newlines"] = {
                "passed": len(newline_findings) == 0,
                "findings": newline_findings,
            }

            # --- Check 3: Residual anchors ---
            anchor_findings: List[Dict[str, Any]] = []
            for block in blocks:
                text = block.get("text", "")
                anchor_matches = ANCHOR_PATTERN.findall(text)
                if anchor_matches:
                    anchor_findings.append({
                        "block_index": block["block_index"],
                        "anchors": anchor_matches,
                    })
            checks["residual_anchors"] = {
                "passed": len(anchor_findings) == 0,
                "findings": anchor_findings,
            }

            # --- Check 4: Heading hierarchy ---
            hierarchy_findings = validate_heading_hierarchy(blocks)
            checks["heading_hierarchy"] = {
                "passed": len(hierarchy_findings) == 0,
                "findings": hierarchy_findings,
            }

            # --- Check 5: Expected sections ---
            if expected_sections is not None:
                heading_texts = [
                    normalize_text(b["text"]).lower()
                    for b in blocks
                    if b["type"] == "heading"
                ]
                missing = [
                    s for s in expected_sections
                    if not any(
                        normalize_text(s).lower() in h for h in heading_texts
                    )
                ]
                checks["expected_sections"] = {
                    "passed": len(missing) == 0,
                    "missing": missing,
                }
            else:
                checks["expected_sections"] = {
                    "passed": True,
                    "missing": [],
                }

            # --- Check 6: Empty sections ---
            # Exclude TITLE, SUBTITLE, and H1 — those are doc chrome, not sections
            empty_findings: List[Dict[str, Any]] = []
            heading_blocks = [
                b for b in blocks
                if b["type"] == "heading"
                and b.get("heading_level", 0) >= 2
                and b.get("named_style") not in ("TITLE", "SUBTITLE")
            ]
            for i, hb in enumerate(heading_blocks):
                if i + 1 < len(heading_blocks):
                    next_hb = heading_blocks[i + 1]
                    # Check if there are any non-heading blocks between them
                    has_body = any(
                        b["block_index"] > hb["block_index"]
                        and b["block_index"] < next_hb["block_index"]
                        and b["type"] != "heading"
                        for b in blocks
                    )
                    if not has_body:
                        empty_findings.append({
                            "block_index": hb["block_index"],
                            "heading": hb["text"],
                        })
            checks["empty_sections"] = {
                "passed": len(empty_findings) == 0,
                "findings": empty_findings,
            }

            # --- Check 7: Style compliance (advisory) ---
            style_findings: List[str] = []
            if blocks:
                first = blocks[0]
                if first["type"] != "heading":
                    style_findings.append(
                        "First block is not a heading (expected title)"
                    )
                has_h2_plus = any(
                    b["type"] == "heading"
                    and b.get("heading_level", 0) >= 2
                    for b in blocks
                )
                if not has_h2_plus:
                    style_findings.append("No H2+ section headings found")
            else:
                style_findings.append("Document has no content blocks")
            # Style compliance is advisory — always passes
            checks["style_compliance"] = {
                "passed": True,
                "findings": style_findings,
            }

            # --- Aggregate ---
            # passed is True if checks 1–6 all pass (style compliance excluded)
            hard_checks = [
                "markdown_remnants", "escaped_newlines", "residual_anchors",
                "heading_hierarchy", "expected_sections", "empty_sections",
            ]
            all_passed = all(checks[c]["passed"] for c in hard_checks)

            passed_count = sum(1 for c in checks.values() if c["passed"])
            total_count = len(checks)
            failed_names = [
                name for name in hard_checks if not checks[name]["passed"]
            ]
            if failed_names:
                summary = (
                    f"{passed_count}/{total_count} checks passed. "
                    f"Issues: {', '.join(failed_names)}"
                )
            else:
                summary = f"{passed_count}/{total_count} checks passed."

            return {
                "document_id": document_id,
                "passed": all_passed,
                "checks": checks,
                "summary": summary,
            }
        except HttpError as e:
            logger.error("Docs qa_check failed: %s", e)
            raise

    def _extract_blocks(self, content: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Walk the document body content and extract a flat block inventory.

        Each structural element (paragraph, table cell, etc.) becomes one
        block entry with a synthetic block_index.
        """
        blocks: List[Dict[str, Any]] = []
        block_index = 0
        table_counter = 0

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

                # Extract per-run formatting detail
                formatting = self._extract_formatting(para.get("elements", []))
                text_runs = self._extract_text_runs(para.get("elements", []))

                block_dict = {
                    "block_index": block_index,
                    "type": block_type,
                    "heading_level": heading_level,
                    "text": normalized,
                    "start_index": start_index,
                    "end_index": end_index,
                    "style": formatting,
                    "text_runs": text_runs,
                }
                # Expose raw named style for TITLE/SUBTITLE distinction
                if named_style in ("TITLE", "SUBTITLE"):
                    block_dict["named_style"] = named_style
                blocks.append(block_dict)
                block_index += 1

            elif "table" in element:
                # Extract text from each table cell as a separate block
                # with table metadata for addressing by (table_index, row, column)
                table = element["table"]
                table_rows = table.get("tableRows", [])
                row_count = len(table_rows)
                column_count = table.get("columns", 0)
                # Infer column_count from first row if not provided
                if not column_count and table_rows:
                    column_count = len(table_rows[0].get("tableCells", []))

                for row_idx, row in enumerate(table_rows):
                    for col_idx, cell in enumerate(row.get("tableCells", [])):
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
                                "table_index": table_counter,
                                "row": row_idx,
                                "column": col_idx,
                                "row_count": row_count,
                                "column_count": column_count,
                            }
                        )
                        block_index += 1
                table_counter += 1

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
        """Extract dominant formatting from the first text run.

        Kept for backward compatibility — returns bold/italic from first run.
        For full run-level detail, use _extract_text_runs().
        """
        for elem in elements:
            if "textRun" in elem:
                style = elem["textRun"].get("textStyle", {})
                return {
                    "bold": style.get("bold", False),
                    "italic": style.get("italic", False),
                }
        return {"bold": False, "italic": False}

    @staticmethod
    def _extract_text_runs(elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Extract per-run formatting detail for verification.

        Returns a list of text runs with their character ranges and styles,
        enabling verification of selective bolding, links, colors, and other
        inline formatting that _extract_formatting (first-run only) cannot see.
        """
        runs = []
        for elem in elements:
            if "textRun" in elem:
                ts = elem["textRun"].get("textStyle", {})
                content = elem["textRun"].get("content", "")
                normalized = normalize_text(content)
                if not normalized:
                    continue
                run_info: Dict[str, Any] = {
                    "text": normalized,
                    "start_index": elem.get("startIndex", 0),
                    "end_index": elem.get("endIndex", 0),
                    "bold": ts.get("bold", False),
                    "italic": ts.get("italic", False),
                    "underline": ts.get("underline", False),
                    "strikethrough": ts.get("strikethrough", False),
                }
                if "fontSize" in ts:
                    mag = ts["fontSize"].get("magnitude")
                    if mag is not None:
                        run_info["font_size"] = mag
                if "foregroundColor" in ts:
                    run_info["foreground_color"] = ts["foregroundColor"]
                link = ts.get("link", {})
                if link.get("url"):
                    run_info["link_url"] = link["url"]
                runs.append(run_info)
        return runs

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

    # ========================================
    # Higher-Level Section Editing
    # ========================================

    def insert_section_after_heading(
        self,
        document_id: str,
        after_heading: str,
        section_heading: str,
        content: str,
        heading_level: int = 2,
        format_markdown: bool = True,
    ) -> Dict[str, Any]:
        """Insert a new section after an existing heading section.

        This is a higher-level helper for report updates where the coordinator
        wants to add a new section without manually resolving block anchors.
        """
        try:
            heading_level = self._validate_heading_level(heading_level)

            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content_blocks = body.get("content", [])
            blocks = self._extract_blocks(content_blocks)

            resolved_index = self._resolve_insertion_target(
                {"after_heading": after_heading}, blocks, content_blocks
            )
            section_markdown = self._compose_markdown_section(
                section_heading, content, heading_level
            )

            self.service.documents().batchUpdate(
                documentId=document_id,
                body={
                    "requests": [
                        {
                            "insertText": {
                                "location": {"index": resolved_index},
                                "text": section_markdown,
                            }
                        }
                    ]
                },
            ).execute()

            format_actions: List[str] = []
            if format_markdown:
                format_result = self.format_markdown(document_id)
                format_actions = format_result.get("actions", [])

            return {
                "document_id": document_id,
                "insert_at_resolved": resolved_index,
                "after_heading": after_heading,
                "section_heading": section_heading,
                "heading_level": heading_level,
                "format_actions": format_actions,
            }
        except AnchorResolutionError:
            raise
        except HttpError as e:
            logger.error("Docs insert_section_after_heading failed: %s", e)
            raise

    def replace_section_by_heading(
        self,
        document_id: str,
        section_heading: str,
        content: str,
        new_heading: Optional[str] = None,
        heading_level: Optional[int] = None,
        format_markdown: bool = True,
    ) -> Dict[str, Any]:
        """Replace an existing heading section by heading text.

        By default this preserves the heading text/style and replaces only the
        body content. If ``new_heading`` is provided, the full section is
        rewritten using markdown and then polished with ``format_markdown``.
        """
        try:
            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content_blocks = body.get("content", [])
            blocks = self._extract_blocks(content_blocks)
            doc_end_index = (
                content_blocks[-1].get("endIndex", 0) if content_blocks else 0
            )

            heading_block, section_start, section_end = (
                self._resolve_heading_section_block(
                    blocks, section_heading, doc_end_index
                )
            )
            delete_end = self._safe_delete_end(
                section_end,
                doc_end_index=doc_end_index,
                lower_bound=heading_block["end_index"],
            )

            if new_heading is not None:
                effective_heading = new_heading
                effective_level = self._validate_heading_level(
                    heading_level or heading_block.get("heading_level") or 2
                )
                replacement_text = self._compose_markdown_section(
                    effective_heading, content, effective_level
                )
                insert_index = section_start
                delete_start = section_start
            else:
                replacement_text = self._normalize_section_body(content)
                insert_index = heading_block["end_index"]
                delete_start = heading_block["end_index"]

            requests: List[Dict[str, Any]] = []
            if delete_end > delete_start:
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "startIndex": delete_start,
                                "endIndex": delete_end,
                            }
                        }
                    }
                )

            if replacement_text:
                requests.append(
                    {
                        "insertText": {
                            "location": {"index": insert_index},
                            "text": replacement_text,
                        }
                    }
                )

            if requests:
                self.service.documents().batchUpdate(
                    documentId=document_id,
                    body={"requests": requests},
                ).execute()

            format_actions: List[str] = []
            if format_markdown:
                format_result = self.format_markdown(document_id)
                format_actions = format_result.get("actions", [])

            return {
                "document_id": document_id,
                "section_resolved": {
                    "heading_text": heading_block["text"],
                    "heading_level": heading_block.get("heading_level"),
                    "start_index": section_start,
                    "end_index": section_end,
                },
                "body_replaced": new_heading is None,
                "heading_rewritten": new_heading is not None,
                "format_actions": format_actions,
            }
        except AnchorResolutionError:
            raise
        except HttpError as e:
            logger.error("Docs replace_section_by_heading failed: %s", e)
            raise

    def append_to_section(
        self,
        document_id: str,
        section_heading: str,
        content: str,
        format_markdown: bool = True,
    ) -> Dict[str, Any]:
        """Append content to the end of an existing section.

        Preserves existing section content. Inserts new content at the end
        of the section (before the next peer-or-higher heading). If
        format_markdown is True, applies scoped formatting to the inserted
        range only — never runs whole-document format_markdown.

        Args:
            document_id: The Google Docs document ID.
            section_heading: Heading text of the section to append to.
            content: Content to append.
            format_markdown: Format the inserted content (default True).

        Returns:
            Dict with document_id, section_heading, insert_at_resolved,
            content_length, format_actions.
        """
        try:
            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content_elements = body.get("content", [])
            blocks = self._extract_blocks(content_elements)
            doc_end_index = (
                content_elements[-1].get("endIndex", 0) if content_elements else 0
            )

            heading_block, section_start, section_end = (
                self._resolve_heading_section_block(
                    blocks, section_heading, doc_end_index
                )
            )

            # Compute insertion point — at the section end, but preserve
            # the final document newline if we're at doc end
            insert_at = section_end
            if insert_at == doc_end_index and insert_at > heading_block["end_index"]:
                insert_at = insert_at - 1

            # Ensure content ends with a newline for proper paragraph separation
            insert_text = content if content.endswith("\n") else content + "\n"

            self.service.documents().batchUpdate(
                documentId=document_id,
                body={
                    "requests": [
                        {
                            "insertText": {
                                "location": {"index": insert_at},
                                "text": insert_text,
                            }
                        }
                    ]
                },
            ).execute()

            format_actions: List[str] = []
            if format_markdown:
                format_actions = self._format_inserted_range(
                    document_id, insert_at, insert_at + len(insert_text)
                )

            return {
                "document_id": document_id,
                "section_heading": section_heading,
                "insert_at_resolved": insert_at,
                "content_length": len(insert_text),
                "format_actions": format_actions,
            }
        except AnchorResolutionError:
            raise
        except HttpError as e:
            logger.error("Docs append_to_section failed: %s", e)
            raise

    def _format_inserted_range(
        self,
        document_id: str,
        range_start: int,
        range_end: int,
    ) -> List[str]:
        """Apply narrow, range-safe formatting to recently inserted content.

        Only transforms within [range_start, range_end):
        - Heading markers (# ## ### etc.) → heading style + delete markers
        - Bullet markers (- item) → bullet list + delete prefix
        - Bold markers (**text**) → bold style + delete markers
        - Italic markers (*text*) → italic style + delete markers

        Does NOT run: table conversion, code blocks, links, report polish,
        or whole-doc re-read loops.

        Returns:
            List of action strings describing what was formatted.
        """
        doc = self.service.documents().get(documentId=document_id).execute()
        body = doc.get("body", {})
        content = body.get("content", [])
        blocks = self._extract_blocks(content)

        # Filter to blocks within the inserted range
        range_blocks = [
            b for b in blocks
            if b["start_index"] >= range_start and b["start_index"] < range_end
        ]

        if not range_blocks:
            return []

        actions: List[str] = []
        format_requests: List[Dict[str, Any]] = []
        delete_requests: List[Dict[str, Any]] = []

        for block in range_blocks:
            text = block.get("text", "")
            start = block["start_index"]
            end = block["end_index"]

            # --- Heading markers ---
            for level, prefix in [
                (6, "###### "), (5, "##### "), (4, "#### "),
                (3, "### "), (2, "## "), (1, "# "),
            ]:
                if text.startswith(prefix):
                    marker_len = len(prefix)
                    heading_style = f"HEADING_{level}" if level <= 6 else "HEADING_6"
                    format_requests.append({
                        "updateParagraphStyle": {
                            "range": {"startIndex": start, "endIndex": end},
                            "paragraphStyle": {"namedStyleType": heading_style},
                            "fields": "namedStyleType",
                        }
                    })
                    delete_requests.append({
                        "deleteContentRange": {
                            "range": {
                                "startIndex": start,
                                "endIndex": start + marker_len,
                            }
                        }
                    })
                    actions.append(f"H{level} heading at block {block['block_index']}")
                    break
            else:
                # --- Bullet markers (only if no heading matched) ---
                if text.startswith("- ") or text.startswith("* "):
                    marker_len = 2
                    format_requests.append({
                        "createParagraphBullets": {
                            "range": {"startIndex": start, "endIndex": end},
                            "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE",
                        }
                    })
                    delete_requests.append({
                        "deleteContentRange": {
                            "range": {
                                "startIndex": start,
                                "endIndex": start + marker_len,
                            }
                        }
                    })
                    actions.append(f"Bullet at block {block['block_index']}")

        # --- Inline bold/italic within range blocks ---
        # Re-scan paragraph text for **bold** and *italic* patterns
        for block in range_blocks:
            text = block.get("text", "")
            block_start = block["start_index"]

            # Bold: **text**
            for match in re.finditer(r"\*\*([^*]+)\*\*", text):
                abs_start = block_start + match.start()
                abs_end = block_start + match.end()
                inner_start = abs_start + 2
                inner_end = abs_end - 2
                format_requests.append({
                    "updateTextStyle": {
                        "range": {"startIndex": inner_start, "endIndex": inner_end},
                        "textStyle": {"bold": True},
                        "fields": "bold",
                    }
                })
                # Delete closing ** first (higher index)
                delete_requests.append({
                    "deleteContentRange": {
                        "range": {
                            "startIndex": inner_end,
                            "endIndex": inner_end + 2,
                        }
                    }
                })
                # Delete opening **
                delete_requests.append({
                    "deleteContentRange": {
                        "range": {
                            "startIndex": abs_start,
                            "endIndex": abs_start + 2,
                        }
                    }
                })
                actions.append(f"Bold at block {block['block_index']}")

            # Italic: *text* (not **)
            for match in re.finditer(r"(?<!\*)\*([^*]+)\*(?!\*)", text):
                abs_start = block_start + match.start()
                abs_end = block_start + match.end()
                inner_start = abs_start + 1
                inner_end = abs_end - 1
                format_requests.append({
                    "updateTextStyle": {
                        "range": {"startIndex": inner_start, "endIndex": inner_end},
                        "textStyle": {"italic": True},
                        "fields": "italic",
                    }
                })
                delete_requests.append({
                    "deleteContentRange": {
                        "range": {
                            "startIndex": inner_end,
                            "endIndex": inner_end + 1,
                        }
                    }
                })
                delete_requests.append({
                    "deleteContentRange": {
                        "range": {
                            "startIndex": abs_start,
                            "endIndex": abs_start + 1,
                        }
                    }
                })
                actions.append(f"Italic at block {block['block_index']}")

        if not format_requests and not delete_requests:
            return actions

        # Sort deletes in reverse index order
        delete_requests.sort(
            key=lambda r: r["deleteContentRange"]["range"]["startIndex"],
            reverse=True,
        )

        all_requests = format_requests + delete_requests
        self.service.documents().batchUpdate(
            documentId=document_id,
            body={"requests": all_requests},
        ).execute()

        return actions

    # ========================================
    # Formatting — Text Style
    # ========================================

    def format_text(
        self,
        document_id: str,
        target: Dict[str, Any],
        bold: Optional[bool] = None,
        italic: Optional[bool] = None,
        underline: Optional[bool] = None,
        strikethrough: Optional[bool] = None,
        font_size: Optional[int] = None,
        foreground_color: Optional[str] = None,
        link_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Apply text-level formatting to a targeted range.

        Uses the Docs API updateTextStyle batchUpdate request. Only the
        fields explicitly provided are changed; other styles are preserved.

        Args:
            document_id: The Google Docs document ID.
            target: Target specification (see resolve_formatting_target).
            bold: Set bold on/off.
            italic: Set italic on/off.
            underline: Set underline on/off.
            strikethrough: Set strikethrough on/off.
            font_size: Font size in points.
            foreground_color: Hex color string "#RRGGBB".
            link_url: URL to apply as a hyperlink, or empty string to remove.

        Returns:
            Dict with document_id, target_resolved, fields_updated.
        """
        try:
            start, end, _ = self._resolve_target(document_id, target)

            text_style, fields = self._build_text_style(
                bold=bold,
                italic=italic,
                underline=underline,
                strikethrough=strikethrough,
                font_size=font_size,
                foreground_color=foreground_color,
                link_url=link_url,
            )

            if not fields:
                return {
                    "document_id": document_id,
                    "target_resolved": {"start_index": start, "end_index": end},
                    "fields_updated": [],
                }

            request = {
                "requests": [
                    {
                        "updateTextStyle": {
                            "range": {"startIndex": start, "endIndex": end},
                            "textStyle": text_style,
                            "fields": ",".join(fields),
                        }
                    }
                ]
            }

            self.service.documents().batchUpdate(
                documentId=document_id, body=request
            ).execute()

            return {
                "document_id": document_id,
                "target_resolved": {"start_index": start, "end_index": end},
                "fields_updated": fields,
            }
        except AnchorResolutionError:
            raise
        except HttpError as e:
            logger.error("Docs format_text failed: %s", e)
            raise

    # ========================================
    # Formatting — Paragraph Style
    # ========================================

    def format_paragraph(
        self,
        document_id: str,
        target: Dict[str, Any],
        named_style: Optional[str] = None,
        alignment: Optional[str] = None,
        line_spacing: Optional[float] = None,
        space_above: Optional[int] = None,
        space_below: Optional[int] = None,
        indent_start: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Apply paragraph-level formatting to a targeted range.

        Uses the Docs API updateParagraphStyle batchUpdate request. Only the
        fields explicitly provided are changed; other styles are preserved.

        Args:
            document_id: The Google Docs document ID.
            target: Target specification (see resolve_formatting_target).
            named_style: Named style type (NORMAL_TEXT, HEADING_1..6, TITLE, SUBTITLE).
            alignment: Paragraph alignment (START, CENTER, END, JUSTIFIED).
            line_spacing: Line spacing multiplier (e.g. 1.15, 1.5, 2.0).
            space_above: Space above paragraph in points.
            space_below: Space below paragraph in points.
            indent_start: Start indentation in points.

        Returns:
            Dict with document_id, target_resolved, fields_updated.
        """
        try:
            start, end, _ = self._resolve_target(document_id, target)

            para_style, fields = self._build_paragraph_style(
                named_style=named_style,
                alignment=alignment,
                line_spacing=line_spacing,
                space_above=space_above,
                space_below=space_below,
                indent_start=indent_start,
            )

            if not fields:
                return {
                    "document_id": document_id,
                    "target_resolved": {"start_index": start, "end_index": end},
                    "fields_updated": [],
                }

            request = {
                "requests": [
                    {
                        "updateParagraphStyle": {
                            "range": {"startIndex": start, "endIndex": end},
                            "paragraphStyle": para_style,
                            "fields": ",".join(fields),
                        }
                    }
                ]
            }

            self.service.documents().batchUpdate(
                documentId=document_id, body=request
            ).execute()

            return {
                "document_id": document_id,
                "target_resolved": {"start_index": start, "end_index": end},
                "fields_updated": fields,
            }
        except AnchorResolutionError:
            raise
        except HttpError as e:
            logger.error("Docs format_paragraph failed: %s", e)
            raise

    # ========================================
    # Formatting — Lists
    # ========================================

    def apply_list(
        self,
        document_id: str,
        target: Dict[str, Any],
        list_type: str = "BULLET",
    ) -> Dict[str, Any]:
        """Apply or remove list formatting on targeted paragraphs.

        Uses createParagraphBullets or deleteParagraphBullets batchUpdate
        requests. No nesting support in MVP — flat lists only.

        Args:
            document_id: The Google Docs document ID.
            target: Target specification (see resolve_formatting_target).
            list_type: One of BULLET, NUMBER, REMOVE.

        Returns:
            Dict with document_id, target_resolved, list_type.
        """
        try:
            start, end, _ = self._resolve_target(document_id, target)

            list_type_upper = list_type.upper()
            valid_types = {"BULLET", "NUMBER", "REMOVE"}
            if list_type_upper not in valid_types:
                raise ValueError(
                    f"Invalid list_type: {list_type!r}. Must be one of: {', '.join(sorted(valid_types))}"
                )

            if list_type_upper == "REMOVE":
                request = {
                    "requests": [
                        {
                            "deleteParagraphBullets": {
                                "range": {"startIndex": start, "endIndex": end}
                            }
                        }
                    ]
                }
            elif list_type_upper == "NUMBER":
                request = {
                    "requests": [
                        {
                            "createParagraphBullets": {
                                "range": {"startIndex": start, "endIndex": end},
                                "bulletPreset": "NUMBERED_DECIMAL_ALPHA_ROMAN",
                            }
                        }
                    ]
                }
            else:
                # Default: BULLET
                request = {
                    "requests": [
                        {
                            "createParagraphBullets": {
                                "range": {"startIndex": start, "endIndex": end},
                                "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE",
                            }
                        }
                    ]
                }

            self.service.documents().batchUpdate(
                documentId=document_id, body=request
            ).execute()

            return {
                "document_id": document_id,
                "target_resolved": {"start_index": start, "end_index": end},
                "list_type": list_type_upper,
            }
        except AnchorResolutionError:
            raise
        except HttpError as e:
            logger.error("Docs apply_list failed: %s", e)
            raise

    # ========================================
    # Images
    # ========================================

    def insert_image(
        self,
        document_id: str,
        insert_at: Dict[str, Any],
        image_url: str,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Insert an image from an HTTPS URL into a Google Doc.

        Args:
            document_id: The Google Docs document ID.
            insert_at: Insertion target (same contract as insert_table).
            image_url: Publicly accessible HTTPS image URL.
            width: Optional width in points.
            height: Optional height in points.

        Returns:
            Dict with document_id, insert_at_resolved.
        """
        try:
            if not image_url or not image_url.startswith("https://"):
                raise ValueError(
                    f"image_url must be a publicly accessible HTTPS URL, got: {image_url!r}"
                )

            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content = body.get("content", [])
            blocks = self._extract_blocks(content)

            resolved_index = self._resolve_insertion_target(insert_at, blocks, content)

            insert_request: Dict[str, Any] = {
                "insertInlineImage": {
                    "uri": image_url,
                    "location": {"index": resolved_index},
                }
            }

            if width is not None or height is not None:
                size: Dict[str, Any] = {}
                if width is not None:
                    size["width"] = {"magnitude": width, "unit": "PT"}
                if height is not None:
                    size["height"] = {"magnitude": height, "unit": "PT"}
                insert_request["insertInlineImage"]["objectSize"] = size

            self.service.documents().batchUpdate(
                documentId=document_id,
                body={"requests": [insert_request]},
            ).execute()

            return {
                "document_id": document_id,
                "insert_at_resolved": resolved_index,
            }
        except HttpError as e:
            logger.error("Docs insert_image failed: %s", e)
            raise

    # ========================================
    # Report Composition
    # ========================================

    def compose_report(
        self,
        title: str,
        sections: List[Dict[str, Any]],
        subtitle: Optional[str] = None,
        parent_folder_id: Optional[str] = None,
        include_provenance: bool = True,
    ) -> Dict[str, Any]:
        """Create a polished Google Doc report from structured section data.

        Uses deterministic placeholder anchors (@@MARGOT_..._9F3A@@) for
        reliable position resolution across all passes.

        Args:
            title: Report title.
            sections: List of section dicts (see report_style.SECTION_TYPES).
            subtitle: Optional subtitle/metadata line below the title.
            parent_folder_id: Optional Drive folder ID to move the doc into.
            include_provenance: Whether to add a provenance footer (default True).

        Returns:
            Dict with document_id, title, web_view_link, sections_composed,
            tables_inserted.
        """
        # Validate sections
        errors = validate_sections(sections)
        if errors:
            raise ValueError(
                f"Invalid sections: {'; '.join(errors)}"
            )

        try:
            # ----- Pass 0: Build text buffer with anchors -----
            text_buffer, anchor_plan = self._build_report_text(
                title, sections, subtitle, include_provenance
            )

            # ----- Create doc and insert all text -----
            doc = self.service.documents().create(body={"title": title}).execute()
            document_id = doc["documentId"]

            if text_buffer:
                self.service.documents().batchUpdate(
                    documentId=document_id,
                    body={
                        "requests": [
                            {
                                "insertText": {
                                    "location": {"index": 1},
                                    "text": text_buffer,
                                }
                            }
                        ]
                    },
                ).execute()

            # ----- Pass 1: Resolve anchors and apply formatting -----
            format_requests, table_anchors = self._resolve_anchors_and_format(
                document_id, anchor_plan
            )

            if format_requests:
                self.service.documents().batchUpdate(
                    documentId=document_id,
                    body={"requests": format_requests},
                ).execute()

            # ----- Pass 2: Insert tables (reverse order) -----
            tables_inserted = 0
            if table_anchors:
                tables_inserted = self._insert_report_tables(
                    document_id, table_anchors
                )

            # ----- Move to folder if requested -----
            if parent_folder_id:
                drive_file = (
                    self.drive_service.files()
                    .get(fileId=document_id, fields="id,parents")
                    .execute()
                )
                existing_parents = ",".join(drive_file.get("parents", []))
                update_kwargs = {
                    "fileId": document_id,
                    "addParents": parent_folder_id,
                    "fields": "id,parents,webViewLink",
                }
                if existing_parents:
                    update_kwargs["removeParents"] = existing_parents
                self.drive_service.files().update(**update_kwargs).execute()

            # ----- Get final doc state -----
            final_doc = (
                self.drive_service.files()
                .get(
                    fileId=document_id,
                    fields="id,name,webViewLink,mimeType",
                )
                .execute()
            )

            # ----- Automatic QA verification -----
            expected = [s["heading"] for s in sections]
            try:
                qa_result = self.qa_check(document_id, expected_sections=expected)
                qa_result["status"] = (
                    "passed" if qa_result["passed"] else "failed"
                )
            except Exception:
                logger.warning(
                    "qa_check failed for doc %s; returning without QA",
                    document_id,
                )
                qa_result = {
                    "document_id": document_id,
                    "passed": False,
                    "status": "error",
                    "checks": {},
                    "summary": "QA check could not be completed due to an error.",
                }

            return {
                "document_id": document_id,
                "title": title,
                "web_view_link": final_doc.get(
                    "webViewLink",
                    f"https://docs.google.com/document/d/{document_id}/edit",
                ),
                "sections_composed": len(sections),
                "tables_inserted": tables_inserted,
                "qa_passed": qa_result.get("passed", False),
                "qa_result": qa_result,
            }
        except HttpError as e:
            logger.error("Docs compose_report failed: %s", e)
            raise

    def _build_report_text(
        self,
        title: str,
        sections: List[Dict[str, Any]],
        subtitle: Optional[str],
        include_provenance: bool,
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """Build the full text buffer with anchors and return the anchor plan.

        Returns:
            (text_buffer, anchor_plan) where anchor_plan is a list of dicts:
            {tag, type, level?, section_index?, section_data?}
        """
        parts: List[str] = []
        plan: List[Dict[str, Any]] = []

        # Title
        title_tag = "TITLE"
        parts.append(f"{anchor(title_tag)}{title}\n")
        plan.append({"tag": title_tag, "type": "title"})

        # Subtitle
        if subtitle:
            sub_tag = "SUBTITLE"
            parts.append(f"{anchor(sub_tag)}{subtitle}\n")
            plan.append({"tag": sub_tag, "type": "subtitle"})

        # Sections
        for i, section in enumerate(sections):
            sec_type = section["type"]
            heading = section["heading"]
            level = section.get("level", 2)

            # Heading
            h_tag = f"S{i}_HEADING"
            parts.append(f"{anchor(h_tag)}{heading}\n")
            plan.append({
                "tag": h_tag,
                "type": "heading",
                "level": level,
                "section_index": i,
            })

            # Body content depends on section type
            if sec_type == "text":
                b_tag = f"S{i}_BODY"
                content = section.get("content", "")
                parts.append(f"{anchor(b_tag)}{content}\n")
                plan.append({"tag": b_tag, "type": "text_body", "section_index": i})

            elif sec_type == "bullets":
                b_tag = f"S{i}_BULLETS"
                content = section.get("content", "")
                # Each line becomes a bullet
                lines = [ln for ln in content.split("\n") if ln.strip()]
                bullet_text = "\n".join(lines) + "\n"
                parts.append(f"{anchor(b_tag)}{bullet_text}")
                plan.append({
                    "tag": b_tag,
                    "type": "bullets",
                    "section_index": i,
                    "line_count": len(lines),
                })

            elif sec_type == "action_plan":
                b_tag = f"S{i}_ACTIONS"
                actions = section.get("actions", [])
                action_lines: List[str] = []
                for a in actions:
                    line = a["action"]
                    if a.get("owner"):
                        line += f" — {a['owner']}"
                    if a.get("deadline"):
                        line += f" (by {a['deadline']})"
                    action_lines.append(line)
                action_text = "\n".join(action_lines) + "\n"
                parts.append(f"{anchor(b_tag)}{action_text}")
                plan.append({
                    "tag": b_tag,
                    "type": "action_plan",
                    "section_index": i,
                    "line_count": len(action_lines),
                })

            elif sec_type in ("table", "metrics"):
                # Table placeholder — will be replaced with native table
                t_tag = f"S{i}_TABLE"
                parts.append(f"{anchor(t_tag)}\n")
                plan.append({
                    "tag": t_tag,
                    "type": "table_placeholder",
                    "section_index": i,
                    "section_data": section,
                })

                # Optional caption
                caption = section.get("caption")
                if caption:
                    c_tag = f"S{i}_CAPTION"
                    parts.append(f"{anchor(c_tag)}{caption}\n")
                    plan.append({
                        "tag": c_tag,
                        "type": "caption",
                        "section_index": i,
                    })

        # Provenance
        if include_provenance:
            p_tag = "PROVENANCE"
            prov_text = f"Generated by Margot on {date.today().isoformat()}"
            parts.append(f"\n{anchor(p_tag)}{prov_text}\n")
            plan.append({"tag": p_tag, "type": "provenance"})

        return "".join(parts), plan

    def _resolve_anchors_and_format(
        self,
        document_id: str,
        anchor_plan: List[Dict[str, Any]],
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Resolve anchors against actual doc, build formatting requests.

        Table placeholder anchors are NOT deleted here — they stay in the
        document so _insert_report_tables() can resolve them by exact text.

        Returns:
            (format_requests, table_anchors) where format_requests is a list
            of batchUpdate requests, and table_anchors is a list of anchor_plan
            entries for tables (handled in a separate pass).

        Raises:
            AnchorResolutionError: If any anchor cannot be found in the document.
        """
        doc = self.service.documents().get(documentId=document_id).execute()
        body = doc.get("body", {})
        content = body.get("content", [])
        blocks = self._extract_blocks(content)

        format_requests: List[Dict[str, Any]] = []
        delete_requests: List[Dict[str, Any]] = []
        table_anchors: List[Dict[str, Any]] = []

        for entry in anchor_plan:
            tag = entry["tag"]
            anchor_text = anchor(tag)
            entry_type = entry["type"]

            # Find the block containing this anchor
            matched_block = None
            for block in blocks:
                if block.get("text", "").startswith(anchor_text):
                    matched_block = block
                    break

            if matched_block is None:
                raise AnchorResolutionError(
                    f"compose_report: anchor {anchor_text} not found in document. "
                    f"Composition cannot proceed with missing anchors.",
                    matches=0,
                )

            block_start = matched_block["start_index"]
            block_end = matched_block["end_index"]
            anchor_len = len(anchor_text)
            content_start = block_start + anchor_len

            if entry_type == "table_placeholder":
                # Do NOT delete table anchors here — they stay in the document
                # so _insert_report_tables() can find them by exact text.
                entry["anchor_text"] = anchor_text
                table_anchors.append(entry)
                continue

            # Schedule anchor marker deletion for non-table entries
            delete_requests.append({
                "deleteContentRange": {
                    "range": {
                        "startIndex": block_start,
                        "endIndex": block_start + anchor_len,
                    }
                }
            })

            # Apply formatting based on entry type
            if entry_type == "title":
                format_requests.extend(
                    build_title_requests(block_start, block_end)
                )

            elif entry_type == "subtitle":
                format_requests.extend(
                    build_subtitle_requests(block_start, block_end)
                )

            elif entry_type == "heading":
                level = entry.get("level", 2)
                format_requests.extend(
                    build_heading_style_requests(block_start, block_end, level)
                )

            elif entry_type == "bullets":
                format_requests.extend(
                    build_bullet_list_requests(content_start, block_end)
                )

            elif entry_type == "action_plan":
                format_requests.extend(
                    build_numbered_list_requests(content_start, block_end)
                )

            elif entry_type == "caption":
                format_requests.extend(
                    build_provenance_requests(content_start, block_end)
                )

            elif entry_type == "provenance":
                format_requests.extend(
                    build_provenance_requests(content_start, block_end)
                )

            # text_body gets no special formatting (NORMAL_TEXT is default)

        # Sort delete requests by startIndex descending to preserve indexes
        delete_requests.sort(
            key=lambda r: r["deleteContentRange"]["range"]["startIndex"],
            reverse=True,
        )

        # Anchor deletions go AFTER formatting (formatting uses pre-deletion indexes)
        all_requests = format_requests + delete_requests
        return all_requests, table_anchors

    def _insert_report_tables(
        self,
        document_id: str,
        table_anchors: List[Dict[str, Any]],
    ) -> int:
        """Insert native tables at their placeholder anchor positions.

        Each table anchor still has its @@MARGOT_..._9F3A@@ marker in the
        document (preserved by _resolve_anchors_and_format). This method:
        1. Re-reads the document and finds each anchor by exact text match
        2. Deletes the anchor paragraph
        3. Inserts a native table at that position
        4. Populates cells

        Processes in reverse document order to preserve character indexes.

        Returns:
            Number of tables inserted.

        Raises:
            AnchorResolutionError: If a table anchor cannot be found.
        """
        if not table_anchors:
            return 0

        tables_inserted = 0
        for ta in table_anchors:
            section_data = ta.get("section_data", {})
            sec_type = section_data.get("type")
            anchor_text = ta.get("anchor_text", "")

            if sec_type == "metrics":
                metrics = section_data.get("metrics", [])
                rows = [["KPI", "Value", "Change"]]
                for m in metrics:
                    rows.append([
                        m.get("label", ""),
                        m.get("value", ""),
                        m.get("change", ""),
                    ])
            elif sec_type == "table":
                rows = section_data.get("rows", [])
            else:
                continue

            if len(rows) < 2:
                continue

            num_rows = len(rows)
            num_cols = len(rows[0])

            # Re-read document for fresh indexes
            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content = body.get("content", [])
            blocks = self._extract_blocks(content)

            # Find the placeholder block by exact anchor text match
            placeholder_block = None
            for block in blocks:
                if block.get("text", "").startswith(anchor_text):
                    placeholder_block = block
                    break

            if placeholder_block is None:
                raise AnchorResolutionError(
                    f"compose_report: table anchor {anchor_text} not found "
                    f"in document during table insertion pass.",
                    matches=0,
                )

            insert_index = placeholder_block["start_index"]

            # Delete the placeholder paragraph
            self.service.documents().batchUpdate(
                documentId=document_id,
                body={
                    "requests": [
                        {
                            "deleteContentRange": {
                                "range": {
                                    "startIndex": placeholder_block["start_index"],
                                    "endIndex": placeholder_block["end_index"],
                                }
                            }
                        }
                    ]
                },
            ).execute()

            # Insert the table at the position where the placeholder was
            self.service.documents().batchUpdate(
                documentId=document_id,
                body={
                    "requests": [
                        {
                            "insertTable": {
                                "rows": num_rows,
                                "columns": num_cols,
                                "location": {"index": insert_index},
                            }
                        }
                    ]
                },
            ).execute()

            # Re-read to get cell positions and populate
            doc = self.service.documents().get(documentId=document_id).execute()
            content = doc.get("body", {}).get("content", [])

            # Find the table we just inserted — the one at or near insert_index
            table_elements = []
            for element in content:
                if "table" in element:
                    table_elements.append(element)

            target_table = None
            for te in table_elements:
                te_start = te.get("startIndex", 0)
                if te_start >= insert_index - 2:
                    target_table = te
                    break

            if target_table is None and table_elements:
                target_table = table_elements[-1]

            if target_table:
                # Populate cells in reverse order
                cell_inserts: List[Dict[str, Any]] = []
                table_data = target_table.get("table", {})
                table_rows = table_data.get("tableRows", [])

                for row_idx in range(min(num_rows, len(table_rows))):
                    row_cells = table_rows[row_idx].get("tableCells", [])
                    for col_idx in range(min(num_cols, len(row_cells))):
                        cell_text = rows[row_idx][col_idx] if col_idx < len(rows[row_idx]) else ""
                        if cell_text:
                            cell_content = row_cells[col_idx].get("content", [])
                            if cell_content:
                                cell_para = cell_content[0]
                                cell_start = cell_para.get("startIndex", 0)
                                cell_inserts.append({
                                    "insertText": {
                                        "location": {"index": cell_start},
                                        "text": cell_text,
                                    }
                                })

                if cell_inserts:
                    # Reverse order to preserve indexes
                    cell_inserts.sort(
                        key=lambda r: r["insertText"]["location"]["index"],
                        reverse=True,
                    )
                    self.service.documents().batchUpdate(
                        documentId=document_id,
                        body={"requests": cell_inserts},
                    ).execute()

                # Bold header row
                if len(table_rows) > 0:
                    header_cells = table_rows[0].get("tableCells", [])
                    if header_cells:
                        header_start = header_cells[0].get("content", [{}])[0].get("startIndex", 0)
                        last_cell = header_cells[-1]
                        last_cell_content = last_cell.get("content", [])
                        header_end = last_cell_content[-1].get("endIndex", header_start + 1) if last_cell_content else header_start + 1
                        if header_end > header_start:
                            self.service.documents().batchUpdate(
                                documentId=document_id,
                                body={
                                    "requests": build_bold_requests(
                                        header_start, header_end
                                    )
                                },
                            ).execute()

            # Apply metrics-specific styling (best-effort)
            if sec_type == "metrics" and len(table_rows) > 1:
                try:
                    metric_style_reqs = build_metric_table_formatting(table_rows)
                    if metric_style_reqs:
                        self.service.documents().batchUpdate(
                            documentId=document_id,
                            body={"requests": metric_style_reqs},
                        ).execute()
                except Exception:
                    logger.warning(
                        "Metrics table styling failed for doc %s; "
                        "continuing with plain text",
                        document_id,
                    )

            tables_inserted += 1

        return tables_inserted

    # ========================================
    # Tables
    # ========================================

    def insert_table(
        self,
        document_id: str,
        insert_at: Dict[str, Any],
        rows: int,
        columns: int,
    ) -> Dict[str, Any]:
        """Insert an N×M table at a target position in a Google Doc.

        Args:
            document_id: The Google Docs document ID.
            insert_at: Insertion target — one of:
                {"index": N}              — explicit insertion index
                {"after_block": N}        — insert after block N's end_index
                {"after_heading": "..."}  — insert after heading section
                {"end": true}             — append at document end
            rows: Number of rows.
            columns: Number of columns.

        Returns:
            Dict with document_id, table_index, rows, columns.
        """
        try:
            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content = body.get("content", [])
            blocks = self._extract_blocks(content)

            resolved_index = self._resolve_insertion_target(insert_at, blocks, content)

            # Count existing tables to determine new table's index
            existing_tables = len(
                set(b["table_index"] for b in blocks if b["type"] == "table_cell")
            )

            request = {
                "requests": [
                    {
                        "insertTable": {
                            "rows": rows,
                            "columns": columns,
                            "location": {"index": resolved_index},
                        }
                    }
                ]
            }

            self.service.documents().batchUpdate(
                documentId=document_id, body=request
            ).execute()

            return {
                "document_id": document_id,
                "table_index": existing_tables,
                "rows": rows,
                "columns": columns,
            }
        except AnchorResolutionError:
            raise
        except HttpError as e:
            logger.error("Docs insert_table failed: %s", e)
            raise

    def update_table_cells(
        self,
        document_id: str,
        table_index: int,
        cells: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Populate cell text by row/column position in a table.

        Args:
            document_id: The Google Docs document ID.
            table_index: 0-based table ordinal from structure readback.
            cells: List of {row: int, column: int, text: str}.

        Returns:
            Dict with document_id, cells_updated count.
        """
        try:
            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content = body.get("content", [])
            blocks = self._extract_blocks(content)

            # Find all cells belonging to this table_index
            table_cells = [
                b
                for b in blocks
                if b["type"] == "table_cell" and b.get("table_index") == table_index
            ]

            if not table_cells:
                raise AnchorResolutionError(
                    f"No table found at table_index={table_index}",
                    matches=0,
                    detail=f"Document has {len(set(b.get('table_index') for b in blocks if b['type'] == 'table_cell'))} table(s).",
                )

            # Build a lookup: (row, col) → cell block
            cell_lookup: Dict[Tuple[int, int], Dict[str, Any]] = {}
            for cell_block in table_cells:
                key = (cell_block["row"], cell_block["column"])
                cell_lookup[key] = cell_block

            # Sort cells by document position descending to preserve indexes
            sorted_cells = sorted(
                cells,
                key=lambda c: cell_lookup.get((c["row"], c["column"]), {}).get(
                    "start_index", 0
                ),
                reverse=True,
            )

            requests: List[Dict[str, Any]] = []
            cells_updated = 0

            for cell_spec in sorted_cells:
                row = cell_spec["row"]
                col = cell_spec["column"]
                text = cell_spec["text"]
                key = (row, col)

                if key not in cell_lookup:
                    row_count = table_cells[0].get("row_count", 0)
                    col_count = table_cells[0].get("column_count", 0)
                    raise AnchorResolutionError(
                        f"Cell ({row}, {col}) not found in table {table_index}",
                        matches=0,
                        detail=f"Table has {row_count} rows × {col_count} columns.",
                    )

                cell_block = cell_lookup[key]
                cell_start = cell_block["start_index"]
                cell_end = cell_block["end_index"]
                existing_text = cell_block["text"]

                # Delete existing cell content if any (preserve paragraph marker)
                if existing_text:
                    # Delete content but keep the trailing newline/paragraph marker
                    if cell_end > cell_start + 1:
                        requests.append(
                            {
                                "deleteContentRange": {
                                    "range": {
                                        "startIndex": cell_start,
                                        "endIndex": cell_end - 1,
                                    }
                                }
                            }
                        )

                # Insert new text
                if text:
                    requests.append(
                        {
                            "insertText": {
                                "location": {"index": cell_start},
                                "text": text,
                            }
                        }
                    )

                cells_updated += 1

            if requests:
                self.service.documents().batchUpdate(
                    documentId=document_id, body={"requests": requests}
                ).execute()

            return {
                "document_id": document_id,
                "cells_updated": cells_updated,
            }
        except AnchorResolutionError:
            raise
        except HttpError as e:
            logger.error("Docs update_table_cells failed: %s", e)
            raise

    def _resolve_insertion_target(
        self,
        insert_at: Dict[str, Any],
        blocks: List[Dict[str, Any]],
        content: List[Dict[str, Any]],
    ) -> int:
        """Resolve an insertion target to a character index.

        Supports:
            {"index": N}              — explicit index
            {"after_block": N}        — after block N's end_index
            {"after_heading": "..."}  — after heading section's last block
            {"end": true}             — document end

        Returns:
            Integer insertion index.
        """
        if not insert_at:
            raise ValueError("insert_at must be a non-empty dict")

        if "index" in insert_at:
            return insert_at["index"]

        if "after_block" in insert_at:
            idx = insert_at["after_block"]
            for block in blocks:
                if block["block_index"] == idx:
                    return block["end_index"]
            raise AnchorResolutionError(
                f"No block found at block_index={idx}",
                matches=0,
                detail=f"Document has {len(blocks)} blocks.",
            )

        if "after_heading" in insert_at:
            heading_text = normalize_text(insert_at["after_heading"])
            heading_blocks = [
                b
                for b in blocks
                if b["type"] == "heading" and heading_text in normalize_text(b["text"])
            ]
            if len(heading_blocks) == 0:
                raise AnchorResolutionError(
                    f"No heading contains text: {heading_text!r}",
                    matches=0,
                )
            if len(heading_blocks) > 1:
                raise AnchorResolutionError(
                    f"Ambiguous: {len(heading_blocks)} headings contain {heading_text!r}",
                    matches=len(heading_blocks),
                )
            heading = heading_blocks[0]
            heading_level = heading["heading_level"] or 1
            # Find end of this heading's section
            for block in blocks:
                if block["block_index"] <= heading["block_index"]:
                    continue
                if block["type"] == "heading" and block["heading_level"] is not None:
                    if block["heading_level"] <= heading_level:
                        return block["start_index"]
            # No subsequent peer heading — use document end
            if content:
                return content[-1].get("endIndex", 0)
            return 0

        if "end" in insert_at:
            if content:
                return content[-1].get("endIndex", 0)
            return 1  # After the initial newline

        raise ValueError(
            "insert_at must contain one of: index, after_block, after_heading, end"
        )

    def _resolve_heading_section_block(
        self,
        blocks: List[Dict[str, Any]],
        heading_text: str,
        doc_end_index: int,
    ) -> Tuple[Dict[str, Any], int, int]:
        """Resolve a heading to the heading block and full section range."""
        normalized_heading = normalize_text(heading_text)
        heading_blocks = [
            b
            for b in blocks
            if b["type"] == "heading"
            and normalized_heading in normalize_text(b["text"])
        ]
        if len(heading_blocks) == 0:
            all_headings = [b["text"] for b in blocks if b["type"] == "heading"]
            shown = all_headings[:15]
            suffix = (
                f" ... and {len(all_headings) - 15} more"
                if len(all_headings) > 15
                else ""
            )
            raise AnchorResolutionError(
                f"No heading contains text: {normalized_heading!r}",
                matches=0,
                detail=(
                    f"Available headings ({len(all_headings)} total): "
                    f"{shown}{suffix}"
                ),
            )
        if len(heading_blocks) > 1:
            match_info = [
                {"block_index": b["block_index"], "text": b["text"]}
                for b in heading_blocks[:10]
            ]
            suffix = (
                f" ... and {len(heading_blocks) - 10} more"
                if len(heading_blocks) > 10
                else ""
            )
            raise AnchorResolutionError(
                f"Ambiguous: {len(heading_blocks)} headings contain {normalized_heading!r}",
                matches=len(heading_blocks),
                detail=f"Matches: {match_info}{suffix}",
            )

        heading_block = heading_blocks[0]
        heading_level = heading_block.get("heading_level") or 1
        section_start = heading_block["start_index"]

        for block in blocks:
            if block["block_index"] <= heading_block["block_index"]:
                continue
            if block["type"] == "heading" and block.get("heading_level") is not None:
                if block["heading_level"] <= heading_level:
                    return heading_block, section_start, block["start_index"]

        return heading_block, section_start, doc_end_index

    @staticmethod
    def _validate_heading_level(heading_level: int) -> int:
        if heading_level < 1 or heading_level > 6:
            raise ValueError("heading_level must be between 1 and 6")
        return heading_level

    @staticmethod
    def _normalize_section_body(content: str) -> str:
        if not content:
            return ""
        return content.strip("\n")

    @staticmethod
    def _compose_markdown_section(
        section_heading: str,
        content: str,
        heading_level: int,
    ) -> str:
        heading_prefix = "#" * heading_level
        heading_line = f"{heading_prefix} {section_heading.strip()}".strip()
        body = DocsTools._normalize_section_body(content)
        if body:
            return f"{heading_line}\n\n{body}\n\n"
        return f"{heading_line}\n\n"

    @staticmethod
    def _safe_delete_end(
        delete_end: int,
        *,
        doc_end_index: int,
        lower_bound: int,
    ) -> int:
        """Preserve the final document newline when deleting to the end."""
        if delete_end == doc_end_index and delete_end > lower_bound:
            return delete_end - 1
        return delete_end

    # ========================================
    # Formatting Helpers
    # ========================================

    @staticmethod
    def _merge_contiguous_list_ops(
        list_ops: List[Dict[str, Any]],
        blocks: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Merge contiguous list items of the same type into single ranges.

        This ensures numbered lists get continuous 1,2,3 numbering via a
        single createParagraphBullets request spanning the full range,
        instead of per-item requests that restart numbering at 1 each time.

        Returns a list of merged group dicts:
            {start_index, end_index, list_type, items: [original ops]}
        """
        if not list_ops:
            return []

        # Sort by block_index ascending
        sorted_ops = sorted(list_ops, key=lambda op: op["block_index"])

        # Build a set of block_indexes for quick adjacency checking
        block_idx_set = {b["block_index"] for b in blocks}

        groups: List[Dict[str, Any]] = []
        current_group: Optional[Dict[str, Any]] = None

        for op in sorted_ops:
            if current_group is None:
                current_group = {
                    "start_index": op["start_index"],
                    "end_index": op["end_index"],
                    "list_type": op["list_type"],
                    "items": [op],
                    "last_block_index": op["block_index"],
                }
            elif (
                op["list_type"] == current_group["list_type"]
                and op["block_index"] == current_group["last_block_index"] + 1
            ):
                # Contiguous same-type item — extend the group
                current_group["end_index"] = op["end_index"]
                current_group["items"].append(op)
                current_group["last_block_index"] = op["block_index"]
            else:
                # Break: different type or non-contiguous
                groups.append(current_group)
                current_group = {
                    "start_index": op["start_index"],
                    "end_index": op["end_index"],
                    "list_type": op["list_type"],
                    "items": [op],
                    "last_block_index": op["block_index"],
                }

        if current_group is not None:
            groups.append(current_group)

        return groups

    def _resolve_target(
        self,
        document_id: str,
        target: Dict[str, Any],
    ) -> Tuple[int, int, List[Dict[str, Any]]]:
        """Fetch fresh document and resolve target to (start_index, end_index, blocks).

        Always fetches a fresh copy of the document to prevent stale-index issues.
        """
        doc = self.service.documents().get(documentId=document_id).execute()
        body = doc.get("body", {})
        content = body.get("content", [])
        blocks = self._extract_blocks(content)

        # Determine document end index
        doc_end_index = (
            body.get("content", [{}])[-1].get("endIndex", 0) if content else 0
        )

        start, end = resolve_formatting_target(blocks, target, content, doc_end_index)
        return (start, end, blocks)

    @staticmethod
    def _build_text_style(
        bold: Optional[bool] = None,
        italic: Optional[bool] = None,
        underline: Optional[bool] = None,
        strikethrough: Optional[bool] = None,
        font_size: Optional[int] = None,
        foreground_color: Optional[str] = None,
        link_url: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], List[str]]:
        """Build a textStyle dict and fields mask from non-None parameters.

        Returns:
            (text_style_dict, fields_list) where fields_list contains only
            the API field names for properties that were explicitly set.
        """
        style: Dict[str, Any] = {}
        fields: List[str] = []

        if bold is not None:
            style["bold"] = bold
            fields.append("bold")
        if italic is not None:
            style["italic"] = italic
            fields.append("italic")
        if underline is not None:
            style["underline"] = underline
            fields.append("underline")
        if strikethrough is not None:
            style["strikethrough"] = strikethrough
            fields.append("strikethrough")
        if font_size is not None:
            style["fontSize"] = {"magnitude": font_size, "unit": "PT"}
            fields.append("fontSize")
        if foreground_color is not None:
            rgb = _parse_hex_color(foreground_color)
            style["foregroundColor"] = {"color": {"rgbColor": rgb}}
            fields.append("foregroundColor")
        if link_url is not None:
            if link_url:
                style["link"] = {"url": link_url}
            else:
                # Empty string removes the link
                style["link"] = {}
            fields.append("link")

        return (style, fields)

    @staticmethod
    def _build_paragraph_style(
        named_style: Optional[str] = None,
        alignment: Optional[str] = None,
        line_spacing: Optional[float] = None,
        space_above: Optional[int] = None,
        space_below: Optional[int] = None,
        indent_start: Optional[int] = None,
    ) -> Tuple[Dict[str, Any], List[str]]:
        """Build a paragraphStyle dict and fields mask from non-None parameters.

        Returns:
            (paragraph_style_dict, fields_list)
        """
        style: Dict[str, Any] = {}
        fields: List[str] = []

        if named_style is not None:
            style["namedStyleType"] = named_style
            fields.append("namedStyleType")
        if alignment is not None:
            style["alignment"] = alignment
            fields.append("alignment")
        if line_spacing is not None:
            # API expects percentage (1.15 → 115)
            style["lineSpacing"] = int(line_spacing * 100)
            fields.append("lineSpacing")
        if space_above is not None:
            style["spaceAbove"] = {"magnitude": space_above, "unit": "PT"}
            fields.append("spaceAbove")
        if space_below is not None:
            style["spaceBelow"] = {"magnitude": space_below, "unit": "PT"}
            fields.append("spaceBelow")
        if indent_start is not None:
            style["indentStart"] = {"magnitude": indent_start, "unit": "PT"}
            fields.append("indentStart")

        return (style, fields)

    # ========================================
    # Markdown Cleanup Pass
    # ========================================

    def format_markdown(self, document_id: str) -> Dict[str, Any]:
        """Deterministic post-create cleanup for documents seeded with markdown text.

        Converts common markdown patterns to native Google Docs formatting
        through five sequential phases, each re-fetching the document for
        fresh indexes:

        Phase 1 — Structural cleanup: headings (H1–H6), horizontal rules,
                  flat and nested lists
        Phase 2 — Table conversion: markdown pipe tables → native Docs tables
        Phase 3 — Inline transforms: bold, italic, links, inline code
        Phase 4 — Code blocks: fenced code blocks → monospace formatting
        Phase 5 — Report layout polish: title/subtitle, section spacing

        Must be called AFTER docs_create_document when the source content
        is markdown or report text.
        """
        try:
            # Quick check: any markdown patterns at all?
            doc = self.service.documents().get(documentId=document_id).execute()
            body = doc.get("body", {})
            content = body.get("content", [])
            blocks = self._extract_blocks(content)

            has_potential_tables = any(
                b["text"].strip().startswith("|") and b["text"].strip().endswith("|")
                for b in blocks
            )
            has_markdown = has_potential_tables or any(
                b["text"].startswith("#")
                or b["text"].strip() in ("---", "***", "___", "- - -")
                or re.match(r"^(\s*)[-*]\s", b["text"])
                or re.match(r"^(\s*)\d+\.\s", b["text"])
                or "**" in b["text"]
                or re.search(r"(?<!\*)\*[^*]", b["text"])
                or re.search(r"\[.+?\]\(.+?\)", b["text"])
                or "`" in b["text"]
                for b in blocks
            )

            if not has_markdown:
                return {
                    "document_id": document_id,
                    "actions": ["No markdown patterns detected"],
                    "has_tables": False,
                    "tables_converted": 0,
                }

            actions: List[str] = []

            # Phase 1: Structural cleanup
            actions.extend(self._apply_structural_cleanup(document_id))

            # Phase 2: Table conversion
            table_result = self._convert_markdown_tables(document_id)
            actions.extend(table_result["actions"])

            # Phase 3: Fenced code blocks — returns protected ranges so
            # Phase 4 can skip inline transforms inside code blocks.
            code_result = self._apply_code_blocks(document_id)
            actions.extend(code_result["actions"])

            # Phase 4: Inline transforms, excluding code block ranges
            actions.extend(
                self._apply_inline_transforms(
                    document_id, exclude_ranges=code_result["protected_ranges"]
                )
            )

            # Phase 5: Report layout polish
            actions.extend(self._apply_report_layout_polish(document_id))

            return {
                "document_id": document_id,
                "actions": actions,
                "has_tables": table_result["has_tables"],
                "tables_converted": table_result["tables_converted"],
            }
        except HttpError as e:
            logger.error("Docs format_markdown failed: %s", e)
            raise

    def _apply_structural_cleanup(self, document_id: str) -> List[str]:
        """Phase 1: Convert headings (H1–H6), remove horizontal rules, convert lists."""
        doc = self.service.documents().get(documentId=document_id).execute()
        body = doc.get("body", {})
        content = body.get("content", [])
        blocks = self._extract_blocks(content)

        actions: List[str] = []
        heading_ops: List[Dict[str, Any]] = []
        delete_ops: List[Dict[str, Any]] = []
        list_ops: List[Dict[str, Any]] = []

        for block in blocks:
            text = block["text"]
            start = block["start_index"]
            end = block["end_index"]

            # --- Horizontal rule lines ---
            stripped = text.strip()
            if stripped in ("---", "***", "___", "- - -"):
                delete_ops.append({"start_index": start, "end_index": end})
                actions.append(
                    f"Removed horizontal rule at block {block['block_index']}"
                )
                continue

            # --- Heading markers (H1–H6) ---
            heading_level = None
            marker_len = 0
            for level in range(6, 0, -1):
                prefix = "#" * level + " "
                if text.startswith(prefix):
                    heading_level = level
                    marker_len = len(prefix)
                    break

            if heading_level is not None:
                heading_ops.append(
                    {
                        "start_index": start,
                        "end_index": end,
                        "named_style": f"HEADING_{heading_level}",
                        "marker_len": marker_len,
                        "block_index": block["block_index"],
                    }
                )
                actions.append(
                    f"Heading {heading_level} at block {block['block_index']}: {text[:40]}..."
                )
                continue

            # --- List items (flat and nested) ---
            # Check for indented (nested) list items first
            indent_match = re.match(r"^(\s+)", text)
            indent_depth = 0
            remaining = text
            if indent_match:
                indent_chars = len(indent_match.group(1))
                indent_depth = indent_chars // 2  # 2 spaces = 1 nesting level
                remaining = text[indent_chars:]

            # Bullet list items
            if re.match(r"^[-*]\s", remaining):
                total_marker_len = (len(text) - len(remaining)) + 2
                list_ops.append(
                    {
                        "start_index": start,
                        "end_index": end,
                        "list_type": "BULLET",
                        "marker_len": total_marker_len,
                        "block_index": block["block_index"],
                        "indent_depth": indent_depth,
                    }
                )
                actions.append(
                    f"Bullet at block {block['block_index']}"
                    + (f" (nested depth {indent_depth})" if indent_depth else "")
                )
                continue

            # Numbered list items
            m = re.match(r"^(\d+)\.\s", remaining)
            if m:
                total_marker_len = (len(text) - len(remaining)) + len(m.group(0))
                list_ops.append(
                    {
                        "start_index": start,
                        "end_index": end,
                        "list_type": "NUMBER",
                        "marker_len": total_marker_len,
                        "block_index": block["block_index"],
                        "indent_depth": indent_depth,
                    }
                )
                actions.append(
                    f"Numbered at block {block['block_index']}"
                    + (f" (nested depth {indent_depth})" if indent_depth else "")
                )
                continue

        if not heading_ops and not delete_ops and not list_ops:
            return actions

        # Merge contiguous list items, then build and execute requests
        merged_list_ops = self._merge_contiguous_list_ops(list_ops, blocks)

        all_ops: List[Tuple[str, Dict[str, Any]]] = []
        all_ops.extend(("delete", op) for op in delete_ops)
        all_ops.extend(("heading", op) for op in heading_ops)
        all_ops.extend(("list_group", op) for op in merged_list_ops)
        all_ops.sort(key=lambda x: x[1]["start_index"], reverse=True)

        requests: List[Dict[str, Any]] = []
        indent_requests: List[Dict[str, Any]] = []  # Applied after list creation

        for op_type, op in all_ops:
            if op_type == "delete":
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "startIndex": op["start_index"],
                                "endIndex": op["end_index"],
                            }
                        }
                    }
                )
            elif op_type == "heading":
                requests.append(
                    {
                        "updateParagraphStyle": {
                            "range": {
                                "startIndex": op["start_index"],
                                "endIndex": op["end_index"],
                            },
                            "paragraphStyle": {"namedStyleType": op["named_style"]},
                            "fields": "namedStyleType",
                        }
                    }
                )
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "startIndex": op["start_index"],
                                "endIndex": op["start_index"] + op["marker_len"],
                            }
                        }
                    }
                )
            elif op_type == "list_group":
                preset = (
                    "NUMBERED_DECIMAL_ALPHA_ROMAN"
                    if op["list_type"] == "NUMBER"
                    else "BULLET_DISC_CIRCLE_SQUARE"
                )
                requests.append(
                    {
                        "createParagraphBullets": {
                            "range": {
                                "startIndex": op["start_index"],
                                "endIndex": op["end_index"],
                            },
                            "bulletPreset": preset,
                        }
                    }
                )
                for item in reversed(op["items"]):
                    requests.append(
                        {
                            "deleteContentRange": {
                                "range": {
                                    "startIndex": item["start_index"],
                                    "endIndex": item["start_index"]
                                    + item["marker_len"],
                                }
                            }
                        }
                    )
                    # Track which block_indexes need indentation
                    if item.get("indent_depth", 0) > 0:
                        indent_requests.append(
                            {
                                "block_index": item["block_index"],
                                "indent_depth": item["indent_depth"],
                            }
                        )

        if requests:
            self.service.documents().batchUpdate(
                documentId=document_id, body={"requests": requests}
            ).execute()

        # Apply indentation in a second pass with FRESH indexes
        if indent_requests:
            fresh_doc = self.service.documents().get(documentId=document_id).execute()
            fresh_blocks = self._extract_blocks(
                fresh_doc.get("body", {}).get("content", [])
            )
            # Build block_index → block lookup from fresh structure
            fresh_lookup = {b["block_index"]: b for b in fresh_blocks}

            style_requests: List[Dict[str, Any]] = []
            for indent_op in indent_requests:
                fresh_block = fresh_lookup.get(indent_op["block_index"])
                if fresh_block:
                    indent_pt = indent_op["indent_depth"] * 36
                    style_requests.append(
                        {
                            "updateParagraphStyle": {
                                "range": {
                                    "startIndex": fresh_block["start_index"],
                                    "endIndex": fresh_block["end_index"],
                                },
                                "paragraphStyle": {
                                    "indentStart": {
                                        "magnitude": indent_pt,
                                        "unit": "PT",
                                    },
                                },
                                "fields": "indentStart",
                            }
                        }
                    )

            if style_requests:
                self.service.documents().batchUpdate(
                    documentId=document_id, body={"requests": style_requests}
                ).execute()

        return actions

    def _convert_markdown_tables(self, document_id: str) -> Dict[str, Any]:
        """Convert markdown pipe tables to native Docs tables.

        Detects contiguous pipe-table blocks, parses them, deletes the
        markdown text, inserts a native table, and populates cells.

        Returns:
            {has_tables: bool, tables_converted: int, actions: List[str]}
        """
        doc = self.service.documents().get(documentId=document_id).execute()
        body = doc.get("body", {})
        content = body.get("content", [])
        blocks = self._extract_blocks(content)

        # Find all markdown table groups
        table_groups = self._find_markdown_tables(blocks)

        if not table_groups:
            return {"has_tables": False, "tables_converted": 0, "actions": []}

        actions: List[str] = []
        tables_converted = 0
        unconverted = 0

        # Process tables in reverse document order to preserve indexes
        for table_data in reversed(table_groups):
            if table_data is None:
                unconverted += 1
                continue

            headers = table_data["headers"]
            rows = table_data["rows"]
            col_count = table_data["columns"]
            row_count = 1 + len(rows)  # header + body rows
            start_idx = table_data["start_index"]
            end_idx = table_data["end_index"]

            # Step 1: Delete the markdown table text
            self.service.documents().batchUpdate(
                documentId=document_id,
                body={
                    "requests": [
                        {
                            "deleteContentRange": {
                                "range": {
                                    "startIndex": start_idx,
                                    "endIndex": end_idx,
                                }
                            }
                        }
                    ]
                },
            ).execute()

            # Step 2: Insert native table at the deletion point
            self.service.documents().batchUpdate(
                documentId=document_id,
                body={
                    "requests": [
                        {
                            "insertTable": {
                                "rows": row_count,
                                "columns": col_count,
                                "location": {"index": start_idx},
                            }
                        }
                    ]
                },
            ).execute()

            # Step 3: Re-read to get cell indexes, then populate
            fresh_doc = self.service.documents().get(documentId=document_id).execute()
            fresh_blocks = self._extract_blocks(
                fresh_doc.get("body", {}).get("content", [])
            )

            # Find the newly inserted table's cells
            # It should be the table closest to start_idx
            new_table_cells = [
                b
                for b in fresh_blocks
                if b["type"] == "table_cell" and b["start_index"] >= start_idx
            ]

            # Build cell lookup by (row, col) from the first table_index found
            if new_table_cells:
                target_table_idx = new_table_cells[0]["table_index"]
                cell_lookup: Dict[Tuple[int, int], Dict[str, Any]] = {}
                for cell in new_table_cells:
                    if cell["table_index"] == target_table_idx:
                        cell_lookup[(cell["row"], cell["column"])] = cell

                # Populate cells in reverse order to preserve indexes
                insert_requests: List[Dict[str, Any]] = []
                all_cells = []
                # Header row
                for col_idx, header in enumerate(headers):
                    all_cells.append((0, col_idx, header))
                # Body rows
                for row_idx, row_data in enumerate(rows):
                    for col_idx, cell_text in enumerate(row_data):
                        all_cells.append((row_idx + 1, col_idx, cell_text))

                # Sort by start_index descending
                all_cells_with_idx = []
                for r, c, text in all_cells:
                    cell_block = cell_lookup.get((r, c))
                    if cell_block and text:
                        all_cells_with_idx.append((cell_block["start_index"], text))

                all_cells_with_idx.sort(key=lambda x: x[0], reverse=True)

                for cell_start, text in all_cells_with_idx:
                    insert_requests.append(
                        {
                            "insertText": {
                                "location": {"index": cell_start},
                                "text": text,
                            }
                        }
                    )

                if insert_requests:
                    self.service.documents().batchUpdate(
                        documentId=document_id,
                        body={"requests": insert_requests},
                    ).execute()

            tables_converted += 1
            actions.append(
                f"Converted markdown table ({row_count} rows × {col_count} cols) "
                f"at index {start_idx}"
            )

        if unconverted > 0:
            actions.append(
                f"WARNING: {unconverted} markdown table(s) could not be converted "
                f"(inconsistent columns or unsupported format)."
            )

        return {
            "has_tables": True,
            "tables_converted": tables_converted,
            "actions": actions,
        }

    @staticmethod
    def _find_markdown_tables(
        blocks: List[Dict[str, Any]],
    ) -> List[Optional[Dict[str, Any]]]:
        """Find and parse markdown pipe tables from document blocks.

        Returns a list of parsed table dicts (or None for unparseable tables).
        Each parsed table has:
            {start_index, end_index, headers: [...], rows: [[...]], columns: int}
        """
        tables: List[Optional[Dict[str, Any]]] = []
        i = 0
        while i < len(blocks):
            block = blocks[i]
            text = block["text"].strip()

            # Check if this looks like a table row
            if not (text.startswith("|") and text.endswith("|")):
                i += 1
                continue

            # Collect contiguous pipe-table lines
            table_blocks = []
            j = i
            while j < len(blocks):
                t = blocks[j]["text"].strip()
                if t.startswith("|") and t.endswith("|"):
                    table_blocks.append(blocks[j])
                    j += 1
                else:
                    break

            # Need at least 3 lines: header, separator, one body row
            if len(table_blocks) < 3:
                i = j
                continue

            # Parse the table
            parsed = DocsTools._parse_markdown_table(table_blocks)
            tables.append(parsed)
            i = j

        return tables

    @staticmethod
    def _parse_markdown_table(
        table_blocks: List[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        """Parse contiguous markdown table blocks into structured table data.

        Expected format:
            | Header1 | Header2 |
            |---------|---------|
            | Cell1   | Cell2   |

        Returns:
            {start_index, end_index, headers, rows, columns} or None if invalid.
        """
        if len(table_blocks) < 3:
            return None

        def parse_row(text: str) -> List[str]:
            """Split a pipe-delimited row into cell values."""
            # Strip leading/trailing pipes and split
            stripped = text.strip().strip("|")
            return [cell.strip() for cell in stripped.split("|")]

        # Parse header row
        headers = parse_row(table_blocks[0]["text"])
        col_count = len(headers)

        # Validate separator row
        sep_cells = parse_row(table_blocks[1]["text"])
        if len(sep_cells) != col_count:
            return None
        # Check separator cells contain only dashes, colons, spaces
        for cell in sep_cells:
            cleaned = cell.replace("-", "").replace(":", "").replace(" ", "")
            if cleaned:
                return None  # Not a valid separator

        # Parse body rows
        rows: List[List[str]] = []
        for block in table_blocks[2:]:
            row_cells = parse_row(block["text"])
            if len(row_cells) != col_count:
                # Inconsistent column count — skip this table
                return None
            rows.append(row_cells)

        return {
            "start_index": table_blocks[0]["start_index"],
            "end_index": table_blocks[-1]["end_index"],
            "headers": headers,
            "rows": rows,
            "columns": col_count,
        }

    def _apply_inline_transforms(
        self,
        document_id: str,
        exclude_ranges: Optional[List[Tuple[int, int]]] = None,
    ) -> List[str]:
        """Phase 4: Convert **bold**, *italic*, [links](url), and `inline code`.

        Re-fetches the document for fresh indexes after structural changes.
        Skips paragraphs whose start_index falls within any exclude_range
        (used to protect fenced code block content from inline conversion).
        """
        actions: List[str] = []
        excluded = exclude_ranges or []

        doc = self.service.documents().get(documentId=document_id).execute()
        body = doc.get("body", {})
        content = body.get("content", [])

        inline_ops: List[Dict[str, Any]] = []

        for element in content:
            if "paragraph" not in element:
                continue

            # Skip paragraphs inside protected code-block ranges
            para_start_idx = element.get("startIndex", 0)
            if any(r_start <= para_start_idx < r_end for r_start, r_end in excluded):
                continue

            para = element["paragraph"]
            elements = para.get("elements", [])
            if not elements:
                continue

            concat_text = ""
            para_start: Optional[int] = None
            for text_elem in elements:
                if "textRun" in text_elem:
                    run_start = text_elem.get("startIndex", 0)
                    if para_start is None:
                        para_start = run_start
                    concat_text += text_elem["textRun"].get("content", "")

            if para_start is None:
                continue

            # **bold**
            for m in re.finditer(r"\*\*(.+?)\*\*", concat_text):
                abs_start = para_start + m.start()
                inline_ops.append(
                    {
                        "type": "bold",
                        "abs_start": abs_start,
                        "abs_end": abs_start + len(m.group(0)),
                        "inner_text": m.group(1),
                        "marker_before": 2,
                        "marker_after": 2,
                    }
                )

            # *italic* (but not **bold**)
            for m in re.finditer(r"(?<!\*)\*([^*]+?)\*(?!\*)", concat_text):
                abs_start = para_start + m.start()
                inline_ops.append(
                    {
                        "type": "italic",
                        "abs_start": abs_start,
                        "abs_end": abs_start + len(m.group(0)),
                        "inner_text": m.group(1),
                        "marker_before": 1,
                        "marker_after": 1,
                    }
                )

            # [text](url) — markdown links
            for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", concat_text):
                abs_start = para_start + m.start()
                link_text = m.group(1)
                link_url = m.group(2)
                inline_ops.append(
                    {
                        "type": "link",
                        "abs_start": abs_start,
                        "abs_end": abs_start + len(m.group(0)),
                        "inner_text": link_text,
                        "link_url": link_url,
                        # Markers: "[" before text, "](url)" after text
                        "marker_before": 1,  # "["
                        "marker_after": len(f"]({link_url})"),  # "](url)"
                    }
                )

            # `inline code`
            for m in re.finditer(r"(?<!`)`([^`]+)`(?!`)", concat_text):
                abs_start = para_start + m.start()
                inline_ops.append(
                    {
                        "type": "code",
                        "abs_start": abs_start,
                        "abs_end": abs_start + len(m.group(0)),
                        "inner_text": m.group(1),
                        "marker_before": 1,
                        "marker_after": 1,
                    }
                )

        if not inline_ops:
            return actions

        # Process in reverse order to preserve indexes
        inline_ops.sort(key=lambda x: x["abs_start"], reverse=True)

        requests: List[Dict[str, Any]] = []
        for op in inline_ops:
            op_type = op["type"]

            if op_type in ("bold", "italic"):
                requests.append(
                    {
                        "updateTextStyle": {
                            "range": {
                                "startIndex": op["abs_start"],
                                "endIndex": op["abs_end"],
                            },
                            "textStyle": {op_type: True},
                            "fields": op_type,
                        }
                    }
                )
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "startIndex": op["abs_end"] - op["marker_after"],
                                "endIndex": op["abs_end"],
                            }
                        }
                    }
                )
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "startIndex": op["abs_start"],
                                "endIndex": op["abs_start"] + op["marker_before"],
                            }
                        }
                    }
                )
                actions.append(
                    f"{op_type.capitalize()} applied: {op['inner_text'][:30]}"
                )

            elif op_type == "link":
                # Apply link to the text portion (between [ and ])
                text_start = op["abs_start"] + 1  # after "["
                text_end = text_start + len(op["inner_text"])
                requests.append(
                    {
                        "updateTextStyle": {
                            "range": {
                                "startIndex": op["abs_start"],
                                "endIndex": op["abs_end"],
                            },
                            "textStyle": {"link": {"url": op["link_url"]}},
                            "fields": "link",
                        }
                    }
                )
                # Delete "](url)" after the text
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {"startIndex": text_end, "endIndex": op["abs_end"]}
                        }
                    }
                )
                # Delete "[" before the text
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "startIndex": op["abs_start"],
                                "endIndex": op["abs_start"] + 1,
                            }
                        }
                    }
                )
                actions.append(
                    f"Link applied: {op['inner_text'][:30]} → {op['link_url'][:40]}"
                )

            elif op_type == "code":
                # Apply monospace font
                requests.append(
                    {
                        "updateTextStyle": {
                            "range": {
                                "startIndex": op["abs_start"],
                                "endIndex": op["abs_end"],
                            },
                            "textStyle": {
                                "weightedFontFamily": {"fontFamily": "Courier New"},
                            },
                            "fields": "weightedFontFamily",
                        }
                    }
                )
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "startIndex": op["abs_end"] - 1,
                                "endIndex": op["abs_end"],
                            }
                        }
                    }
                )
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "startIndex": op["abs_start"],
                                "endIndex": op["abs_start"] + 1,
                            }
                        }
                    }
                )
                actions.append(f"Inline code: {op['inner_text'][:30]}")

        if requests:
            self.service.documents().batchUpdate(
                documentId=document_id, body={"requests": requests}
            ).execute()

        return actions

    def _apply_code_blocks(self, document_id: str) -> Dict[str, Any]:
        """Phase 3: Convert fenced code blocks (```...```) to monospace formatting.

        Returns dict with:
            actions: List[str] — what was done
            protected_ranges: List[Tuple[int, int]] — (start, end) ranges that
                contain code content and should be excluded from inline transforms
        """
        doc = self.service.documents().get(documentId=document_id).execute()
        body = doc.get("body", {})
        content = body.get("content", [])
        blocks = self._extract_blocks(content)

        actions: List[str] = []
        protected_ranges: List[Tuple[int, int]] = []

        # Find pairs of ``` fence markers
        fence_blocks: List[Dict[str, Any]] = []
        for block in blocks:
            if block["text"].strip().startswith("```"):
                fence_blocks.append(block)

        if len(fence_blocks) < 2:
            return {"actions": actions, "protected_ranges": protected_ranges}

        # Collect protected ranges BEFORE processing (using pre-deletion indexes)
        # These will be approximate after fence deletion shifts indexes, but
        # the content between fences keeps its relative document position.
        i = 0
        while i + 1 < len(fence_blocks):
            open_fence = fence_blocks[i]
            close_fence = fence_blocks[i + 1]
            # Protect the entire span from open fence start to close fence end
            protected_ranges.append(
                (open_fence["start_index"], close_fence["end_index"])
            )
            i += 2

        # Process pairs in reverse order for batchUpdate
        requests: List[Dict[str, Any]] = []
        j = len(fence_blocks) - 1
        while j >= 1:
            close_fence = fence_blocks[j]
            open_fence = fence_blocks[j - 1]

            content_start = open_fence["end_index"]
            content_end = close_fence["start_index"]

            if content_end > content_start:
                requests.append(
                    {
                        "updateTextStyle": {
                            "range": {
                                "startIndex": content_start,
                                "endIndex": content_end,
                            },
                            "textStyle": {
                                "weightedFontFamily": {"fontFamily": "Courier New"},
                                "fontSize": {"magnitude": 10, "unit": "PT"},
                            },
                            "fields": "weightedFontFamily,fontSize",
                        }
                    }
                )

            # Delete closing fence
            requests.append(
                {
                    "deleteContentRange": {
                        "range": {
                            "startIndex": close_fence["start_index"],
                            "endIndex": close_fence["end_index"],
                        }
                    }
                }
            )
            # Delete opening fence
            requests.append(
                {
                    "deleteContentRange": {
                        "range": {
                            "startIndex": open_fence["start_index"],
                            "endIndex": open_fence["end_index"],
                        }
                    }
                }
            )

            actions.append(
                f"Code block formatted (indexes {content_start}–{content_end})"
            )
            j -= 2

        if requests:
            self.service.documents().batchUpdate(
                documentId=document_id, body={"requests": requests}
            ).execute()

        return {"actions": actions, "protected_ranges": protected_ranges}

    def _apply_report_layout_polish(self, document_id: str) -> List[str]:
        """Phase 5: Apply report-level layout polish (title/subtitle, spacing).

        Rules:
        1. First heading → TITLE if it's H1
        2. Second block → SUBTITLE if it's a short non-heading line (date/byline)
        3. Section spacing: 18pt before H1/H2, 12pt before H3+
        """
        doc = self.service.documents().get(documentId=document_id).execute()
        body = doc.get("body", {})
        content = body.get("content", [])
        blocks = self._extract_blocks(content)

        if not blocks:
            return []

        actions: List[str] = []
        requests: List[Dict[str, Any]] = []

        # Rule 1: First heading → TITLE
        first_block = blocks[0]
        if first_block["type"] == "heading" and first_block["heading_level"] == 1:
            requests.append(
                {
                    "updateParagraphStyle": {
                        "range": {
                            "startIndex": first_block["start_index"],
                            "endIndex": first_block["end_index"],
                        },
                        "paragraphStyle": {"namedStyleType": "TITLE"},
                        "fields": "namedStyleType",
                    }
                }
            )
            actions.append(f"Title applied to: {first_block['text'][:40]}")

        # Rule 2: Second block → SUBTITLE if short non-heading
        if len(blocks) >= 2:
            second_block = blocks[1]
            if second_block["type"] == "paragraph" and len(second_block["text"]) < 80:
                requests.append(
                    {
                        "updateParagraphStyle": {
                            "range": {
                                "startIndex": second_block["start_index"],
                                "endIndex": second_block["end_index"],
                            },
                            "paragraphStyle": {"namedStyleType": "SUBTITLE"},
                            "fields": "namedStyleType",
                        }
                    }
                )
                actions.append(f"Subtitle applied to: {second_block['text'][:40]}")

        # Rule 3: Section spacing before headings
        for block in blocks:
            if block["type"] != "heading" or block == first_block:
                continue
            level = block["heading_level"]
            if level is None:
                continue
            space_pt = 18 if level <= 2 else 12
            requests.append(
                {
                    "updateParagraphStyle": {
                        "range": {
                            "startIndex": block["start_index"],
                            "endIndex": block["end_index"],
                        },
                        "paragraphStyle": {
                            "spaceAbove": {"magnitude": space_pt, "unit": "PT"},
                        },
                        "fields": "spaceAbove",
                    }
                }
            )

        if not requests:
            return actions

        # Track whether we actually added spacing requests (vs just title/subtitle)
        spacing_count = sum(
            1
            for r in requests
            if "updateParagraphStyle" in r
            and "spaceAbove" in r["updateParagraphStyle"].get("paragraphStyle", {})
        )

        self.service.documents().batchUpdate(
            documentId=document_id, body={"requests": requests}
        ).execute()

        if spacing_count > 0:
            actions.append(f"Section spacing applied ({spacing_count} headings)")

        return actions


def _parse_hex_color(hex_str: str) -> Dict[str, float]:
    """Parse a hex color string (#RRGGBB) to an rgbColor dict with 0.0-1.0 values."""
    hex_str = hex_str.lstrip("#")
    if len(hex_str) != 6 or not re.match(r"^[0-9a-fA-F]{6}$", hex_str):
        raise ValueError(f"Invalid hex color: #{hex_str}. Expected format: #RRGGBB")
    r = int(hex_str[0:2], 16) / 255.0
    g = int(hex_str[2:4], 16) / 255.0
    b = int(hex_str[4:6], 16) / 255.0
    return {"red": r, "green": g, "blue": b}
