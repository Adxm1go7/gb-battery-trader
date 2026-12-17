import json

import pandas as pd
import pytest
import requests

from src import fetch


def row(start_time, price, provider="APXMIDP"):
    """One price, in the format Elexon sends it."""
    return {"startTime": start_time, "dataProvider": provider, "price": price}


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


def test_leaves_out_the_end_time(elexon):
    elexon([row("2026-12-07T23:30:00Z", 70.0), row("2026-12-08T00:00:00Z", 60.0)])

    prices = fetch.fetch_prices("2026-12-07", "2026-12-08")

    assert list(prices["price"]) == [70.0]


def test_stops_if_elexon_returns_an_error(elexon):
    elexon([], status=400)

    with pytest.raises(requests.HTTPError):
        fetch.fetch_prices("2026-12-07", "2026-12-08")
