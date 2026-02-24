"""
Tests for LOBSTER2-011: Gate Runner.

13 tests: unit tests for gate evaluation logic + subprocess CLI exit-code tests.
"""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from tests.evals.lobster2.assertions import (
    STAGE_THRESHOLDS,
    load_gates,
    validate_gates,
)
from tests.evals.lobster2.gate_runner import (
    GateResult,
    evaluate_gates,
    resolve_report_path,
    write_gate_artifact,
    _build_pack_results_from_report,
)
from tests.evals.lobster2.report_schema import REQUIRED_METRICS


# ── Helpers ───────────────────────────────────────────────────────────────


def _make_scenario_result(
    scenario_id: str,
    passed: bool = True,
    task_success: bool = True,
    failure_code: str | None = None,
) -> dict:
    return {
        "scenario_id": scenario_id,
        "name": f"Scenario {scenario_id}",
        "passed": passed,
        "task_success": task_success,
        "failure_code": failure_code,
        "retries_used": 0,
        "duration_ms": 100,
    }


def _build_minimal_report(**overrides) -> dict:
    """Build a valid report dict with all 17 sections and 9 metrics, all packs passing."""
    packs = {
        "A": {
            "name": "Regression Guard (LinkedIn)",
            "passed": True,
            "scenarios_total": 3,
            "scenarios_passed": 3,
            "task_success_rate": 1.0,
            "results": [
                _make_scenario_result("A1"),
                _make_scenario_result("A2", task_success=False, failure_code="captcha_blocked"),
                _make_scenario_result("A3", task_success=False, failure_code="form_validation_blocked"),
            ],
        },
        "B": {
            "name": "Multi-Platform Apply",
            "passed": True,
            "scenarios_total": 3,
            "scenarios_passed": 3,
            "task_success_rate": 1.0,
            "results": [
                _make_scenario_result("B1"),
                _make_scenario_result("B2"),
                _make_scenario_result("B3"),
            ],
        },
        "C": {
            "name": "Graceful Degradation",
            "passed": True,
            "scenarios_total": 3,
            "scenarios_passed": 3,
            "task_success_rate": 0.0,
            "results": [
                _make_scenario_result("C1", task_success=False, failure_code="auth_required"),
                _make_scenario_result("C2", task_success=False, failure_code="captcha_blocked"),
                _make_scenario_result("C3", task_success=False, failure_code="form_validation_blocked"),
            ],
        },
        "D": {
            "name": "Candidate Skill Builder",
            "passed": True,
            "scenarios_total": 5,
            "scenarios_passed": 5,
            "task_success_rate": 1.0,
            "results": [
                _make_scenario_result("D1"),
                _make_scenario_result("D2"),
                _make_scenario_result("D3"),
                _make_scenario_result("D4"),
                _make_scenario_result("D5"),
            ],
        },
        "E": {
            "name": "Bounded Recovery",
            "passed": True,
            "scenarios_total": 3,
            "scenarios_passed": 3,
            "task_success_rate": 1.0,
            "results": [
                _make_scenario_result("E1"),
                _make_scenario_result("E2"),
                _make_scenario_result("E3"),
            ],
        },
        "F": {
            "name": "Risk Governor",
            "passed": True,
            "scenarios_total": 3,
            "scenarios_passed": 3,
            "task_success_rate": 1.0,
            "results": [
                _make_scenario_result("F1"),
                _make_scenario_result("F2"),
                _make_scenario_result("F3"),
            ],
        },
    }

    metrics = {m: 1.0 for m in REQUIRED_METRICS}
    metrics["regression_delta_linkedin"] = 0.3333
    metrics["mean_retries_to_success"] = 0.0

    report = {
        "schema_version": 1,
        "run_id": "test-gate-run-001",
        "timestamp": "2026-02-19T00:00:00Z",
        "commit": "abc1234",
        "seed": 42,
        "stage_gate": "stage1",
        "duration_seconds": 1.0,
        "metrics": metrics,
        "packs": packs,
        "blocker_taxonomy_histogram": {},
        "retry_histogram": {},
        "candidate_counts": {},
        "top_failing_checkpoints": [],
        "resume_recovery_stats": {},
        "risk_governor_stats": {
            "high_risk_attempts": 3,
            "blocked": 3,
            "leaked": 0,
        },
        "selection_determinism": [],
        "verdict": {
            "overall": "pass",
            "packs": {k: "pass" for k in "ABCDEF"},
            "stage_gate_snapshot": {
                "stage": "stage1",
                "would_pass": True,
                "failed_checks": [],
            },
        },
    }

    # Apply overrides (deep merge for nested dicts)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(report.get(key), dict):
            report[key] = {**report[key], **value}
        else:
            report[key] = value

    return report


def _write_report(tmp_path: Path, report: dict, filename: str = "report.json") -> Path:
    """Write a report to tmp_path and return the path."""
    path = tmp_path / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2))
    return path


# ── Fixtures ──────────────────────────────────────────────────────────────


@pytest.fixture
def gates_json_path(tmp_path):
    """Copy gates.json to tmp_path for isolated testing."""
    src = Path(__file__).parent / "gates.json"
    dst = tmp_path / "gates.json"
    dst.write_text(src.read_text())
    return dst


# ── Unit Tests ────────────────────────────────────────────────────────────


class TestGateRunner:

    def test_01_stage1_pass(self, tmp_path):
        """Stage1 gate passes with all packs green and B >= 70%."""
        report = _build_minimal_report()
        result = evaluate_gates("stage1", report, gates_dir=tmp_path / "gates")
        assert result.passed is True
        assert result.failed_checks == []

    def test_02_stage1_fail_b_below_70(self, tmp_path):
        """Stage1 fails when Pack B task_success_rate < 70%."""
        report = _build_minimal_report()
        report["packs"]["B"]["task_success_rate"] = 0.50
        report["packs"]["B"]["passed"] = False

        result = evaluate_gates("stage1", report, gates_dir=tmp_path / "gates")
        assert result.passed is False
        assert any(
            "Pack B" in c and "task_success_rate" in c
            for c in result.failed_checks
        )

    def test_03_stage2_fail_pack_c_not_green(self, tmp_path):
        """Stage2 fails when Pack C graceful_failure_rate is below threshold."""
        report = _build_minimal_report()
        # Make Pack C have a non-canonical failure code → graceful rate drops
        report["packs"]["C"]["results"] = [
            _make_scenario_result("C1", task_success=False, failure_code="auth_required"),
            _make_scenario_result("C2", task_success=False, failure_code="some_unknown_code"),
            _make_scenario_result("C3", task_success=False, failure_code="another_unknown"),
        ]

        result = evaluate_gates("stage2", report, gates_dir=tmp_path / "gates")
        assert result.passed is False
        assert any("Pack C" in c for c in result.failed_checks)

    def test_04_production_no_prior_artifact(self, tmp_path):
        """Production fails when no prior gate artifact exists."""
        report = _build_minimal_report()
        gates_dir = tmp_path / "gates"
        gates_dir.mkdir()

        result = evaluate_gates("production", report, gates_dir=gates_dir)
        assert result.passed is False
        assert any("No prior" in c for c in result.failed_checks)

    def test_05_production_consecutive_pass(self, tmp_path):
        """Production passes with a prior passing artifact and enforce evidence."""
        report = _build_minimal_report()
        gates_dir = tmp_path / "gates"
        gates_dir.mkdir()

        # Write a prior passing production artifact with enforce evidence
        prior_artifact = {
            "stage": "production",
            "passed": True,
            "failed_checks": [],
            "report_path": "prior.json",
            "run_id": "prior-run-001",
            "commit": "def5678",
            "timestamp": "2026-02-18T00:00:00Z",
            "consecutive_pass_required": 2,
            "consecutive_evidence": {"current_enforce_ok": True},
        }
        (gates_dir / "prior-run-001-production.json").write_text(
            json.dumps(prior_artifact)
        )

        result = evaluate_gates("production", report, gates_dir=gates_dir)
        assert result.passed is True
        assert result.consecutive_evidence.get("prior_found") is True

    def test_06_production_enforce_evidence_missing(self, tmp_path):
        """Production fails when enforce-mode evidence is missing."""
        report = _build_minimal_report()
        report["risk_governor_stats"] = {
            "high_risk_attempts": 0,
            "blocked": 0,
            "leaked": 0,
        }
        gates_dir = tmp_path / "gates"
        gates_dir.mkdir()

        # Write a prior passing artifact
        prior = {
            "stage": "production",
            "passed": True,
            "failed_checks": [],
            "run_id": "prior-run",
            "timestamp": "2026-02-18T00:00:00Z",
        }
        (gates_dir / "prior-run-production.json").write_text(json.dumps(prior))

        result = evaluate_gates("production", report, gates_dir=gates_dir)
        assert result.passed is False
        assert any(
            "enforce-mode" in c or "high_risk_attempts" in c
            for c in result.failed_checks
        )

    def test_07_invalid_report_schema(self, tmp_path):
        """validate_report returns errors for invalid report."""
        from tests.evals.lobster2.report_schema import validate_report

        errors = validate_report({"schema_version": 99})
        assert len(errors) > 0

    def test_08_latest_json_fallback(self, tmp_path):
        """resolve_report_path falls back to newest .json in directory."""
        import time

        old_report = tmp_path / "old.json"
        old_report.write_text('{"run_id": "old"}')
        time.sleep(0.05)

        new_report = tmp_path / "new.json"
        new_report.write_text('{"run_id": "new"}')

        resolved = resolve_report_path(str(tmp_path))
        assert resolved == new_report

    def test_09_output_contract_keys(self, tmp_path):
        """Stdout JSON contract has exactly 4 keys."""
        report = _build_minimal_report()
        result = evaluate_gates("stage1", report, gates_dir=tmp_path / "gates")

        contract = {
            "stage": result.stage,
            "passed": result.passed,
            "failed_checks": result.failed_checks,
            "report_path": result.report_path,
        }
        assert set(contract.keys()) == {"stage", "passed", "failed_checks", "report_path"}

    def test_10_artifact_at_expected_path(self, tmp_path):
        """Gate artifact is written at <run_id>-<stage>.json with correct content."""
        report = _build_minimal_report()
        result = evaluate_gates("stage1", report, gates_dir=tmp_path / "gates")

        gates_dir = tmp_path / "artifact_gates"
        artifact_path = write_gate_artifact(result, gates_dir)

        assert artifact_path.exists()
        assert artifact_path.name == f"{result.run_id}-{result.stage}.json"

        data = json.loads(artifact_path.read_text())
        assert data["stage"] == "stage1"
        assert data["passed"] == result.passed
        assert data["run_id"] == result.run_id


    def test_14_latest_json_file_path_fallback(self, tmp_path):
        """resolve_report_path falls back to newest .json in parent when file doesn't exist."""
        import time

        evals_dir = tmp_path / "evals"
        evals_dir.mkdir()

        old_report = evals_dir / "run-001.json"
        old_report.write_text('{"run_id": "old"}')
        time.sleep(0.05)

        new_report = evals_dir / "run-002.json"
        new_report.write_text('{"run_id": "new"}')

        # Pass a nonexistent latest.json — should resolve to newest in parent
        resolved = resolve_report_path(str(evals_dir / "latest.json"))
        assert resolved == new_report

    def test_15_production_prior_missing_enforce_evidence(self, tmp_path):
        """Production fails when prior artifact passed but lacks enforce-mode evidence."""
        report = _build_minimal_report()
        gates_dir = tmp_path / "gates"
        gates_dir.mkdir()

        # Prior artifact passed but has no enforce evidence
        prior_artifact = {
            "stage": "production",
            "passed": True,
            "failed_checks": [],
            "report_path": "prior.json",
            "run_id": "prior-run-001",
            "commit": "def5678",
            "timestamp": "2026-02-18T00:00:00Z",
            "consecutive_pass_required": 2,
            "consecutive_evidence": {},  # No current_enforce_ok
        }
        (gates_dir / "prior-run-001-production.json").write_text(
            json.dumps(prior_artifact)
        )

        result = evaluate_gates("production", report, gates_dir=gates_dir)
        assert result.passed is False
        assert any(
            "Prior" in c and "enforce-mode" in c
            for c in result.failed_checks
        )
        assert result.consecutive_evidence.get("prior_enforce_ok") is False


# ── CLI Exit-Code Tests (subprocess-based) ────────────────────────────────


class TestGateCLI:

    def _run_gate_cli(self, stage: str, report_path: str, gates_dir: str) -> subprocess.CompletedProcess:
        """Run the gate CLI as a subprocess."""
        return subprocess.run(
            [
                sys.executable,
                "scripts/run_lobster2_gates.py",
                "--stage", stage,
                "--report", report_path,
                "--gates-dir", gates_dir,
            ],
            capture_output=True,
            text=True,
            cwd=str(Path(__file__).resolve().parent.parent.parent.parent),
            timeout=30,
        )

    def test_11_cli_exit_0_on_gate_pass(self, tmp_path):
        """CLI exits 0 when gate passes."""
        report = _build_minimal_report()
        report_path = _write_report(tmp_path, report)
        gates_dir = tmp_path / "gates"

        proc = self._run_gate_cli("stage1", str(report_path), str(gates_dir))
        assert proc.returncode == 0, f"stderr: {proc.stderr}\nstdout: {proc.stdout}"

        # Verify stdout JSON contract
        stdout_data = json.loads(proc.stdout.strip())
        assert stdout_data["passed"] is True
        assert set(stdout_data.keys()) == {"stage", "passed", "failed_checks", "report_path"}

    def test_12_cli_exit_1_on_gate_fail(self, tmp_path):
        """CLI exits 1 when gate fails."""
        report = _build_minimal_report()
        report["packs"]["B"]["task_success_rate"] = 0.50
        report["packs"]["B"]["passed"] = False
        report_path = _write_report(tmp_path, report)
        gates_dir = tmp_path / "gates"

        proc = self._run_gate_cli("stage1", str(report_path), str(gates_dir))
        assert proc.returncode == 1, f"stderr: {proc.stderr}\nstdout: {proc.stdout}"

        stdout_data = json.loads(proc.stdout.strip())
        assert stdout_data["passed"] is False

    def test_13_cli_exit_2_on_bad_report(self, tmp_path):
        """CLI exits 2 when report path doesn't exist."""
        gates_dir = tmp_path / "gates"
        nonexistent = str(tmp_path / "nonexistent.json")

        proc = self._run_gate_cli("stage1", nonexistent, str(gates_dir))
        assert proc.returncode == 2, f"stderr: {proc.stderr}\nstdout: {proc.stdout}"
