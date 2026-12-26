# GB auction to cash-out: older-year test, fixed before any older profit was computed
Written 25 December 2026, 23:05. Rule tested: `auction_cashout` in `../../gb/strategy.py`, functions `features_a`, `orders` and `_fills`, unchanged.

## Period
- Scored: 1 October 2017 to 24 June 2021, every calendar day. This is one score.
- Start rule: 365 days of complete training rows before the first month scored. The first phase began the same way (data from September 2021, first
  score in autumn 2022). The market index (MID) starts on 12 September 2016 in Elexon's API, so the first month is October 2017.
- End: 24 June 2021 is the last date in the auction copies found. 25 June to 20 September 2021 is missing and is not scored.
- An hour with a missing price or input is not traded, as before.

## Forced changes
| Input | First phase | Older years | Reason |
|---|---|---|---|
| Auction price | NESO copy of N2EX, from 21 September 2021 | Open Power System Data (ENTSO-E GB series) to 30 September 2020; a public N2EX copy from 1 July 2020 to 24 June 2021 | NESO copy starts later |
| National demand forecast | Elexon NDF, latest by 09:15 | NESO day-ahead forecast at turning points, spread over half-hours with the shape of the same day last week, from 2 January 2018; before that, the ENTSO-E day-ahead load forecast with its mean error of the last 21 days (to D-2) removed | Elexon holds no NDF before mid-2021 |
| Embedded solar and wind forecast | NESO archive | set to zero, so it carries no information | The archive starts on 18 June 2019 |
| Wind forecast, MID, system price, generation by fuel | Elexon | same source, same code | none |

Everything else (settings, features, models, £2 threshold, monthly refit on up to 1,500 days, size cut, tight-day rule) is as frozen.

## Checks made before this plan, none of which used a strategy profit
- OPSD against 46 original N2EX files (21 December 2017 to 17 December 2018): 8,060 hours, all equal to the penny at zero shift.
- OPSD against the N2EX copy (July to September 2020): 2,209 hours, all equal.
- Hourly changes of the auction price match MID best at zero shift in summer and in winter, in every year from 2017 to 2021.
- Error of the rebuilt demand forecast: standard deviation 987 to 1,096 MW in 2018 to 2021, and 934 to 1,120 MW in 2022 to 2025 for the same method.
  No jump in accuracy in November 2019, when the file's time stamps move from about 08:45 to about 11:30. The later stamps are read as filing times.
  ENTSO-E's publication time is not stored; the EU transparency rule requires it before the auction. This is an assumption.
- The changed inputs are run on the search years 2022-25 first (`trials.csv`, rows "oldinputs").

## Costs
- Main score: £0.50/MWh, as frozen, and no BSUoS. The charging code made generators and suppliers liable for BSUoS on energy taken from or supplied to the
  transmission system (CUSC 14.29.4, [legal text of CMP296/297](https://www.nationalgrid.com/sites/default/files/documents/CMP296%20297%20Legal%20Text.pdf)).
  A trading party with no metered volume took none and supplied none. The lead's note assumed that it paid; the text found says otherwise.
- Second line, fixed now: the same trades with the final BSUoS price of each hour added to the cost, as if the volume had been metered. It averaged £2.6 to £6.0/MWh in 2017-21.

- Third line, added 23:12, still before scoring: the same trades settled at Elexon's best available settlement run
  (`/market-reports/best-view-prices`). The first phase used `/balancing/settlement/system-prices`, whose creation times show that it is the indicative price
  computed within an hour (to 2022) or a day (from 2024) of delivery. Cash is paid on the later runs. The main score keeps the frozen source.

## Reported
Mark: t of 2.5 or more on daily net profit (Newey-West, 5 lags). Also net per MWh, net at double cost, net without the best 5 days, both halves, by year.
The result is reported whatever it is. Older markets were less competitive, so a profit would show the effect was real, not that it still pays.
Diagnostics (by season, side, hour, exit) come after the score and do not change it.

# Improved versions: reasons and rules fixed before any of them was run (25 December 2026, 23:35)
At most two. Judged on 1 January 2023 to 31 December 2025 only, on final settlement prices, at 1 MW and at 10 MW with measured own impact. 2026 is shown as "used".
A version replaces the frozen rule only if its t at 10 MW and its net profit at 10 MW are both higher on 2023-25.
- **Version A, graded curve.** (1) Volume rises in a straight line from zero at an expected gain of £1/MWh to full size at £4, in place of all or nothing at £2: own impact and
  estimation error both argue for small volume where the gain is small, and the auction accepts price-volume curves. (2) Size is cut by risk: full size times the ratio of the
  normal to the current spread of system price minus auction price in that four-hour block (last 120 days to D-2, against the median of the past year), at most 1. It replaces the cut by price level.
  (3) The models are trained on final settlement prices, because that is what is paid. Tight-day rule, inputs and models unchanged.
- **Version B, longer memory.** Version A trained on all data from September 2016 (up to 3,500 days) in place of 1,500 days. The older inputs are those of the older-year test. NESO's
  estimated embedded solar and wind output stands in for the missing forecasts, in training rows only. Reason: the main error is noise in the fit, and the older test shows that the effect existed then.
- Exit at the market index was tested on the frozen rule and rejected (lower profit and lower t), so neither version uses it.
- No second-auction leg: no public price history of the GB half-hourly auctions was found.
