"""Download 2 years of data into the database. Run with: python -m src.load

It can be stopped at any time. Running it again carries on from where it stopped.
"""

from pathlib import Path

import pandas as pd

from src import db, fetch

DATABASE = Path("data/power.db")
START, END = "2024-12-16", "2026-12-16"  # END is not included


def load(conn, start, end):
    """Download everything needed for the UK days from start up to, but not including, end."""
    # A UK summer day starts at 23:00 UTC the evening before, so begin one day early.
    for week_start, week_end in _weeks(_add_days(start, -1), end):
        _download(conn, f"prices {week_start} to {week_end}",
                  lambda: db.save_prices(conn, fetch.fetch_prices(week_start, week_end)))
        _download(conn, f"solar {week_start} to {week_end}",
                  lambda: db.save_forecasts(conn, "solar", fetch.fetch_solar_forecast(week_start, week_end)))

    _download(conn, f"auction {start} to {end}",
              lambda: db.save_forecasts(conn, "auction", fetch.fetch_auction_prices(_add_days(start, -1), end)))

    for day in _days(start, end):
        _download(conn, f"demand {day}",
                  lambda: db.save_forecasts(conn, "demand", fetch.fetch_demand_forecast(day)))
        _download(conn, f"wind {day}",
                  lambda: db.save_forecasts(conn, "wind", fetch.fetch_wind_forecast(day)))


def missing_data(conn, start, end):
    """Count the missing half-hours in each column, with one row per day."""
    counts = {}
    for day in _days(start, end):
        table = db.inputs_for(conn, day)
        table["price"] = db.prices_for(conn, day)
        counts[day] = table.isna().sum()
    return pd.DataFrame(counts).T


def complete_days(conn, start, end):
    """Return the days with nothing missing. Every strategy uses only these."""
    missing = missing_data(conn, start, end)
    return list(missing.index[missing.sum(axis=1) == 0])


def _download(conn, name, download_and_save):
    """Do one download, unless it was already done."""
    if db.is_downloaded(conn, name):
        return
    with conn:  # save the data and the "done" note together, or neither
        download_and_save()
        db.mark_downloaded(conn, name)
    print("Downloaded", name)


def _add_days(day, days):
    return str((pd.Timestamp(day) + pd.Timedelta(days=days)).date())


def _days(start, end):
    return [str(day.date()) for day in pd.date_range(start, end, inclusive="left")]


def _weeks(start, end):
    return [(day, min(_add_days(day, 7), end)) for day in _days(start, end)[::7]]


if __name__ == "__main__":
    DATABASE.parent.mkdir(exist_ok=True)
    conn = db.connect(DATABASE)
    load(conn, START, END)

    missing = missing_data(conn, START, END)
    incomplete = missing[missing.sum(axis=1) > 0]
    print(f"{len(missing) - len(incomplete)} of {len(missing)} days are complete")
    if len(incomplete):
        print("Missing half-hours on the other days:")
        print(incomplete.to_string())
