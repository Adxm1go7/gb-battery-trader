"""Download electricity market data from Elexon."""

import pandas as pd
import requests

from src.days import decision_time, half_hours

ELEXON_URL = "https://data.elexon.co.uk/bmrs/api/v1"


def fetch_prices(start, end):
    """Return half-hourly prices (£/MWh) from start up to, but not including, end.

    Dates are UTC, such as "2026-12-07". Elexon allows at most 7 days at a time.
    """
    prices = _get(
        "/balancing/pricing/market-index",
        {"from": f"{start}T00:00Z", "to": f"{end}T00:00Z"},
    )
    prices = prices[prices["dataProvider"] == "APXMIDP"]
    prices = prices[prices["volume"] > 0]  # no trades means no real price, though Elexon shows £0
    prices["start_time"] = pd.to_datetime(prices["startTime"], utc=True)
    prices = prices[prices["start_time"] < pd.Timestamp(end, tz="UTC")]

    return prices[["start_time", "price"]].sort_values("start_time", ignore_index=True)


def fetch_demand_forecast(day):
    """Return the national demand forecast (MW) for a UK day, as known at its decision time."""
    demand = _get("/forecast/demand/day-ahead/history", {"publishTime": _decision_text(day)})
    demand = demand[demand["boundary"] == "N"]
    return _keep_day(_tidy_forecast(demand, "nationalDemand"), day)


def fetch_wind_forecast(day):
    """Return the hourly wind forecast (MW) for a UK day, as known at its decision time."""
    wind = _get("/forecast/generation/wind/history", {"publishTime": _decision_text(day)})
    return _keep_day(_tidy_forecast(wind, "generation"), day)


def fetch_solar_forecast(start, end):
    """Return the half-hourly solar forecast (MW) between two UTC dates, at most 7 days apart."""
    solar = _get(
        "/forecast/generation/wind-and-solar/day-ahead",
        {"from": start, "to": end, "processType": "day ahead"},
    )
    solar = solar[solar["psrType"] == "Solar"]
    return _tidy_forecast(solar, "quantity")


def _get(path, params):
    """Ask Elexon for data and return it as a table. Raise an error if the request fails."""
    response = requests.get(ELEXON_URL + path, params={**params, "format": "json"}, timeout=30)
    response.raise_for_status()
    return pd.DataFrame(response.json()["data"])


def _decision_text(day):
    return decision_time(day).strftime("%Y-%m-%dT%H:%MZ")


def _tidy_forecast(rows, value_column):
    """Give every forecast the same three columns."""
    return pd.DataFrame({
        "start_time": pd.to_datetime(rows["startTime"], utc=True),
        "publish_time": pd.to_datetime(rows["publishTime"], utc=True),
        "value": rows[value_column],
    }).reset_index(drop=True)


def _keep_day(forecast, day):
    in_day = forecast["start_time"].isin(half_hours(day))
    return forecast[in_day].reset_index(drop=True)
