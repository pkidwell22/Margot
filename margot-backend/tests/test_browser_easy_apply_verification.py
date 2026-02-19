import pytest
from unittest.mock import AsyncMock

from app.services.browser_control.verification import ActionVerifier


@pytest.mark.asyncio
async def test_easy_apply_click_fails_without_dialog(monkeypatch):
    verifier = ActionVerifier(playwright_client=None)

    before_state = {
        "url": "https://www.linkedin.com/jobs/",
        "snapshot": "LinkedIn Jobs page",
        "snapshot_hash": "aaa",
        "tab_count": 1,
    }
    after_state = {
        "url": "https://www.linkedin.com/jobs/",
        "snapshot": "LinkedIn Jobs page with no dialog",
        "snapshot_hash": "bbb",
        "tab_count": 1,
    }

    async def fake_capture_state():
        return after_state

    monkeypatch.setattr(verifier, "capture_state", fake_capture_state)

    result = await verifier.verify_action(
        action_type="browser_click",
        params={"element": "Easy Apply"},
        state_before=before_state,
    )

    assert result["verified"] is False
    assert "no apply dialog" in result["details"].lower()


@pytest.mark.asyncio
async def test_easy_apply_click_passes_with_dialog(monkeypatch):
    verifier = ActionVerifier(playwright_client=None)

    before_state = {
        "url": "https://www.linkedin.com/jobs/",
        "snapshot": "LinkedIn Jobs page",
        "snapshot_hash": "aaa",
        "tab_count": 1,
    }
    after_state = {
        "url": "https://www.linkedin.com/jobs/",
        "snapshot": 'dialog "Apply to Company" and application progress',
        "snapshot_hash": "bbb",
        "tab_count": 1,
    }

    async def fake_capture_state():
        return after_state

    monkeypatch.setattr(verifier, "capture_state", fake_capture_state)

    result = await verifier.verify_action(
        action_type="browser_click",
        params={"element": "Easy Apply"},
        state_before=before_state,
    )

    assert result["verified"] is True


@pytest.mark.asyncio
async def test_trusted_click_switches_to_new_tab(monkeypatch):
    verifier = ActionVerifier(playwright_client=None)

    before_state = {
        "url": "https://drive.google.com/drive/my-drive",
        "snapshot": "Drive list",
        "snapshot_hash": "aaa",
        "tab_count": 1,
    }

    monkeypatch.setattr(
        verifier,
        "_maybe_switch_to_new_tab",
        AsyncMock(
            return_value=(True, 2, "https://docs.google.com/spreadsheets/d/123/edit")
        ),
    )

    result = await verifier.verify_action(
        action_type="browser_click",
        params={"element": "Gate Depot Reports"},
        state_before=before_state,
    )

    assert result["verified"] is True
    assert result["assumed"] is True
    assert result["changed"] is True
    assert "new tab" in result["details"].lower()
    assert result["new_url"].startswith("https://docs.google.com")


@pytest.mark.asyncio
async def test_trusted_click_without_new_tab_stays_assumed(monkeypatch):
    verifier = ActionVerifier(playwright_client=None)

    before_state = {
        "url": "https://drive.google.com/drive/my-drive",
        "snapshot": "Drive list",
        "snapshot_hash": "aaa",
        "tab_count": 1,
    }

    monkeypatch.setattr(
        verifier,
        "_maybe_switch_to_new_tab",
        AsyncMock(return_value=(False, 1, "https://drive.google.com/drive/my-drive")),
    )

    result = await verifier.verify_action(
        action_type="browser_click",
        params={"element": "My Drive"},
        state_before=before_state,
    )

    assert result["verified"] is True
    assert result["assumed"] is True
    assert result["changed"] is False


# ── LOBSTER2-004: Form Validation Detection ──────────────────────────────────


class TestFormValidationDetection:
    """Tests for ActionVerifier.detect_form_validation()."""

    def test_required_field_positive(self):
        assert ActionVerifier.detect_form_validation(
            "Error: This field is required"
        ) is True

    def test_please_enter_valid_positive(self):
        assert ActionVerifier.detect_form_validation(
            "Please enter a valid phone number"
        ) is True

    def test_validation_error_positive(self):
        assert ActionVerifier.detect_form_validation(
            "Validation error: name cannot be empty"
        ) is True

    def test_normal_page_negative(self):
        assert ActionVerifier.detect_form_validation(
            "Welcome to LinkedIn Jobs"
        ) is False

    def test_empty_string_negative(self):
        assert ActionVerifier.detect_form_validation("") is False

    def test_none_negative(self):
        assert ActionVerifier.detect_form_validation(None) is False
