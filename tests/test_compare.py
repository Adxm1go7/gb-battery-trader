import pandas as pd
import pytest

from src import db
from src.compare import compare
from src.days import half_hours

DAY = "2026-12-07"


@pytest.fixture
def results():
    """One day: £50 until 05:00, then £100. One forecast is right and one has it backwards."""
    times = half_hours(DAY)
    actual = [50.0] * 10 + [100.0] * 38
    conn = db.connect(":memory:")
    db.save_prices(conn, pd.DataFrame({"start_time": times, "price": actual}))
    forecasts = pd.DataFrame(
        {"good": actual, "bad": [100.0] * 4 + [50.0] * 6 + [60.0] * 34 + [100.0] * 4}, index=times
    )
    return compare(conn, [DAY], forecasts)


def test_profits_have_one_row_per_day_and_one_column_per_strategy(results):
    _, profits = results
    assert list(profits.index) == [DAY]
    assert list(profits.columns) == ["Fixed-time rule", "Optimiser (good)", "Optimiser (bad)", "Best possible"]


def test_a_perfect_forecast_earns_the_best_possible_profit(results):
    _, profits = results
    assert profits.loc[DAY, "Optimiser (good)"] == pytest.approx(3500)
    assert profits.loc[DAY, "Best possible"] == pytest.approx(3500)


def test_optimiser_is_scored_on_actual_prices_not_its_forecast():
    times = half_hours(DAY)
    conn = db.connect(":memory:")
    db.save_prices(conn, pd.DataFrame({"start_time": times, "price": 80.0}))  # flat in reality
    forecasts = pd.DataFrame({"hopeful": [50.0] * 10 + [100.0] * 38}, index=times)

    _, profits = compare(conn, [DAY], forecasts)

    assert profits.loc[DAY, "Optimiser (hopeful)"] == pytest.approx(85 * 80 - 100 * 80)


def test_schedules_have_one_row_per_half_hour_with_forecasts(results):
    schedules, _ = results
    assert len(schedules) == 48
    assert list(schedules["Fixed-time rule"][4:8]) == [1, 1, 1, 1]
    assert list(schedules["Optimiser (good) forecast"][9:11]) == [50.0, 100.0]


def test_llm_schedules_are_scored_on_actual_prices():
    times = half_hours(DAY)
    conn = db.connect(":memory:")
    db.save_prices(conn, pd.DataFrame({"start_time": times, "price": [50.0] * 10 + [100.0] * 38}))
    forecasts = pd.DataFrame({"good": 1.0}, index=times)
    llm = {"LLM (test)": pd.Series([1] * 4 + [0] * 40 + [-1] * 4, index=times)}

    schedules, profits = compare(conn, [DAY], forecasts, llm)

    assert list(profits.columns) == ["Fixed-time rule", "Optimiser (good)", "LLM (test)", "Best possible"]
    assert profits.loc[DAY, "LLM (test)"] == pytest.approx(3500)
    assert list(schedules["LLM (test)"][:5]) == [1, 1, 1, 1, 0]
