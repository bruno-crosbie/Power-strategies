# GB imbalance strategy

Paper trading only. Dashboard: https://bruno-crosbie.github.io/Power-strategies/imbalance.html

## The trade in one paragraph
Every half-hour, GB settles anyone who is out of balance at the system imbalance price (SIP). When the grid is short,
NESO buys expensive flexibility and SIP rises above the traded market price (MID). When it is long, SIP falls below.
90 minutes before each half-hour, the model estimates the chance that SIP will beat MID. If it is confident, it buys
(or sells) up to 50 MW at MID and is settled at SIP. P&L = MW × 0.5 h × (SIP − MID) − £1/MWh.

## Result
Seven variants competed (see the dashboard leaderboard). They were ranked on Jul to Dec 2025, and only the survivor
ran on the locked Jan to Nov 2026 test.

| | Linear NIV on test (Jan to Nov 2026) |
|---|---|
| Net P&L | about £19.9k on 8,100 MWh |
| Hit rate | 68% |
| Sharpe (daily, annualised) | 1.75 |
| Max drawdown | about −£6.7k |
| Break-even trading cost | about £3.46/MWh |

## Why it works
- **Imbalance is sticky.** Wind and demand forecast errors last for hours, so a system that was short 2.5 hours ago
  tends to still be short. The biggest positive weight is on the last settled NIV.
- **NESO tells you its view.** The indicated imbalance (IMBALNGC) is published before delivery. A large expected
  surplus points to a long system, so the model sells.
- **It wins on ordinary half-hours, not spikes.** The trades that landed on gaps above £50/MWh lost money in total.
  The profit comes from many modest, correct calls, mostly short calls when the system was long.

## What could break it
- **Execution cost.** The edge is about £3.50/MWh before costs. Real intraday liquidity close to gate closure could
  cost more than that, which would erase it. MID is an average price, not a guaranteed fill.
- **Crowding.** Batteries now chase NIV too, which shrinks the gap the model trades.
- **Regime change.** Market reform, new balancing services or a change to imbalance pricing rules would move the
  relationships the model learnt.
- **Regulation.** Deliberately leaving a position open to the imbalance price draws regulator attention in GB. A real
  desk would run this as a flexible asset optimising its own position, not as naked spill.
- **Data.** Historical SIPs are the latest settlement run, which can differ from the first published price a trader
  saw live. The live book uses first-published prices.

## What the swarm taught us
- The more complex LightGBM models looked as good or better on validation, but fell apart: removing 34 duplicated
  half-hours flipped one from +£3.1k to −£8.1k, and it lost £33k on test. Simple and stable beat clever and fragile.
- Trading costs decide everything. Persistence makes £226k gross on test but trades 11,000 times, so £3/MWh of
  slippage turns it into a £612k loss.

## Live timing
Each half-hour is decided 90 to 60 minutes before it starts. GitHub's own schedule started the job only every few
hours, so from 14 to 22 December 2026 most half-hours were never decided. Those gaps are left empty, not filled in
afterwards. Each run now starts the next one about 14 minutes later, using a 12 minute wait timer on the
`imbalance-timer` environment (Settings > Environments). GitHub's schedule only restarts the chain if it breaks.

## Files
| File | What it does |
|---|---|
| `config.py` | every setting: dates, split, position limit, costs |
| `data.py` | downloads 7 Elexon datasets with publish times (`python data.py`) |
| `features.py` | builds one row per half-hour using only data public 90 min before |
| `harness.py` | walk-forward scorer: `python harness.py valid`, then `python harness.py test NAME` |
| `variants/` | the seven competing models |
| `report.py`, `page_template.html` | build `docs/imbalance.html` |
| `live.py` | one live step: decide the open half-hour, settle old ones, rebuild the page |
| `solar_live.py` | the same live step for the version with solar inputs, kept in its own record |
| `weather_live.py` | the same live step for the version with weather engine inputs, kept in its own record |
| `solar_input.py`, `solar_checks.py`, `SOLAR_INPUT.md` | the solar study |
| `solar_history.parquet` | solar inputs to November 2026, so the live job does not download the archives again |
| `due.py` | tells the workflow whether a half-hour is waiting to be decided |
| `results/` | leaderboards, swarm decisions, per-variant trades, live book |
