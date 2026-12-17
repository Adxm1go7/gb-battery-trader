"""UK trading days. Days are text, such as "2026-12-07"."""

import pandas as pd


def half_hours(day):
    """Return the start of every half-hour in one UK day, in UTC."""
    start = pd.Timestamp(day, tz="Europe/London")
    end = start + pd.DateOffset(days=1)
    return pd.date_range(start, end, freq="30min", inclusive="left").tz_convert("UTC")


def decision_time(day):
    """Return the moment we must choose the day's schedule: 17:30 UTC the day before."""
    return pd.Timestamp(day, tz="UTC") - pd.Timedelta(days=1) + pd.Timedelta(hours=17, minutes=30)
