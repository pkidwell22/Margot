import json

from app.services.browser_control import recording
from app.services.browser_control.skills import recorded_flows


def test_build_script_from_events_placeholders(monkeypatch):
    monkeypatch.setattr(recording, "USER_PROFILE", {
        "name": "Jane Doe",
        "email": "jane@example.com",
        "phone": "123",
        "location": "Bradenton, Florida",
        "resume_path": "/tmp/resume.pdf"
    })

    events = [
        {
            "type": "input",
            "selector": {"label": "Location (city)"},
            "value": "Bradenton, Florida"
        },
        {
            "type": "select",
            "selector": {"label": "Education"},
            "value": "Bachelor's"
        },
        {
            "type": "input",
            "selector": {"label": "Location (city)"},
            "value": "Bradenton, Florida"
        }
    ]

    steps = recording.build_script_from_events(events)

    assert steps[0]["action"] == "type"
    assert steps[0]["value"] == "{{location_city}}"
    assert steps[1]["action"] == "select"


def test_update_recorded_flows_content_appends_when_missing():
    content = "Intro text"
    updated = recorded_flows.update_recorded_flows_content(
        content,
        "easy_apply",
        ["Apply to"],
        [{"action": "click", "selector": {"text": "Next"}}]
    )

    assert recorded_flows.SECTION_HEADER in updated
    flows = recorded_flows.parse_recorded_flows_from_text(updated)
    assert "easy_apply" in flows


def test_update_recorded_flows_content_replaces_flow():
    content = (
        "Intro\n\n"
        "## Deterministic Flows (Recorded)\n"
        "```json\n"
        + json.dumps({
            "easy_apply": {"anchors": ["Old"], "steps": []},
            "other": {"anchors": ["Keep"], "steps": []}
        }, indent=2)
        + "\n```\n\nFooter\n"
    )

    updated = recorded_flows.update_recorded_flows_content(
        content,
        "easy_apply",
        ["Apply to"],
        [{"action": "click", "selector": {"text": "Next"}}]
    )
    flows = recorded_flows.parse_recorded_flows_from_text(updated)
    assert flows["easy_apply"]["anchors"] == ["Apply to"]
    assert "other" in flows
