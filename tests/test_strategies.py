import random
from itertools import product

import pandas as pd
import pytest

from src.battery import Battery, simulate
from src.strategies import best_schedule, rule_schedule

BATTERY = Battery()


def uk_day(date):
    """Every half-hour of one UK day, in UTC."""
    start = pd.Timestamp(date, tz="Europe/London")
    end = start + pd.DateOffset(days=1)
    times = pd.date_range(start, end, freq="30min", inclusive="left")
    return pd.Series(times.tz_convert("UTC"))


@pytest.mark.parametrize(
    "date, half_hours",
    [
        ("2026-12-07", 48),
        ("2026-07-07", 48),
        ("2026-03-29", 46),  # clocks go forward
        ("2026-10-25", 50),  # clocks go back
    ],
)
def test_rule_uses_the_same_uk_times_every_day(date, half_hours):
    times = uk_day(date)
    schedule = rule_schedule(times)
    uk = times.dt.tz_convert("Europe/London").dt.strftime("%H:%M")

    assert len(schedule) == half_hours
    assert [t for t, s in zip(uk, schedule) if s == 1] == ["02:00", "02:30", "03:00", "03:30"]
    assert [t for t, s in zip(uk, schedule) if s == -1] == ["17:00", "17:30", "18:00", "18:30"]


def test_best_buys_cheapest_and_sells_dearest():
    prices = [90, 50, 50, 50, 50, 90, 100, 100, 100, 100, 90]
    assert best_schedule(prices, BATTERY) == [0, 1, 1, 1, 1, 0, -1, -1, -1, -1, 0]


def test_best_does_not_trade_when_prices_are_flat():
    assert best_schedule([80] * 48, BATTERY) == [0] * 48


def test_best_does_not_trade_when_the_gain_is_less_than_the_energy_lost():
    assert best_schedule([100] * 4 + [115] * 4, BATTERY) == [0] * 8


def test_best_only_makes_the_trades_that_pay():
    assert best_schedule([50, 100, 100, 110], BATTERY) == [1, 0, 0, -1]


def test_best_matches_checking_every_possible_schedule():
    small = Battery(capacity_mwh=50)  # 2 half-hours to fill, to keep this quick
    rng = random.Random(1)

    def profit(prices, schedule):
        try:
            return simulate(prices, schedule, small)
        except ValueError:
            return float("-inf")

    for _ in range(15):
        prices = [rng.randint(-50, 200) for _ in range(7)]
        best_possible = max(profit(prices, s) for s in product([1, 0, -1], repeat=7))
        assert simulate(prices, best_schedule(prices, small), small) == pytest.approx(best_possible)
