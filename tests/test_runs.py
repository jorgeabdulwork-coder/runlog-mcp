import pytest

from runlog.runs import RunValidationError, build_run, format_pace, parse_duration, to_meters


def test_parse_duration_mm_ss():
    assert parse_duration("42:30") == 2550


def test_parse_duration_h_mm_ss():
    assert parse_duration("1:05:10") == 3910


def test_parse_duration_rejects_bad_format():
    with pytest.raises(RunValidationError):
        parse_duration("42 minutes")


def test_to_meters_miles():
    assert to_meters(5, "mi") == 8047


def test_format_pace_miles():
    assert format_pace(2400, 8047, "mi") == "8:00 /mi"


def test_build_run_defaults():
    run = build_run({"distance": 3.1, "duration": "25:00"}, "jorge")
    assert run["runType"] == "easy"
    assert run["distanceMeters"] == 4989
    assert run["userId"] == "jorge"


def test_build_run_rejects_effort_out_of_range():
    with pytest.raises(RunValidationError):
        build_run({"distance": 3, "duration": "25:00", "effort": 11}, "jorge")