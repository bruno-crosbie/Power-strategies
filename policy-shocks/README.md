# Political responses to price shocks

Tests whether energy prices can be traded after a supply cut, a government rescue, a stock release, a net zero subsidy decision or a generator tax. Rules, event list and code were committed before scoring ([RULES.md](RULES.md)).

## Result: no rule passed
| Rule | Trades | Won | Average net | Development | Unseen | Random dates at least as good |
|---|---|---|---|---|---|---|
| Buy gas after a supply cut | 10 | 60% | +9.9% | +18.2% | -2.6% | 22% |
| Sell gas after a rescue | 7 | 71% | -0.5% | -0.5% | -0.3% | 78% |
| Sell crude after a stock release | 10 | 50% | -1.0% | -0.5% | -2.8% | 41% |
| Oppose net zero news | 22 | 64% | +1.9% | +1.2% | +2.5% | 14% |
| Sell taxed generators | 8 | 63% | 0.0% | -0.5% | +1.6% | 34% |

- Net zero passed two of three marks. It failed the comparison with random dates, and depends on the 20-day exit and on EU and UK events. It is suitable for paper trading only.
- Gas rescue: two losses (July 2022, September 2026) cancel five wins.
- Governments intervened within 28 days on about half of the days when gas was at least 1.5 times its 250-day average.

## Changes after scoring
- Sources were added for 13 event dates. No date, event or rule changed, so results did not change.
- `diagnose.py` was written after the main result. It includes one event found later (UK pause of the 2027 auction, +6.9%), which is not in the scored sample.

## Limitations
- Events were chosen by hand with the 2022 outcome known. Few trades per rule.
- Gas has no 5 September 2022 price, so that entry is one day late.
- 18 event dates are marked as not fully checked in `events.csv`.

## Run
`python study.py DATA_DIR`, then `python diagnose.py DATA_DIR`. Inputs: TTF and NBP front month and share prices (unofficial copies of Yahoo Finance data), Brent spot (EIA). Reuse rights are uncertain, so prices are not stored here. The page from `build_page.py` draws the gas price and is kept private for the same reason.
