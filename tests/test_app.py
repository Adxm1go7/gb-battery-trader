"""Run the real page, without a browser, on the saved results."""

import datetime
import json

import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture
def page():
    page = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not page.exception
    return page


def shown(page):
    return {metric.label: metric.value for metric in page.metric}


def test_shows_the_two_year_totals(page):
    assert shown(page)["Fixed-time rule, all days"] == "£1.43m"
    assert shown(page)["Best possible, all days"] == "£3.56m"
    assert shown(page)["Share captured by the rule"] == "40%"


def test_shows_the_profit_for_the_chosen_day(page):
    page.date_input[0].set_value(datetime.date(2026, 12, 12)).run()

    assert not page.exception
    assert shown(page)["Fixed-time rule"] == "-£1,356"
    assert shown(page)["Best possible"] == "£193"


def test_explains_when_a_day_has_missing_data(page):
    page.date_input[0].set_value(datetime.date(2026, 12, 1)).run()

    assert not page.exception
    assert "missing" in page.info[0].value
    assert "Best possible" not in shown(page)


@pytest.mark.parametrize("day", [datetime.date(2026, 3, 29), datetime.date(2025, 10, 26)])
def test_works_when_the_clocks_change(page, day):
    page.date_input[0].set_value(day).run()

    assert not page.exception
    assert "Best possible" in shown(page)


def test_compares_two_strategies_side_by_side(page):
    assert [box.value for box in page.selectbox] == ["Fixed-time rule", "Best possible"]
    assert len(page.get("plotly_chart")) == 2


def test_either_side_can_show_any_strategy(page):
    page.date_input[0].set_value(datetime.date(2026, 12, 12))
    page.selectbox[0].set_value("Best possible").run()

    assert not page.exception  # both sides now show the same strategy
    assert [m.value for m in page.metric if m.label == "Best possible"] == ["£193", "£193"]


def test_both_charts_use_the_same_price_scale(page):
    charts = [json.loads(chart.proto.spec) for chart in page.get("plotly_chart")]
    ranges = [chart["layout"]["yaxis"].get("range") for chart in charts]

    assert ranges[0] is not None
    assert ranges[0] == ranges[1]
