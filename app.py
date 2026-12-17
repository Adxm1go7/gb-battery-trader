"""The dashboard. Run with: streamlit run app.py"""

import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

RESULTS = Path(__file__).parent / "results"
RULE, BEST = "Fixed-time rule", "Best possible"
SLIM, WIDE = 704, 1200  # section widths in pixels


@st.cache_data
def load_results():
    schedules = pd.read_csv(RESULTS / "schedules.csv", parse_dates=["start_time"])
    profits = pd.read_csv(RESULTS / "profits.csv", index_col="day")
    return schedules, profits


def pounds(amount):
    return f"{'-' if amount < 0 else ''}£{abs(amount):,.0f}"


def draw_day(table, strategy):
    """Draw one day's prices, marking when the battery charged and discharged."""
    # Number the half-hours instead of using clock times, because 01:00 happens
    # twice on the day the clocks go back.
    uk_time = table["start_time"].dt.tz_convert("Europe/London")
    labels = uk_time.dt.strftime("%H:%M")
    ticks = table.index[(uk_time.dt.minute == 0) & (uk_time.dt.hour % 3 == 0)]

    # Fix the price scale, so that two charts of the same day line up exactly.
    low, high = table["price"].min(), table["price"].max()
    gap = max((high - low) * 0.08, 1)

    fig = go.Figure()
    fig.add_scatter(
        x=table.index, y=table["price"], customdata=labels, name="Price", mode="lines",
        line={"color": "#8a8a8a", "width": 2},
        hovertemplate="%{customdata}: £%{y:.2f}<extra></extra>",
    )
    for action, name, color, symbol in [
        (1, "Charging (buying)", "#2a78d6", "triangle-down"),
        (-1, "Discharging (selling)", "#eb6834", "triangle-up"),
    ]:
        chosen = table[table[strategy] == action]
        fig.add_scatter(
            x=chosen.index, y=chosen["price"], name=name, mode="markers", hoverinfo="skip",
            marker={"color": color, "symbol": symbol, "size": 13, "line": {"color": "white", "width": 1}},
        )
    fig.update_layout(
        height=400, margin={"l": 0, "r": 0, "t": 40, "b": 0}, hovermode="x",
        legend={"orientation": "h", "y": 1.12, "x": 0},
        xaxis={"title": "UK time", "tickvals": ticks, "ticktext": labels[ticks], "showgrid": False},
        yaxis={"title": "Price (£/MWh)", "range": [low - gap, high + gap]},
    )
    return fig


def centred(width):
    """Return a centred section of the page. It shrinks to fit smaller screens."""
    return st.container(horizontal_alignment="center").container(width=width)


schedules, profits = load_results()
totals = profits.sum()

st.set_page_config(page_title="Can an AI trade a battery?", page_icon="🔋", layout="wide")
with centred(SLIM):
    st.title("Can an AI trade a battery?")
    st.write(
        "Electricity prices in Great Britain change every half-hour. A battery can make money by "
        "charging when power is cheap and selling when it is expensive. This project tests different "
        "ways of choosing those times, using real prices and a virtual 50 MW / 100 MWh battery."
    )
    st.write(
        "**The battery loses 15% of the energy it stores:** it buys 100 MWh but can only sell 85 MWh. "
        "So the selling price must be about 18% higher than the buying price just to break even. "
        "It can fill and empty once a day, and each takes 2 hours."
    )

    st.subheader(f"Results over {len(profits)} days")
    left, middle, right = st.columns(3)
    left.metric(f"{RULE}, all days", f"£{totals[RULE] / 1e6:.2f}m")
    middle.metric(f"{BEST}, all days", f"£{totals[BEST] / 1e6:.2f}m")
    right.metric("Share captured by the rule", f"{totals[RULE] / totals[BEST]:.0%}")
    st.caption(
        f"**{RULE}** buys 02:00-04:00 and sells 17:00-19:00 every day. "
        f"**{BEST}** knows every price in advance, so it is the most any strategy here could make."
    )

    st.subheader("Compare two strategies on one day")
    day = st.date_input(
        "Day", datetime.date(2026, 12, 8), format="DD/MM/YYYY", width=340,
        min_value=datetime.date.fromisoformat(profits.index.min()),
        max_value=datetime.date.fromisoformat(profits.index.max()),
    )

if str(day) not in profits.index:
    centred(SLIM).info("Some data is missing for this day, so it was left out of the results. Try another day.")
else:
    table = schedules[schedules["day"] == str(day)].reset_index(drop=True)
    numbers = pd.DataFrame({
        "UK time": table["start_time"].dt.tz_convert("Europe/London").dt.strftime("%H:%M"),
        "Price (£/MWh)": table["price"],
    })

    names = list(profits.columns)
    for column, side, default in zip(centred(WIDE).columns(2, gap="large"), ["First", "Second"], [RULE, BEST]):
        with column:
            strategy = st.selectbox(f"{side} strategy", names, index=names.index(default))
            st.metric(strategy, pounds(profits.loc[str(day), strategy]))
            st.plotly_chart(draw_day(table, strategy), config={"displayModeBar": False}, key=side)
        numbers[strategy] = table[strategy].map({1: "Charging", 0: "", -1: "Discharging"})

    with centred(SLIM).expander("See the numbers"):
        st.dataframe(numbers, hide_index=True)

centred(SLIM).caption(
    "Limitations: ignores trading fees and battery wear. Prices are averages of short-term trades, "
    "so a real trader might not get exactly these prices. "
    "Contains BMRS data © Elexon Limited copyright and database right 2026."
)
