from datetime import date

from attendance_scheduler.calendar_service import (
    column_letter,
    column_number,
    is_double_rest_week,
    week_index,
    weekday_code,
)


def test_column_round_trip():
    for column in ("A", "E", "Z", "AA", "AI"):
        assert column_letter(column_number(column)) == column


def test_week_index_and_phase():
    anchor = date(2026, 12, 7)
    assert week_index(date(2026, 12, 5), anchor) == -1
    assert week_index(date(2026, 12, 7), anchor) == 0
    assert is_double_rest_week(date(2026, 12, 5), anchor, 1)
    assert not is_double_rest_week(date(2026, 12, 5), anchor, 0)
    assert weekday_code(date(2026, 12, 12)) == "SATURDAY"
