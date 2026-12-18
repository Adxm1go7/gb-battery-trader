# Build plan: can an AI trade a battery?

**Goal:** compare three ways of trading a virtual battery on GB power prices: fixed times, forecast + optimiser, and an LLM.

[PROJECT_PLAN.md](PROJECT_PLAN.md) says what the project is. This file says how to build it.

**How we work:** one step at a time. Each step ends with passing tests, a commit, and you able to answer its "Understand" question.

## How it fits together

```
Elexon + NESO -> SQLite -> price forecast -> strategy picks a schedule -> simulator -> profit -> dashboard
```

Every strategy returns the same thing: a schedule for one day. One simulator scores them all on actual prices, so the comparison is fair.

## Decisions

| Topic | Decision |
|---|---|
| Trading price | Elexon Market Index, provider `APXMIDP`. The other provider, `N2EXMIDP`, returned £0 when checked, so filter it out. Also drop any `APXMIDP` price with zero volume: it shows £0 but means no trades |
| Decision time | 17:30 UTC the day before. Use only data published by then |
| Trading day | UK calendar day. Usually 48 half-hours, but 46 or 50 when clocks change. Store times in UTC |
| Full cycle | Buy 100 MWh over 4 half-hours, sell 85 MWh over 4 half-hours (25 MWh in, 21.25 MWh out each) |
| Daily limits | Start and end empty, finish charging before discharging, do nothing if no trade is profitable |

**Limitation to state in the README:** the Market Index is an average of short-term trades, so a real trader could not be sure of getting that exact price.

## Data sources (checked 17 Dec 2026)

Elexon paths start with `https://data.elexon.co.uk/bmrs/api/v1`.

| Data | Source | Notes |
|---|---|---|
| Prices | `/balancing/pricing/market-index` | Max 7 days per request |
| Demand forecast | `/forecast/demand/day-ahead/history` | Ask by publish time. Use `boundary` = `N` |
| Wind forecast | `/forecast/generation/wind/history` | Ask by publish time. Hourly |
| Solar forecast | `/forecast/generation/wind-and-solar/day-ahead` | Published about 16:45 UTC the day before |
| Day-ahead auction price | NESO: "Day-Ahead Power Exchange prices (Nord Pool)" | Hourly, from Sept 2021. Times are UTC. Publish time isn't given, so assume 12:00 UTC the day before. The last hour of the UK day belongs to the next auction, so it is unknown at decision time |

## Files

```
src/fetch.py       download data          src/forecast.py    price forecasts
src/db.py          SQLite read/write      src/llm.py         LLM strategy
src/days.py        UK days, decision time src/load.py        download everything
src/battery.py     simulator              src/compare.py     run all strategies
src/strategies.py  rule and optimiser     app.py             dashboard
tests/
```

## Steps

### 1. First data
- [x] `fetch_prices(start, end) -> DataFrame` with `start_time` (UTC) and `price`
- [x] Plot one week

**Done when:** the chart shows a daily pattern with no unexplained gaps.
**Understand:** why are prices usually higher in the early evening?

### 2. Simulator and strategies
- [x] `Battery` dataclass: 100 MWh, 50 MW, 85% efficiency
- [x] `simulate(prices, schedule, battery) -> profit`. A schedule has one value per half-hour: `1` charge, `0` idle, `-1` discharge. Reject illegal schedules
- [x] `rule_schedule(day)`: charge 02:00-04:00, discharge 17:00-19:00 UK time
- [x] `best_schedule(prices, battery)`: try every split of the day, pairing the cheapest half-hours before it with the priciest after it. Keep only profitable pairs, up to 4

**Tests:** buying at £50 and selling at £100 makes £3,500. Flat prices mean no trade. Negative prices work. Discharging before charging is rejected. 46 and 50 half-hour days work.
**Understand:** why must the selling price be about 18% above the buying price?

`best_schedule` does two jobs: with actual prices it gives the perfect-foresight ceiling, and with forecast prices it is the optimiser.

### 3. Full data pipeline
- [x] Load 2 years of prices and forecasts into SQLite, keeping each forecast's `publish_time`
- [x] Make it safe to stop and rerun without creating duplicates
- [x] `inputs_for(day)`: return only data published by the decision time
- [x] Report missing data. Skip incomplete days for every strategy

**Tests:** a forecast published at 17:31 UTC is excluded. Running the load twice adds no rows.
**Understand:** what is data leakage, and how does `publish_time` prevent it?

### 4. Dashboard: first version to show people
- [x] Streamlit page: pick a day, see prices, battery activity and profit for the rule and the ceiling
- [x] Put it online, reading a small results file instead of the full database (https://gb-battery-trader.streamlit.app)

**Done when:** a public link works. It can go on your CV from here.

### 5. Forecast and optimiser
- [x] Baselines: same price as yesterday (using the latest prices known at decision time), and the day-ahead auction price
- [x] Random forest using demand, wind, solar, time, weekday, season and recent prices
- [x] Train on older days, test on newer ones. Never shuffle
- [x] Feed each forecast into `best_schedule`

**Done when:** you have average price error and profit for all three forecasts.
**Understand:** why can a forecast with a bigger price error still make more money?

### 6. LLM trader
- [x] Give the LLM (Gemma 4 12B locally; Gemini optional) the same forecast and inputs as the optimiser. Ask for a JSON schedule
- [x] Check every reply in code. Retry once, then make no trade and count it as a failure
- [x] Save every prompt and reply, so reruns are free and repeatable
- [x] Keep the API key in `.env`, listed in `.gitignore`

**Check first:** the chosen model's training cutoff and free-tier limits. They decide how many days you can test.
**Tests:** broken JSON, the wrong number of half-hours and illegal schedules all end in no trade, not a crash.
**Understand:** why test only on days after the training cutoff?

### 7. Compare and write up
- [x] Run every strategy on the same days, all after the LLM's training cutoff
- [x] Report total profit, share of the ceiling captured, losing days and LLM failures
- [ ] LLM explains why days won or lost, using numbers calculated by code
- [ ] README: question, method, results, limitations, screenshots

**Done when:** a stranger can understand the result from the README in two minutes.

## If time runs short
Steps 1-5 make a complete project. Cut the LLM explanations first, then the LLM trader.

## Later
Outages, gas price, temperature, fees and battery wear.
