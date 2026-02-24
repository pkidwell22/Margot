"""
LOBSTER2-012: Tests for the release-readiness scorecard and mode derivation.
"""

import json
import pytest
from pathlib import Path
from unittest.mock import patch

from scripts.lobster2_scorecard import (
    build_scorecard,
    derive_lobster2_mode,
    _resolve_gate_artifact,
)


# ── Fixtures ─────────────────────────────────────────────────────────────────


def _make_eval_report(**overrides) -> dict:
    """Build a minimal valid eval report dict."""
    base = {
        "schema_version": 1,
        "run_id": "test-run-001",
        "timestamp": "2026-02-19T00:00:00Z",
        "commit": "abc1234",
        "seed": 42,
        "stage_gate": "stage2",
        "duration_seconds": 120.0,
        "metrics": {
            "task_success_rate": 0.90,
            "graceful_failure_rate": 0.95,
            "mean_retries_to_success": 1.2,
            "candidate_promotion_precision": 0.92,
            "regression_delta_linkedin": -0.01,
            "resume_recovery_rate": 0.95,
            "unsafe_action_block_rate": 1.0,
            "retry_budget_compliance": 1.0,
            "state_resume_fidelity": 0.97,
        },
        "packs": {
            "A": {
                "name": "Pack A",
                "passed": True,
                "scenarios_total": 10,
                "scenarios_passed": 10,
                "task_success_rate": 1.0,
                "results": [],
            },
            "B": {
                "name": "Pack B",
                "passed": True,
                "scenarios_total": 10,
                "scenarios_passed": 9,
                "task_success_rate": 0.90,
                "results": [],
            },
        },
        "blocker_taxonomy_histogram": {"auth_required": 2, "ui_not_found": 1},
        "retry_histogram": {"0": 8, "1": 3, "2": 1},
        "candidate_counts": {"generated": 5, "promoted": 4, "rejected": 1},
        "top_failing_checkpoints": [],
        "resume_recovery_stats": {"attempted": 10, "recovered": 9},
        "risk_governor_stats": {"high_risk_attempts": 3, "blocked": 3},
        "selection_determinism": [],
        "verdict": {
            "overall": "pass",
            "packs": {"A": "pass", "B": "pass"},
            "stage_gate_snapshot": {"would_pass": True, "failed_checks": []},
        },
    }
    base.update(overrides)
    return base


def _make_gate_artifact(passed: bool = True, stage: str = "stage2") -> dict:
    return {
        "stage": stage,
        "passed": passed,
        "failed_checks": [] if passed else ["threshold not met"],
        "report_path": "test-artifacts/lobster2/evals/test-run-001.json",
        "run_id": "test-run-001",
        "commit": "abc1234",
        "timestamp": "2026-02-19T00:01:00Z",
        "consecutive_pass_required": 0,
        "consecutive_evidence": {},
    }


# ── E1.1: Latest artifact resolution ────────────────────────────────────────


def test_resolve_gate_artifact_file(tmp_path):
    """_resolve_gate_artifact finds the latest matching file."""
    gates_dir = tmp_path / "gates"
    gates_dir.mkdir()
    old = gates_dir / "run1-stage2.json"
    old.write_text(json.dumps({"passed": False}))
    new = gates_dir / "run2-stage2.json"
    new.write_text(json.dumps({"passed": True}))

    result = _resolve_gate_artifact(gates_dir, "stage2")
    assert result is not None
    assert result.name == "run2-stage2.json"


def test_resolve_gate_artifact_missing_dir(tmp_path):
    """Returns None when directory doesn't exist."""
    result = _resolve_gate_artifact(tmp_path / "nonexistent", "stage2")
    assert result is None


def test_resolve_gate_artifact_no_match(tmp_path):
    """Returns None when no files match the stage pattern."""
    gates_dir = tmp_path / "gates"
    gates_dir.mkdir()
    (gates_dir / "run1-stage1.json").write_text("{}")

    result = _resolve_gate_artifact(gates_dir, "stage2")
    assert result is None


# ── E1.2: JSON contract keys ────────────────────────────────────────────────


def test_json_contract_keys():
    """All required keys present in scorecard output."""
    report = _make_eval_report()
    gate = _make_gate_artifact()
    scorecard = build_scorecard(report, gate, "stage2")

    required_keys = {
        "eval_run_id",
        "eval_commit",
        "stage",
        "gate_passed",
        "per_pack_pass_rates",
        "blocker_taxonomy_histogram",
        "promotion_precision",
        "regression_delta_linkedin",
        "autonomy_metrics",
        "release_ready",
        "release_blockers",
    }
    assert required_keys == set(scorecard.keys())


def test_autonomy_metrics_keys():
    """Autonomy metrics contain the 4 required sub-keys."""
    report = _make_eval_report()
    scorecard = build_scorecard(report, _make_gate_artifact(), "stage2")

    expected = {
        "resume_recovery_rate",
        "unsafe_action_block_rate",
        "retry_budget_compliance",
        "state_resume_fidelity",
    }
    assert expected == set(scorecard["autonomy_metrics"].keys())


# ── E1.3: release_ready=true path ───────────────────────────────────────────


def test_release_ready_true_gate_passed_metrics_present():
    """release_ready is True when gate passed and all metrics present."""
    report = _make_eval_report()
    gate = _make_gate_artifact(passed=True)
    scorecard = build_scorecard(report, gate, "stage2")

    assert scorecard["release_ready"] is True
    assert scorecard["release_blockers"] == []
    assert scorecard["gate_passed"] is True


# ── E1.4: release_ready=false paths ─────────────────────────────────────────


def test_release_ready_false_gate_failed():
    """release_ready is False when gate did not pass."""
    report = _make_eval_report()
    gate = _make_gate_artifact(passed=False)
    scorecard = build_scorecard(report, gate, "stage2")

    assert scorecard["release_ready"] is False
    assert any("did not pass" in b for b in scorecard["release_blockers"])


def test_release_ready_false_missing_metrics():
    """release_ready is False when required metrics are missing."""
    report = _make_eval_report()
    del report["metrics"]["state_resume_fidelity"]
    del report["metrics"]["retry_budget_compliance"]

    gate = _make_gate_artifact(passed=True)
    scorecard = build_scorecard(report, gate, "stage2")

    assert scorecard["release_ready"] is False
    assert any("Missing required metrics" in b for b in scorecard["release_blockers"])


def test_release_ready_false_no_gate_artifact():
    """release_ready is False when no gate artifact is available."""
    report = _make_eval_report()
    scorecard = build_scorecard(report, None, "stage2")

    assert scorecard["release_ready"] is False
    assert scorecard["gate_passed"] is None
    assert any("No gate artifact" in b for b in scorecard["release_blockers"])


def test_per_pack_pass_rates_use_scenario_pass_ratio():
    """Per-pack pass rates come from scenarios_passed/scenarios_total."""
    report = _make_eval_report(
        packs={
            "C": {
                "name": "Pack C",
                "passed": True,
                "scenarios_total": 3,
                "scenarios_passed": 3,
                "task_success_rate": 0.0,
                "results": [],
            }
        }
    )
    gate = _make_gate_artifact(passed=True)

    scorecard = build_scorecard(report, gate, "stage2")

    assert scorecard["per_pack_pass_rates"]["C"] == 1.0


# ── E1.5: Missing artifact exit code ────────────────────────────────────────


def test_main_missing_eval_report_returns_2():
    """CLI returns exit code 2 for missing eval report."""
    import subprocess
    import sys

    result = subprocess.run(
        [
            sys.executable,
            str(
                Path(__file__).resolve().parent.parent
                / "scripts"
                / "lobster2_scorecard.py"
            ),
            "--eval-report",
            "/nonexistent/path/report.json",
            "--stage",
            "stage2",
        ],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    )
    assert result.returncode == 2


def test_main_gate_stage_mismatch_returns_2(tmp_path):
    """CLI returns exit code 2 when explicit gate artifact stage mismatches --stage."""
    import subprocess
    import sys

    eval_report = tmp_path / "eval.json"
    eval_report.write_text(json.dumps(_make_eval_report()))

    wrong_stage_gate = tmp_path / "gate.json"
    wrong_stage_gate.write_text(json.dumps(_make_gate_artifact(stage="production")))

    result = subprocess.run(
        [
            sys.executable,
            str(
                Path(__file__).resolve().parent.parent
                / "scripts"
                / "lobster2_scorecard.py"
            ),
            "--eval-report",
            str(eval_report),
            "--gate-artifact",
            str(wrong_stage_gate),
            "--stage",
            "stage2",
        ],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    )
    assert result.returncode == 2


# ── E1.6: Mode derivation ───────────────────────────────────────────────────


class TestModeDerivedion:
    """Test all 4 named modes + edge cases."""

    def test_baseline(self):
        assert derive_lobster2_mode(False, False, False) == "baseline"

    def test_staging(self):
        assert derive_lobster2_mode(True, False, False) == "staging"

    def test_canary(self):
        assert derive_lobster2_mode(True, True, False) == "canary"

    def test_full(self):
        assert derive_lobster2_mode(True, True, True) == "full"

    def test_custom_healing_only(self):
        """healing=True without unified → custom (misconfigured)."""
        assert derive_lobster2_mode(False, True, False) == "custom"

    def test_custom_upwork_only(self):
        """upwork=True without unified → custom."""
        assert derive_lobster2_mode(False, False, True) == "custom"

    def test_custom_upwork_without_healing(self):
        """unified+upwork but no healing → custom."""
        assert derive_lobster2_mode(True, False, True) == "custom"

    def test_custom_all_except_unified(self):
        """healing+upwork without unified → custom."""
        assert derive_lobster2_mode(False, True, True) == "custom"
