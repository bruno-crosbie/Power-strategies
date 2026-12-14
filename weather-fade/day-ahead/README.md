# Day-ahead weather fade (GB power)

**Bet:** the GB day-ahead auction over-prices extreme, uncertain wind forecasts. When this morning's wind
forecast is in the extreme 10% and the weather models disagree, take the other side: sell day-ahead on calm
days, buy on windy days, and close the position intraday. Paper trading only.

**Dashboard:** https://bruno-crosbie.github.io/Power-strategies/weather-fade-day-ahead.html
**Plan and four-head review:** https://claude.ai/artifact/EWg8JA4tsMMpntcEAPQ4DH

## Data (free, no keys)

| What | Source | Use |
|---|---|---|
| Day-ahead price (entry) | NESO Data Portal, N2EX GB day-ahead price, hourly | the price we trade at |
| Intraday price (exit) | Elexon Insights API, market index (MID, APX), half-hourly → hourly | where we close out |
| Imbalance price | Elexon Insights API, system prices | stress test only |
| Weather forecasts as issued | Open-Meteo previous-runs API: 100 m wind (ECMWF, GFS, ICON) at 8 GB wind-farm areas, temperature, solar | signals |
| Metered wind | Elexon FUELHH | checking the thesis only, never a model input |

## No-peeking rules

- Decision at 09:00 UK on D-1, before the N2EX auction closes at 09:50. Open-Meteo's `previous_day1` for
  most delivery hours comes from runs published *after* the auction, so day-ahead decisions use `previous_day2`
  (and `previous_day3` for momentum). See the docstring in `features.py`.
- "Extreme" and "disagree more than usual" are measured against the previous 90 days only.
- Train to 2025-12-31, validate to 2026-06-30. The hold-out after that is not evaluated until a final model is chosen.

## Swarm

`swarm.py` scores every module in `variants/` the same way (10 MW, £3/MWh, daily loss limit). A variant
survives only if it made money in training **and** validation with validation Sharpe ≥ 0.5; the top 2
survivors run once on the hold-out (`python swarm.py --final`, logged in `results/holdout_used.json`).
Results: `results/leaderboard.json` and the dashboard.

## Files

- `config.py` – every setting
- `data.py` – downloads to `data/` (git-ignored)
- `features.py` – one row per delivery hour, only what was known at decision time
- `backtest.py` – baseline rule, P&L, stress tests, attribution
- `dashboard.py` – builds `docs/weather-fade-day-ahead.html`
- `swarm.py`, `variants/` – competing variants and the leaderboard
- `run.py` – all of the above: `python run.py` (or `--no-download`)
