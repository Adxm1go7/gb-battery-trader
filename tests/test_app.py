"""Run the real page, without a browser, on the saved results."""

import datetime
import json
import os
import shutil
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture
def page():
    page = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not page.exception
    return page


def shown(page):
    return {metric.label: metric.value for metric in page.metric}


def test_ranks_every_strategy_over_the_whole_test(page):
    results = page.dataframe[0].value.set_index("Strategy")

    assert len(results) == 7
    assert results.loc["Best possible", "Profit"] == "£1,869,619"
    assert results.loc["Optimiser (auction)", "Share of best possible"] == pytest.approx(82.6, abs=0.1)
    assert results.loc["Fixed-time rule", "Losing days"] == 104


def test_shows_the_profit_for_the_chosen_day(page):
    page.date_input[0].set_value(datetime.date(2026, 11, 14))
    page.selectbox[0].set_value("Fixed-time rule").run()

    assert not page.exception
    assert shown(page)["Fixed-time rule"] == "-£2,338"
    assert shown(page)["Best possible"] == "£100"


def test_explains_when_a_day_has_missing_data(page):
    page.date_input[0].set_value(datetime.date(2026, 12, 1)).run()

    assert not page.exception
    assert "missing" in page.info[0].value
    assert "Best possible" not in shown(page)


@pytest.mark.parametrize("day", [datetime.date(2026, 3, 29), datetime.date(2026, 10, 25)])
def test_works_when_the_clocks_change(page, day):
    page.date_input[0].set_value(day).run()

    assert not page.exception
    assert "Best possible" in shown(page)


def test_compares_two_strategies_side_by_side(page):
    assert [box.value for box in page.selectbox] == ["Optimiser (ML)", "Best possible"]
    assert len(page.get("plotly_chart")) == 2


def test_either_side_can_show_any_strategy(page):
    page.date_input[0].set_value(datetime.date(2026, 11, 14))
    page.selectbox[0].set_value("Best possible").run()

    assert not page.exception  # both sides now show the same strategy
    assert [m.value for m in page.metric if m.label == "Best possible"] == ["£100", "£100"]


def charts_on(page):
    return [json.loads(chart.proto.spec) for chart in page.get("plotly_chart")]


def test_only_optimisers_show_a_forecast_line(page):
    lines = [[line["name"] for line in chart["data"]] for chart in charts_on(page)]

    assert "Forecast price" in lines[0]  # Optimiser (ML)
    assert "Forecast price" not in lines[1]  # Best possible


def test_both_charts_use_the_same_price_scale(page):
    charts = charts_on(page)
    ranges = [chart["layout"]["yaxis"].get("range") for chart in charts]

    assert ranges[0] is not None
    assert ranges[0] == ranges[1]


def test_picks_up_new_results_without_a_restart(tmp_path):
    project = Path(__file__).parent.parent
    shutil.copy(project / "app.py", tmp_path)
    shutil.copytree(project / "results", tmp_path / "results")
    page = AppTest.from_file(str(tmp_path / "app.py"), default_timeout=30).run()
    assert len(page.dataframe[0].value) == 7

    # Save new results with one strategy fewer, as if compare.py had been run again.
    profits = tmp_path / "results" / "profits.csv"
    pd.read_csv(profits, index_col="day").drop(columns="Optimiser (yesterday)").to_csv(profits)
    os.utime(profits, (2_000_000_000, 2_000_000_000))
    page.run()

    assert not page.exception
    assert len(page.dataframe[0].value) == 6


def test_explains_every_strategy_in_the_table(page):
    text = " ".join(block.value for block in page.markdown)
    for strategy in page.dataframe[0].value["Strategy"]:
        assert f"**{strategy}:**" in text


def test_credits_both_data_sources(page):
    footer = page.caption[-1].value
    assert "Elexon" in footer
    assert "National Energy System Operator" in footer


def test_reports_how_often_the_llm_broke_the_rules(page):
    text = " ".join(block.value for block in page.markdown)
    assert "15 of 343 days" in text
    assert "failed on 0" in text


def test_results_are_ranked_by_share_of_best_possible(page):
    shares = list(page.dataframe[0].value["Share of best possible"])
    assert shares == sorted(shares, reverse=True)
