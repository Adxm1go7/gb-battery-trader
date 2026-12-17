import pandas as pd
import pytest

from src import db, fetch, load
from src.days import decision_time, half_hours

START, END = "2026-12-01", "2026-12-11"  # 10 days


@pytest.fixture
def conn():
    return db.connect(":memory:")


@pytest.fixture
def source(monkeypatch):
    """A fake Elexon that records each request and can be told to fail."""

    class Source:
        requests = []
        fail_on = None

    source = Source()
    source.requests = []

    def record(request):
        if request == source.fail_on:
            raise ConnectionError("internet went down")
        source.requests.append(request)

    def prices(start, end):
        record(("prices", start))
        times = pd.date_range(start, end, freq="30min", inclusive="left", tz="UTC")
        return pd.DataFrame({"start_time": times, "price": 80.0})

    def solar(start, end):
        record(("solar", start))
        times = pd.date_range(start, end, freq="30min", inclusive="left", tz="UTC")
        published = times.normalize() - pd.Timedelta(hours=7)
        return pd.DataFrame({"start_time": times, "publish_time": published, "value": 5.0})

    def auction(start, end):
        record(("auction", start))
        times = pd.date_range(start, end, freq="1h", inclusive="left", tz="UTC")
        published = times.normalize() - pd.Timedelta(hours=12)
        return pd.DataFrame({"start_time": times, "publish_time": published, "value": 70.0})

    def daily(kind):
        def fetch_one(day):
            record((kind, day))
            return pd.DataFrame(
                {"start_time": half_hours(day), "publish_time": decision_time(day), "value": 1.0}
            )
        return fetch_one

    monkeypatch.setattr(fetch, "fetch_prices", prices)
    monkeypatch.setattr(fetch, "fetch_solar_forecast", solar)
    monkeypatch.setattr(fetch, "fetch_auction_prices", auction)
    monkeypatch.setattr(fetch, "fetch_demand_forecast", daily("demand"))
    monkeypatch.setattr(fetch, "fetch_wind_forecast", daily("wind"))
    return source


def test_loads_every_day_completely(conn, source):
    load.load(conn, START, END)

    missing = load.missing_data(conn, START, END)
    assert len(missing) == 10
    assert missing.to_numpy().sum() == 0


def test_running_again_downloads_nothing(conn, source):
    load.load(conn, START, END)
    source.requests.clear()

    load.load(conn, START, END)

    assert source.requests == []


def test_carries_on_after_being_interrupted(conn, source):
    source.fail_on = ("demand", "2026-12-05")
    with pytest.raises(ConnectionError):
        load.load(conn, START, END)
    before = list(source.requests)

    source.fail_on = None
    load.load(conn, START, END)

    assert len(source.requests) == len(set(source.requests))  # nothing fetched twice
    assert len(source.requests) > len(before)
    assert load.missing_data(conn, START, END).to_numpy().sum() == 0


def test_incomplete_days_are_reported_and_skipped(conn, source):
    load.load(conn, START, END)
    conn.execute("DELETE FROM prices WHERE start_time = '2026-12-03T12:00:00Z'")

    assert load.missing_data(conn, START, END).loc["2026-12-03", "price"] == 1
    days = load.complete_days(conn, START, END)
    assert len(days) == 9
    assert "2026-12-03" not in days
