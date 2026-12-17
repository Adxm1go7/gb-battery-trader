"""Save market data to SQLite and read it back."""

import sqlite3

import pandas as pd

from src.days import decision_time, half_hours

FORECASTS = ["demand", "wind", "solar"]

# The primary keys stop the same row being stored twice.
TABLES = """
CREATE TABLE IF NOT EXISTS prices (
    start_time TEXT PRIMARY KEY,
    price REAL
);
CREATE TABLE IF NOT EXISTS forecasts (
    kind TEXT,
    start_time TEXT,
    publish_time TEXT,
    value REAL,
    PRIMARY KEY (kind, start_time, publish_time)
);
CREATE TABLE IF NOT EXISTS downloads (
    name TEXT PRIMARY KEY
);
"""


def connect(path):
    """Open the database, creating its tables if they don't exist yet."""
    conn = sqlite3.connect(path)
    conn.executescript(TABLES)
    return conn


def save_prices(conn, prices):
    rows = zip(_to_text(prices["start_time"]), prices["price"])
    conn.executemany("INSERT OR REPLACE INTO prices VALUES (?, ?)", rows)


def save_forecasts(conn, kind, forecast):
    rows = [
        (kind, start, published, value)
        for start, published, value in zip(
            _to_text(forecast["start_time"]), _to_text(forecast["publish_time"]), forecast["value"]
        )
    ]
    conn.executemany("INSERT OR REPLACE INTO forecasts VALUES (?, ?, ?, ?)", rows)


def prices_for(conn, day):
    """Return the day's actual prices. Use these only to score a schedule, never to choose one."""
    times = half_hours(day)
    rows = conn.execute(
        "SELECT start_time, price FROM prices WHERE start_time BETWEEN ? AND ?", _first_last(times)
    )
    return _to_series(rows, times)


def inputs_for(conn, day):
    """Return the day's forecasts, using only what was published by the decision time.

    One row per half-hour and one column per forecast. Missing values are NaN.
    """
    times = half_hours(day)
    inputs = pd.DataFrame(index=times)
    for kind in FORECASTS:
        rows = conn.execute(
            """SELECT start_time, value FROM forecasts
               WHERE kind = ? AND start_time BETWEEN ? AND ? AND publish_time <= ?
               ORDER BY publish_time""",
            (kind, *_first_last(times), _to_text([decision_time(day)])[0]),
        )
        inputs[kind] = _to_series(rows, times)

    # Wind is hourly, so use each hour's value for its second half too.
    inputs["wind"] = inputs["wind"].ffill(limit=1)
    return inputs


def is_downloaded(conn, name):
    return conn.execute("SELECT 1 FROM downloads WHERE name = ?", (name,)).fetchone() is not None


def mark_downloaded(conn, name):
    conn.execute("INSERT INTO downloads VALUES (?)", (name,))


def _to_text(times):
    """Write UTC times as text that sorts in time order, such as 2026-12-07T00:30:00Z."""
    return list(pd.DatetimeIndex(times).strftime("%Y-%m-%dT%H:%M:%SZ"))


def _first_last(times):
    return _to_text([times[0], times[-1]])


def _to_series(rows, times):
    """Line rows up with the day's half-hours. If a time repeats, the last row wins."""
    values = dict(rows)
    return pd.Series([values.get(t) for t in _to_text(times)], index=times, dtype=float)
