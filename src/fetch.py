"""Download electricity market data."""

import pandas as pd
import requests

ELEXON_URL = "https://data.elexon.co.uk/bmrs/api/v1"


def fetch_prices(start, end):
    """Return half-hourly prices (£/MWh) from start up to, but not including, end.

    Dates are UTC, such as "2026-12-07". Elexon allows at most 7 days at a time.
    """
    response = requests.get(
        f"{ELEXON_URL}/balancing/pricing/market-index",
        params={"from": f"{start}T00:00Z", "to": f"{end}T00:00Z", "format": "json"},
        timeout=30,
    )
    response.raise_for_status()

    prices = pd.DataFrame(response.json()["data"])
    prices = prices[prices["dataProvider"] == "APXMIDP"]
    prices["start_time"] = pd.to_datetime(prices["startTime"], utc=True)
    prices = prices[prices["start_time"] < pd.Timestamp(end, tz="UTC")]

    return prices[["start_time", "price"]].sort_values("start_time", ignore_index=True)
