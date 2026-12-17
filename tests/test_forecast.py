import numpy as np
import pandas as pd
import pytest

from src import db
from src.days import half_hours
from src.forecast import model_inputs, walk_forward


def test_latest_price_is_yesterdays_or_the_day_before_if_not_known_yet():
    conn = db.connect(":memory:")
    for day, price in [("2026-12-05", 5.0), ("2026-12-06", 6.0), ("2026-12-07", 7.0)]:
        db.save_prices(conn, pd.DataFrame({"start_time": half_hours(day), "price": price}))

    latest = model_inputs(conn, "2026-12-07")["latest_price"]

    # 00:00 to 17:00 on 6 December was known at 17:30. After that, use 5 December.
    assert list(latest) == [6.0] * 35 + [5.0] * 13


@pytest.fixture
def table():
    """Three months of made-up data where the price follows demand."""
    times = pd.date_range("2026-01-01", "2026-04-01", freq="30min", inclusive="left", tz="UTC")
    demand = np.random.default_rng(1).uniform(20, 40, len(times))
    return pd.DataFrame(
        {"day": times.strftime("%Y-%m-%d"), "demand": demand, "price": demand * 3}, index=times
    )


def test_walk_forward_learns_from_the_past(table):
    forecast = walk_forward(table, ["demand"], "2026-02-01", trees=20)

    assert forecast.index[0] == pd.Timestamp("2026-02-01", tz="UTC")
    assert len(forecast) == (table["day"] >= "2026-02-01").sum()
    assert (forecast - table["price"]).abs().mean() < 3


def test_walk_forward_never_uses_prices_from_after_the_decision(table):
    before = walk_forward(table, ["demand"], "2026-02-01", trees=20)
    # 31 January counts as the future too: at 17:30 that day, its evening hasn't happened.
    table.loc[table["day"] >= "2026-01-31", "price"] = 9999.0
    after = walk_forward(table, ["demand"], "2026-02-01", trees=20)

    # Allow for tiny rounding differences between runs.
    assert (before["2026-02"] - after["2026-02"]).abs().max() < 1e-6
    assert (before["2026-03"] - after["2026-03"]).abs().max() > 1  # March may learn from February
