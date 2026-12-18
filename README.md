# Can an AI trade a battery?

A backtest of a virtual grid battery trading in the Great Britain electricity market. It compares a fixed schedule, an optimiser driven by different price forecasts, and an LLM, all on the same days and with the same battery.

**Live dashboard:** https://gb-battery-trader.streamlit.app

## Results

Tested on 343 days (16 Dec 2025 to 15 Dec 2026). The year before was used only for training and design choices.

| Strategy | Profit | Share of best possible | Losing days |
|---|---|---|---|
| Fixed-time rule | £0.61m | 32% | 104 |
| Optimiser with yesterday's prices | £1.05m | 56% | 56 |
| Optimiser with ML forecast | £1.32m | 70% | 36 |
| Optimiser with ML + auction prices | £1.50m | 80% | 28 |
| LLM (Gemma 4 12B, run locally) | £1.14m | 61% | 59 |
| **Optimiser with day-ahead auction prices** | **£1.54m** | **83%** | **20** |
| Best possible (knows prices in advance) | £1.87m | 100% | 0 |

**Main finding:** the random forest more than doubled the fixed rule's profit, but didn't beat the day-ahead auction price, which already contains most of the same information. Adding the model to the auction price didn't help either.

**LLM finding:** Gemma 4 12B saw the same table as the optimisers, including the auction prices and the ML forecast, yet did worse than following either one. It traded 4 slots on nearly every day, even when the price gap couldn't cover the 15% energy loss. Its first plan broke the battery's rules on 15 of 343 days; each was fixed on one retry.

## What didn't work

**Correcting the auction price.** Instead of predicting the whole price, I trained the random forest to predict only how far the actual price lands from the auction price, then added that to the auction. On the validation months (Sep to Dec 2025), it made the forecast worse: an average error of £11.22/MWh against £10.16 for the auction alone, and 79.6% of the best possible profit against 80.4%. A cautious version with larger tree leaves scored £10.45, and a simple average correction for each time of day scored £10.00, an improvement too small to count.

The auction's errors average almost zero, but they are large (typically £15 to £52/MWh) and come from events after it closes, such as outages and forecast changes, which no 17:30 input can see. With nothing real to learn, the model learned noise. Since this was rejected on validation, the test year was never run with it.

## How it works

1. **Data:** half-hourly prices and demand, wind and solar forecasts from Elexon, plus day-ahead auction prices from NESO, stored in SQLite.
2. **Decision:** every evening at 17:30 UTC, each strategy chooses when to charge and discharge the next day.
3. **Forecasts:** a random forest predicts each half-hour's price. It is retrained every month on earlier days only.
4. **Optimiser:** given any set of prices, it finds the most profitable legal schedule by trying every split between charging and discharging.
5. **Scoring:** every schedule is scored on actual prices by the same simulator.

**Battery:** 50 MW / 100 MWh, 85% round-trip efficiency, one cycle a day, too small to move prices.

## Keeping the test honest

- Each forecast is stored with the time it was published. Strategies only see data published before the decision.
- Models train only on days that had finished by the decision time.
- Design choices were made on the first year only. The test year was run once with those choices fixed.
- The LLM is tested only on days after its training data ends, and the year is left out of its prompt.
- Profit is always calculated by code, never by the LLM.
- Days with missing data are skipped for every strategy.

## Limitations

- Ignores trading fees and battery wear.
- Prices are averages of short-term trades, so a real trader might not get exactly these prices.
- One fixed plan a day, with no trading during the day and no balancing services.

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate             # Windows. On Mac or Linux: source .venv/bin/activate
pip install -r requirements-dev.txt   # requirements.txt alone is enough for the dashboard

python -m src.load                 # download 2 years of data (about 10 minutes)
python -m src.compare              # run every strategy and save the results
streamlit run app.py               # open the dashboard
pytest                             # run the tests
```

The LLM's replies are saved in `results/`, so the steps above repeat its results without running it. To ask it again, install [Ollama](https://ollama.com), run `ollama pull gemma4:12b`, then `python -m src.llm gemma`.

## Code

| File | Purpose |
|---|---|
| `src/fetch.py`, `src/load.py`, `src/db.py` | Download data and store it in SQLite |
| `src/days.py` | UK trading days and the daily decision time |
| `src/battery.py` | Battery rules and profit |
| `src/strategies.py` | Fixed rule and optimiser |
| `src/forecast.py` | Price forecasts |
| `src/compare.py` | Run every strategy and save the results |
| `src/llm.py` | LLM trader |
| `app.py` | Streamlit dashboard |

**Built with:** Python, pandas, SQLite, scikit-learn, Streamlit, Plotly, Ollama, Gemma 4 12B.

## Data

Contains BMRS data © Elexon Limited copyright and database right 2026. Day-ahead auction prices supported by National Energy System Operator open data.
