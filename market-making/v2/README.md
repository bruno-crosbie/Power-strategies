# Version 2: forward products and options

A market maker quotes GB power for delivery tomorrow, at the weekend and next week, and options on next week. A trader with its own forecast, simulated customers and
the person at the screen trade against it. Quotes are simulated, because no reusable daily history of GB forward quotes was
found. Each contract settles at the mean N2EX day-ahead price of its hours. A delivery day runs from 23:00 to 23:00, as in the auction.

Page: https://bruno-crosbie.github.io/Power-strategies/terminal/

**Status:** the rules in `rules.json` are provisional. They will be locked before the contest starts.

## Products

| Code | Product | Quoted | Lot | Maker limit |
|---|---|---|---|---|
| DA, DAP | Day-ahead base, peak (07:00-19:00 weekdays) | from 11:00 two days before delivery until 09:00 the day before | 5 MW | 50 MW |
| WE | Weekend base | Monday to Friday 09:00 before | 2 MW | 20 MW |
| W1, W1P | Week ahead base, peak | Monday to Friday of the week before | 1, 2 MW | 10, 20 MW |

| OPT | Calls and puts on W1, five strikes | with W1 | 1 MW | 4 MW each |
| W2, M1 | Two weeks ahead, month ahead | weekdays | shown, not traded | |

Two weeks ahead is not traded because its forecast does not reliably beat the mean of the last seven days (74.0 against 72.2
£/MWh in 2022, 14.1 against 15.6 in 2023). Month ahead gives only 24 results in two years. Its forecast is the average of the
7-day and 28-day mean prices.

## Rules

- Quotes are remade hourly, 07:00 to 17:00 UK time, from data published by then.
- The market maker shows up to three prices a side with a size at each. The referee cuts sizes that could break its limit.
- The trader starts with £500,000. Each open MWh ties up three times the recent forecast error of the product.
  A bought option ties up its value instead.
- Equity values open positions at a public forecast that neither side controls.
- Positions can be closed early at the current quote. The rest settles at the auction price.

## Forecast error

Mean absolute error of the market maker's forecast, £/MWh. Settings were chosen on 2022-23.

| | 2022 | 2023 |
|---|---|---|
| Day-ahead base | 26.1 | 9.7 |
| Day-ahead peak | 35.3 | 11.5 |
| Weekend base | 31.3 | 12.0 |
| Week ahead base | 49.6 | 12.3 |
| Week ahead peak | 56.5 | 14.0 |

Against the mean of the last seven days, day-ahead error is about a third lower in 2022 and a quarter lower in 2023. Week-ahead
error is 8-10% lower.

## Options

Bachelier prices on the week's mean price, which allow negative prices. The standard deviation is the root mean square of the
player's own week-ahead errors on the same weekday over the last 26 weeks, relative to the 7-day mean price. A full year of
errors, or errors in plain £, fitted 2022-23 worse. It is not a market volatility.

| Mean over all strikes and quotes, £/MWh | 2022 | 2023 |
|---|---|---|
| Price | 39.1 | 18.0 |
| Paid out | 42.8 | 16.5 |

The market maker prices options from its own moved week-ahead price, so call minus put always equals the week minus the strike.

## Fairness

Two close forecasts were swapped between the sides on 2022-23 (8 draws). The side with the better forecast finished ahead both
ways: market maker £1.51m against -£0.31m, and trader £1.30m against £0.42m. The average tilt is about £470,000 to the market
maker over the two years. It was £142,000 before options were added, so sizes and gaps need another look before the lock.

## Today's quotes

`live.py` adds each hour once and never changes it. It is started by `.github/workflows/terminal.yml`. A late run gives the same
numbers because only data published before the hour is used. Hours from 11:00 wait for the auction price. For 22 and 23 December
2026 the live forecasts differed from the backtest by £0.2 to £0.4/MWh on average, because the live fit uses two hours per day.

## Files

`state.py` what was known at each hour; `curve.py` 1-20 day price forecast; `contracts.py` products, uncertainty and volatility; `options.py` option prices; `engine2.py` referee;
`reference.py` reference players; `export_terminal.py` page data; `live.py` today's quotes. The browser referee is `docs/terminal/js/engine.js`, and
`../tests/test_v2.py` checks that both give the same result.

Run from `market-making/`: `python v2/state.py history DIR`, `python v2/curve.py`, `python v2/contracts.py`,
`python v2/export_terminal.py DIR/remit_all_revisions.parquet`, where DIR holds the outage archive.
