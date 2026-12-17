"""The dashboard. Run with: streamlit run app.py"""

import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

RESULTS = Path(__file__).parent / "results"
ML, BEST = "Optimiser (ML)", "Best possible"
EXPLANATIONS = {
    "Fixed-time rule": "buys 02:00-04:00 and sells 17:00-19:00 every day, whatever the price.",
    "Optimiser (yesterday)": "expects the latest known prices, usually yesterday's, to repeat.",
    "Optimiser (auction)": "expects the prices set in the day-ahead auction, where companies trade "
    "electricity the morning before. This is the benchmark for the ML model to beat.",
    "Optimiser (ML)": "uses a machine learning model (a random forest) that predicts prices from "
    "demand, wind and solar forecasts, the time and recent prices.",
    "Optimiser (ML + auction)": "gives the same model the auction prices too, to test whether it "
    "knows anything the auction doesn't.",
    "LLM (Gemma 4 12B)": "Google's Gemma 4 12B, run on a home graphics card. It reads the same "
    "table as the optimisers (auction prices, ML forecast, recent prices, and demand, wind and solar "
    "forecasts) and picks the times itself.",
    "LLM (Gemini 3.8 Flash)": "Google's Gemini 3.8 Flash, online. It gets the same question as Gemma.",
    "Best possible": "sees the real prices in advance. This is impossible in real life, but it "
    "shows the most any strategy here could make.",
}
SLIM, WIDE = 704, 1200  # section widths in pixels


@st.cache_data
def load_results(last_changed):
    """Read the results. Streamlit remembers them until last_changed is different."""
    schedules = pd.read_csv(RESULTS / "schedules.csv", parse_dates=["start_time"])
    profits = pd.read_csv(RESULTS / "profits.csv", index_col="day")
    llm_summary = pd.read_csv(RESULTS / "llm_summary.csv", index_col="strategy")
    return schedules, profits, llm_summary


def pounds(amount):
    return f"{'-' if amount < 0 else ''}£{abs(amount):,.0f}"


def draw_day(table, strategy, price_range):
    """Draw one day's prices, marking when the battery charged and discharged."""
    # Number the half-hours instead of using clock times, because 01:00 happens
    # twice on the day the clocks go back.
    uk_time = table["start_time"].dt.tz_convert("Europe/London")
    labels = uk_time.dt.strftime("%H:%M")
    ticks = table.index[(uk_time.dt.minute == 0) & (uk_time.dt.hour % 3 == 0)]

    fig = go.Figure()
    fig.add_scatter(
        x=table.index, y=table["price"], customdata=labels, name="Actual price", mode="lines",
        line={"color": "#8a8a8a", "width": 2},
        hovertemplate="%{customdata}: £%{y:.2f}<extra></extra>",
    )
    if f"{strategy} forecast" in table:
        fig.add_scatter(
            x=table.index, y=table[f"{strategy} forecast"], name="Forecast price", mode="lines",
            line={"color": "#6a4ce2", "width": 2, "dash": "dot"},
            hovertemplate="Forecast: £%{y:.2f}<extra></extra>",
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
        height=420, margin={"l": 0, "r": 0, "t": 60, "b": 0}, hovermode="x",
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0},
        xaxis={"title": "UK time", "tickvals": ticks, "ticktext": labels[ticks], "showgrid": False},
        yaxis={"title": "Price (£/MWh)", "range": price_range},
    )
    return fig


def shared_range(table, strategies):
    """Return one price scale that fits every line, so charts of the same day line up."""
    forecasts = [f"{name} forecast" for name in strategies if f"{name} forecast" in table]
    prices = table[["price", *forecasts]]
    low, high = prices.min().min(), prices.max().max()
    gap = max((high - low) * 0.08, 1)
    return [low - gap, high + gap]


def centred(width):
    """Return a centred section of the page. It shrinks to fit smaller screens."""
    return st.container(horizontal_alignment="center").container(width=width)


last_changed = [
    (RESULTS / name).stat().st_mtime for name in ("schedules.csv", "profits.csv", "llm_summary.csv")
]
schedules, profits, llm_summary = load_results(last_changed)
totals = profits.sum().sort_values(ascending=False)  # best first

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
    st.dataframe(
        pd.DataFrame({
            "Strategy": totals.index,
            "Profit": totals.map(pounds),
            "Share of best possible": totals / totals[BEST] * 100,
            "Losing days": (profits < 0).sum()[totals.index],  # same order as totals
        }),
        hide_index=True,
        column_config={
            "Share of best possible": st.column_config.ProgressColumn(format="%.0f%%", max_value=100)
        },
    )
    st.markdown("**What each strategy does**")
    st.markdown("\n".join(f"- **{name}:** {EXPLANATIONS[name]}" for name in totals.index))
    for name, llm in llm_summary.iterrows():
        st.markdown(
            f"**{name}** had to follow the battery's rules. On {llm['retried']} of {llm['days']} days its "
            f"first plan broke a rule, so it was told why and asked again. It failed on {llm['failed']} "
            "days, which count as no trade."
        )
    st.markdown(
        "All four optimisers pick the most profitable times for the prices they expect. "
        "Only the price forecast is different, so the table shows which forecast is most useful."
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
    columns = centred(WIDE).columns(2, gap="large")
    strategies = [
        column.selectbox(f"{side} strategy", names, index=names.index(default))
        for column, side, default in zip(columns, ["First", "Second"], [ML, BEST])
    ]
    price_range = shared_range(table, strategies)
    for side, (column, strategy) in enumerate(zip(columns, strategies)):
        column.metric(strategy, pounds(profits.loc[str(day), strategy]))
        column.plotly_chart(
            draw_day(table, strategy, price_range), config={"displayModeBar": False}, key=f"chart {side}"
        )
        numbers[strategy] = table[strategy].map({1: "Charging", 0: "", -1: "Discharging"})

    with centred(SLIM).expander("See the numbers"):
        st.dataframe(numbers, hide_index=True)

centred(SLIM).caption(
    "Limitations: ignores trading fees and battery wear. Prices are averages of short-term trades, "
    "so a real trader might not get exactly these prices. "
    "Contains BMRS data © Elexon Limited copyright and database right 2026. "
    "Day-ahead auction prices supported by National Energy System Operator open data."
)
