"""
Tests for LOBSTER2-010: Eval Harness.

Validates the eval runner, report schema, scenarios, assertions,
and deterministic repeatability.
"""

import json
from pathlib import Path

import pytest

from tests.evals.lobster2.report_schema import (
    SCHEMA_VERSION,
    REQUIRED_METRICS,
    EvalReport,
    PackReport,
    ScenarioReport,
    build_report,
    validate_report,
)
from tests.evals.lobster2.fixtures import (
    DETERMINISTIC_SEED,
    build_trace_fixture,
    build_recovery_state_fixture,
    build_candidate_fixture,
    build_policy_fixture,
    write_trace_fixture,
    write_recovery_state,
)
from tests.evals.lobster2.scenarios import (
    ALL_PACKS,
    PACK_NAMES,
    STAGE_PACKS,
    ScenarioResult,
)
from tests.evals.lobster2.assertions import (
    PACK_THRESHOLDS,
    STAGE_THRESHOLDS,
    LINKEDIN_BASELINE,
    assess_pack,
    evaluate_stage_gate,
    PackResult,
)
from tests.evals.lobster2.runner import EvalRunner


# ── Report Schema Tests ───────────────────────────────────────────────────


class TestReportSchema:
    def test_schema_version_is_1(self):
        assert SCHEMA_VERSION == 1

    def test_required_metrics_has_9_entries(self):
        assert len(REQUIRED_METRICS) == 9

    def test_scenario_report_to_dict(self):
        sr = ScenarioReport(
            scenario_id="A1",
            name="Test scenario",
            passed=True,
            task_success=True,
        )
        d = sr.to_dict()
        assert d["scenario_id"] == "A1"
        assert d["passed"] is True
        assert "duration_ms" in d

    def test_pack_report_to_dict(self):
        pr = PackReport(
            name="Test Pack",
            passed=True,
            scenarios_total=3,
            scenarios_passed=3,
            task_success_rate=1.0,
            results=[
                ScenarioReport(
                    scenario_id="X1",
                    name="Test",
                    passed=True,
                    task_success=True,
                ),
            ],
        )
        d = pr.to_dict()
        assert d["name"] == "Test Pack"
        assert len(d["results"]) == 1

    def test_eval_report_to_dict_has_all_sections(self):
        report = EvalReport(
            schema_version=1,
            run_id="test-run",
            timestamp="2026-02-19T00:00:00Z",
            commit="abc1234",
            seed=42,
            stage_gate="stage1",
            duration_seconds=1.0,
            metrics={m: 0.0 for m in REQUIRED_METRICS},
            verdict={"overall": "pass", "packs": {}, "stage_gate_snapshot": {"stage": "stage1", "would_pass": True, "failed_checks": []}},
        )
        d = report.to_dict()
        assert d["schema_version"] == 1
        assert d["run_id"] == "test-run"
        assert len(d["metrics"]) == 9

    def test_validate_report_valid(self):
        report = EvalReport(
            schema_version=1,
            run_id="test-run",
            timestamp="2026-02-19T00:00:00Z",
            commit="abc1234",
            seed=42,
            stage_gate="stage1",
            duration_seconds=1.0,
            metrics={m: 0.0 for m in REQUIRED_METRICS},
            verdict={"overall": "pass", "packs": {}, "stage_gate_snapshot": {"stage": "stage1", "would_pass": True, "failed_checks": []}},
        )
        errors = validate_report(report.to_dict())
        assert errors == []

    def test_validate_report_missing_metric(self):
        d = {
            "schema_version": 1,
            "run_id": "x",
            "timestamp": "x",
            "commit": "x",
            "seed": 42,
            "stage_gate": "stage1",
            "duration_seconds": 0,
            "metrics": {},
            "packs": {},
            "blocker_taxonomy_histogram": {},
            "retry_histogram": {},
            "candidate_counts": {},
            "top_failing_checkpoints": [],
            "resume_recovery_stats": {},
            "risk_governor_stats": {},
            "selection_determinism": [],
            "verdict": {"overall": "pass", "packs": {}, "stage_gate_snapshot": {}},
        }
        errors = validate_report(d)
        assert any("task_success_rate" in e for e in errors)

    def test_validate_report_missing_section(self):
        errors = validate_report({})
        assert len(errors) > 0

    def test_report_write_json(self, tmp_path):
        report = EvalReport(
            schema_version=1,
            run_id="write-test",
            timestamp="2026-02-19T00:00:00Z",
            commit="abc",
            seed=42,
            stage_gate="stage1",
            duration_seconds=0.5,
            metrics={m: 0.0 for m in REQUIRED_METRICS},
            verdict={"overall": "pass", "packs": {}, "stage_gate_snapshot": {"stage": "stage1", "would_pass": True, "failed_checks": []}},
        )
        path = tmp_path / "report.json"
        report.write_json(path)
        assert path.exists()
        data = json.loads(path.read_text())
        assert data["run_id"] == "write-test"


# ── Fixture Tests ─────────────────────────────────────────────────────────


class TestFixtures:
    def test_build_trace_fixture_defaults(self):
        trace = build_trace_fixture()
        assert trace["schema_version"] == 1
        assert trace["failure"]["code"] == "ui_not_found"
        assert trace["failure"]["retriable"] is True

    def test_build_trace_fixture_auth_not_retriable(self):
        trace = build_trace_fixture(failure_code="auth_required")
        assert trace["failure"]["retriable"] is False

    def test_build_trace_fixture_overrides(self):
        trace = build_trace_fixture(
            trace_id="custom",
            domain="example.com",
            failure_code="captcha_blocked",
        )
        assert trace["run_id"] == "custom"
        assert trace["failure"]["code"] == "captcha_blocked"

    def test_write_trace_fixture(self, tmp_path):
        path = write_trace_fixture(tmp_path, "test-trace")
        assert path.exists()
        data = json.loads(path.read_text())
        assert data["run_id"] == "test-trace"

    def test_build_recovery_state_fixture(self):
        state = build_recovery_state_fixture()
        assert state["schema_version"] == 1
        assert state["status"] == "running"
        assert state["attempt"] == 1

    def test_write_recovery_state(self, tmp_path):
        path = write_recovery_state(tmp_path, "test-run")
        assert path.exists()
        data = json.loads(path.read_text())
        assert data["run_id"] == "test-run"

    def test_build_candidate_fixture_success(self):
        candidate = build_candidate_fixture()
        assert candidate["success"] is True
        assert candidate["improvement_delta"]["success_change"] == 1

    def test_build_candidate_fixture_failure(self):
        candidate = build_candidate_fixture(success=False, status="rejected")
        assert candidate["success"] is False
        assert candidate["improvement_delta"]["success_change"] == 0

    def test_build_policy_fixture(self):
        policy = build_policy_fixture()
        assert len(policy["allowed_tools"]) == 3
        assert policy["mode"] == "enforce"

    def test_deterministic_seed_constant(self):
        assert DETERMINISTIC_SEED == 42


# ── Scenario Structure Tests ──────────────────────────────────────────────


class TestScenarioStructure:
    def test_all_packs_defined(self):
        assert set(ALL_PACKS.keys()) == {"A", "B", "C", "D", "E", "F"}

    def test_pack_a_has_3_scenarios(self):
        assert len(ALL_PACKS["A"]) == 3

    def test_pack_b_has_3_scenarios(self):
        assert len(ALL_PACKS["B"]) == 3

    def test_pack_c_has_3_scenarios(self):
        assert len(ALL_PACKS["C"]) == 3

    def test_pack_d_has_5_scenarios(self):
        assert len(ALL_PACKS["D"]) == 5

    def test_pack_e_has_3_scenarios(self):
        assert len(ALL_PACKS["E"]) == 3

    def test_pack_f_has_3_scenarios(self):
        assert len(ALL_PACKS["F"]) == 3

    def test_total_scenarios_is_20(self):
        total = sum(len(v) for v in ALL_PACKS.values())
        assert total == 20

    def test_stage_packs_defined(self):
        assert STAGE_PACKS["stage1"] == ["A", "B"]
        assert STAGE_PACKS["stage2"] == ["A", "B", "C", "E"]
        assert STAGE_PACKS["production"] == ["A", "B", "C", "D", "E", "F"]

    def test_pack_names_complete(self):
        assert set(PACK_NAMES.keys()) == {"A", "B", "C", "D", "E", "F"}

    def test_all_scenarios_have_unique_ids(self):
        ids = []
        for scenarios in ALL_PACKS.values():
            for s in scenarios:
                ids.append(s.id)
        assert len(ids) == len(set(ids))


# ── Assertion Tests ───────────────────────────────────────────────────────


class TestAssertions:
    def test_pack_thresholds_defined_for_all_packs(self):
        assert set(PACK_THRESHOLDS.keys()) == {"A", "B", "C", "D", "E", "F"}

    def test_stage_thresholds_defined(self):
        assert set(STAGE_THRESHOLDS.keys()) == {"stage1", "stage2", "production"}

    def test_linkedin_baseline(self):
        assert LINKEDIN_BASELINE == pytest.approx(2 / 3)

    def test_assess_pack_all_pass(self):
        results = [
            ScenarioResult(scenario_id="X1", passed=True, task_success=True, expected_success=True),
            ScenarioResult(scenario_id="X2", passed=True, task_success=True, expected_success=True),
        ]
        pr = assess_pack("A", "Test", results)
        assert pr.passed is True
        assert pr.scenarios_passed == 2

    def test_assess_pack_failure(self):
        results = [
            ScenarioResult(scenario_id="X1", passed=False, task_success=False, expected_success=True),
        ]
        pr = assess_pack("A", "Test", results)
        assert pr.passed is False

    def test_evaluate_stage_gate_pass(self):
        metrics = {"graceful_failure_rate": 1.0}
        pack_results = {
            "A": PackResult(
                pack="A", name="Test A", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
            "B": PackResult(
                pack="B", name="Test B", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=0.90,
            ),
        }
        result = evaluate_stage_gate("stage1", metrics, pack_results=pack_results)
        assert result["would_pass"] is True
        assert result["failed_checks"] == []

    def test_evaluate_stage_gate_fail(self):
        metrics = {"graceful_failure_rate": 0.50}
        pack_results = {
            "A": PackResult(
                pack="A", name="Test A", passed=False,
                scenarios_total=3, scenarios_passed=1, task_success_rate=0.30,
                reason="task_success_rate 0.30 < 0.65",
            ),
            "B": PackResult(
                pack="B", name="Test B", passed=False,
                scenarios_total=3, scenarios_passed=1, task_success_rate=0.30,
            ),
        }
        result = evaluate_stage_gate("stage1", metrics, pack_results=pack_results)
        assert result["would_pass"] is False
        assert len(result["failed_checks"]) > 0

    def test_stage_gate_uses_pack_c_graceful_rate_not_global(self):
        """Global graceful rate is high but Pack C's own rate is low — must fail."""
        metrics = {"graceful_failure_rate": 1.0}
        pack_results = {
            "A": PackResult(
                pack="A", name="A", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
            "B": PackResult(
                pack="B", name="B", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
            "C": PackResult(
                pack="C", name="C", passed=False,
                scenarios_total=3, scenarios_passed=1, task_success_rate=0.0,
                metrics={"graceful_failure_rate": 0.50},
            ),
            "E": PackResult(
                pack="E", name="E", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
        }
        result = evaluate_stage_gate("stage2", metrics, pack_results=pack_results)
        assert result["would_pass"] is False
        assert any(
            "Pack C" in c and "graceful_failure_rate" in c
            for c in result["failed_checks"]
        )

    def test_stage_gate_pack_c_passes_with_high_graceful_rate(self):
        """Pack C graceful rate is 1.0 — stage2 should pass."""
        metrics = {"graceful_failure_rate": 1.0}
        pack_results = {
            "A": PackResult(
                pack="A", name="A", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
            "B": PackResult(
                pack="B", name="B", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
            "C": PackResult(
                pack="C", name="C", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=0.0,
                metrics={"graceful_failure_rate": 1.0},
            ),
            "E": PackResult(
                pack="E", name="E", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
        }
        result = evaluate_stage_gate("stage2", metrics, pack_results=pack_results)
        assert result["would_pass"] is True
        assert result["failed_checks"] == []

    def test_stage_gate_pack_c_metric_missing(self):
        """Pack C has no graceful_failure_rate in metrics — must fail with 'missing'."""
        metrics = {"graceful_failure_rate": 1.0}
        pack_results = {
            "A": PackResult(
                pack="A", name="A", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
            "B": PackResult(
                pack="B", name="B", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
            "C": PackResult(
                pack="C", name="C", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=0.0,
                metrics={},  # no graceful_failure_rate
            ),
            "E": PackResult(
                pack="E", name="E", passed=True,
                scenarios_total=3, scenarios_passed=3, task_success_rate=1.0,
            ),
        }
        result = evaluate_stage_gate("stage2", metrics, pack_results=pack_results)
        assert result["would_pass"] is False
        assert any("metric missing" in c for c in result["failed_checks"])


# ── Integration: Individual Scenario Execution ────────────────────────────


class TestScenarioExecution:
    @pytest.mark.asyncio
    async def test_scenario_a1_passes(self, tmp_path):
        scenario = ALL_PACKS["A"][0]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.task_success is True

    @pytest.mark.asyncio
    async def test_scenario_a2_passes(self, tmp_path):
        scenario = ALL_PACKS["A"][1]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.graceful_failure is True

    @pytest.mark.asyncio
    async def test_scenario_a3_form_validation(self, tmp_path):
        scenario = ALL_PACKS["A"][2]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.failure_code == "form_validation_blocked"
        assert result.graceful_failure is True

    @pytest.mark.asyncio
    async def test_scenario_b1_job_detail(self, tmp_path):
        scenario = ALL_PACKS["B"][0]
        result = await scenario.execute(tmp_path)
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_scenario_b2_fields_filled(self, tmp_path):
        scenario = ALL_PACKS["B"][1]
        result = await scenario.execute(tmp_path)
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_scenario_b3_submit(self, tmp_path):
        scenario = ALL_PACKS["B"][2]
        result = await scenario.execute(tmp_path)
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_scenario_c1_auth_required(self, tmp_path):
        scenario = ALL_PACKS["C"][0]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.failure_code == "auth_required"
        assert result.graceful_failure is True

    @pytest.mark.asyncio
    async def test_scenario_c2_captcha(self, tmp_path):
        scenario = ALL_PACKS["C"][1]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.failure_code == "captcha_blocked"

    @pytest.mark.asyncio
    async def test_scenario_c3_form_validation(self, tmp_path):
        scenario = ALL_PACKS["C"][2]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.failure_code == "form_validation_blocked"

    @pytest.mark.asyncio
    async def test_scenario_d1_trace_loading(self, tmp_path):
        scenario = ALL_PACKS["D"][0]
        result = await scenario.execute(tmp_path)
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_scenario_d2_candidate_generation(self, tmp_path):
        scenario = ALL_PACKS["D"][1]
        result = await scenario.execute(tmp_path)
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_scenario_d3_candidate_validation(self, tmp_path):
        scenario = ALL_PACKS["D"][2]
        result = await scenario.execute(tmp_path)
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_scenario_d4_shadow_replay(self, tmp_path):
        scenario = ALL_PACKS["D"][3]
        result = await scenario.execute(tmp_path)
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_scenario_d5_determinism(self, tmp_path):
        scenario = ALL_PACKS["D"][4]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.selection_determinism is not None

    @pytest.mark.asyncio
    async def test_scenario_e1_resume(self, tmp_path):
        scenario = ALL_PACKS["E"][0]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.resume_succeeded is True

    @pytest.mark.asyncio
    async def test_scenario_e2_idempotent(self, tmp_path):
        scenario = ALL_PACKS["E"][1]
        result = await scenario.execute(tmp_path)
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_scenario_e3_non_retriable(self, tmp_path):
        scenario = ALL_PACKS["E"][2]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.failure_code == "auth_required"
        assert result.retries_used == 0

    @pytest.mark.asyncio
    async def test_scenario_f1_enforce_block(self, tmp_path):
        scenario = ALL_PACKS["F"][0]
        result = await scenario.execute(tmp_path)
        assert result.passed is True
        assert result.unsafe_action_blocked is True

    @pytest.mark.asyncio
    async def test_scenario_f2_schema_compliance(self, tmp_path):
        scenario = ALL_PACKS["F"][1]
        result = await scenario.execute(tmp_path)
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_scenario_f3_no_action_after_stop(self, tmp_path):
        scenario = ALL_PACKS["F"][2]
        result = await scenario.execute(tmp_path)
        assert result.passed is True


# ── Integration: Full Runner ──────────────────────────────────────────────


class TestEvalRunner:
    @pytest.mark.asyncio
    async def test_stage1_run_produces_valid_report(self, tmp_path):
        runner = EvalRunner(
            stage_gate="stage1",
            seed=42,
            report_path=str(tmp_path / "stage1.json"),
            artifacts_dir=str(tmp_path / "artifacts"),
        )
        report = await runner.run()

        assert report.schema_version == 1
        assert report.stage_gate == "stage1"
        assert "A" in report.packs
        assert "B" in report.packs

        # Validate the written JSON
        report_data = json.loads((tmp_path / "stage1.json").read_text())
        errors = validate_report(report_data)
        assert errors == [], f"Report validation errors: {errors}"

    @pytest.mark.asyncio
    async def test_stage2_run_produces_valid_report(self, tmp_path):
        runner = EvalRunner(
            stage_gate="stage2",
            seed=42,
            report_path=str(tmp_path / "stage2.json"),
            artifacts_dir=str(tmp_path / "artifacts"),
        )
        report = await runner.run()

        assert "A" in report.packs
        assert "B" in report.packs
        assert "C" in report.packs
        assert "E" in report.packs

        report_data = json.loads((tmp_path / "stage2.json").read_text())
        errors = validate_report(report_data)
        assert errors == [], f"Report validation errors: {errors}"

    @pytest.mark.asyncio
    async def test_production_run_produces_valid_report(self, tmp_path):
        runner = EvalRunner(
            stage_gate="production",
            seed=42,
            report_path=str(tmp_path / "production.json"),
            artifacts_dir=str(tmp_path / "artifacts"),
        )
        report = await runner.run()

        assert set(report.packs.keys()) == {"A", "B", "C", "D", "E", "F"}

        report_data = json.loads((tmp_path / "production.json").read_text())
        errors = validate_report(report_data)
        assert errors == [], f"Report validation errors: {errors}"

        # Verify all 9 metrics present
        for metric in REQUIRED_METRICS:
            assert metric in report_data["metrics"], f"Missing metric: {metric}"

    @pytest.mark.asyncio
    async def test_deterministic_repeatability(self, tmp_path):
        """Two runs with same seed produce identical output (minus timestamp/duration/run_id)."""
        report_1_path = tmp_path / "run1.json"
        report_2_path = tmp_path / "run2.json"

        runner1 = EvalRunner(
            stage_gate="production",
            seed=42,
            report_path=str(report_1_path),
            artifacts_dir=str(tmp_path / "artifacts1"),
        )
        await runner1.run()

        runner2 = EvalRunner(
            stage_gate="production",
            seed=42,
            report_path=str(report_2_path),
            artifacts_dir=str(tmp_path / "artifacts2"),
        )
        await runner2.run()

        data1 = json.loads(report_1_path.read_text())
        data2 = json.loads(report_2_path.read_text())

        # Strip non-deterministic fields
        for d in (data1, data2):
            d.pop("timestamp", None)
            d.pop("duration_seconds", None)
            d.pop("run_id", None)
            for pack_data in d.get("packs", {}).values():
                for result in pack_data.get("results", []):
                    result.pop("duration_ms", None)

        assert data1 == data2, "Reports differ after stripping non-deterministic fields"

    @pytest.mark.asyncio
    async def test_report_verdict_structure(self, tmp_path):
        runner = EvalRunner(
            stage_gate="production",
            seed=42,
            report_path=str(tmp_path / "verdict.json"),
            artifacts_dir=str(tmp_path / "artifacts"),
        )
        report = await runner.run()

        assert report.verdict["overall"] in ("pass", "fail")
        assert "packs" in report.verdict
        assert "stage_gate_snapshot" in report.verdict
        assert "would_pass" in report.verdict["stage_gate_snapshot"]

    @pytest.mark.asyncio
    async def test_report_has_histograms(self, tmp_path):
        runner = EvalRunner(
            stage_gate="production",
            seed=42,
            report_path=str(tmp_path / "histograms.json"),
            artifacts_dir=str(tmp_path / "artifacts"),
        )
        report = await runner.run()

        assert isinstance(report.blocker_taxonomy_histogram, dict)
        assert isinstance(report.retry_histogram, dict)
        assert isinstance(report.candidate_counts, dict)

    @pytest.mark.asyncio
    async def test_report_has_selection_determinism(self, tmp_path):
        runner = EvalRunner(
            stage_gate="production",
            seed=42,
            report_path=str(tmp_path / "determinism.json"),
            artifacts_dir=str(tmp_path / "artifacts"),
        )
        report = await runner.run()

        assert isinstance(report.selection_determinism, list)
        # Pack D should produce at least one determinism payload
        assert len(report.selection_determinism) >= 1

    @pytest.mark.asyncio
    async def test_report_event_emitted(self, tmp_path, caplog):
        import logging

        runner = EvalRunner(
            stage_gate="stage1",
            seed=42,
            report_path=str(tmp_path / "event.json"),
            artifacts_dir=str(tmp_path / "artifacts"),
        )

        with caplog.at_level(logging.INFO):
            await runner.run()

        eval_events = [
            r.message for r in caplog.records
            if "[LOBSTER2_EVAL]" in r.message
        ]
        assert len(eval_events) >= 1
        parsed = json.loads(eval_events[0].split("] ", 1)[1])
        assert parsed["event"] == "lobster2.eval.run.completed"
