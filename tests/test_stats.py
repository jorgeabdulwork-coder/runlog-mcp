from datetime import date

import pytest

from runlog.runs import RunValidationError, build_run
from runlog.stats import build_pace_trend, format_duration, parse_limit, recent_runs, summarize_week


def make_run(day, distance, duration, run_type="easy"):
    return build_run(
        {"date": day, "distance": distance, "duration": duration, "run_type": run_type},
        "jorge",
    )


def test_format_duration_with_and_without_hours():
    assert format_duration(2550) == "42:30"
    assert format_duration(3910) == "1:05:10"


def test_recent_runs_newest_first_and_limited():
    runs = [make_run("2026-10-01", 3, "27:00"), make_run("2026-10-05", 4, "36:00"),
            make_run("2026-10-03", 5, "45:00")]
    result = recent_runs(runs, limit=2, unit="mi")
    assert [run["date"] for run in result] == ["2026-10-05", "2026-10-03"]


def test_summarize_week_totals():
    runs = [
        make_run("2026-10-05", 3, "27:00"),           # Monday, in week
        make_run("2026-10-07", 5, "45:00", "long"),   # Wednesday, in week
        make_run("2026-10-12", 10, "1:30:00"),        # next Monday, excluded
    ]
    summary = summarize_week(runs, date(2026, 10, 8), "mi")
    assert summary["weekStart"] == "2026-10-05"
    assert summary["runCount"] == 2
    assert summary["totalDistance"] == 8.0
    assert summary["averagePace"] == "9:00 /mi"
    assert summary["longestRun"]["runType"] == "long"


def test_summarize_week_empty():
    summary = summarize_week([], date(2026, 10, 8), "mi")
    assert summary["runCount"] == 0


def test_parse_limit_rejects_zero():
    with pytest.raises(RunValidationError):
        parse_limit(0)


def test_pace_trend_detects_faster_pace():
    runs = [
        make_run("2026-09-29", 3, "30:00"),   # week of Sep 28: 10:00 /mi
        make_run("2026-10-06", 3, "27:00"),   # week of Oct 5:   9:00 /mi
    ]
    trend = build_pace_trend(runs, weeks=2, end_day=date(2026, 10, 8), unit="mi")
    assert [week["weekStart"] for week in trend["weeks"]] == ["2026-09-28", "2026-10-05"]
    assert trend["weeks"][0]["averagePace"] == "10:00 /mi"
    assert trend["change"].startswith("1:00 per mi faster")


def test_pace_trend_filters_by_run_type():
    runs = [
        make_run("2026-10-06", 3, "27:00", "easy"),
        make_run("2026-10-07", 4, "28:00", "tempo"),
    ]
    trend = build_pace_trend(runs, weeks=1, end_day=date(2026, 10, 8), unit="mi", run_type="tempo")
    assert trend["weeks"][0]["runCount"] == 1
    assert trend["runType"] == "tempo"


def test_pace_trend_includes_empty_weeks_and_skips_change():
    runs = [make_run("2026-10-06", 3, "27:00")]
    trend = build_pace_trend(runs, weeks=3, end_day=date(2026, 10, 8), unit="mi")
    assert [week["runCount"] for week in trend["weeks"]] == [0, 0, 1]
    assert "change" not in trend


def test_pace_trend_per_week_uses_all_weeks():
    runs = [
        make_run("2026-09-22", 3, "30:00"),   # 10:00 /mi
        make_run("2026-09-29", 3, "28:30"),   #  9:30 /mi
        make_run("2026-10-06", 3, "27:00"),   #  9:00 /mi
    ]
    trend = build_pace_trend(runs, weeks=3, end_day=date(2026, 10, 8), unit="mi")
    assert trend["trendPerWeek"] == "30 sec per mi faster per week"