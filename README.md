# UK power paper trading

Three GB power trading strategies, backtested on 12 months of Elexon data and paper-traded live for 10 days.
**No real money. Not financial advice.**

**Live dashboard:** https://bruno-crosbie.github.io/Power-strategies/

**Interactive Trading Lab:** https://bruno-crosbie.github.io/Power-strategies/lab/ - watch the models train, price a single trade, and move every parameter yourself. All maths runs in the browser on exported real data (`lab/`).

**Portfolio:** https://bruno-crosbie.github.io/Power-strategies/lab/#portfolio - the five live models run as one book, with adjustable weights and date ranges, a weight search under a drawdown limit and a walk-forward check (`portfolio/`).

## Market-making simulator
The [`market-making/`](market-making/) folder has a market maker that quotes every half-hour of GB power against an informed
trader and simulated customers, settled at the real imbalance price. Page:
https://bruno-crosbie.github.io/Power-strategies/market-making/

The GB power terminal quotes day-ahead, weekend and week-ahead power and weekly options, with new quotes every hour ([`market-making/v2/`](market-making/v2/)):
https://bruno-crosbie.github.io/Power-strategies/terminal/

## GB weather engine
The [`weather-engine/`](weather-engine/) folder corrects GB wind, solar and demand forecasts daily, and gives each hour a range and a confidence
score that other models can read. Page: https://bruno-crosbie.github.io/Power-strategies/weather/

## GB battery optimiser
The [`battery/`](battery/) folder forecasts prices and schedules a battery across the day-ahead, intraday, ancillary and balancing
markets, compares 27 locations and checks the result against real batteries. Page: https://bruno-crosbie.github.io/Power-strategies/battery/

## US gas storage forecast log
The [`us-gas/`](us-gas/) folder forecasts the weekly change in US gas storage from weather, before each EIA report, and scores it
afterwards. Page: https://bruno-crosbie.github.io/Power-strategies/us-gas.html

## Failed research
The [`failed-research/`](failed-research/) folder holds the rules, code and results of 35 trading ideas that failed and two that are not settled, and
the page lists each one with the step that failed. Page: https://bruno-crosbie.github.io/Power-strategies/failed-research/

## Weather fade research
The [`weather-fade/`](weather-fade/) folder tests whether forward power and gas prices lean too hard on the
weather, at week-ahead, month-ahead and quarter-ahead horizons. Write-up:
https://bruno-crosbie.github.io/Power-strategies/weather-fade.html

## Imbalance strategy (swarm)
The [`imbalance/`](imbalance/) folder pits seven models against each other on 2024 to 2026 Elexon data, keeps the one that survives a locked
2026 test, and paper-trades it live every 30 minutes. Dashboard: https://bruno-crosbie.github.io/Power-strategies/imbalance.html

## REMIT outage strategy (swarm)
The [`remit/`](remit/) folder trades GB power on REMIT outage messages. Nine variants built by competing agents were trained on
2021 to 2023 Elexon data and ranked on 2024; two survivors paper-trade live, updated every 3 hours. Dashboard:
https://bruno-crosbie.github.io/Power-strategies/remit.html

## Live solar check (cut)
The [`solar-check/`](solar-check/) folder tests whether satellite sunlight by 11:00 improves on NESO's afternoon solar forecast.
It did not on 2025, so no strategy was built from it.

## Solar input to the imbalance model
Adding NESO's solar forecast and Sheffield Solar's output estimate raised 2026 paper profit in the backtest. That
version is now paper traded live next to the current model, with its own record. Write-up: [`imbalance/SOLAR_INPUT.md`](imbalance/SOLAR_INPUT.md)

## French nuclear and river heat (cut)
The [`french-nuclear/`](french-nuclear/) folder tests whether river heat predicts French nuclear cuts and moves GB prices. The forecast
failed on 2023 and 2024, so no strategy was built from it.

## How a trade works
Each trade is 1 MW for one half-hour settlement period, entered at the Elexon market index price (MID) and settled at the
system imbalance price (SIP): P&L = position × (SIP − MID) × 0.5 MWh, less an assumed £2/MWh cost. Decisions use only data
published before the period's gate closure (60 min before it starts).

## Strategies
| Strategy | Idea | Data |
|---|---|---|
| Weather fade | Fade the price premium on unusually calm (low wind forecast) periods | Elexon WINDFOR, FUELHH |
| REMIT outage (simple, root) | Go long after a sudden unplanned trip of a ≥800 MW non-weather unit; the full swarm version is in `remit/` | Elexon REMIT |
| Imbalance momentum | The system's imbalance direction persists; follow unusually large recent NIV | Elexon system prices |

## Files
- `common.py` – Elexon API fetchers and the trade model
- `strategies.py` – the three strategies and their parameter grids
- `fetch_history.py`, `backtest.py` – download a year of data, pick settings on Oct–Jun, test on Jul–Oct → `results/backtest.json`
- `live.py` – one live step: decide the next tradeable half-hour, settle old trades, rebuild the dashboard
- `report.py` – builds `results/dashboard.html` and `docs/index.html`
- `.github/workflows/paper-trade.yml` – runs `live.py` every 30 minutes on GitHub Actions and commits the results
