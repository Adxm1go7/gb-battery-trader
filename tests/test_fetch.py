import json

import pandas as pd
import pytest
import requests

from src import fetch


def row(start_time, price, provider="APXMIDP", volume=1000.0):
    """One price, in the format Elexon sends it."""
    return {"startTime": start_time, "dataProvider": provider, "price": price, "volume": volume}


@pytest.fixture
def elexon(monkeypatch):
    """Replace the real website with a fake reply, so tests need no internet."""

    def set_reply(rows, status=200):
        reply = requests.Response()
        reply.status_code = status
        reply._content = json.dumps({"data": rows}).encode()
        monkeypatch.setattr(requests, "get", lambda *args, **kwargs: reply)

    return set_reply


def test_returns_prices_oldest_first(elexon):
    elexon([row("2026-12-07T00:30:00Z", 80.0), row("2026-12-07T00:00:00Z", 90.0)])

    prices = fetch.fetch_prices("2026-12-07", "2026-12-08")

    assert list(prices.columns) == ["start_time", "price"]
    assert list(prices["price"]) == [90.0, 80.0]
    assert prices["start_time"].iloc[0] == pd.Timestamp("2026-12-07 00:00", tz="UTC")


def test_ignores_the_provider_that_reports_zero(elexon):
    elexon([
        row("2026-12-07T00:00:00Z", 0.0, provider="N2EXMIDP"),
        row("2026-12-07T00:00:00Z", 90.0),
    ])

    prices = fetch.fetch_prices("2026-12-07", "2026-12-08")

    assert list(prices["price"]) == [90.0]


def test_drops_a_zero_price_with_no_trades_but_keeps_a_real_one(elexon):
    elexon([
        row("2026-12-07T00:00:00Z", 0.0, volume=0.0),
        row("2026-12-07T00:30:00Z", 0.0, volume=1442.8),
    ])

    prices = fetch.fetch_prices("2026-12-07", "2026-12-08")

    assert list(prices["start_time"]) == [pd.Timestamp("2026-12-07 00:30", tz="UTC")]


def test_leaves_out_the_end_time(elexon):
    elexon([row("2026-12-07T23:30:00Z", 70.0), row("2026-12-08T00:00:00Z", 60.0)])

    prices = fetch.fetch_prices("2026-12-07", "2026-12-08")

    assert list(prices["price"]) == [70.0]


def test_stops_if_elexon_returns_an_error(elexon):
    elexon([], status=400)

    with pytest.raises(requests.HTTPError):
        fetch.fetch_prices("2026-12-07", "2026-12-08")


def test_demand_forecast_keeps_only_the_day_asked_for(elexon):
    elexon([
        {"startTime": t, "publishTime": "2026-12-06T17:17:00Z", "boundary": b, "nationalDemand": v}
        for t, b, v in [
            ("2026-12-06T23:30:00Z", "N", 1),
            ("2026-12-07T00:00:00Z", "N", 2),
            ("2026-12-07T00:00:00Z", "B1", 3),  # one region, not the whole country
            ("2026-12-08T00:00:00Z", "N", 4),
        ]
    ])

    demand = fetch.fetch_demand_forecast("2026-12-07")

    assert list(demand.columns) == ["start_time", "publish_time", "value"]
    assert list(demand["value"]) == [2]
    assert demand["publish_time"].iloc[0] == pd.Timestamp("2026-12-06 17:17", tz="UTC")


def test_wind_forecast_keeps_only_the_day_asked_for(elexon):
    elexon([
        {"startTime": t, "publishTime": "2026-12-06T15:30:00Z", "generation": v}
        for t, v in [("2026-12-06T23:00:00Z", 1), ("2026-12-07T00:00:00Z", 2), ("2026-12-08T00:00:00Z", 3)]
    ])

    assert list(fetch.fetch_wind_forecast("2026-12-07")["value"]) == [2]


def test_solar_forecast_leaves_out_wind(elexon):
    elexon([
        {"startTime": "2026-12-07T12:00:00Z", "publishTime": "2026-12-06T16:45:00Z", "psrType": p, "quantity": v}
        for p, v in [("Solar", 900.5), ("Wind Offshore", 5000), ("Wind Onshore", 3000)]
    ])

    assert list(fetch.fetch_solar_forecast("2026-12-07", "2026-12-08")["value"]) == [900.5]


def test_auction_prices_get_the_publish_time_of_their_auction(monkeypatch):
    reply = requests.Response()
    reply.status_code = 200
    reply._content = (
        "Date,Delivery Period,Price\n"
        "2026-07-07,21:00 - 22:00,70.0\n"
        "2026-07-07,22:00 - 23:00,75.0\n"  # midnight in Paris: the next day's auction
        "2026-12-07,22:00 - 23:00,80.0\n"
        "2026-12-07,23:00 - 00:00,85.0\n"  # midnight in Paris in winter
        "2026-12-20,10:00 - 11:00,99.0\n"
    ).encode()
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: reply)

    auction = fetch.fetch_auction_prices("2026-07-01", "2026-12-10")

    assert list(auction["value"]) == [70.0, 75.0, 80.0, 85.0]
    assert [str(t)[:16] for t in auction["publish_time"]] == [
        "2026-07-06 12:00", "2026-07-07 12:00", "2026-12-06 12:00", "2026-12-07 12:00",
    ]
