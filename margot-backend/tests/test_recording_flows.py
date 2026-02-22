import json

from app.services.browser_control import recording
from app.services.browser_control.skills import recorded_flows
from app.services.browser_control.skills.recorded_flows import (
    select_best_flow,
    SelectionInfo,
)


def test_build_script_from_events_placeholders(monkeypatch):
    monkeypatch.setattr(
        recording,
        "USER_PROFILE",
        {
            "name": "Jane Doe",
            "email": "jane@example.com",
            "phone": "123",
            "location": "Bradenton, Florida",
            "resume_path": "/tmp/resume.pdf",
        },
    )

    events = [
        {
            "type": "input",
            "selector": {"label": "Location (city)"},
            "value": "Bradenton, Florida",
        },
        {"type": "select", "selector": {"label": "Education"}, "value": "Bachelor's"},
        {
            "type": "input",
            "selector": {"label": "Location (city)"},
            "value": "Bradenton, Florida",
        },
    ]

    steps = recording.build_script_from_events(events)

    assert steps[0]["action"] == "type"
    assert steps[0]["value"] == "{{location_city}}"
    assert steps[1]["action"] == "select"


def test_build_script_from_events_file_upload_resume_placeholder(monkeypatch):
    monkeypatch.setattr(
        recording,
        "USER_PROFILE",
        {
            "resume_path": "/Users/test/Documents/resume.pdf",
        },
    )

    events = [
        {
            "type": "file_upload",
            "selector": {"label": "Upload resume"},
            "fileName": "resume.pdf",
        }
    ]

    steps = recording.build_script_from_events(events)

    assert steps[0]["action"] == "upload_file"
    assert steps[0]["value"] == "{{resume_path}}"
    assert steps[0]["file_name"] == "resume.pdf"


def test_build_script_from_events_file_upload_slug_fallback(monkeypatch):
    monkeypatch.setattr(recording, "USER_PROFILE", {"resume_path": ""})

    events = [
        {
            "type": "file_upload",
            "selector": {"label": "Work Sample"},
            "fileName": "sample.pdf",
        }
    ]

    steps = recording.build_script_from_events(events)

    assert steps[0]["action"] == "upload_file"
    assert steps[0]["value"] == "{{work_sample_path}}"


def test_build_script_from_events_file_upload_attach_defaults_resume(monkeypatch):
    monkeypatch.setattr(recording, "USER_PROFILE", {"resume_path": "/tmp/resume.pdf"})

    events = [
        {
            "type": "file_upload",
            "selector": {"label": "Attach file"},
            "fileName": "application.pdf",
        }
    ]

    steps = recording.build_script_from_events(events)

    assert steps[0]["action"] == "upload_file"
    assert steps[0]["value"] == "{{resume_path}}"


def test_update_recorded_flows_content_appends_when_missing():
    content = "Intro text"
    updated = recorded_flows.update_recorded_flows_content(
        content,
        "easy_apply",
        ["Apply to"],
        [{"action": "click", "selector": {"text": "Next"}}],
    )

    assert recorded_flows.SECTION_HEADER in updated
    flows = recorded_flows.parse_recorded_flows_from_text(updated)
    assert "easy_apply" in flows


def test_update_recorded_flows_content_replaces_flow():
    content = (
        "Intro\n\n"
        "## Deterministic Flows (Recorded)\n"
        "```json\n"
        + json.dumps(
            {
                "easy_apply": {"anchors": ["Old"], "steps": []},
                "other": {"anchors": ["Keep"], "steps": []},
            },
            indent=2,
        )
        + "\n```\n\nFooter\n"
    )

    updated = recorded_flows.update_recorded_flows_content(
        content,
        "easy_apply",
        ["Apply to"],
        [{"action": "click", "selector": {"text": "Next"}}],
    )
    flows = recorded_flows.parse_recorded_flows_from_text(updated)
    assert flows["easy_apply"]["anchors"] == ["Apply to"]
    assert "other" in flows


# ---------------------------------------------------------------------------
# BROWSER-018: select_best_flow tests
# ---------------------------------------------------------------------------


def test_select_best_flow_modal_scoped_blocked_without_modal():
    """Modal-scoped flow should NOT be selected when modal_open=False."""
    flows = {
        "easy_apply": {
            "anchors": ["Apply to"],
            "steps": [{"action": "click"}],
            # scope omitted → defaults to "modal"
        }
    }
    result, info = select_best_flow(
        flows, "Apply to Software Engineer", modal_open=False
    )
    assert result is None
    assert info.reason == "scope_blocked"


def test_select_best_flow_page_scoped_no_modal_needed():
    """Page-scoped flow should be selected even when modal_open=False."""
    flows = {
        "navigate_sheet": {
            "anchors": ["Google Sheets"],
            "scope": "page",
            "steps": [{"action": "click"}],
        }
    }
    result, info = select_best_flow(
        flows, "Open Google Sheets document", modal_open=False
    )
    assert result is not None
    name, flow = result
    assert name == "navigate_sheet"
    assert info.reason == "selected"
    assert info.scope == "page"


def test_select_best_flow_best_anchor_count_wins():
    """Flow with more matching anchors should win."""
    flows = {
        "flow_a": {
            "anchors": ["Contact info"],
            "scope": "modal",
            "steps": [],
        },
        "flow_b": {
            "anchors": ["Contact info", "Resume"],
            "scope": "modal",
            "steps": [],
        },
    }
    page = "Contact info\nResume\nFirst name"
    result, info = select_best_flow(flows, page, modal_open=True)
    assert result is not None
    name, _ = result
    assert name == "flow_b"
    assert info.score == 2


def test_select_best_flow_placeholder_anchors_skipped():
    """{{placeholder}} anchors should be skipped; only non-placeholder anchors count."""
    flows = {
        "sheet_flow": {
            "anchors": ["Google Sheets", "{{sheet_name}}"],
            "scope": "page",
            "steps": [],
        }
    }
    result, info = select_best_flow(flows, "Welcome to Google Sheets", modal_open=False)
    assert result is not None
    assert info.matched_anchors == ["Google Sheets"]
    assert info.skipped_anchors == ["{{sheet_name}}"]


def test_select_best_flow_all_placeholders_ineligible():
    """Flow with ONLY placeholder anchors should return None."""
    flows = {
        "sheet_flow": {
            "anchors": ["{{sheet_name}}", "{{sheet_tab}}"],
            "scope": "page",
            "steps": [],
        }
    }
    result, info = select_best_flow(flows, "Some page content", modal_open=False)
    assert result is None
    assert info.reason == "all_placeholders"


def test_select_best_flow_default_scope_is_modal():
    """Flow without a scope field should default to modal behavior."""
    flows = {
        "easy_apply": {
            "anchors": ["Apply to"],
            "steps": [],
            # no "scope" key
        }
    }
    # Should work when modal is open
    result_open, info_open = select_best_flow(
        flows, "Apply to Engineer", modal_open=True
    )
    assert result_open is not None
    assert info_open.scope == "modal"

    # Should not work when modal is closed
    result_closed, info_closed = select_best_flow(
        flows, "Apply to Engineer", modal_open=False
    )
    assert result_closed is None


def test_select_best_flow_no_match_returns_none():
    """When no anchors match the page content, return None."""
    flows = {
        "easy_apply": {
            "anchors": ["Apply to", "Contact info"],
            "scope": "modal",
            "steps": [],
        }
    }
    result, info = select_best_flow(flows, "Totally unrelated page", modal_open=True)
    assert result is None
    assert info.reason == "no_match"


def test_select_best_flow_returns_selection_info():
    """Verify SelectionInfo telemetry payload is correct."""
    flows = {
        "easy_apply": {
            "anchors": ["Apply to", "Contact info", "{{resume_path}}"],
            "scope": "modal",
            "steps": [{"action": "click"}],
        }
    }
    result, info = select_best_flow(
        flows, "Apply to Engineer\nContact info\nResume", modal_open=True
    )
    assert result is not None
    assert isinstance(info, SelectionInfo)
    assert info.flow_name == "easy_apply"
    assert info.score == 2
    assert "Apply to" in info.matched_anchors
    assert "Contact info" in info.matched_anchors
    assert "{{resume_path}}" in info.skipped_anchors
    assert info.scope == "modal"
    assert info.reason == "selected"


# ---------------------------------------------------------------------------
# BROWSER-019: Anchor resolution with resolve_placeholder callback
# ---------------------------------------------------------------------------


def test_select_best_flow_resolves_placeholder_anchors():
    """{{sheet_tab}} resolved to 'February 2026' matches page → flow selected."""
    flows = {
        "sheets_select_tab": {
            "anchors": ["{{sheet_tab}}"],
            "scope": "page",
            "steps": [{"action": "click", "selector": {"text": "tab"}}],
        }
    }

    def resolver(text: str) -> str:
        if text == "{{sheet_tab}}":
            return "February 2026"
        return text

    page = "Google Sheets\nFebruary 2026\nsome data"
    result, info = select_best_flow(
        flows, page, modal_open=False, resolve_placeholder=resolver
    )
    assert result is not None
    name, _ = result
    assert name == "sheets_select_tab"
    assert info.reason == "selected"
    assert info.score == 1  # resolved placeholder counts as matched


def test_select_best_flow_resolved_anchor_no_match():
    """Resolved anchor not present on page → flow not selected."""
    flows = {
        "sheets_select_tab": {
            "anchors": ["{{sheet_tab}}"],
            "scope": "page",
            "steps": [],
        }
    }

    def resolver(text: str) -> str:
        if text == "{{sheet_tab}}":
            return "March 2026"
        return text

    page = "Google Sheets\nFebruary 2026"
    result, info = select_best_flow(
        flows, page, modal_open=False, resolve_placeholder=resolver
    )
    assert result is None


def test_select_best_flow_without_resolver_backward_compat():
    """No resolver → placeholder anchors skipped (existing behavior)."""
    flows = {
        "sheets_select_tab": {
            "anchors": ["{{sheet_tab}}"],
            "scope": "page",
            "steps": [],
        }
    }
    result, info = select_best_flow(flows, "February 2026", modal_open=False)
    assert result is None
    assert info.reason == "all_placeholders"


def test_select_best_flow_mixed_resolved_and_literal_anchors():
    """3 anchors (2 literal + 1 placeholder), all match → score=3."""
    flows = {
        "sheet_flow": {
            "anchors": ["Google Sheets", "Gate Depot", "{{sheet_tab}}"],
            "scope": "page",
            "steps": [],
        }
    }

    def resolver(text: str) -> str:
        if text == "{{sheet_tab}}":
            return "February 2026"
        return text

    page = "Google Sheets - Gate Depot Reports\nFebruary 2026"
    result, info = select_best_flow(
        flows, page, modal_open=False, resolve_placeholder=resolver
    )
    assert result is not None
    assert info.score == 3


# ---------------------------------------------------------------------------
# BROWSER-020: Order tiebreaking tests
# ---------------------------------------------------------------------------


def test_select_best_flow_order_tiebreaks_equal_anchors():
    """When anchor counts tie, lower `order` wins."""
    flows = {
        "flow_late": {
            "anchors": ["Google Sheets"],
            "scope": "page",
            "order": 3,
            "steps": [],
        },
        "flow_early": {
            "anchors": ["Google Sheets"],
            "scope": "page",
            "order": 1,
            "steps": [],
        },
    }
    result, info = select_best_flow(
        flows, "Google Sheets landing page", modal_open=False
    )
    assert result is not None
    name, _ = result
    assert name == "flow_early"
    assert info.order == 1


def test_select_best_flow_anchor_count_beats_order():
    """More anchors still beats lower order."""
    flows = {
        "flow_early": {
            "anchors": ["Google Sheets"],
            "scope": "page",
            "order": 1,
            "steps": [],
        },
        "flow_late": {
            "anchors": ["Google Sheets", "Recent spreadsheets"],
            "scope": "page",
            "order": 3,
            "steps": [],
        },
    }
    page = "Google Sheets\nRecent spreadsheets"
    result, info = select_best_flow(flows, page, modal_open=False)
    assert result is not None
    name, _ = result
    assert name == "flow_late"
    assert info.score == 2


def test_select_best_flow_default_order_is_999():
    """Flows without `order` default to 999."""
    flows = {
        "no_order": {
            "anchors": ["Page content"],
            "scope": "page",
            "steps": [],
        }
    }
    result, info = select_best_flow(flows, "Page content here", modal_open=False)
    assert result is not None
    assert info.order == 999


def test_select_best_flow_resolved_anchor_normalization():
    """Resolved placeholder with extra whitespace/case still matches via _normalize."""
    flows = {
        "sheet_flow": {
            "anchors": ["{{sheet_tab}}"],
            "scope": "page",
            "steps": [],
        }
    }

    def resolver(text: str) -> str:
        if text == "{{sheet_tab}}":
            return "  February  2026 "
        return text

    page = "Tab: february 2026"
    result, info = select_best_flow(
        flows, page, modal_open=False, resolve_placeholder=resolver
    )
    assert result is not None
    assert info.reason == "selected"
