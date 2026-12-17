"""Predict each day's prices, using only what was known at its decision time."""

import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from src import db

INPUTS = [
    "demand", "wind", "solar", "hour", "weekday", "month",
    "latest_price", "week_average", "recent_average",
]


def model_inputs(conn, day):
    """Return everything a forecast may use for one day, with one row per half-hour."""
    inputs = db.inputs_for(conn, day)
    uk_time = inputs.index.tz_convert("Europe/London")
    inputs["hour"] = uk_time.hour + uk_time.minute / 60
    inputs["weekday"] = uk_time.day_of_week  # Monday is 0
    inputs["month"] = uk_time.month

    # Look up the price at the same time of day, 1 to 7 days earlier. Unknown ones are NaN.
    known = db.known_prices(conn, day)
    earlier = pd.DataFrame(
        {days: known.reindex(inputs.index - pd.Timedelta(days=days)).to_numpy() for days in range(1, 8)},
        index=inputs.index,
    )
    inputs["latest_price"] = earlier.bfill(axis=1)[1]
    inputs["week_average"] = earlier.mean(axis=1)
    inputs["recent_average"] = known.iloc[-48:].mean()
    return inputs


def build_table(conn, days):
    """Return the inputs and actual price for every half-hour of the given days."""
    tables = []
    for day in days:
        table = model_inputs(conn, day)
        table["day"] = day
        table["price"] = db.prices_for(conn, day)
        tables.append(table)
    return pd.concat(tables)


def walk_forward(table, columns, test_start, trees=200):
    """Forecast every day from test_start, one month at a time.

    Before each month, train a new model on the days that had finished by the decision time.
    That leaves out the day just before the month, whose evening hasn't happened yet.
    """
    month = table["day"].str[:7]
    forecasts = []
    for this_month in sorted(month[table["day"] >= test_start].unique()):
        first_day = max(test_start, f"{this_month}-01")
        day_before = str((pd.Timestamp(first_day) - pd.Timedelta(days=1)).date())
        past = table[table["day"] < day_before]
        present = table[(month == this_month) & (table["day"] >= first_day)]

        model = RandomForestRegressor(
            n_estimators=trees, min_samples_leaf=20, max_features=0.5, random_state=0, n_jobs=-1
        )
        model.fit(past[columns], past["price"])
        forecasts.append(pd.Series(model.predict(present[columns]), index=present.index))
    return pd.concat(forecasts)


def all_forecasts(table, test_start):
    """Return one column per forecast, for every half-hour from test_start."""
    test = table[table["day"] >= test_start]
    return pd.DataFrame({
        "yesterday": test["latest_price"],
        "auction": test["auction"],
        "ML": walk_forward(table, INPUTS, test_start),
        "ML + auction": walk_forward(table, INPUTS + ["auction"], test_start),
    })
