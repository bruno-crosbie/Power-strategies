# Market-making simulator

A market maker quotes a bid and an offer for every half-hour of GB power, from 6 h to 30 min before delivery, and requotes
every 30 minutes and after every trade. An informed trader and random customers trade against it. Whatever each side holds
at delivery is settled at the real imbalance price (Elexon system price).

Page: https://bruno-crosbie.github.io/Power-strategies/market-making/

## Results of the two sealed entries
Simulated £, mean of 20 random sets of customers. Market maker: `entries/consensus`. Trader: `entries/challenger`.

| Period | Market maker | Trader | Customers |
|---|---|---|---|
| Backtest 2022-23 (both sides tuned here) | -1,114,637 | 2,734,471 | -1,619,834 |
| Warm-up 1 Jan 2024 - 22 Dec 2026 (played once, code sealed) | 999,170 | 837,841 | -1,837,011 |

The trader had the lower mean forecast error in every year. With the two forecasts swapped the market maker would have won
2022-23 by about £4.3m. The warm-up lead of £161k is not firm: 8 January 2025 alone gave the market maker £234k more than the
trader. The live season from 1 January 2027 decides the winner. The size of the profits depends on the assumed number of customers.

With the reference players the market maker led both periods (`results/reference/`).

## Files
| File | Purpose |
|---|---|
| `rules.json` | Locked rules |
| `dataset.py` | Market state per slot and quoting time, using only what was public then |
| `players.py` | Interface for both sides |
| `maker/fair_price.py`, `maker/quoting.py` | Reference market maker: monthly ridge regressions; gap, reaction to trades, position shift |
| `trader/reference.py` | Reference trader: boosted trees and a gain threshold |
| `engine.py` | Referee: clock, matching, settlement |
| `forecasts.py`, `run.py` | Monthly walk-forward fit, backtest, warm-up, score |
| `fairness.py` | Balance test used to set the quote limit and customer rate |
| `live.py`, `entries.json`, `live/` | Evening run, player versions by date, live record |
| `entries/` | The two sealed entries and their published fingerprints; not to be edited |
| `seal.py`, `TRADER_BRIEF.md` | Sealed entries and the brief for the opposing side |
| `export_page.py` | Data for `docs/market-making/` |

## Run
```
pip install -r requirements.txt pytest
python dataset.py DATA_DIR 2026-12-23     # DATA_DIR: output of remit/src/pull_*.py
python run.py forecasts && python run.py all && python run.py reference && python fairness.py && python export_page.py
python -m pytest tests -q
```

## Assumptions and limits
- No historical GB intraday order book was available. Quotes and trades are simulated; only information and settlement are real.
- Customers: random direction, 5 MW each, chance of trading falls as the quote moves away from a public forecast. This sets
  the level of the market maker's income.
- The £6/MWh quote limit and the customer rate were chosen so that, with the two forecasts swapped between the sides, neither
  side has an advantage on 2022-23 (`results/fairness.json`). With identical forecasts the market maker still earns from customers.
- Historical imbalance prices are from the latest settlement run. The live record uses the value available that evening.
- The tree models are sensitive to small changes in its training data: rounding the inputs moved its price view by
  about £2/MWh on average on two test days. Each live day is therefore played once and never recomputed.
- One market maker, no fees, no credit limits. Holding positions to imbalance on purpose attracts regulatory attention in GB.
