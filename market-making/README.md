# Market-making simulator

A market maker quotes a bid and an offer for every half-hour of GB power, from 6 h to 30 min before delivery, and requotes
every 30 minutes and after every trade. An informed trader and random customers trade against it. Whatever each side holds
at delivery is settled at the real imbalance price (Elexon system price).

Page: https://bruno-crosbie.github.io/Power-strategies/market-making/

## Results with the reference players
Simulated £, mean of 20 random sets of customers.

| Period | Market maker | Trader | Customers |
|---|---|---|---|
| Backtest 2022-23 (settings chosen here) | 1,880,806 | -458,226 | -1,422,580 |
| Warm-up 1 Jan 2024 - 22 Dec 2026 (settings fixed) | 1,239,452 | 470,179 | -1,709,631 |

8 January 2025 (imbalance price £2,900/MWh) gave £443k of the £769k warm-up lead. In 2026 the trader was £28k ahead. The
size of the market maker's profit depends on the assumed number of customers.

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
| `seal.py`, `TRADER_BRIEF.md` | Sealed entries and the brief for the opposing side |
| `export_page.py` | Data for `docs/market-making/` |

## Run
```
pip install -r requirements.txt pytest
python dataset.py DATA_DIR 2026-12-23     # DATA_DIR: output of remit/src/pull_*.py
python run.py forecasts && python run.py all && python fairness.py && python export_page.py
python -m pytest tests -q
```

## Assumptions and limits
- No historical GB intraday order book was available. Quotes and trades are simulated; only information and settlement are real.
- Customers: random direction, 5 MW each, chance of trading falls as the quote moves away from a public forecast. This sets
  the level of the market maker's income.
- The £6/MWh quote limit and the customer rate were chosen so that, with the two forecasts swapped between the sides, neither
  side has an advantage on 2022-23 (`results/fairness.json`). With identical forecasts the market maker still earns from customers.
- Historical imbalance prices are from the latest settlement run. The live record uses the value available that evening.
- The boosted-tree trader is sensitive to small changes in its training data: rounding the inputs moved its price view by
  about £2/MWh on average on two test days. Each live day is therefore played once and never recomputed.
- One market maker, no fees, no credit limits. Holding positions to imbalance on purpose attracts regulatory attention in GB.
