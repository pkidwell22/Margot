"""Tests for LOBSTER-09 schedule parser — natural language to schedule config."""

import pytest

from app.services.schedule_parser import parse_schedule, describe_schedule


class TestParseSchedule:
    def test_every_5_minutes(self):
        result = parse_schedule("every 5 minutes")
        assert result["schedule_mode"] == "interval"
        assert result["interval_minutes"] == 5

    def test_every_30_min(self):
        result = parse_schedule("every 30 min")
        assert result["schedule_mode"] == "interval"
        assert result["interval_minutes"] == 30

    def test_every_2_hours(self):
        result = parse_schedule("every 2 hours")
        assert result["schedule_mode"] == "interval"
        assert result["interval_minutes"] == 120

    def test_hourly(self):
        result = parse_schedule("hourly")
        assert result["schedule_mode"] == "interval"
        assert result["interval_minutes"] == 60

    def test_every_hour(self):
        result = parse_schedule("every hour")
        assert result["schedule_mode"] == "interval"
        assert result["interval_minutes"] == 60

    def test_daily_at_9am(self):
        result = parse_schedule("daily at 9am")
        assert result["schedule_mode"] == "slot"
        assert result["schedule_slots"] == ["09:00"]

    def test_daily_at_3pm(self):
        result = parse_schedule("daily at 3pm")
        assert result["schedule_mode"] == "slot"
        assert result["schedule_slots"] == ["15:00"]

    def test_at_noon(self):
        result = parse_schedule("at 12pm")
        assert result["schedule_mode"] == "slot"
        assert result["schedule_slots"] == ["12:00"]

    def test_at_midnight(self):
        result = parse_schedule("at 12am")
        assert result["schedule_mode"] == "slot"
        assert result["schedule_slots"] == ["00:00"]

    def test_at_with_minutes(self):
        result = parse_schedule("at 9:30am")
        assert result["schedule_mode"] == "slot"
        assert result["schedule_slots"] == ["09:30"]

    def test_morning_and_evening(self):
        result = parse_schedule("morning and evening")
        assert result["schedule_mode"] == "slot"
        assert result["schedule_slots"] == ["09:00", "18:00"]

    def test_morning_only(self):
        result = parse_schedule("morning")
        assert result["schedule_mode"] == "slot"
        assert result["schedule_slots"] == ["09:00"]

    def test_evening_only(self):
        result = parse_schedule("evening")
        assert result["schedule_mode"] == "slot"
        assert result["schedule_slots"] == ["18:00"]

    def test_cron_expression(self):
        result = parse_schedule("0 */2 * * *")
        assert result["schedule_mode"] == "cron"
        assert result["cron_expression"] == "0 */2 * * *"

    def test_cron_every_minute(self):
        result = parse_schedule("* * * * *")
        assert result["schedule_mode"] == "cron"

    def test_default_fallback(self):
        result = parse_schedule("whenever you feel like it")
        assert result["schedule_mode"] == "slot"
        assert len(result["schedule_slots"]) == 4

    def test_case_insensitive(self):
        result = parse_schedule("Daily At 3PM")
        assert result["schedule_mode"] == "slot"
        assert result["schedule_slots"] == ["15:00"]


class TestDescribeSchedule:
    def test_interval_minutes(self):
        desc = describe_schedule({"schedule_mode": "interval", "interval_minutes": 5})
        assert "5 minutes" in desc

    def test_interval_hours(self):
        desc = describe_schedule({"schedule_mode": "interval", "interval_minutes": 120})
        assert "2 hours" in desc

    def test_interval_1_hour(self):
        desc = describe_schedule({"schedule_mode": "interval", "interval_minutes": 60})
        assert "1 hour" in desc
        assert "hours" not in desc

    def test_cron(self):
        desc = describe_schedule({"schedule_mode": "cron", "cron_expression": "0 */2 * * *"})
        assert "cron" in desc
        assert "0 */2 * * *" in desc

    def test_slot_few(self):
        desc = describe_schedule({"schedule_mode": "slot", "schedule_slots": ["09:00", "18:00"]})
        assert "09:00" in desc
        assert "18:00" in desc

    def test_slot_many(self):
        desc = describe_schedule({
            "schedule_mode": "slot",
            "schedule_slots": ["06:00", "09:00", "12:00", "15:00", "18:00"],
        })
        assert "5 check times" in desc

    def test_empty_slots(self):
        desc = describe_schedule({"schedule_mode": "slot", "schedule_slots": []})
        assert desc == "no schedule"

    def test_missing_mode_defaults_to_slot(self):
        desc = describe_schedule({"schedule_slots": ["09:00"]})
        assert "09:00" in desc
