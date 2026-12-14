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

## Round 3: better inputs (`swarm3.py`, `features3.py`, `data3.py`, `variants3/`)

Inputs the market itself sees before the 09:50 auction, back to Oct 2021 (4+ years of history):
Elexon's published wind (WINDFOR) and demand (NDF) forecasts, latest vintage by 09:00 UK on D-1;
gas price (ONS SAP, lagged 10 days); D-1 auction prices; D-2 realised spreads and wind forecast errors.
Variants may bid **auction limit orders** (sell only if the auction clears above a level fixed beforehand).
The leaderboard adds a **luck bar** (expected best Sharpe of N skill-less tries) so a lucky result is flagged.

| Finalist | Validation (H1 2026) | Hold-out (Jul to early Dec 2026, run once) |
|---|---|---|
| ridge_spread3 | +£7.8k, Sharpe 1.71, 147 h | +£32.0k, Sharpe 3.84, 515 h (+£21.7k at £5/MWh cost) |
| ridge_limit3 | +£10.0k, Sharpe 0.95, 582 h | +£41.2k, Sharpe 2.34, 1,067 h (+£19.9k at £5/MWh cost) |

Both make most of their money selling day-ahead, and most hold-out profit came from a few tight days in
late 2026 (top 5 days: 71% and 99% of P&L). Treat as promising, not proven: the next test is live paper trading.
Run: `python data.py`, `python data3.py`, then `python swarm3.py` (`--final` is already used, see `results/holdout_used.json`).

## Live paper trading (`live.py`, from delivery day 2026-12-15)

`.github/workflows/weather-fade.yml` runs `live.py` at 13:20 and 19:20 UTC. It records both round-3
finalists' positions for each new delivery day once the auction result is out, using only inputs
published by 09:00 UK on D-1, and settles hours once Elexon publishes the intraday index.
Ledger: `results/live/trades.csv`; summary: `results/live/summary.json`; shown on the dashboard.
