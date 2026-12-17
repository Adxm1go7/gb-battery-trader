# Can an AI trade a battery?

A backtested arbitrage simulator for the Great Britain (GB) power market that compares three ways of deciding when a virtual battery charges and discharges. Solo CV project for software engineering and analyst roles.

## Strategies to compare
1. **Rule:** charge and discharge at fixed times
2. **Optimiser:** pick the most profitable times from the ML price forecast
3. **LLM:** choose times from the forecast and market information

## Battery (starting assumptions)
- 100 MWh capacity, 50 MW max charge/discharge
- 85% round-trip efficiency, at most one full cycle a day
- Too small to move prices; ignores fees and wear

## Data
- **Elexon Insights API** (no key): https://data.elexon.co.uk/bmrs/api/v1
- **NESO Data Portal:** demand, wind and solar
- Price to start with: Elexon Market Index price, half-hourly (check this first)
- Inputs: demand forecast, wind and solar forecast, time/day/season, recent prices
- Later: outages, gas price, temperature

## Stack
Python, pandas, SQLite, scikit-learn, Streamlit, Gemini API (free tier)

## Phases
- [ ] **1. First data:** fetch one week of prices and plot it
- [ ] **2. Data pipeline:** 1-2 years of prices and forecasts in SQLite
- [ ] **3. Simulator:** battery logic, rule strategy, tests
- [ ] **4. Dashboard:** prices, battery activity, profit; put it online
- [ ] **5. ML forecast:** same-as-yesterday baseline, then random forest
- [ ] **6. Optimiser:** schedule from forecast prices
- [ ] **7. LLM trader:** fixed reply format, checked by code
- [ ] **8. Compare:** profit per strategy, plus a perfect-foresight ceiling
- [ ] **9. LLM explanations:** why each day won or lost
- [ ] **10. Polish:** README, screenshots, results, limitations

## Rules that keep results honest
- Set a daily decision time; use only information published before it
- Split data by date: train on older, test on newer
- Test the LLM only on days after its training cutoff
- All strategies get the same days and battery
- Profit is calculated by code, never by the LLM
- Keep API keys out of GitHub
