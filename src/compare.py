"""Run every strategy on every complete day and save the results. Run with: python -m src.compare"""

from pathlib import Path

import pandas as pd

from src import db, load
from src.battery import Battery, simulate
from src.strategies import best_schedule, rule_schedule

RESULTS = Path("results")
BATTERY = Battery()

# Each strategy takes the database and a day, and returns a schedule.
STRATEGIES = {
    "Fixed-time rule": lambda conn, day: rule_schedule(db.prices_for(conn, day).index.to_series()),
    "Best possible": lambda conn, day: best_schedule(db.prices_for(conn, day), BATTERY),
}


def compare(conn, days):
    """Return two tables: every half-hour's price and actions, and every day's profits."""
    schedules, profits = [], {}
    for day in days:
        prices = db.prices_for(conn, day)
        table = pd.DataFrame({"day": day, "start_time": prices.index, "price": prices.to_numpy()})
        profits[day] = {}
        for name, choose_schedule in STRATEGIES.items():
            table[name] = choose_schedule(conn, day)
            profits[day][name] = simulate(prices, table[name], BATTERY)
        schedules.append(table)

    return pd.concat(schedules, ignore_index=True), pd.DataFrame.from_dict(profits, orient="index")


if __name__ == "__main__":
    conn = db.connect(load.DATABASE)
    schedules, profits = compare(conn, load.complete_days(conn, load.START, load.END))

    RESULTS.mkdir(exist_ok=True)
    schedules.to_csv(RESULTS / "schedules.csv", index=False)
    profits.round(2).to_csv(RESULTS / "profits.csv", index_label="day")

    print(f"{len(profits)} days")
    print("Total profit (£):", profits.sum().round().to_dict())
    print("Losing days:", (profits < 0).sum().to_dict())
