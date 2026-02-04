import pytest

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
