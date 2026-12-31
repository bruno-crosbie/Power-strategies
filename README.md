# Power Strategies

Power and gas trading strategies for Great Britain and the United States, built on public data, backtested and paper traded.
**No real money. Not financial advice.**

**Website:** https://bruno-crosbie.github.io/Power-strategies/

## GB strategies
| Page | What it does | Code |
|---|---|---|
| [Combined GB strategy](https://bruno-crosbie.github.io/Power-strategies/mega/) | Day-ahead auction orders, one revision within the day and one position limit, with a daily paper trade | [`mega/`](mega/) |
| [Battery optimiser](https://bruno-crosbie.github.io/Power-strategies/battery/) | Schedules a battery across the day-ahead, intraday, ancillary and balancing markets, and compares 27 locations | [`battery/`](battery/) |
| [Imbalance model](https://bruno-crosbie.github.io/Power-strategies/imbalance.html) | Seven models compared, the best paper traded, with a [solar version](imbalance/SOLAR_INPUT.md) beside it | [`imbalance/`](imbalance/) |
| [Power station outages](https://bruno-crosbie.github.io/Power-strategies/remit.html) | Nine variants on REMIT outage messages, two paper traded | [`remit/`](remit/) |
| [Weather fade](https://bruno-crosbie.github.io/Power-strategies/weather-fade.html) | Whether prices react too strongly to weather, from day-ahead to quarter-ahead | [`weather-fade/`](weather-fade/) |
| [Five-model paper book](https://bruno-crosbie.github.io/Power-strategies/lab/#portfolio) | The live models as one book, with a weight search and a walk-forward check | [`portfolio/`](portfolio/) |

## GB market tools
| Page | What it does | Code |
|---|---|---|
| [Market model](https://bruno-crosbie.github.io/Power-strategies/market-model/) | Supply stack that gives a price for each hour, tested on 2025 and 2026 | [`gb-model/`](gb-model/) |
| [Weather engine](https://bruno-crosbie.github.io/Power-strategies/weather/) | Wind, solar and demand forecasts corrected daily, with a range and a confidence score other models can read | [`weather-engine/`](weather-engine/) |
| [Power station profiles](https://bruno-crosbie.github.io/Power-strategies/plants/) | How 242 stations and batteries bid, run and break down, and a score of outage notices | [`plant-profiles/`](plant-profiles/) |
| [Trading lab](https://bruno-crosbie.github.io/Power-strategies/lab/) | The strategies step by step in the browser, with settings that can be changed | [`lab/`](lab/) |
| [Market-making simulator](https://bruno-crosbie.github.io/Power-strategies/market-making/) | A market maker against an informed trader, settled at the real imbalance price | [`market-making/`](market-making/) |
| [Power terminal](https://bruno-crosbie.github.io/Power-strategies/terminal/) | Simulated hourly quotes for day-ahead to week-ahead power and options | [`market-making/v2/`](market-making/v2/) |

## Europe
| Page | What it does | Code |
|---|---|---|
| [Hydro and nuclear](https://bruno-crosbie.github.io/Power-strategies/hydro-nuclear/) | French nuclear availability and reservoir levels up to 26 weeks ahead, and their effect on prices | [`hydro-nuclear/`](hydro-nuclear/) |

## United States
| Page | What it does | Code |
|---|---|---|
| [US power and gas](https://bruno-crosbie.github.io/Power-strategies/us/) | Seven power markets, and a California strategy paper traded daily | [`us-power/`](us-power/) |
| [US gas storage forecast log](https://bruno-crosbie.github.io/Power-strategies/us-gas.html) | Weekly storage change forecast from weather before each EIA report | [`us-gas/`](us-gas/) |

## Europe
| Page | What it does | Code |
|---|---|---|
| [European gas storage and LNG](https://bruno-crosbie.github.io/Power-strategies/eu-gas/) | End-of-winter storage forecast, the LNG needed and the 2027 refill | [`eu-gas/`](eu-gas/) |

## Research
| Page | What it does | Code |
|---|---|---|
| [Power desk search](https://bruno-crosbie.github.io/Power-strategies/power-desk/) | Rules for GB and five US markets, and a daily paper trade of the GB auction rule | [`power-desk-search/`](power-desk-search/) |
| [How strategies adapt](https://bruno-crosbie.github.io/Power-strategies/strategy-adaptation/) | Retraining, losses and very large models | [`adaptation/`](adaptation/) |
| [Crack and spark spreads](https://bruno-crosbie.github.io/Power-strategies/spreads/) | Nine rules, one narrow pass | [`spreads/`](spreads/) |
| [Political responses to price shocks](https://bruno-crosbie.github.io/Power-strategies/political-shocks/) | Five rules, none passed | [`policy-shocks/`](policy-shocks/) |
| [UK and EU bill support](https://bruno-crosbie.github.io/Power-strategies/bill-support/) | Event study, main trade failed | [`bill-support-split/`](bill-support-split/) |
| [Failed research](https://bruno-crosbie.github.io/Power-strategies/failed-research/) | 35 failed ideas and two not settled | [`failed-research/`](failed-research/) |

Two studies have no page: [`solar-check/`](solar-check/) (satellite sunlight did not improve on NESO's solar forecast) and
[`french-nuclear/`](french-nuclear/) (river heat did not predict French nuclear cuts).

## Adding a page
Put `<script src="../site/nav.js"></script>` straight after `<body>`, add the page to the list in `docs/site/nav.js`, and add a card to `docs/index.html`.
Generated pages carry the tag in their template. `site/build_research.py` writes the data of the spreads, political and bill support pages.

# First 10-day tracker
The rest of this file describes the first test, which ended in October 2026. Its record is kept at https://bruno-crosbie.github.io/Power-strategies/tracker.html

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
- `report.py` – builds `results/dashboard.html` and `docs/tracker.html`
- `.github/workflows/paper-trade.yml` – runs `live.py` every 30 minutes on GitHub Actions and commits the results
