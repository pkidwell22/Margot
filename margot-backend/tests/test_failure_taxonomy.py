"""
Tests for Browser Failure Taxonomy — LOBSTER2-004.
"""

import json
import logging
import pytest

from app.services.browser_control.failure_taxonomy import (
    FailureCode,
    FailureOrigin,
    RetryClass,
    FailureEnvelope,
    classify_ralph_failure,
    classify_v2_failure,
    detect_form_validation_in_snapshot,
    emit_failure_telemetry,
    _derive_ralph_checkpoint,
    _derive_v2_checkpoint,
)


# ── TestRalphClassification ──────────────────────────────────────────────────

class TestRalphClassification:
    def test_captcha_text_maps_to_captcha_blocked(self):
        env = classify_ralph_failure(
            failure_reason="Blocked by captcha on page",
        )
        assert env.code == FailureCode.captcha_blocked
        assert env.retriable is False
        assert env.retry_class == RetryClass.no_retry
        assert env.failure_origin == FailureOrigin.site_ui

    def test_recaptcha_in_message(self):
        env = classify_ralph_failure(final_message="recaptcha challenge detected")
        assert env.code == FailureCode.captcha_blocked

    def test_login_text_maps_to_auth_required(self):
        env = classify_ralph_failure(
            failure_reason="Please sign in to continue",
        )
        assert env.code == FailureCode.auth_required
        assert env.retriable is False
        assert env.retry_class == RetryClass.no_retry

    def test_sign_in_text_maps_to_auth_required(self):
        env = classify_ralph_failure(
            exit_reason="cannot_complete",
            final_message="The page is showing a sign-in prompt",
        )
        assert env.code == FailureCode.auth_required

    def test_max_iterations_maps_to_navigation_loop(self):
        env = classify_ralph_failure(exit_reason="max_iterations")
        assert env.code == FailureCode.navigation_loop
        assert env.retriable is True
        assert env.failure_origin == FailureOrigin.browser_tool

    def test_connection_error_maps_to_navigation_loop_transport(self):
        env = classify_ralph_failure(
            exit_reason="error",
            failure_reason="Connection timeout to browser",
        )
        assert env.code == FailureCode.navigation_loop
        assert env.failure_origin == FailureOrigin.transport
        assert env.retry_class == RetryClass.reconnect_then_retry

    def test_form_validation_text_maps_to_form_validation_blocked(self):
        env = classify_ralph_failure(
            failure_reason="this field is required and was left empty",
        )
        assert env.code == FailureCode.form_validation_blocked
        assert env.retriable is True

    def test_unknown_text_maps_to_ui_not_found(self):
        env = classify_ralph_failure(
            failure_reason="Something unexpected happened",
        )
        assert env.code == FailureCode.ui_not_found

    def test_empty_inputs_maps_to_ui_not_found(self):
        env = classify_ralph_failure()
        assert env.code == FailureCode.ui_not_found


# ── TestV2Classification ─────────────────────────────────────────────────────

class TestV2Classification:
    def test_captcha_maps_correctly(self):
        env = classify_v2_failure(failure_reason_value="captcha")
        assert env.code == FailureCode.captcha_blocked
        assert env.retriable is False

    def test_login_required_maps_correctly(self):
        env = classify_v2_failure(failure_reason_value="login_required")
        assert env.code == FailureCode.auth_required
        assert env.retriable is False

    def test_permission_denied_maps_correctly(self):
        env = classify_v2_failure(failure_reason_value="permission_denied")
        assert env.code == FailureCode.permission_blocked
        assert env.retriable is False

    def test_rate_limited_maps_to_navigation_loop(self):
        env = classify_v2_failure(failure_reason_value="rate_limited")
        assert env.code == FailureCode.navigation_loop
        assert env.retriable is True
        assert env.retry_class == RetryClass.bounded_retry

    def test_element_not_found_maps_correctly(self):
        env = classify_v2_failure(failure_reason_value="element_not_found")
        assert env.code == FailureCode.ui_not_found

    def test_unknown_maps_to_ui_not_found(self):
        env = classify_v2_failure(failure_reason_value="unknown")
        assert env.code == FailureCode.ui_not_found

    def test_none_maps_to_ui_not_found(self):
        env = classify_v2_failure(failure_reason_value=None)
        assert env.code == FailureCode.ui_not_found

    def test_verification_failed_maps_to_ui_not_found(self):
        env = classify_v2_failure(failure_reason_value="verification_failed")
        assert env.code == FailureCode.ui_not_found
        assert env.failure_origin == FailureOrigin.skill_runtime

    def test_no_state_change_maps_to_navigation_loop(self):
        env = classify_v2_failure(failure_reason_value="no_state_change")
        assert env.code == FailureCode.navigation_loop

    def test_unknown_with_validation_message_maps_to_form_validation(self):
        """V2 classifier scans message when static map yields generic code."""
        env = classify_v2_failure(
            failure_reason_value="unknown",
            message="this field is required, please fix it",
        )
        assert env.code == FailureCode.form_validation_blocked
        assert env.failure_origin == FailureOrigin.site_ui

    def test_unknown_with_validation_in_details_maps_to_form_validation(self):
        env = classify_v2_failure(
            failure_reason_value="unknown",
            details=[
                {"step_id": "s1", "success": False, "failure_reason": "validation error on phone field"},
            ],
        )
        assert env.code == FailureCode.form_validation_blocked

    def test_element_not_found_with_validation_message_maps_to_form_validation(self):
        env = classify_v2_failure(
            failure_reason_value="element_not_found",
            message="please enter a valid email address",
        )
        assert env.code == FailureCode.form_validation_blocked


# ── TestCheckpointDerivation ─────────────────────────────────────────────────

class TestCheckpointDerivation:
    def test_ralph_failed_loop(self):
        details = [
            {"loop": "open_page", "success": True},
            {"loop": "fill_form", "success": False},
        ]
        assert _derive_ralph_checkpoint(details) == "loop:fill_form"

    def test_ralph_empty_details(self):
        assert _derive_ralph_checkpoint([]) == "runtime:finalize"
        assert _derive_ralph_checkpoint(None) == "runtime:finalize"

    def test_ralph_all_success_uses_last(self):
        details = [
            {"loop": "open_page", "success": True},
            {"loop": "submit", "success": True},
        ]
        assert _derive_ralph_checkpoint(details) == "loop:submit"

    def test_ralph_name_fallback(self):
        details = [{"name": "search_loop", "success": False}]
        assert _derive_ralph_checkpoint(details) == "loop:search_loop"

    def test_v2_failed_step(self):
        details = [
            {"step_id": "s1", "success": True},
            {"step_id": "s2", "success": False},
        ]
        assert _derive_v2_checkpoint(details) == "step:s2"

    def test_v2_all_success_uses_last(self):
        details = [
            {"step_id": "s1", "success": True},
            {"step_id": "s3", "success": True},
        ]
        assert _derive_v2_checkpoint(details) == "step:s3"

    def test_v2_empty_details(self):
        assert _derive_v2_checkpoint([]) == "runtime:finalize"
        assert _derive_v2_checkpoint(None) == "runtime:finalize"


# ── TestEnvelopeSerialization ────────────────────────────────────────────────

class TestEnvelopeSerialization:
    def test_to_dict_returns_all_fields(self):
        env = FailureEnvelope(
            code=FailureCode.auth_required,
            retriable=True,
            retry_class=RetryClass.bounded_retry,
            failure_origin=FailureOrigin.site_ui,
            message="Login required.",
            checkpoint="loop:login",
            raw_reason="sign in needed",
        )
        d = env.to_dict()
        assert d["code"] == "auth_required"
        assert d["retriable"] is True
        assert d["retry_class"] == "bounded_retry"
        assert d["failure_origin"] == "site_ui"
        assert d["message"] == "Login required."
        assert d["checkpoint"] == "loop:login"
        assert d["raw_reason"] == "sign in needed"

    def test_to_dict_is_json_serializable(self):
        env = classify_ralph_failure(failure_reason="captcha detected")
        serialized = json.dumps(env.to_dict())
        parsed = json.loads(serialized)
        assert parsed["code"] == "captcha_blocked"

    def test_to_dict_with_none_raw_reason(self):
        env = classify_ralph_failure()
        d = env.to_dict()
        assert d["raw_reason"] is None


# ── TestTelemetryEmission ────────────────────────────────────────────────────

class TestTelemetryEmission:
    def test_emits_structured_log(self, caplog):
        env = classify_ralph_failure(failure_reason="captcha on page")
        with caplog.at_level(logging.INFO, logger="app.services.browser_control.failure_taxonomy"):
            emit_failure_telemetry(
                env,
                runtime="ralph",
                domain="linkedin.com",
                elapsed_seconds=12.345,
            )
        assert len(caplog.records) >= 1
        record = caplog.records[-1]
        assert "[BROWSER_FAILURE]" in record.message
        payload = json.loads(record.message.replace("[BROWSER_FAILURE] ", ""))
        assert payload["event"] == "browser.failure.classified"
        assert payload["runtime"] == "ralph"
        assert payload["domain"] == "linkedin.com"
        assert payload["code"] == "captcha_blocked"
        assert payload["elapsed_seconds"] == 12.35

    def test_emits_with_unknown_domain(self, caplog):
        env = classify_v2_failure(failure_reason_value="unknown")
        with caplog.at_level(logging.INFO, logger="app.services.browser_control.failure_taxonomy"):
            emit_failure_telemetry(env, runtime="browser_v2", domain=None)
        record = caplog.records[-1]
        payload = json.loads(record.message.replace("[BROWSER_FAILURE] ", ""))
        assert payload["domain"] == "unknown"


# ── TestFormValidationDetection ──────────────────────────────────────────────

class TestFormValidationDetection:
    def test_required_field_detected(self):
        assert detect_form_validation_in_snapshot("Error: This field is required") is True

    def test_please_enter_valid_detected(self):
        assert detect_form_validation_in_snapshot(
            "Please enter a valid email address"
        ) is True

    def test_validation_error_detected(self):
        assert detect_form_validation_in_snapshot("Validation error on form") is True

    def test_normal_page_not_detected(self):
        assert detect_form_validation_in_snapshot("Welcome to our homepage!") is False

    def test_empty_string(self):
        assert detect_form_validation_in_snapshot("") is False

    def test_none_input(self):
        assert detect_form_validation_in_snapshot(None) is False
