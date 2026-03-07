from app.workers.task_executor import TaskExecutor


def test_extract_task_tags_from_dict_and_json_string() -> None:
    executor = TaskExecutor()

    assert executor._extract_task_tags({"tags": [" Email ", "gmail", "EMAIL"]}) == [
        "email",
        "gmail",
    ]
    assert executor._extract_task_tags('{"tags": ["newsletter", "Email"]}') == [
        "newsletter",
        "email",
    ]


def test_derive_automatic_task_tags_from_email_address() -> None:
    executor = TaskExecutor()

    tags = executor._derive_automatic_task_tags(
        prompt="Send this weekly report to John@gmail.com",
        task_name="Weekly report email",
    )

    assert "email" in tags
    assert "gmail" in tags


def test_derive_automatic_task_tags_without_email_address() -> None:
    executor = TaskExecutor()

    tags = executor._derive_automatic_task_tags(
        prompt="Summarize website traffic trends for last month",
        task_description="No outbound communication",
    )

    assert tags == []


def test_build_execution_run_diagnostics_includes_skill_data() -> None:
    executor = TaskExecutor()

    diagnostics = executor._build_execution_run_diagnostics(
        execution_id="exec-123",
        status="ok",
        duration_ms=1234,
        tool_calls=7,
        iterations=4,
        skill_diagnostics={
            "task_tags": ["newsletter", "email"],
            "auto_derived_tags": ["email", "gmail"],
            "injected_skills": ["email-compose"],
            "available_skills": ["research-synthesis"],
            "skill_context_chars": 2048,
        },
    )

    assert diagnostics["execution_id"] == "exec-123"
    assert diagnostics["status"] == "ok"
    assert diagnostics["duration_ms"] == 1234
    assert diagnostics["tool_calls"] == 7
    assert diagnostics["iterations"] == 4
    assert diagnostics["auto_derived_tags"] == ["email", "gmail"]
    assert diagnostics["injected_skills"] == ["email-compose"]


def test_task_requires_email_send_true_with_address() -> None:
    executor = TaskExecutor()

    prompt = "After generating the digest, send email to analyst@example.com with the report."
    assert executor._task_requires_email_send(prompt) is True


def test_task_requires_email_send_false_for_draft_only() -> None:
    executor = TaskExecutor()

    prompt = "Create a draft for analyst@example.com with today's report."
    assert executor._task_requires_email_send(prompt) is False


def test_task_requires_email_send_false_for_non_email_send_target() -> None:
    executor = TaskExecutor()

    prompt = (
        "After compiling the metrics, send to Google Sheets and include "
        "analyst@example.com as the escalation contact."
    )
    assert executor._task_requires_email_send(prompt) is False


def test_email_body_placeholder_detection() -> None:
    executor = TaskExecutor()

    assert (
        executor._email_body_references_chat_context(
            "See above in chat for full report"
        )
        is True
    )
    assert (
        executor._email_body_references_chat_context(
            "Attached below is a full standalone report"
        )
        is False
    )


def test_build_verification_retry_instruction_includes_email_state() -> None:
    executor = TaskExecutor()

    message = executor._build_verification_retry_instruction(
        total_writes=1,
        verified_writes=1,
        pending_writes=0,
        rows_written=1,
        analyzed_url_count=1,
        expected_url_count=1,
        total_file_writes=0,
        verified_file_writes=0,
        pending_file_writes=0,
        file_read_calls=0,
        successful_tool_calls=2,
        expected_email_send=True,
        email_send_calls=0,
        email_draft_calls=1,
    )

    assert "expected email send: true" in message
    assert "email send calls: 0" in message
    assert "email draft calls: 1" in message
    assert "use a send tool" in message


def test_verification_error_retryable_for_email_failures() -> None:
    executor = TaskExecutor()

    assert executor._is_verification_error_retryable(
        "Task prompt requires sending an email, but no successful email send tool calls were executed"
    )
    assert executor._is_verification_error_retryable(
        "Scheduled email content referenced chat context"
    )


def test_normalize_email_tool_arguments_forces_markdown_autoformat() -> None:
    executor = TaskExecutor()

    normalized = executor._normalize_email_tool_arguments(
        tool_name="gcloud_gmail_send_message",
        arguments={
            "to": ["analyst@example.com"],
            "subject": "Daily Brief",
            "body": "# Daily Brief\n\n- Item 1\n- Item 2",
            "is_html": True,
        },
    )

    assert normalized["is_html"] is False
    assert "auto_format" not in normalized


def test_normalize_email_tool_arguments_preserves_real_html() -> None:
    executor = TaskExecutor()

    normalized = executor._normalize_email_tool_arguments(
        tool_name="gcloud_gmail_send_message",
        arguments={
            "to": ["analyst@example.com"],
            "subject": "Daily Brief",
            "body": "<html><body><h1>Daily Brief</h1><p>Item 1</p></body></html>",
            "is_html": True,
        },
    )

    assert normalized["is_html"] is True
    assert "auto_format" not in normalized


def test_normalize_email_tool_arguments_extracts_markdown_from_html_wrapper() -> None:
    executor = TaskExecutor()

    wrapped_markdown = """<!DOCTYPE html>
<html>
<head><style>body { font-family: Arial; }</style></head>
<body>
# US-Iran Conflict Briefing

## Executive Summary
- **Khamenei Confirmed Dead**
</body>
</html>"""

    normalized = executor._normalize_email_tool_arguments(
        tool_name="gcloud_gmail_send_message",
        arguments={
            "to": ["analyst@example.com"],
            "subject": "Daily Brief",
            "body": wrapped_markdown,
            "is_html": True,
        },
    )

    assert normalized["is_html"] is False
    assert normalized["body"].startswith("# US-Iran Conflict Briefing")
    assert "<style>" not in normalized["body"]


def test_normalize_email_tool_arguments_decodes_escaped_newlines() -> None:
    executor = TaskExecutor()

    normalized = executor._normalize_email_tool_arguments(
        tool_name="gcloud_gmail_send_message",
        arguments={
            "to": ["analyst@example.com"],
            "subject": "Daily Brief",
            "body": "# Daily Brief\\n\\n## Highlights\\n- Item 1\\n- Item 2",
            "is_html": False,
        },
    )

    assert "\\n" not in normalized["body"]
    assert "\n\n" in normalized["body"]


def test_normalize_email_tool_arguments_forces_markdown_for_hybrid_content() -> None:
    executor = TaskExecutor()

    normalized = executor._normalize_email_tool_arguments(
        tool_name="gcloud_gmail_send_message",
        arguments={
            "to": ["analyst@example.com"],
            "subject": "Daily Brief",
            "body": "## Executive Summary\\n\\n<strong>Key update:</strong> Escalation continues.<br>\\n- Item 1",
            "is_html": True,
        },
    )

    assert normalized["is_html"] is False


def test_normalize_email_tool_arguments_preserves_structured_html_fragment() -> None:
    executor = TaskExecutor()

    normalized = executor._normalize_email_tool_arguments(
        tool_name="gcloud_gmail_send_message",
        arguments={
            "to": ["analyst@example.com"],
            "subject": "Daily Brief",
            "body": "<div><h2>Daily Brief</h2><p>Item 1</p><ul><li>A</li><li>B</li></ul></div>",
            "is_html": True,
        },
    )

    assert normalized["is_html"] is True


def test_result_content_indicates_tool_failure_for_error_text() -> None:
    executor = TaskExecutor()

    assert executor._result_content_indicates_tool_failure("Error: Path not allowed")
    assert executor._result_content_indicates_tool_failure(
        '{"success": false, "error": "boom"}'
    )
    assert not executor._result_content_indicates_tool_failure(
        "SEARCH COMPLETED SUCCESSFULLY"
    )


def test_derive_automatic_task_tags_newsletter_synonyms_with_delivery() -> None:
    executor = TaskExecutor()

    for phrase in [
        "Send a roundup to analyst@example.com",
        "Email the news summary to the team",
        "Draft a top stories digest and send it",
    ]:
        tags = executor._derive_automatic_task_tags(prompt=phrase)
        assert "newsletter" in tags, f"Expected 'newsletter' tag for: {phrase}"


def test_derive_automatic_task_tags_newsletter_synonyms_without_delivery() -> None:
    executor = TaskExecutor()

    for phrase in [
        "Save top stories to Google Sheets",
        "Compile a roundup and store in Drive",
        "Write a news summary to the database",
        "Save top stories to Google Sheets and include analyst@example.com as escalation contact.",
        "Compile roundup into Drive folder; contact analyst@example.com if blocked.",
    ]:
        tags = executor._derive_automatic_task_tags(prompt=phrase)
        assert "newsletter" not in tags, f"Unexpected 'newsletter' tag for: {phrase}"


def test_derive_automatic_task_tags_no_false_positives_for_synonyms() -> None:
    executor = TaskExecutor()

    for phrase in [
        "Summarize website traffic trends",
        "Get the latest news from CNN",
        "Find stories about AI progress",
        "Send the analytics report to analyst@example.com",
    ]:
        tags = executor._derive_automatic_task_tags(prompt=phrase)
        assert "newsletter" not in tags, f"Unexpected 'newsletter' tag for: {phrase}"


def test_derive_automatic_task_tags_known_tags_not_duplicated() -> None:
    executor = TaskExecutor()

    for phrase in [
        "Send the daily briefing to analyst@example.com",
        "Email the digest to analyst@example.com",
    ]:
        tags = executor._derive_automatic_task_tags(prompt=phrase)
        assert "email" in tags
        assert "gmail" in tags
        assert "newsletter" not in tags, (
            f"'briefing'/'digest' should match via skill selector, not auto-tag: {phrase}"
        )


def test_result_content_indicates_tool_failure_ignores_metric_prefixes() -> None:
    executor = TaskExecutor()

    assert not executor._result_content_indicates_tool_failure("Error count: 5")
    assert not executor._result_content_indicates_tool_failure("Failed requests: 127")
