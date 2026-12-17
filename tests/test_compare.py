import pandas as pd
import pytest

from src import db
from src.compare import compare
from src.days import half_hours

DAY = "2026-12-07"


@pytest.fixture
def conn():
    """One day: £50 until 05:00, then £100."""
    conn = db.connect(":memory:")
    db.save_prices(conn, pd.DataFrame({"start_time": half_hours(DAY), "price": [50.0] * 10 + [100.0] * 38}))
    return conn


def test_profits_have_one_row_per_day_and_one_column_per_strategy(conn):
    _, profits = compare(conn, [DAY])

    assert list(profits.index) == [DAY]
    assert profits.loc[DAY, "Fixed-time rule"] == pytest.approx(3500)
    assert profits.loc[DAY, "Best possible"] == pytest.approx(3500)


def test_schedules_have_one_row_per_half_hour(conn):
    schedules, _ = compare(conn, [DAY])

    assert list(schedules.columns) == ["day", "start_time", "price", "Fixed-time rule", "Best possible"]
    assert len(schedules) == 48
    assert list(schedules["Fixed-time rule"][4:8]) == [1, 1, 1, 1]
