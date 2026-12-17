import pandas as pd
import pytest

from src import db
from src.days import half_hours

DAY = "2026-12-07"  # its decision time is 17:30 UTC on 6 December


@pytest.fixture
def conn():
    return db.connect(":memory:")


def forecast(publish_time, value, times=None):
    times = half_hours(DAY) if times is None else times
    return pd.DataFrame({
        "start_time": times,
        "publish_time": pd.Timestamp(publish_time, tz="UTC"),
        "value": value,
    })


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_saving_twice_adds_no_rows(conn):
    prices = pd.DataFrame({"start_time": half_hours(DAY), "price": 80.0})
    for _ in range(2):
        db.save_prices(conn, prices)
        db.save_forecasts(conn, "demand", forecast("2026-12-06 17:17", 30000))

    assert count(conn, "prices") == 48
    assert count(conn, "forecasts") == 48


def test_prices_for_returns_one_uk_day(conn):
    two_days = half_hours("2026-07-07").append(half_hours("2026-07-08"))
    db.save_prices(conn, pd.DataFrame({"start_time": two_days, "price": range(96)}))

    assert list(db.prices_for(conn, "2026-07-08")) == list(range(48, 96))


def test_inputs_include_a_forecast_published_exactly_at_the_decision_time(conn):
    db.save_forecasts(conn, "demand", forecast("2026-12-06 17:30", 30000))
    assert (db.inputs_for(conn, DAY)["demand"] == 30000).all()


def test_inputs_exclude_a_forecast_published_a_minute_too_late(conn):
    db.save_forecasts(conn, "demand", forecast("2026-12-06 17:31", 30000))
    assert db.inputs_for(conn, DAY)["demand"].isna().all()


def test_inputs_use_the_latest_version_available(conn):
    db.save_forecasts(conn, "demand", forecast("2026-12-06 17:17", 2))
    db.save_forecasts(conn, "demand", forecast("2026-12-06 09:15", 1))
    db.save_forecasts(conn, "demand", forecast("2026-12-06 20:00", 3))
    assert (db.inputs_for(conn, DAY)["demand"] == 2).all()


def test_hourly_wind_covers_both_halves_of_the_hour(conn):
    hourly = half_hours(DAY)[::2]
    db.save_forecasts(conn, "wind", forecast("2026-12-06 15:30", range(24), hourly))
    assert list(db.inputs_for(conn, DAY)["wind"][:4]) == [0, 0, 1, 1]


def test_a_missing_wind_hour_stays_missing(conn):
    hourly = half_hours(DAY)[::2].delete(1)  # nothing for 01:00
    db.save_forecasts(conn, "wind", forecast("2026-12-06 15:30", range(23), hourly))
    assert list(db.inputs_for(conn, DAY)["wind"][:6].isna()) == [False, False, True, True, False, False]


def test_last_auction_hour_is_unknown_so_it_copies_the_hour_before(conn):
    hourly = half_hours(DAY)[::2]
    db.save_forecasts(conn, "auction", forecast("2026-12-06 12:00", range(23), hourly[:-1]))
    db.save_forecasts(conn, "auction", forecast("2026-12-07 12:00", 999, hourly[-1:]))  # too late

    assert list(db.inputs_for(conn, DAY)["auction"][-4:]) == [22, 22, 22, 22]


def test_known_prices_stop_at_the_decision_time(conn):
    times = half_hours("2026-12-06")
    db.save_prices(conn, pd.DataFrame({"start_time": times, "price": 80.0}))

    # The 17:00 half-hour has just finished at 17:30. The 17:30 one has not.
    assert db.known_prices(conn, DAY).index[-1] == pd.Timestamp("2026-12-06 17:00", tz="UTC")
