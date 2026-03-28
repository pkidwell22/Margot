"""Characterization tests for task executor verification logic.

These tests lock in the current behavior of the verification guard chain,
summary generation, retry logic, and helper heuristics.  They must ALL pass
before any refactoring of the verification internals.

Every test uses TaskExecutor() instantiation directly (no DB, no async)
and calls the method under test with representative inputs.
"""

import pytest
from app.workers.task_executor import (
    TaskExecutor,
    SHEETS_WRITE_TOOLS,
    SHEETS_VERIFY_TOOLS,
    DOCS_WRITE_TOOLS,
    DOCS_VERIFY_TOOLS,
    SLIDES_WRITE_TOOLS,
    SLIDES_VERIFY_TOOLS,
    DESTRUCTIVE_FILE_WRITE_MODES,
    INCREMENTAL_FILE_WRITE_MODES,
)
from app.workers.verification_state import VerificationState


@pytest.fixture
def executor():
    return TaskExecutor()


# ── Tool set sanity ─────────────────────────────────────────────────

class TestToolSets:
    def test_sheets_write_tools_not_empty(self):
        assert len(SHEETS_WRITE_TOOLS) >= 8

    def test_sheets_verify_tools_not_empty(self):
        assert len(SHEETS_VERIFY_TOOLS) >= 3

    def test_docs_write_tools_not_empty(self):
        assert len(DOCS_WRITE_TOOLS) >= 10

    def test_docs_verify_tools_not_empty(self):
        assert len(DOCS_VERIFY_TOOLS) >= 2

    def test_slides_write_tools_not_empty(self):
        assert len(SLIDES_WRITE_TOOLS) >= 2

    def test_slides_verify_tools_not_empty(self):
        assert len(SLIDES_VERIFY_TOOLS) >= 1

    def test_write_and_verify_disjoint_sheets(self):
        assert SHEETS_WRITE_TOOLS.isdisjoint(SHEETS_VERIFY_TOOLS)

    def test_write_and_verify_disjoint_docs(self):
        assert DOCS_WRITE_TOOLS.isdisjoint(DOCS_VERIFY_TOOLS)

    def test_destructive_modes_not_empty(self):
        assert "rewrite" in DESTRUCTIVE_FILE_WRITE_MODES
        assert "overwrite" in DESTRUCTIVE_FILE_WRITE_MODES

    def test_incremental_modes_not_empty(self):
        assert "append" in INCREMENTAL_FILE_WRITE_MODES
        assert "upsert" in INCREMENTAL_FILE_WRITE_MODES


# ── Prompt heuristics ───────────────────────────────────────────────

class TestTaskRequiresSheetWrites:
    def test_true_for_upsert(self, executor):
        assert executor._task_requires_sheet_writes("upsert the data into Sheet A")

    def test_true_for_write_to_sheet(self, executor):
        assert executor._task_requires_sheet_writes("write to sheet for this report")

    def test_true_for_append_a_row(self, executor):
        assert executor._task_requires_sheet_writes("Append a row for each entry")

    def test_false_for_read_only(self, executor):
        assert not executor._task_requires_sheet_writes("read the spreadsheet data")

    def test_false_for_none(self, executor):
        assert not executor._task_requires_sheet_writes(None)


class TestTaskRequiresFileWrites:
    def test_true_for_file_write_with_md(self, executor):
        assert executor._task_requires_file_writes(
            "write the reflections to /tmp/output.md"
        )

    def test_true_for_reflections_file(self, executor):
        assert executor._task_requires_file_writes(
            "reflections_file: /Users/me/notes.md\nAppend entries"
        )

    def test_false_for_spreadsheet_keyword(self, executor):
        assert not executor._task_requires_file_writes(
            "write data to the spreadsheet"
        )

    def test_false_for_none(self, executor):
        assert not executor._task_requires_file_writes(None)


class TestTaskRequiresEmailSend:
    def test_true_for_send_email_to(self, executor):
        # The heuristic requires specific send-context patterns near the
        # email address — "send email to" or "send an update to", etc.
        assert executor._task_requires_email_send(
            "Send an update to john@example.com"
        )

    def test_false_for_send_with_adjective_gap(self, executor):
        # "Send the weekly report to" has "weekly" between article and noun,
        # which the regex doesn't match — this is current behavior.
        assert not executor._task_requires_email_send(
            "Send the weekly report to john@example.com"
        )

    def test_false_for_draft_only(self, executor):
        assert not executor._task_requires_email_send(
            "Draft an email for john@example.com"
        )

    def test_false_for_do_not_send(self, executor):
        assert not executor._task_requires_email_send(
            "Do not send the email to john@example.com"
        )

    def test_false_for_none(self, executor):
        assert not executor._task_requires_email_send(None)

    def test_false_for_no_email_address(self, executor):
        assert not executor._task_requires_email_send("Send the report to the team")


class TestTaskRequiresNonDestructiveUpdates:
    def test_true_for_preserve(self, executor):
        assert executor._task_requires_non_destructive_updates(
            "preserve existing entries and append new data"
        )

    def test_true_for_upsert(self, executor):
        assert executor._task_requires_non_destructive_updates(
            "upsert new rows based on ID"
        )

    def test_false_for_generic_prompt(self, executor):
        assert not executor._task_requires_non_destructive_updates(
            "Create a new spreadsheet with analysis results"
        )

    def test_false_for_none(self, executor):
        assert not executor._task_requires_non_destructive_updates(None)


class TestExtractExpectedWriteFilePaths:
    def test_extracts_target_file(self, executor):
        paths = executor._extract_expected_write_file_paths(
            "target_file: /Users/me/output.md\nWrite the report"
        )
        assert "/Users/me/output.md" in paths

    def test_extracts_reflections_file(self, executor):
        paths = executor._extract_expected_write_file_paths(
            "reflections_file: /tmp/reflections.md"
        )
        assert "/tmp/reflections.md" in paths

    def test_empty_for_no_labels(self, executor):
        assert executor._extract_expected_write_file_paths("Just write something") == set()

    def test_empty_for_none(self, executor):
        assert executor._extract_expected_write_file_paths(None) == set()


class TestExtractExpectedUrlCount:
    def test_pagespeed_with_urls(self, executor):
        count = executor._extract_expected_url_count(
            "Run PageSpeed analysis on https://example.com and https://test.com"
        )
        assert count == 2

    def test_zero_without_pagespeed(self, executor):
        assert executor._extract_expected_url_count(
            "Analyze https://example.com"
        ) == 0

    def test_zero_for_none(self, executor):
        assert executor._extract_expected_url_count(None) == 0


class TestSelfVerificationHeuristics:
    def test_requests_self_verification(self, executor):
        assert executor._task_requests_self_verification_status(
            "Output run_status and verified fields at the end"
        )

    def test_does_not_request_without_both_keywords(self, executor):
        assert not executor._task_requests_self_verification_status(
            "Output run_status at the end"
        )

    def test_false_for_none(self, executor):
        assert not executor._task_requests_self_verification_status(None)

    def test_extract_verified_true(self, executor):
        assert executor._extract_self_reported_verification(
            "VERIFIED: true"
        ) is True

    def test_extract_verified_false(self, executor):
        assert executor._extract_self_reported_verification(
            "VERIFIED: false"
        ) is False

    def test_extract_none_when_absent(self, executor):
        assert executor._extract_self_reported_verification(
            "Task completed successfully."
        ) is None

    def test_last_match_wins(self, executor):
        result = executor._extract_self_reported_verification(
            "VERIFIED: false\n\nAfter fix:\nVERIFIED: true"
        )
        assert result is True


# ── File path helpers ───────────────────────────────────────────────

class TestNormalizeFilePath:
    def test_strips_whitespace_and_quotes(self, executor):
        assert executor._normalize_file_path('  "/tmp/test.md"  ') == "/tmp/test.md"

    def test_returns_none_for_urls(self, executor):
        assert executor._normalize_file_path("https://example.com") is None

    def test_returns_none_for_empty(self, executor):
        assert executor._normalize_file_path("") is None

    def test_returns_none_for_none(self, executor):
        assert executor._normalize_file_path(None) is None


class TestIsTempArtifactPath:
    def test_true_for_margot_task_prefix(self, executor):
        assert executor._is_temp_artifact_path("/tmp/margot-task-abc.md")

    def test_true_for_newsletter_pass(self, executor):
        assert executor._is_temp_artifact_path("/tmp/newsletter-pass1.md")

    def test_true_for_newsletter_final(self, executor):
        assert executor._is_temp_artifact_path("/tmp/newsletter-final-v2.md")

    def test_false_for_non_tmp(self, executor):
        assert not executor._is_temp_artifact_path("/Users/me/output.md")

    def test_false_for_none(self, executor):
        assert not executor._is_temp_artifact_path(None)


# ── Claimed row changes extraction ─────────────────────────────────

class TestExtractClaimedSheetRowChanges:
    def test_parses_severity_lines_with_count(self, executor):
        summary = "- High priority (3)\n- Medium priority (2)"
        assert executor._extract_claimed_sheet_row_changes(summary) == 5

    def test_zero_for_no_severity(self, executor):
        assert executor._extract_claimed_sheet_row_changes(
            "Task completed successfully"
        ) == 0

    def test_zero_for_none(self, executor):
        assert executor._extract_claimed_sheet_row_changes(None) == 0


# ── Summary / note generation ──────────────────────────────────────

class TestAppendVerificationNote:
    def test_appends_note_to_summary(self, executor):
        result = executor._append_verification_note(
            summary="Task done",
            total_writes=3,
            verified_writes=2,
            pending_writes=1,
            read_calls=5,
        )
        assert "Verification:" in result
        assert "writes=3" in result
        assert "verified=2" in result
        assert "pending=1" in result
        assert "reads=5" in result

    def test_failed_flag_appends_marker(self, executor):
        result = executor._append_verification_note(
            summary="Task done",
            total_writes=1,
            verified_writes=0,
            pending_writes=1,
            failed=True,
        )
        assert "(FAILED)" in result

    def test_idempotent_when_already_present(self, executor):
        first = executor._append_verification_note(
            summary="Task done",
            total_writes=1,
            verified_writes=0,
            pending_writes=1,
        )
        second = executor._append_verification_note(
            summary=first,
            total_writes=1,
            verified_writes=0,
            pending_writes=1,
        )
        assert first == second

    def test_includes_docs_slides_when_nonzero(self, executor):
        result = executor._append_verification_note(
            summary="Done",
            total_writes=0,
            verified_writes=0,
            pending_writes=0,
            total_docs_writes=2,
            verified_docs_writes=1,
            pending_docs_writes=1,
            total_slides_writes=1,
            verified_slides_writes=0,
            pending_slides_writes=1,
        )
        assert "docs_writes=2" in result
        assert "slides_writes=1" in result

    def test_includes_url_when_nonzero(self, executor):
        result = executor._append_verification_note(
            summary="Done",
            total_writes=0,
            verified_writes=0,
            pending_writes=0,
            analyzed_url_count=3,
            expected_url_count=5,
        )
        assert "url_expected=5" in result
        assert "url_analyzed=3" in result

    def test_null_summary_handled(self, executor):
        result = executor._append_verification_note(
            summary=None,
            total_writes=0,
            verified_writes=0,
            pending_writes=0,
        )
        assert "Task completed (no output)" in result


class TestAppendEmailVerificationNote:
    def test_appends_email_evidence(self, executor):
        result = executor._append_email_verification_note(
            summary="Report sent",
            expected_send=True,
            email_send_calls=1,
            email_draft_calls=0,
            sent_recipients=["john@example.com"],
            draft_recipients=[],
        )
        assert "Email verification:" in result
        assert "expected_send=true" in result
        assert "sent=1" in result
        assert "john@example.com" in result

    def test_placeholder_flag(self, executor):
        result = executor._append_email_verification_note(
            summary="Done",
            expected_send=True,
            email_send_calls=0,
            email_draft_calls=1,
            sent_recipients=[],
            draft_recipients=["test@example.com"],
            placeholder_found=True,
        )
        assert "placeholder_reference=true" in result

    def test_failed_flag(self, executor):
        result = executor._append_email_verification_note(
            summary="Done",
            expected_send=True,
            email_send_calls=0,
            email_draft_calls=0,
            sent_recipients=[],
            draft_recipients=[],
            failed=True,
        )
        assert "(FAILED)" in result

    def test_idempotent(self, executor):
        first = executor._append_email_verification_note(
            summary="Done",
            expected_send=True,
            email_send_calls=1,
            email_draft_calls=0,
            sent_recipients=[],
            draft_recipients=[],
        )
        second = executor._append_email_verification_note(
            summary=first,
            expected_send=True,
            email_send_calls=1,
            email_draft_calls=0,
            sent_recipients=[],
            draft_recipients=[],
        )
        assert first == second


# ── Verification error retryable ────────────────────────────────────

class TestIsVerificationErrorRetryable:
    def test_spreadsheet_retryable(self, executor):
        assert executor._is_verification_error_retryable(
            "Task completed without read-back verification for one or more "
            "spreadsheet write actions"
        )

    def test_file_write_retryable(self, executor):
        assert executor._is_verification_error_retryable(
            "Task completed without read-back verification for one or more "
            "file write actions"
        )

    def test_email_retryable(self, executor):
        assert executor._is_verification_error_retryable(
            "Task prompt requires sending an email, but no successful "
            "email send tool calls were executed"
        )

    def test_placeholder_retryable(self, executor):
        assert executor._is_verification_error_retryable(
            "Scheduled email content referenced chat context (for example, "
            "'above in chat') instead of a standalone report"
        )

    def test_self_reported_retryable(self, executor):
        assert executor._is_verification_error_retryable(
            "Task self-reported verification failure (VERIFIED: false)"
        )

    def test_no_tools_retryable(self, executor):
        assert executor._is_verification_error_retryable(
            "Task completed without any successful tool execution; cannot "
            "confirm scheduled task work was performed"
        )

    def test_docs_retryable_via_read_back_keyword(self, executor):
        # Docs error message contains "read-back verification" which
        # matches the retryable keyword check — this IS retryable.
        assert executor._is_verification_error_retryable(
            "Task completed without read-back verification for 1 Google Docs "
            "write action(s). Call docs_get_document_structure after every Docs edit."
        )

    def test_url_row_mismatch_retryable_via_spreadsheet_keyword(self, executor):
        # URL/row mismatch message contains "spreadsheet" which matches.
        assert executor._is_verification_error_retryable(
            "Task analyzed 3 URLs but only wrote 1 spreadsheet rows"
        )

    def test_wrong_path_not_retryable(self, executor):
        assert not executor._is_verification_error_retryable(
            "Task did not write to expected target file path(s): /tmp/output.md"
        )

    def test_false_then_true_conflict_retryable_via_keyword(self, executor):
        # Contains "self-reported verification failure" which matches.
        assert executor._is_verification_error_retryable(
            "Task run contained an earlier self-reported verification "
            "failure (VERIFIED: false) before final success"
        )

    def test_destructive_mode_not_retryable(self, executor):
        assert not executor._is_verification_error_retryable(
            "Task used destructive write mode(s) despite non-destructive "
            "update requirements: /tmp/data.md (mode=rewrite)"
        )

    def test_truncation_not_retryable(self, executor):
        assert not executor._is_verification_error_retryable(
            "Task appears to have overwritten/truncated existing entries "
            "despite non-destructive update requirements: /tmp/data.md"
        )


# ── Retry instruction builder ──────────────────────────────────────

class TestBuildVerificationRetryInstruction:
    def test_contains_reset_protocol(self, executor):
        instruction = executor._build_verification_retry_instruction(
            total_writes=2,
            verified_writes=1,
            pending_writes=1,
            rows_written=10,
            analyzed_url_count=0,
            expected_url_count=0,
        )
        assert "RESET protocol" in instruction
        assert "Verification guard failed" in instruction

    def test_contains_observed_state(self, executor):
        instruction = executor._build_verification_retry_instruction(
            total_writes=5,
            verified_writes=3,
            pending_writes=2,
            rows_written=15,
            analyzed_url_count=2,
            expected_url_count=4,
            total_file_writes=1,
            verified_file_writes=0,
            pending_file_writes=1,
            file_read_calls=3,
            successful_tool_calls=10,
            expected_email_send=True,
            email_send_calls=0,
            email_draft_calls=1,
        )
        assert "spreadsheet writes: 5" in instruction
        assert "verified writes: 3" in instruction
        assert "pending writes: 2" in instruction
        assert "rows written: 15" in instruction
        assert "URLs analyzed: 2/4" in instruction
        assert "file writes: 1" in instruction
        assert "expected email send: true" in instruction
        assert "email send calls: 0" in instruction
        assert "email draft calls: 1" in instruction


# ── PageSpeed workflow detection ────────────────────────────────────

class TestPagespeedWorkflowDetection:
    def test_true_for_pagespeed_sheet_workflow(self, executor):
        assert executor._task_looks_like_pagespeed_sheet_workflow(
            "Run PageSpeed via Google API on each URL and write results to spreadsheet"
        )

    def test_false_without_pagespeed(self, executor):
        assert not executor._task_looks_like_pagespeed_sheet_workflow(
            "Write results to spreadsheet using Google API"
        )

    def test_false_for_none(self, executor):
        assert not executor._task_looks_like_pagespeed_sheet_workflow(None)


# ── Sheet row extraction from tool results ──────────────────────────

# ── VerificationState.from_checkpoint ────────────────────────────────

class TestVerificationStateFromCheckpoint:
    def test_empty_checkpoint(self):
        vs = VerificationState.from_checkpoint({})
        assert vs.total_writes == 0
        assert vs.pending_file_paths == []
        assert vs.written_file_paths == set()
        assert vs.email_send_calls == 0
        assert vs.self_verified_false_seen is False

    def test_extracts_spreadsheet_counters(self):
        checkpoint = {
            "sheet_write_verification": {
                "total_writes": 5,
                "verified_writes": 3,
                "pending_writes": 2,
                "read_calls": 10,
                "rows_written": 15,
            }
        }
        vs = VerificationState.from_checkpoint(checkpoint)
        assert vs.total_writes == 5
        assert vs.verified_writes == 3
        assert vs.pending_writes == 2
        assert vs.read_calls == 10
        assert vs.rows_written == 15

    def test_extracts_docs_slides_counters(self):
        checkpoint = {
            "sheet_write_verification": {
                "total_docs_writes": 2,
                "verified_docs_writes": 1,
                "pending_docs_writes": 1,
                "total_slides_writes": 3,
                "verified_slides_writes": 2,
                "pending_slides_writes": 1,
            }
        }
        vs = VerificationState.from_checkpoint(checkpoint)
        assert vs.total_docs_writes == 2
        assert vs.pending_docs_writes == 1
        assert vs.total_slides_writes == 3
        assert vs.pending_slides_writes == 1

    def test_extracts_file_paths(self):
        checkpoint = {
            "sheet_write_verification": {
                "pending_file_paths": ["/tmp/a.md", "/tmp/b.md"],
                "written_file_paths": ["/tmp/a.md"],
                "total_file_writes": 2,
                "verified_file_writes": 1,
                "file_read_calls": 3,
            }
        }
        vs = VerificationState.from_checkpoint(checkpoint)
        assert len(vs.pending_file_paths) == 2
        assert "/tmp/a.md" in vs.written_file_paths
        assert vs.total_file_writes == 2
        assert vs.file_read_calls == 3

    def test_extracts_email_state(self):
        checkpoint = {
            "sheet_write_verification": {
                "email_send_calls": 1,
                "email_draft_calls": 2,
                "sent_email_recipients": ["John@Example.com"],
                "draft_email_recipients": ["Test@Example.com"],
                "email_body_placeholder_hit": True,
            }
        }
        vs = VerificationState.from_checkpoint(checkpoint)
        assert vs.email_send_calls == 1
        assert vs.email_draft_calls == 2
        assert vs.sent_email_recipients == ["john@example.com"]
        assert vs.draft_email_recipients == ["test@example.com"]
        assert vs.email_body_placeholder_hit is True

    def test_normalize_path_callable(self):
        def mock_normalize(path):
            if path == "bad":
                return None
            return path.strip()

        checkpoint = {
            "sheet_write_verification": {
                "pending_file_paths": [" /tmp/a.md ", "bad"],
                "written_file_paths": ["/tmp/a.md", "bad"],
            }
        }
        vs = VerificationState.from_checkpoint(
            checkpoint, normalize_path=mock_normalize
        )
        assert vs.pending_file_paths == ["/tmp/a.md"]
        assert vs.written_file_paths == {"/tmp/a.md"}

    def test_fallback_successful_tool_calls(self):
        checkpoint = {"sheet_write_verification": {}}
        vs = VerificationState.from_checkpoint(
            checkpoint, slice_result={"tool_calls": 7}
        )
        assert vs.successful_tool_calls == 7

    def test_any_workspace_writes_property(self):
        vs = VerificationState(total_writes=1)
        assert vs.any_workspace_writes is True

        vs2 = VerificationState(total_docs_writes=1)
        assert vs2.any_workspace_writes is True

        vs3 = VerificationState()
        assert vs3.any_workspace_writes is False

    def test_file_mode_maps(self):
        checkpoint = {
            "sheet_write_verification": {
                "file_write_mode_by_path": {"/tmp/a.md": "REWRITE"},
                "file_read_size_by_path": {"/tmp/a.md": 5000},
                "file_write_size_by_path": {"/tmp/a.md": 1000},
            }
        }
        vs = VerificationState.from_checkpoint(checkpoint)
        assert vs.file_write_mode_by_path["/tmp/a.md"] == "rewrite"
        assert vs.file_read_size_by_path["/tmp/a.md"] == 5000
        assert vs.file_write_size_by_path["/tmp/a.md"] == 1000


# ── Sheet row extraction from tool results ──────────────────────────

class TestExtractSheetRowsWritten:
    def test_from_updated_rows(self, executor):
        assert executor._extract_sheet_rows_written(
            {"updated_rows": 5}, {}
        ) == 5

    def test_from_values_list(self, executor):
        assert executor._extract_sheet_rows_written(
            {}, {"values": [[1], [2], [3]]}
        ) == 3

    def test_default_to_one(self, executor):
        assert executor._extract_sheet_rows_written({}, {}) == 1
