# Version 2: day-ahead and week-ahead

A market maker quotes GB power for delivery tomorrow and next week. A trader with its own forecast, simulated customers and
the person at the screen trade against it. Quotes are simulated, because no reusable daily history of GB forward quotes was
found. Each contract settles at the mean N2EX day-ahead price of its hours.

Page: https://bruno-crosbie.github.io/Power-strategies/terminal/

**Status:** the rules in `rules.json` are provisional. They will be locked before the contest starts. Quotes for today are not
running yet, so the page replays past days.

## Products

| Code | Product | Quoted | Lot | Maker limit |
|---|---|---|---|---|
| DA, DAP | Day-ahead base, peak (07:00-19:00 weekdays) | from 11:00 two days before delivery until 09:00 the day before | 5 MW | 50 MW |
| W1, W1P | Week ahead base, peak | Monday to Friday of the week before | 1, 2 MW | 10, 20 MW |

Weekend and two weeks ahead are in the referee but not on the page. Two weeks ahead stays out of the contest because the
forecast does not beat the mean of the last seven days.

## Rules

- Quotes are remade hourly, 07:00 to 17:00 UK time, from data published by then.
- The market maker shows up to three prices a side with a size at each. The referee cuts sizes that could break its limit.
- The trader starts with £500,000. Each open MWh ties up three times the recent forecast error of the product.
- Equity values open positions at a public forecast that neither side controls.
- Positions can be closed early at the current quote. The rest settles at the auction price.

## Forecast error

Mean absolute error of the market maker's forecast, £/MWh. Settings were chosen on 2022-23.

| | 2022 | 2023 |
|---|---|---|
| Day-ahead base | 26.0 | 9.6 |
| Day-ahead peak | 35.3 | 11.5 |
| Week ahead base | 49.5 | 12.2 |
| Week ahead peak | 56.5 | 14.0 |

Against the mean of the last seven days, day-ahead error is about a third lower in 2022 and a quarter lower in 2023. Week-ahead
error is 8-10% lower.

## Fairness

Two close forecasts were swapped between the sides on 2022-23. At a maximum half-gap of 0.05 forecast errors, the side with
the better forecast finished ahead both ways, with a tilt of about £142,000 to the market maker over the two years (8 draws).

## Files

`state.py` what was known at each hour; `curve.py` 1-20 day price forecast; `contracts.py` products; `engine2.py` referee;
`reference.py` reference players; `export_terminal.py` page data. The browser referee is `docs/terminal/js/engine.js`, and
`../tests/test_v2.py` checks that both give the same result.

Run from `market-making/`: `python v2/state.py history DIR`, `python v2/curve.py`, `python v2/contracts.py`,
`python v2/export_terminal.py DIR/remit_all_revisions.parquet`, where DIR holds the outage archive.
