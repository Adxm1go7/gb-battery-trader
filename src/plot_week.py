"""Draw one week of prices. Run with: python -m src.plot_week"""

from pathlib import Path

import matplotlib.pyplot as plt

from src.fetch import fetch_prices

START, END = "2026-12-07", "2026-12-14"  # Monday to Sunday
CHART = Path("charts/first_week.png")

prices = fetch_prices(START, END)
uk_time = prices["start_time"].dt.tz_convert("Europe/London")

fig, ax = plt.subplots(figsize=(12, 5))
ax.plot(uk_time, prices["price"])
ax.set_title(f"GB electricity price, week starting {START}")
ax.set_xlabel("UK time (one point every 30 minutes)")
ax.set_ylabel("Price (£/MWh)")
ax.grid(alpha=0.3)
fig.tight_layout()

CHART.parent.mkdir(exist_ok=True)
fig.savefig(CHART)
print(f"{len(prices)} prices saved to {CHART}")
