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

- Decision at 09:00 UK on D-1, before the N2EX auction closes at 09:50. Weather uses the D-1 00Z run
  (`previous_day1`) and, for momentum, the D-2 run. See the docstring in `features.py`.
- "Extreme" and "disagree more than usual" are measured against the previous 90 days only.
- Train to 2025-12-31, validate to 2026-06-30. The hold-out after that is not evaluated until a final model is chosen.

## Files

- `config.py` – every setting
- `data.py` – downloads to `data/` (git-ignored)
- `features.py` – one row per delivery hour, only what was known at decision time
- `backtest.py` – baseline rule, P&L, stress tests, attribution
- `dashboard.py` – builds `docs/weather-fade-day-ahead.html`
- `run.py` – all of the above: `python run.py` (or `--no-download`)
