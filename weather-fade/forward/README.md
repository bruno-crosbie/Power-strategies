# Forward weather fade (GB power and gas quarterly forwards)

**Bet:** forward prices over-react to recent weather and recent spot prices, then revert. Tested against
**real** quotes: Ofgem's weekly volume-weighted prices of GB quarterly forward contracts (power £/MWh,
gas p/therm, broker data). Earlier research in `../strategies/weather_month_ahead.py` had to simulate the market.

**Dashboard:** https://bruno-crosbie.github.io/Power-strategies/weather-fade-forward.html

## How it trades
Decide each Sunday using data public by then, hold through the next trading week, mark to market at the
following week's average. 10 MW baseload power and 15,000 therms/day gas for a quarter; costs £1/MWh and
0.5 p/therm round trip. Train May 2022 to Dec 2023, validation 2024, hold-out 2025 to Sep 2026.

## Swarm result
9 variants from 3 agents (rules, ML, fair value) plus non-weather controls. Survive only if profitable in
train and validation with validation Sharpe ≥ 0.5. Two survived and ran once on the hold-out:

| Variant | Validation | Hold-out |
|---|---|---|
| control_fwd_reversal (no weather: fade the forward's own 3-week move) | +£875k, Sharpe 0.87 | −£1.95m, Sharpe −0.78 |
| gas_cold_rally_fade (sell gas after a cold-weather rally) | +£172k, Sharpe 0.62 | +£37k, Sharpe 0.08 |

No robust weather edge. Full table in `results/leaderboard.json`; hold-out use is logged in `results/holdout_used.json`.

## Caveats
- Ofgem does not say which quarterly contract each week refers to, so contract rolls may add jumps.
- The train period is short and dominated by the end of the 2022 energy crisis.
- Ofgem's indicators are "not intended for commercial use": fine for research, not for a live desk.

## Files
`data.py` (downloads to `data/`, git-ignored) · `swarm.py` (features, scoring, cut rule; `--final` for the
hold-out) · `variants/` · `dashboard.py` (builds `docs/weather-fade-forward.html`)
