# Version 2: forward products and options

A market maker quotes GB power for delivery tomorrow, at the weekend and next week, and options on next week. A trader with its own forecast, simulated customers and
the person at the screen trade against it. Quotes are simulated, because no reusable daily history of GB forward quotes was
found. Each contract settles at the mean N2EX day-ahead price of its hours. A delivery day runs from 23:00 to 23:00, as in the auction.

Page: https://bruno-crosbie.github.io/Power-strategies/terminal/

**Status:** rules locked on 23 December 2026 (`rules.json`, `locked.json`). `BRIEF.md` tells both sides how to enter. The page plays the
two sealed entries. The season counts from 1 January 2027.

## Results of the two sealed entries

Simulated £, mean of 20 random sets of customers. Market maker: `entries/compass`. Trader: `entries/ensemble`. Both were tuned on 2022-23 only and
their fingerprints were published before either was revealed.

| Period | Market maker | Trader | Customers |
|---|---|---|---|
| Backtest 2022-23 | -2,976,066 | 4,549,814 | -1,573,748 |
| Warm-up 1 Jan 2024 - 23 Dec 2026 (played once) | -1,914,182 | 2,815,913 | -901,731 |
| of which 2024 | -1,211,612 | 1,410,543 | -198,932 |
| of which 2025 | 826,799 | -465,733 | -361,066 |
| of which 2026 | -1,529,370 | 1,871,103 | -341,734 |

The trader stays ahead in 97% of the resampled warm-ups (four-week blocks). The mean forecast errors of the two sides are close, for example 30.7
against 30.5 £/MWh for the week ahead in 2022-23. The forecasts still decide the result: with them swapped on 2022-23, the market maker wins by
£1.73m to -£0.50m (8 draws).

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

## The person at the screen

None of this is part of the contest or its rules.

- **Own price:** an order can wait at a chosen price. It trades when the market maker's quote reaches it, or when the trader or a
  customer finds it better than the market maker's price. Without such orders the browser referee gives the same result as `engine2.py`.
- **WHY:** splits the profit into price, volatility, time and bid-offer spread. The parts add up to the result at the market maker's prices.
- **RISK:** revalues the open positions with past day-to-day moves (up to 250 weekdays before the replay date) and with the largest moves
  between a last week-ahead quote and its settlement since 2022: +99% (28 Nov 2022) and -49% (16 Dec 2024). HEDGE trades the week ahead
  against the price risk of its options.
- **LOG:** each trade with its reason and result.
- **GAS:** day-ahead power against the gas cost of a 49% efficient plant, without carbon. The gas price is the daily System Average Price,
  published weekly by the ONS (`gas.py`), so it is shown but not traded.
- **MATCH:** results of the two entries and, from 1 January 2027, the season score (`live.py` plays it again after every new hour; past days
  do not change).
- **DEMO:** four replays with notes (`docs/terminal/js/demos.js`). Prices come from this data; causes are linked to their source.

## Forecast error

Mean absolute error of the reference market maker's forecast, £/MWh. Settings were chosen on 2022-23.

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

The two reference forecasts were swapped between the sides on 2022-23 (`fairness.py`, 16 draws of customers). The largest distance
from mid-price to best price is 3% of the recent forecast error. It was 5% before, which gave the market maker a lead of about £470,000.

| | Market maker | Trader |
|---|---|---|
| Forecasts as given | £1.36m | -£0.28m |
| Forecasts swapped | -£0.07m | £1.57m |

The side with the better forecast finished ahead in every draw, both ways. The mean lead of the market maker over both ways is £5,000,
with a standard error of about £66,000 from the customer draws. The balance does not hold in each year alone: at 3% the market maker was
£640,000 ahead of balance in 2022 and £320,000 behind in 2023 (8 draws).

## Today's quotes

`live.py` adds each hour once and never changes it. It is started by `.github/workflows/terminal.yml`. A late run gives the same
numbers because only data published before the hour is used. Hours from 11:00 wait for the auction price. For 22 and 23 December
2026 the reference forecasts made live differed from the backtest by £0.2 to £0.4/MWh on average, because the live fit uses two hours per day.

## Files

`state.py` what was known at each hour; `curve.py` 1-20 day price forecast; `contracts.py` products, uncertainty and volatility; `options.py` option prices; `engine2.py` referee;
`reference.py` reference players; `contest.py` plays two entries; `fairness.py` balance test; `export_terminal.py` page data; `live.py` today's quotes; `gas.py` gas price. `docs/terminal/js/tools.js` holds the breakdown and risk calculations. The browser referee is `docs/terminal/js/engine.js`, and
`../tests/test_v2.py` checks that both give the same result.

Run from `market-making/`: `python v2/state.py history DIR`, `python v2/curve.py`, `python v2/contracts.py` (reference players),
`python v2/contest.py forecasts`, `python v2/contest.py results`, `python v2/export_terminal.py DIR/remit_all_revisions.parquet`, where DIR holds the outage archive.
