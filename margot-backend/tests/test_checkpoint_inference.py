"""Tests for TEACH-006: Checkpoint auto-inference from recorded steps."""

import pytest

from app.services.browser_control.recording import infer_checkpoints


class TestSubmitClickDetection:
    """Detect submit-type clicks as checkpoint candidates."""

    def test_submit_button(self):
        steps = [
            {"action": "type", "selector": {"label": "Name"}, "value": "Alice"},
            {"action": "click", "selector": {"text": "Submit", "role": "button"}},
        ]
        cps = infer_checkpoints(steps)
        assert len(cps) == 1
        assert cps[0]["after_step"] == 1
        assert cps[0]["name"] == "submit"
        assert cps[0]["reason"] == "submit_click"

    def test_send_button(self):
        steps = [
            {
                "action": "click",
                "selector": {"text": "Send for 6 Connects", "role": "button"},
            },
        ]
        cps = infer_checkpoints(steps)
        assert len(cps) == 1
        assert cps[0]["name"] == "send_for_6_connects"

    def test_apply_button(self):
        steps = [
            {"action": "click", "selector": {"text": "Apply Now", "role": "button"}},
        ]
        cps = infer_checkpoints(steps)
        assert len(cps) == 1
        assert "apply" in cps[0]["name"]

    def test_continue_button(self):
        steps = [
            {
                "action": "click",
                "selector": {"text": "Continue to next step", "role": "button"},
            },
        ]
        cps = infer_checkpoints(steps)
        assert len(cps) == 1
        assert cps[0]["reason"] == "submit_click"

    def test_no_submit_clicks(self):
        steps = [
            {"action": "click", "selector": {"text": "Options", "role": "button"}},
            {"action": "type", "selector": {"label": "Search"}, "value": "test"},
        ]
        cps = infer_checkpoints(steps)
        assert len(cps) == 0

    def test_multiple_submit_clicks(self):
        steps = [
            {"action": "type", "selector": {"label": "Rate"}, "value": "50"},
            {"action": "click", "selector": {"text": "Continue", "role": "button"}},
            {"action": "type", "selector": {"label": "Cover Letter"}, "value": "..."},
            {
                "action": "click",
                "selector": {"text": "Submit Proposal", "role": "button"},
            },
        ]
        cps = infer_checkpoints(steps)
        assert len(cps) == 2
        assert cps[0]["after_step"] == 1
        assert cps[1]["after_step"] == 3

    def test_aria_label_detection(self):
        steps = [
            {
                "action": "click",
                "selector": {
                    "text": "",
                    "ariaLabel": "Confirm application",
                    "role": "button",
                },
            },
        ]
        cps = infer_checkpoints(steps)
        assert len(cps) == 1
        assert "confirm" in cps[0]["name"]

    def test_submit_role_detection(self):
        steps = [
            {"action": "click", "selector": {"text": "Go", "role": "submit"}},
        ]
        cps = infer_checkpoints(steps)
        assert len(cps) == 1


class TestURLChangeDetection:
    """Detect page-boundary transitions from raw events."""

    def test_url_change_checkpoint(self):
        steps = [
            {"action": "click", "selector": {"text": "Next Page", "role": "link"}},
        ]
        events = [
            {
                "type": "click",
                "selector": {"text": "Next Page"},
                "url": "https://example.com/page1",
            },
            {"type": "navigation", "url": "https://example.com/page2"},
        ]
        cps = infer_checkpoints(steps, events)
        # Should detect the URL change after the click
        url_cps = [c for c in cps if c["reason"] == "url_change"]
        assert len(url_cps) == 1
        assert url_cps[0]["after_step"] == 0

    def test_no_url_change(self):
        steps = [
            {"action": "click", "selector": {"text": "Open", "role": "button"}},
        ]
        events = [
            {
                "type": "click",
                "selector": {"text": "Open"},
                "url": "https://example.com",
            },
        ]
        cps = infer_checkpoints(steps, events)
        assert len(cps) == 0

    def test_no_events_provided(self):
        steps = [
            {"action": "click", "selector": {"text": "Open", "role": "button"}},
        ]
        cps = infer_checkpoints(steps, events=None)
        assert len(cps) == 0


class TestCheckpointNaming:
    """Checkpoint names should be unique and sanitized."""

    def test_unique_names(self):
        steps = [
            {"action": "click", "selector": {"text": "Submit", "role": "button"}},
            {"action": "click", "selector": {"text": "Submit", "role": "button"}},
        ]
        cps = infer_checkpoints(steps)
        assert len(cps) == 2
        names = [c["name"] for c in cps]
        assert len(set(names)) == 2  # All unique
        assert names[0] == "submit"
        assert names[1] == "submit_2"

    def test_special_chars_sanitized(self):
        steps = [
            {
                "action": "click",
                "selector": {"text": "Send for 6 Connects!", "role": "button"},
            },
        ]
        cps = infer_checkpoints(steps)
        name = cps[0]["name"]
        assert "!" not in name
        assert " " not in name

    def test_empty_steps(self):
        cps = infer_checkpoints([])
        assert cps == []


class TestCombinedDetection:
    """Test submit clicks and URL changes together."""

    def test_submit_and_url_change_at_same_step(self):
        steps = [
            {
                "action": "click",
                "selector": {"text": "Submit Application", "role": "button"},
            },
        ]
        events = [
            {
                "type": "click",
                "selector": {"text": "Submit Application"},
                "url": "https://example.com/form",
            },
            {"type": "navigation", "url": "https://example.com/confirmation"},
        ]
        cps = infer_checkpoints(steps, events)
        # Both should be detected (submit click + URL change)
        assert len(cps) == 2
        reasons = {c["reason"] for c in cps}
        assert "submit_click" in reasons
        assert "url_change" in reasons

    def test_sorted_by_step_index(self):
        steps = [
            {"action": "type", "selector": {"label": "Email"}, "value": "a@b.com"},
            {"action": "click", "selector": {"text": "Continue", "role": "button"}},
            {"action": "type", "selector": {"label": "Name"}, "value": "Alice"},
            {"action": "click", "selector": {"text": "Finish", "role": "button"}},
        ]
        cps = infer_checkpoints(steps)
        indices = [c["after_step"] for c in cps]
        assert indices == sorted(indices)


def test_file_upload_checkpoint_reason():
    steps = [
        {
            "action": "upload_file",
            "selector": {"label": "Resume"},
            "value": "{{resume_path}}",
        }
    ]

    cps = infer_checkpoints(steps)

    assert len(cps) == 1
    assert cps[0]["after_step"] == 0
    assert cps[0]["reason"] == "file_upload"
    assert cps[0]["name"] == "resume_attached"
