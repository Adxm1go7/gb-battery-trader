import pandas as pd
import pytest

from src.days import decision_time, half_hours


@pytest.mark.parametrize(
    "day, count, first",
    [
        ("2026-12-07", 48, "2026-12-07 00:00"),
        ("2026-07-07", 48, "2026-07-06 23:00"),  # summer: UK is an hour ahead of UTC
        ("2026-03-29", 46, "2026-03-29 00:00"),  # clocks go forward
        ("2026-10-25", 50, "2026-10-24 23:00"),  # clocks go back
    ],
)
def test_half_hours_cover_one_uk_day_in_utc(day, count, first):
    times = half_hours(day)
    assert len(times) == count
    assert times[0] == pd.Timestamp(first, tz="UTC")


def test_decision_is_at_1730_utc_the_day_before():
    assert decision_time("2026-07-07") == pd.Timestamp("2026-07-06 17:30", tz="UTC")
