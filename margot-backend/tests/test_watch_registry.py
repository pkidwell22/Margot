"""Tests for heartbeat watch registry (HB-03).

Covers CRUD, evaluator threshold logic, cooldown, hysteresis,
state persistence, error isolation, price parsing, events, and admin auth.
"""

from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, Optional
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from app.services.watch_evaluators import (
    VALID_WATCH_TYPES,
    WATCH_ALLOWED_TOOLS,
    CustomEvaluator,
    EvalResult,
    MetricDropPctEvaluator,
    PriceAboveEvaluator,
    PriceBelowEvaluator,
    parse_ga4_metric,
    parse_price,
)
from app.services.watch_registry import (
    acknowledge_watch,
    resolve_watch,
    _apply_hysteresis,
    _should_notify,
)
from app.services.watch_tools import WATCH_TOOL_NAMES, execute_watch_tool

ET = ZoneInfo("America/New_York")
TEST_USER_ID = "test-user-123"


# ─────────────────────────────────────────────────────────────────────────────
# Price parser tests
# ─────────────────────────────────────────────────────────────────────────────


class TestPriceParser:
    def test_price_parser_dollar_sign(self):
        assert parse_price("The price is $119.99 today") == Decimal("119.99")

    def test_price_parser_commas(self):
        assert parse_price("On sale for $1,299.99") == Decimal("1299.99")

    def test_price_parser_no_cents(self):
        assert parse_price("Only $120") == Decimal("120")

    def test_price_parser_usd_prefix(self):
        assert parse_price("USD 119.99") == Decimal("119.99")

    def test_price_parser_us_dollar(self):
        assert parse_price("US $59.99 per unit") == Decimal("59.99")

    def test_price_parser_no_match(self):
        assert parse_price("out of stock") is None

    def test_price_parser_empty(self):
        assert parse_price("") is None
        assert parse_price(None) is None

    def test_price_parser_custom_pattern(self):
        result = parse_price("Price: 42.50 EUR", custom_pattern=r"([\d.]+)\s*EUR")
        assert result == Decimal("42.50")

    def test_price_parser_multiple_prices_returns_first(self):
        result = parse_price("$99.99 or $149.99")
        assert result == Decimal("99.99")


# ─────────────────────────────────────────────────────────────────────────────
# GA4 metric parser tests
# ─────────────────────────────────────────────────────────────────────────────


class TestGA4MetricParser:
    def test_ga4_metric_parser_json(self):
        data = json.dumps({"metric_totals": {"activeUsers": 1234}})
        assert parse_ga4_metric(data, "activeUsers") == Decimal("1234")

    def test_ga4_metric_parser_nested_content(self):
        data = json.dumps({"content": {"metric_totals": {"sessions": 5678}}})
        assert parse_ga4_metric(data, "sessions") == Decimal("5678")

    def test_ga4_metric_parser_text(self):
        text = "Report results:\nTotal activeUsers: 1,234\nDone."
        assert parse_ga4_metric(text, "activeUsers") == Decimal("1234")

    def test_ga4_metric_parser_no_match(self):
        assert parse_ga4_metric("No data here", "activeUsers") is None

    def test_ga4_metric_parser_none(self):
        assert parse_ga4_metric(None, "activeUsers") is None

    def test_ga4_metric_parser_dict_input(self):
        data = {"metric_totals": {"pageviews": 999}}
        assert parse_ga4_metric(data, "pageviews") == Decimal("999")


# ─────────────────────────────────────────────────────────────────────────────
# Evaluator: price_below
# ─────────────────────────────────────────────────────────────────────────────


class TestPriceBelowEvaluator:
    @pytest.mark.asyncio
    async def test_price_below_triggers(self):
        mock_exec = AsyncMock(
            return_value={"content": "DDR5 32GB RAM is currently $109.99 on Amazon"}
        )
        evaluator = PriceBelowEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"query": "DDR5 32GB RAM price"},
            threshold_numeric=Decimal("120"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "triggered"
        assert result.observed_numeric == Decimal("109.99")

    @pytest.mark.asyncio
    async def test_price_below_no_trigger(self):
        mock_exec = AsyncMock(
            return_value={"content": "DDR5 32GB RAM is currently $125.00 on Amazon"}
        )
        evaluator = PriceBelowEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"query": "DDR5 32GB RAM price"},
            threshold_numeric=Decimal("120"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "ok"
        assert result.observed_numeric == Decimal("125.00")

    @pytest.mark.asyncio
    async def test_price_below_missing_threshold(self):
        evaluator = PriceBelowEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"query": "DDR5 32GB RAM price"},
            threshold_numeric=None,
            threshold_text=None,
            execute_tool=AsyncMock(),
            user_id=TEST_USER_ID,
        )
        assert result.status == "error"
        assert "Missing threshold_numeric" in result.reason

    @pytest.mark.asyncio
    async def test_price_below_missing_query(self):
        evaluator = PriceBelowEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={},
            threshold_numeric=Decimal("120"),
            threshold_text=None,
            execute_tool=AsyncMock(),
            user_id=TEST_USER_ID,
        )
        assert result.status == "error"
        assert "query" in result.reason.lower()

    @pytest.mark.asyncio
    async def test_price_below_tool_failure(self):
        mock_exec = AsyncMock(side_effect=Exception("Network error"))
        evaluator = PriceBelowEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"query": "DDR5 32GB RAM price"},
            threshold_numeric=Decimal("120"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "error"
        assert result.error_transient is True

    @pytest.mark.asyncio
    async def test_price_below_no_price_found(self):
        mock_exec = AsyncMock(return_value={"content": "out of stock everywhere"})
        evaluator = PriceBelowEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"query": "DDR5 32GB RAM price"},
            threshold_numeric=Decimal("120"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "error"
        assert result.error_transient is False

    @pytest.mark.asyncio
    async def test_decimal_precision(self):
        """Decimal(119.999) < Decimal(120.000) triggers correctly (no float drift)."""
        mock_exec = AsyncMock(return_value={"content": "Price: $119.99"})
        evaluator = PriceBelowEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"query": "test"},
            threshold_numeric=Decimal("120.000"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "triggered"
        assert result.observed_numeric == Decimal("119.99")


# ─────────────────────────────────────────────────────────────────────────────
# Evaluator: price_above
# ─────────────────────────────────────────────────────────────────────────────


class TestPriceAboveEvaluator:
    @pytest.mark.asyncio
    async def test_price_above_triggers(self):
        mock_exec = AsyncMock(return_value={"content": "Current price is $210.00"})
        evaluator = PriceAboveEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"query": "item price"},
            threshold_numeric=Decimal("200"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "triggered"
        assert result.observed_numeric == Decimal("210.00")

    @pytest.mark.asyncio
    async def test_price_above_no_trigger(self):
        mock_exec = AsyncMock(return_value={"content": "Current price is $190.00"})
        evaluator = PriceAboveEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"query": "item price"},
            threshold_numeric=Decimal("200"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "ok"


# ─────────────────────────────────────────────────────────────────────────────
# Evaluator: metric_drop_pct
# ─────────────────────────────────────────────────────────────────────────────


class TestMetricDropPctEvaluator:
    @pytest.mark.asyncio
    async def test_metric_drop_triggers(self):
        """25% drop > 20% threshold → triggered."""

        async def mock_exec(tool, args, uid):
            dr = args["date_ranges"][0]
            # Return higher value for prior period, lower for current
            if dr["start_date"] < str(date.today() - timedelta(days=7)):
                return {"content": json.dumps({"metric_totals": {"activeUsers": 1000}})}
            else:
                return {"content": json.dumps({"metric_totals": {"activeUsers": 750}})}

        evaluator = MetricDropPctEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"metric": "activeUsers", "compare_days": 7},
            threshold_numeric=Decimal("20"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "triggered"
        assert result.observed_numeric == Decimal("25")

    @pytest.mark.asyncio
    async def test_metric_drop_no_trigger(self):
        """15% drop < 20% threshold → ok."""

        async def mock_exec(tool, args, uid):
            dr = args["date_ranges"][0]
            if dr["start_date"] < str(date.today() - timedelta(days=7)):
                return {"content": json.dumps({"metric_totals": {"activeUsers": 1000}})}
            else:
                return {"content": json.dumps({"metric_totals": {"activeUsers": 850}})}

        evaluator = MetricDropPctEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"metric": "activeUsers", "compare_days": 7},
            threshold_numeric=Decimal("20"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "ok"

    @pytest.mark.asyncio
    async def test_metric_drop_missing_metric(self):
        evaluator = MetricDropPctEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={},
            threshold_numeric=Decimal("20"),
            threshold_text=None,
            execute_tool=AsyncMock(),
            user_id=TEST_USER_ID,
        )
        assert result.status == "error"
        assert "metric" in result.reason.lower()

    @pytest.mark.asyncio
    async def test_metric_drop_zero_prior(self):
        """Prior period = 0 → drop_pct = 0, no division error."""

        async def mock_exec(tool, args, uid):
            dr = args["date_ranges"][0]
            if dr["start_date"] < str(date.today() - timedelta(days=7)):
                return {"content": json.dumps({"metric_totals": {"activeUsers": 0}})}
            else:
                return {"content": json.dumps({"metric_totals": {"activeUsers": 100}})}

        evaluator = MetricDropPctEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"metric": "activeUsers", "compare_days": 7},
            threshold_numeric=Decimal("20"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "ok"
        assert result.observed_numeric == Decimal("0")


# ─────────────────────────────────────────────────────────────────────────────
# Evaluator: custom
# ─────────────────────────────────────────────────────────────────────────────


class TestCustomEvaluator:
    @pytest.mark.asyncio
    async def test_custom_numeric_lt(self):
        mock_exec = AsyncMock(return_value={"content": "Value: $50.00"})
        evaluator = CustomEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={
                "tool_name": "search_web",
                "tool_args": {"query": "test"},
                "comparison": "numeric_lt",
                "extract_pattern": r"\$([\d.]+)",
            },
            threshold_numeric=Decimal("100"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "triggered"
        assert result.observed_numeric == Decimal("50.00")

    @pytest.mark.asyncio
    async def test_custom_text_contains_trigger(self):
        mock_exec = AsyncMock(return_value={"content": "Status: CRITICAL alert active"})
        evaluator = CustomEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={
                "tool_name": "search_web",
                "tool_args": {"query": "test"},
                "comparison": "text_contains",
            },
            threshold_numeric=None,
            threshold_text="CRITICAL",
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "triggered"

    @pytest.mark.asyncio
    async def test_custom_text_contains_no_trigger(self):
        mock_exec = AsyncMock(return_value={"content": "Status: OK"})
        evaluator = CustomEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={
                "tool_name": "search_web",
                "tool_args": {"query": "test"},
                "comparison": "text_contains",
            },
            threshold_numeric=None,
            threshold_text="CRITICAL",
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "ok"

    @pytest.mark.asyncio
    async def test_custom_disallowed_tool(self):
        evaluator = CustomEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={
                "tool_name": "send_notification",
                "tool_args": {},
                "comparison": "numeric_lt",
            },
            threshold_numeric=Decimal("100"),
            threshold_text=None,
            execute_tool=AsyncMock(),
            user_id=TEST_USER_ID,
        )
        assert result.status == "error"
        assert "allowlist" in result.reason.lower()

    @pytest.mark.asyncio
    async def test_custom_missing_tool_name(self):
        evaluator = CustomEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"tool_args": {}, "comparison": "numeric_lt"},
            threshold_numeric=Decimal("100"),
            threshold_text=None,
            execute_tool=AsyncMock(),
            user_id=TEST_USER_ID,
        )
        assert result.status == "error"

    @pytest.mark.asyncio
    async def test_custom_llm_judge_triggered(self):
        mock_exec = AsyncMock(return_value={"content": "Some data here"})
        mock_llm = MagicMock()
        mock_llm.get_completion = AsyncMock(return_value={"content": "YES"})

        evaluator = CustomEvaluator()
        with patch("app.services.llm_service.get_llm_service", return_value=mock_llm):
            result = await evaluator.evaluate(
                watch_id="w1",
                target={
                    "tool_name": "search_web",
                    "tool_args": {"query": "test"},
                    "comparison": "llm_judge",
                },
                threshold_numeric=None,
                threshold_text=None,
                execute_tool=mock_exec,
                user_id=TEST_USER_ID,
                prompt_override="Is this important?",
            )
        assert result.status == "triggered"

    @pytest.mark.asyncio
    async def test_custom_llm_judge_not_triggered(self):
        mock_exec = AsyncMock(return_value={"content": "Some data here"})
        mock_llm = MagicMock()
        mock_llm.get_completion = AsyncMock(return_value={"content": "NO"})

        evaluator = CustomEvaluator()
        with patch("app.services.llm_service.get_llm_service", return_value=mock_llm):
            result = await evaluator.evaluate(
                watch_id="w1",
                target={
                    "tool_name": "search_web",
                    "tool_args": {"query": "test"},
                    "comparison": "llm_judge",
                },
                threshold_numeric=None,
                threshold_text=None,
                execute_tool=mock_exec,
                user_id=TEST_USER_ID,
                prompt_override="Is this important?",
            )
        assert result.status == "ok"

    @pytest.mark.asyncio
    async def test_custom_llm_judge_missing_prompt(self):
        evaluator = CustomEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={
                "tool_name": "search_web",
                "tool_args": {"query": "test"},
                "comparison": "llm_judge",
            },
            threshold_numeric=None,
            threshold_text=None,
            execute_tool=AsyncMock(return_value={"content": "data"}),
            user_id=TEST_USER_ID,
            prompt_override=None,
        )
        assert result.status == "error"
        assert "prompt_override" in result.reason


# ─────────────────────────────────────────────────────────────────────────────
# Hysteresis tests
# ─────────────────────────────────────────────────────────────────────────────


class TestHysteresis:
    def test_hysteresis_prevents_oscillation(self):
        """price_below threshold=120, hysteresis=5%: price 122 < recovery 126 → stays triggered."""
        status = _apply_hysteresis(
            raw_status="ok",
            prior_status="triggered",
            observed_numeric=Decimal("122"),
            threshold_numeric=Decimal("120"),
            hysteresis_pct=Decimal("5"),
            watch_type="price_below",
        )
        assert status == "triggered"

    def test_hysteresis_clears_on_recovery(self):
        """price_below threshold=120, hysteresis=5%: price 127 > recovery 126 → ok."""
        status = _apply_hysteresis(
            raw_status="ok",
            prior_status="triggered",
            observed_numeric=Decimal("127"),
            threshold_numeric=Decimal("120"),
            hysteresis_pct=Decimal("5"),
            watch_type="price_below",
        )
        assert status == "ok"

    def test_hysteresis_zero_no_stickiness(self):
        """hysteresis=0 → status flips immediately."""
        status = _apply_hysteresis(
            raw_status="ok",
            prior_status="triggered",
            observed_numeric=Decimal("121"),
            threshold_numeric=Decimal("120"),
            hysteresis_pct=Decimal("0"),
            watch_type="price_below",
        )
        assert status == "ok"

    def test_hysteresis_price_above(self):
        """price_above threshold=200, hysteresis=5%: price 195 > recovery 190 → stays triggered."""
        status = _apply_hysteresis(
            raw_status="ok",
            prior_status="triggered",
            observed_numeric=Decimal("195"),
            threshold_numeric=Decimal("200"),
            hysteresis_pct=Decimal("5"),
            watch_type="price_above",
        )
        assert status == "triggered"

    def test_hysteresis_price_above_clears(self):
        """price_above threshold=200, hysteresis=5%: price 185 < recovery 190 → ok."""
        status = _apply_hysteresis(
            raw_status="ok",
            prior_status="triggered",
            observed_numeric=Decimal("185"),
            threshold_numeric=Decimal("200"),
            hysteresis_pct=Decimal("5"),
            watch_type="price_above",
        )
        assert status == "ok"

    def test_hysteresis_metric_drop(self):
        """metric_drop threshold=20%, hysteresis=10%: drop 19% > recovery 18% → stays triggered."""
        status = _apply_hysteresis(
            raw_status="ok",
            prior_status="triggered",
            observed_numeric=Decimal("19"),
            threshold_numeric=Decimal("20"),
            hysteresis_pct=Decimal("10"),
            watch_type="metric_drop_pct",
        )
        assert status == "triggered"

    def test_hysteresis_not_applied_when_raw_triggered(self):
        """Hysteresis only applies on ok→triggered recovery; raw triggered stays triggered."""
        status = _apply_hysteresis(
            raw_status="triggered",
            prior_status="triggered",
            observed_numeric=Decimal("119"),
            threshold_numeric=Decimal("120"),
            hysteresis_pct=Decimal("5"),
            watch_type="price_below",
        )
        assert status == "triggered"

    def test_hysteresis_not_applied_when_prior_not_triggered(self):
        """Hysteresis only applies when prior was triggered."""
        status = _apply_hysteresis(
            raw_status="ok",
            prior_status="ok",
            observed_numeric=Decimal("121"),
            threshold_numeric=Decimal("120"),
            hysteresis_pct=Decimal("5"),
            watch_type="price_below",
        )
        assert status == "ok"


# ─────────────────────────────────────────────────────────────────────────────
# Cooldown / notification decision tests
# ─────────────────────────────────────────────────────────────────────────────


class TestNotificationDecision:
    def test_cooldown_suppresses_notification(self):
        """Trigger within cooldown → skipped_cooldown."""
        recent = datetime.now(ET) - timedelta(minutes=30)
        should, status = _should_notify(
            effective_status="triggered",
            prior_state={"last_status": "ok", "last_notified_at": recent},
            cooldown_minutes=720,
        )
        assert should is False
        assert status == "skipped_cooldown"

    def test_cooldown_expired_allows_notification(self):
        """Trigger after cooldown elapsed → notify."""
        old = datetime.now(ET) - timedelta(minutes=800)
        should, status = _should_notify(
            effective_status="triggered",
            prior_state={"last_status": "ok", "last_notified_at": old},
            cooldown_minutes=720,
        )
        assert should is True

    def test_cooldown_zero_always_notifies(self):
        """cooldown_minutes=0 → every trigger notifies."""
        recent = datetime.now(ET) - timedelta(minutes=1)
        should, status = _should_notify(
            effective_status="triggered",
            prior_state={"last_status": "ok", "last_notified_at": recent},
            cooldown_minutes=0,
        )
        assert should is True

    def test_no_notify_when_status_ok(self):
        should, _ = _should_notify(
            effective_status="ok",
            prior_state={},
            cooldown_minutes=720,
        )
        assert should is False

    def test_no_notify_when_status_error(self):
        should, _ = _should_notify(
            effective_status="error",
            prior_state={},
            cooldown_minutes=720,
        )
        assert should is False

    def test_status_transition_check(self):
        """Already triggered → no new notification (until cooldown expires)."""
        should, _ = _should_notify(
            effective_status="triggered",
            prior_state={"last_status": "triggered", "last_notified_at": None},
            cooldown_minutes=720,
        )
        assert should is False

    def test_first_trigger_ever_notifies(self):
        """No prior state → notify on first trigger."""
        should, _ = _should_notify(
            effective_status="triggered",
            prior_state={},
            cooldown_minutes=720,
        )
        assert should is True

    def test_first_trigger_with_none_last_notified(self):
        """Prior state exists but never notified → notify."""
        should, _ = _should_notify(
            effective_status="triggered",
            prior_state={"last_status": "ok", "last_notified_at": None},
            cooldown_minutes=720,
        )
        assert should is True


# ─────────────────────────────────────────────────────────────────────────────
# Error isolation tests
# ─────────────────────────────────────────────────────────────────────────────


class TestErrorIsolation:
    @pytest.mark.asyncio
    async def test_evaluator_crash_returns_error_result(self):
        """Unhandled exception in evaluator → EvalResult(status="error")."""
        mock_exec = AsyncMock(side_effect=RuntimeError("kaboom"))
        evaluator = PriceBelowEvaluator()
        result = await evaluator.evaluate(
            watch_id="w1",
            target={"query": "test"},
            threshold_numeric=Decimal("120"),
            threshold_text=None,
            execute_tool=mock_exec,
            user_id=TEST_USER_ID,
        )
        assert result.status == "error"
        assert result.error_transient is True


# ─────────────────────────────────────────────────────────────────────────────
# Watch registry slot execution tests (mocked DB)
# ─────────────────────────────────────────────────────────────────────────────


def _mock_db_session():
    """Create a mock async context manager for get_db_session."""
    mock_db = AsyncMock()
    mock_db.__aenter__ = AsyncMock(return_value=mock_db)
    mock_db.__aexit__ = AsyncMock(return_value=False)
    return mock_db


class TestRunWatchesForSlot:
    @pytest.mark.asyncio
    async def test_no_watches_returns_zeros(self):
        mock_db = _mock_db_session()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_db.execute = AsyncMock(return_value=mock_result)

        with patch("app.services.watch_registry.get_db_session", return_value=mock_db):
            from app.services.watch_registry import run_watches_for_slot

            summary = await run_watches_for_slot("09:00", date.today(), TEST_USER_ID)

        assert summary["evaluated"] == 0
        assert summary["triggered"] == 0

    @pytest.mark.asyncio
    async def test_failing_watch_does_not_block_others(self):
        """Watch A throws, Watch B succeeds."""
        from app.services.watch_registry import _evaluate_single_watch

        call_order = []

        async def mock_eval(**kwargs):
            watch_id = kwargs["watch_id"]
            call_order.append(watch_id)
            if watch_id == "watch-a":
                raise RuntimeError("Watch A failed")
            return "ok"

        with (
            patch(
                "app.services.watch_registry._evaluate_single_watch",
                side_effect=mock_eval,
            ),
            patch(
                "app.services.watch_registry._persist_state_and_event",
                new_callable=AsyncMock,
            ),
        ):
            mock_db = _mock_db_session()
            mock_result = MagicMock()
            # Two watches: A (will fail) and B (will succeed)
            mock_result.fetchall.return_value = [
                (
                    "watch-a",
                    "Watch A",
                    "price_below",
                    {"query": "test"},
                    Decimal("120"),
                    None,
                    None,
                    None,
                    720,
                    Decimal("0"),
                    None,
                ),
                (
                    "watch-b",
                    "Watch B",
                    "price_below",
                    {"query": "test"},
                    Decimal("120"),
                    None,
                    None,
                    None,
                    720,
                    Decimal("0"),
                    None,
                ),
            ]
            mock_db.execute = AsyncMock(return_value=mock_result)

            with patch(
                "app.services.watch_registry.get_db_session", return_value=mock_db
            ):
                from app.services.watch_registry import run_watches_for_slot

                summary = await run_watches_for_slot(
                    "09:00", date.today(), TEST_USER_ID
                )

        assert "watch-a" in call_order
        assert "watch-b" in call_order
        assert summary["errors"] >= 1


# ─────────────────────────────────────────────────────────────────────────────
# Alert lifecycle ownership hardening tests
# ─────────────────────────────────────────────────────────────────────────────


class TestAlertLifecycleOwnership:
    @pytest.mark.asyncio
    async def test_acknowledge_watch_enforces_user_scope(self):
        mock_db = _mock_db_session()
        mock_result = MagicMock()
        mock_result.rowcount = 1
        mock_db.execute = AsyncMock(return_value=mock_result)

        with patch("app.services.watch_registry.get_db_session", return_value=mock_db):
            ok = await acknowledge_watch("watch-123", TEST_USER_ID)

        assert ok is True
        call = mock_db.execute.call_args
        sql = call.args[0].text
        params = call.args[1]

        assert "FROM heartbeat_watches w" in sql
        assert "w.user_id = :user_id" in sql
        assert params["user_id"] == TEST_USER_ID


class TestWatchToolsResolveExposure:
    @pytest.mark.asyncio
    async def test_resolve_watch_is_exposed(self):
        assert "resolve_watch" in WATCH_TOOL_NAMES

    @pytest.mark.asyncio
    async def test_execute_resolve_watch_tool(self):
        with patch(
            "app.services.watch_registry.resolve_watch",
            new_callable=AsyncMock,
            return_value=True,
        ):
            result = await execute_watch_tool(
                "resolve_watch", {"watch_id": "watch-123"}, TEST_USER_ID
            )

        assert result["success"] is True
        payload = json.loads(result["content"])
        assert payload["success"] is True
        assert "resolved" in payload["message"].lower()

    @pytest.mark.asyncio
    async def test_resolve_watch_enforces_user_scope(self):
        mock_db = _mock_db_session()
        mock_result = MagicMock()
        mock_result.rowcount = 1
        mock_db.execute = AsyncMock(return_value=mock_result)

        with patch("app.services.watch_registry.get_db_session", return_value=mock_db):
            ok = await resolve_watch("watch-123", TEST_USER_ID)

        assert ok is True
        call = mock_db.execute.call_args
        sql = call.args[0].text
        params = call.args[1]

        assert "FROM heartbeat_watches w" in sql
        assert "w.user_id = :user_id" in sql
        assert params["user_id"] == TEST_USER_ID


# ─────────────────────────────────────────────────────────────────────────────
# Admin validation tests (Pydantic models)
# ─────────────────────────────────────────────────────────────────────────────


class TestAdminValidation:
    def test_valid_watch_create(self):
        from app.routers.admin import WatchCreate

        w = WatchCreate(
            name="RAM price watch",
            watch_type="price_below",
            target={"query": "DDR5 32GB RAM"},
            threshold_numeric=120.0,
        )
        assert w.watch_type == "price_below"
        assert w.cooldown_minutes == 720

    def test_invalid_watch_type(self):
        from app.routers.admin import WatchCreate
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchCreate(
                name="bad",
                watch_type="invalid_type",
                target={"query": "test"},
            )

    def test_invalid_schedule_slot(self):
        from app.routers.admin import WatchCreate
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchCreate(
                name="bad",
                watch_type="price_below",
                schedule_slots=["10:00"],
                target={"query": "test"},
                threshold_numeric=100,
            )

    def test_negative_cooldown(self):
        from app.routers.admin import WatchCreate
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchCreate(
                name="bad",
                watch_type="price_below",
                target={"query": "test"},
                threshold_numeric=100,
                cooldown_minutes=-1,
            )

    def test_negative_hysteresis(self):
        from app.routers.admin import WatchCreate
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchCreate(
                name="bad",
                watch_type="price_below",
                target={"query": "test"},
                threshold_numeric=100,
                hysteresis_pct=-1.0,
            )

    def test_name_too_long(self):
        from app.routers.admin import WatchCreate
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchCreate(
                name="x" * 121,
                watch_type="price_below",
                target={"query": "test"},
                threshold_numeric=100,
            )

    def test_partial_update(self):
        from app.routers.admin import WatchUpdate

        u = WatchUpdate(name="new name")
        dumped = u.model_dump(exclude_none=True)
        assert dumped == {"name": "new name"}

    def test_update_validates_watch_type(self):
        from app.routers.admin import WatchUpdate
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchUpdate(watch_type="bogus")


# ─────────────────────────────────────────────────────────────────────────────
# EvalResult dataclass tests
# ─────────────────────────────────────────────────────────────────────────────


class TestEvalResult:
    def test_defaults(self):
        r = EvalResult(watch_id="w1", status="ok", reason="All good")
        assert r.observed_numeric is None
        assert r.observed_text is None
        assert r.error_transient is False

    def test_with_values(self):
        r = EvalResult(
            watch_id="w1",
            status="triggered",
            observed_numeric=Decimal("119.99"),
            observed_text="$119.99",
            reason="Price below threshold",
        )
        assert r.observed_numeric == Decimal("119.99")


# ─────────────────────────────────────────────────────────────────────────────
# Constants / registry tests
# ─────────────────────────────────────────────────────────────────────────────


class TestConstants:
    def test_valid_watch_types(self):
        assert "price_below" in VALID_WATCH_TYPES
        assert "price_above" in VALID_WATCH_TYPES
        assert "metric_drop_pct" in VALID_WATCH_TYPES
        assert "custom" in VALID_WATCH_TYPES
        assert "uptime_check" in VALID_WATCH_TYPES
        assert "content_change" in VALID_WATCH_TYPES
        assert "github_pr_stale" in VALID_WATCH_TYPES
        assert len(VALID_WATCH_TYPES) == 7

    def test_watch_allowed_tools_excludes_notification(self):
        assert "send_notification" not in WATCH_ALLOWED_TOOLS

    def test_evaluator_registry_completeness(self):
        from app.services.watch_evaluators import EVALUATOR_REGISTRY

        for wt in VALID_WATCH_TYPES:
            assert wt in EVALUATOR_REGISTRY


# ─────────────────────────────────────────────────────────────────────────────
# Admin endpoint auth tests (TestClient)
# ─────────────────────────────────────────────────────────────────────────────


class TestWatchEndpointAuth:
    """Verify all watch endpoints enforce X-Admin-Key authentication."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.main import app

        return TestClient(app)

    WATCH_ENDPOINTS = [
        ("GET", "/api/admin/heartbeat/watches"),
        ("POST", "/api/admin/heartbeat/watches"),
        ("PATCH", "/api/admin/heartbeat/watches/00000000-0000-0000-0000-000000000000"),
        ("DELETE", "/api/admin/heartbeat/watches/00000000-0000-0000-0000-000000000000"),
        (
            "POST",
            "/api/admin/heartbeat/watches/00000000-0000-0000-0000-000000000000/acknowledge",
        ),
        (
            "POST",
            "/api/admin/heartbeat/watches/00000000-0000-0000-0000-000000000000/resolve",
        ),
        (
            "POST",
            "/api/admin/heartbeat/watches/00000000-0000-0000-0000-000000000000/test",
        ),
    ]

    def test_watch_endpoints_require_auth(self, client):
        """All endpoints return 401 without X-Admin-Key header."""
        for method, path in self.WATCH_ENDPOINTS:
            if method == "GET":
                resp = client.get(path)
            elif method == "POST":
                resp = client.post(path, json={})
            elif method == "PATCH":
                resp = client.patch(path, json={})
            elif method == "DELETE":
                resp = client.delete(path)
            else:
                continue
            assert resp.status_code == 401, (
                f"{method} {path} should require auth, got {resp.status_code}"
            )

    def test_watch_endpoints_reject_bad_key(self, client):
        """Wrong key → 401."""
        for method, path in self.WATCH_ENDPOINTS:
            headers = {"X-Admin-Key": "wrong-key-123"}
            if method == "GET":
                resp = client.get(path, headers=headers)
            elif method == "POST":
                resp = client.post(path, json={}, headers=headers)
            elif method == "PATCH":
                resp = client.patch(path, json={}, headers=headers)
            elif method == "DELETE":
                resp = client.delete(path, headers=headers)
            else:
                continue
            assert resp.status_code == 401, (
                f"{method} {path} should reject bad key, got {resp.status_code}"
            )


# ─────────────────────────────────────────────────────────────────────────────
# PATCH merged validation tests
# ─────────────────────────────────────────────────────────────────────────────


class TestPatchMergedValidation:
    """Verify that PATCH validates merged state when watch_type changes."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.main import app

        return TestClient(app)

    @pytest.mark.asyncio
    async def test_patch_type_change_validates_existing_target(self):
        """Changing watch_type to price_below when existing target has no 'query' → 422."""
        from app.routers.admin import _validate_target_for_type
        from fastapi import HTTPException

        # Existing watch has target suitable for custom (tool_name) but not price_below (query)
        existing_target = {"tool_name": "search_web", "tool_args": {"query": "test"}}
        with pytest.raises(HTTPException) as exc_info:
            _validate_target_for_type("price_below", existing_target)
        assert exc_info.value.status_code == 422

    @pytest.mark.asyncio
    async def test_patch_type_change_validates_existing_threshold(self):
        """Changing watch_type to metric_drop_pct when existing threshold is None → 422."""
        from app.routers.admin import _validate_threshold_for_type
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc_info:
            _validate_threshold_for_type("metric_drop_pct", None)
        assert exc_info.value.status_code == 422

    @pytest.mark.asyncio
    async def test_patch_type_change_valid_merged_state(self):
        """Changing watch_type when merged state satisfies new type → no error."""
        from app.routers.admin import (
            _validate_target_for_type,
            _validate_threshold_for_type,
        )

        # target has 'query' and threshold is set → valid for price_below
        _validate_target_for_type("price_below", {"query": "DDR5 RAM"})
        _validate_threshold_for_type("price_below", 120.0)
        # If no exception, merged validation passed

    @pytest.mark.asyncio
    async def test_patch_type_change_custom_needs_tool_name(self):
        """Changing to custom when merged target lacks tool_name → 422."""
        from app.routers.admin import _validate_target_for_type
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc_info:
            _validate_target_for_type("custom", {"query": "test"})
        assert exc_info.value.status_code == 422

    @pytest.mark.asyncio
    async def test_patch_type_change_metric_needs_metric_key(self):
        """Changing to metric_drop_pct when merged target lacks 'metric' → 422."""
        from app.routers.admin import _validate_target_for_type
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc_info:
            _validate_target_for_type("metric_drop_pct", {"query": "test"})
        assert exc_info.value.status_code == 422

    def test_patch_target_revalidates_without_type_change(self, client, monkeypatch):
        """PATCH target-only must still validate against existing watch_type."""
        from app.config import settings
        import app.services.watch_registry as watch_registry

        monkeypatch.setattr(settings, "admin_api_key", "test-admin-key")

        async def fake_get_watch(_watch_id, _user_id):
            return {
                "id": "00000000-0000-0000-0000-000000000001",
                "watch_type": "price_below",
                "target": {"query": "old valid query"},
                "threshold_numeric": "120.0",
            }

        update_mock = AsyncMock(return_value={"id": "x"})
        monkeypatch.setattr(watch_registry, "get_watch", fake_get_watch)
        monkeypatch.setattr(watch_registry, "update_watch", update_mock)

        resp = client.patch(
            "/api/admin/heartbeat/watches/00000000-0000-0000-0000-000000000001",
            json={"target": {"tool_name": "search_web"}},
            headers={"X-Admin-Key": "test-admin-key"},
        )

        assert resp.status_code == 422
        update_mock.assert_not_called()

    def test_patch_threshold_revalidates_without_type_change(self, client, monkeypatch):
        """PATCH threshold-only must still validate existing target for current type."""
        from app.config import settings
        import app.services.watch_registry as watch_registry

        monkeypatch.setattr(settings, "admin_api_key", "test-admin-key")

        async def fake_get_watch(_watch_id, _user_id):
            return {
                "id": "00000000-0000-0000-0000-000000000001",
                "watch_type": "price_below",
                "target": {"tool_name": "search_web"},  # Invalid for price_below
                "threshold_numeric": "120.0",
            }

        update_mock = AsyncMock(return_value={"id": "x"})
        monkeypatch.setattr(watch_registry, "get_watch", fake_get_watch)
        monkeypatch.setattr(watch_registry, "update_watch", update_mock)

        resp = client.patch(
            "/api/admin/heartbeat/watches/00000000-0000-0000-0000-000000000001",
            json={"threshold_numeric": 119.5},
            headers={"X-Admin-Key": "test-admin-key"},
        )

        assert resp.status_code == 422
        update_mock.assert_not_called()

    def test_patch_target_valid_for_existing_type_succeeds(self, client, monkeypatch):
        """Valid target-only patch should pass merged validation and call update."""
        from app.config import settings
        import app.services.watch_registry as watch_registry

        monkeypatch.setattr(settings, "admin_api_key", "test-admin-key")

        async def fake_get_watch(_watch_id, _user_id):
            return {
                "id": "00000000-0000-0000-0000-000000000001",
                "watch_type": "price_below",
                "target": {"query": "old valid query"},
                "threshold_numeric": "120.0",
            }

        update_mock = AsyncMock(
            return_value={
                "id": "00000000-0000-0000-0000-000000000001",
                "name": "RAM watch",
                "enabled": True,
                "watch_type": "price_below",
                "schedule_slots": ["09:00"],
                "target": {"query": "new query"},
                "threshold_numeric": "120.0",
                "threshold_text": None,
                "currency": "USD",
                "skill_name": None,
                "cooldown_minutes": 720,
                "hysteresis_pct": "0",
                "prompt_override": None,
                "created_at": datetime.now(ET).isoformat(),
                "updated_at": datetime.now(ET).isoformat(),
            }
        )
        monkeypatch.setattr(watch_registry, "get_watch", fake_get_watch)
        monkeypatch.setattr(watch_registry, "update_watch", update_mock)

        resp = client.patch(
            "/api/admin/heartbeat/watches/00000000-0000-0000-0000-000000000001",
            json={"target": {"query": "new query"}},
            headers={"X-Admin-Key": "test-admin-key"},
        )

        assert resp.status_code == 200
        update_mock.assert_called_once()


# ─────────────────────────────────────────────────────────────────────────────
# Skill name notification tests
# ─────────────────────────────────────────────────────────────────────────────


class TestSkillNameInNotification:
    @pytest.mark.asyncio
    async def test_notification_includes_skill_hint(self):
        """When skill_name is set, notification body includes the skill hint."""
        from app.services.watch_registry import _send_watch_notification

        mock_orchestrator = MagicMock()
        mock_orchestrator.dispatch = AsyncMock()

        with patch(
            "app.services.notification_orchestrator.NotificationOrchestrator.get_instance",
            return_value=mock_orchestrator,
        ):
            result = await _send_watch_notification(
                user_id=TEST_USER_ID,
                watch_id="w1",
                watch_name="RAM Price",
                skill_name="buy_ram_deal",
                reason="Price $109.99 is below threshold $120",
                date_et=date.today(),
                scheduled_time="09:00",
            )

        assert result is True
        mock_orchestrator.dispatch.assert_called_once()
        call_kwargs = mock_orchestrator.dispatch.call_args[1]
        assert "buy_ram_deal" in call_kwargs["body"]
        assert "Suggested skill:" in call_kwargs["body"]

    @pytest.mark.asyncio
    async def test_notification_without_skill_name(self):
        """When skill_name is None, notification body is just the reason."""
        from app.services.watch_registry import _send_watch_notification

        mock_orchestrator = MagicMock()
        mock_orchestrator.dispatch = AsyncMock()

        with patch(
            "app.services.notification_orchestrator.NotificationOrchestrator.get_instance",
            return_value=mock_orchestrator,
        ):
            result = await _send_watch_notification(
                user_id=TEST_USER_ID,
                watch_id="w1",
                watch_name="RAM Price",
                skill_name=None,
                reason="Price $109.99 is below threshold $120",
                date_et=date.today(),
                scheduled_time="09:00",
            )

        assert result is True
        call_kwargs = mock_orchestrator.dispatch.call_args[1]
        assert "Suggested skill:" not in call_kwargs["body"]
        assert call_kwargs["body"] == "Price $109.99 is below threshold $120"

    @pytest.mark.asyncio
    async def test_notification_dispatch_failure_returns_false(self):
        """Notification dispatch throws → returns False, doesn't propagate."""
        from app.services.watch_registry import _send_watch_notification

        mock_orchestrator = MagicMock()
        mock_orchestrator.dispatch = AsyncMock(side_effect=RuntimeError("APNs down"))

        with patch(
            "app.services.notification_orchestrator.NotificationOrchestrator.get_instance",
            return_value=mock_orchestrator,
        ):
            result = await _send_watch_notification(
                user_id=TEST_USER_ID,
                watch_id="w1",
                watch_name="Test",
                reason="test",
                date_et=date.today(),
                scheduled_time="09:00",
            )

        assert result is False
