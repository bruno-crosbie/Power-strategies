# Five US power and gas ideas

None of the five passed. Texas reserves came closest, with t 1.94 against a pass mark of 2. Rules were fixed in `RULES.md` and committed before the unseen prices were scored.

| Idea | Unseen period | Net after costs | t | Without best 5 days | Versions | Verdict |
|---|---|---|---|---|---|---|
| Texas reserves | 1 Apr to 19 Dec 2026 | +$0.64/MW per hour | 1.94 | +$0.38 | 12 | Fail, narrow: lead |
| Gas-day seam, New England | winters, 2014 and 2017 to Mar 2020 | +$2.20/MWh | 1.29 | -$0.67 | 12 | Fail |
| Neighbour price, New England | 2014, 2017 to Sep 2020 | -$0.39/MWh | -0.70 | -$0.69 | 24 | Fail |
| Fear memory, New York | 2006 to Sep 2020 | -$0.28/MWh | -0.50 | -$0.49 | 18 | Fail |
| Weekend gas package, Henry Hub | 2012 to 18 Dec 2026 | -$0.11/MMBtu | -0.85 | -$0.25 | 10 | Fail |

## Findings

- Texas reserves: the result falls to +$0.09 if the assumed $0.50 cost is doubled. July and August 2026 lost money. Unhedged, it made +$0.68, t 1.85.
- Neighbour price: on 24 June 2025 to 23 December 2026 it made +$3.12/MWh, t 2.3, against +$1.75 for selling every hour. Those prices had been used by earlier tests, so this is not clean evidence.
- Gas-day seam: 83 trading days in the unseen period, and the second half lost money.
- Fear memory: t 2.5 in the search period and negative on 15 unseen years, so the search result is consistent with selection.

## Limitations

- Costs are assumptions. Texas reserve offers without a plant can also attract reliability-commitment charges, which are not modelled.
- 1 MW trades with no effect on the auction price are assumed.
- Ideas 2 to 4 are scored on years before the search years.
- The first run's benchmark for idea 2 never traded because of a sign error. It was corrected after scoring. No rule or strategy result changed.
- All periods listed are now used. A further test needs prices after December 2026.

## Run

`python3 pull.py`, `python3 search.py`, `python3 score.py`, `python3 diagnose.py`. Data are written to `/tmp/f5` and are not stored here. The 2025-26 New England check also reads the project's `new_prices.parquet`, which is not in this repository. New York posting times come from the file stamps in the operator's monthly archives.
