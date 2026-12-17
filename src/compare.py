"""Run every strategy on the test days and save the results. Run with: python -m src.compare"""

from pathlib import Path

import pandas as pd

from src import db, load
from src.battery import Battery, simulate
from src.forecast import all_forecasts, build_table
from src.llm import LLMS, schedules_file
from src.strategies import best_schedule, rule_schedule

RESULTS = Path("results")
BATTERY = Battery()
TEST_START = "2025-12-16"  # the first year is only for training


def compare(conn, days, forecasts, llms=None):
    """Return two tables: every half-hour's prices and actions, and every day's profits.

    forecasts has one column per forecast, and each one gets its own optimiser.
    llms maps each LLM's name to its saved actions, one per half-hour.
    """
    llms = llms or {}
    schedules, profits = [], {}
    for day in days:
        prices = db.prices_for(conn, day)
        forecast = forecasts.loc[prices.index]

        strategies = {"Fixed-time rule": rule_schedule(prices.index.to_series())}
        for name in forecasts.columns:
            strategies[f"Optimiser ({name})"] = best_schedule(forecast[name], BATTERY)
        for name, actions in llms.items():
            strategies[name] = list(actions.loc[prices.index])
        strategies["Best possible"] = best_schedule(prices, BATTERY)

        # Every schedule is scored on the actual prices.
        profits[day] = {name: simulate(prices, plan, BATTERY) for name, plan in strategies.items()}

        table = pd.DataFrame({"day": day, "price": prices, **strategies})
        for name in forecasts.columns:
            table[f"Optimiser ({name}) forecast"] = forecast[name].round(2)
        schedules.append(table.rename_axis("start_time").reset_index())

    return pd.concat(schedules, ignore_index=True), pd.DataFrame.from_dict(profits, orient="index")


if __name__ == "__main__":
    conn = db.connect(load.DATABASE)
    table = build_table(conn, load.complete_days(conn, load.START, load.END))
    forecasts = all_forecasts(table, TEST_START)
    test = table[table["day"] >= TEST_START]
    # Add each LLM that has been run, and keep only the days every strategy has.
    days, llms, llm_summary = list(test["day"].unique()), {}, {}
    for key, llm in LLMS.items():
        if schedules_file(key).exists():
            saved = pd.read_csv(schedules_file(key), parse_dates=["start_time"], index_col="start_time")
            llms[llm["name"]] = saved["action"]
            per_day = saved.groupby("day")[["retried", "failed"]].first()
            llm_summary[llm["name"]] = {"days": len(per_day), **per_day.sum().to_dict()}
            days = [day for day in days if day in set(per_day.index)]

    schedules, profits = compare(conn, days, forecasts, llms)

    RESULTS.mkdir(exist_ok=True)
    schedules.to_csv(RESULTS / "schedules.csv", index=False)
    profits.round(2).to_csv(RESULTS / "profits.csv", index_label="day")
    pd.DataFrame(llm_summary).T.to_csv(RESULTS / "llm_summary.csv", index_label="strategy")

    print(f"{len(profits)} test days from {TEST_START}, with LLMs: {list(llms) or 'none'}")
    print("\nAverage price error (GBP/MWh):")
    print(forecasts.sub(test["price"], axis=0).abs().mean().round(2).to_string())
    summary = pd.DataFrame({
        "profit": profits.sum().round(),
        "share of best": (profits.sum() / profits["Best possible"].sum()).round(3),
        "losing days": (profits < 0).sum(),
    })
    print("\n" + summary.to_string())
