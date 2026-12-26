# Forward test, New York
Frozen 26 December 2026 02:33 UTC, before its 2025-26 result was computed: version 'V2 slope x2, hurdle 2x cost' (code/versions.py), chosen on 2007-2021 (t 7.34 after middle impact), confirmed on 2022-24 (t 3.94 against 2.98 for the first-phase rule).

**Paper only.** The stop rule below is already broken on past data (2026 net is -$106k after middle impact). No money should be at risk until the paper record passes.

## Rule
For each delivery day D, 11 zones and 24 hours:
1. Inputs, fit and risk model are those of `ny_congestion_neutral` in `../../newyork/strategy.py`, unchanged: 17 inputs, fit half-life 1,500 days refitted daily, covariance half-life 180 days with off-diagonals halved, history from 1 January 2002.
2. Maximise forecast profit, less 2 x fee ($0.60/MWh supply, $0.34/MWh load), less the risk penalty at a $15,000 a day target, less **2 x q x MW²**. q is the mean own-price slope for that zone, hour, season and weekday type, in `code/qslope_zone_hour.npy` (from 2022-24 bids, fixed).
3. Net MW is zero in each hour, apart from rounding. Largest order 50 MW. Whole MW.
4. Supply is offered and load is bid at prices that always clear. No limit prices.

Run: `python3 code/forward_orders.py YYYY-MM-DD DATA_DIR`. It takes about two minutes and writes the orders. On three test days (2 July 2025, 4 July and 22 December 2026) it gave exactly the research orders with everything after 04:00 on D-1 blanked out.

**Size.** As it comes out: about 700 MWh a day, mean order 7 MW, 5% of MWh in orders of 40 MW or more. Do not scale up.

## Files and times (New York time)
| File at https://mis.nyiso.com/public/ | Needed | Posted |
|---|---|---|
| `damlbmp` zone prices for D-1 | all hours | about 09:33 on D-2 |
| `rtlbmp` zone prices for D-2 | all hours | 23:57 on D-2 |
| `rtlbmp` zone prices for D-1 | hours 00 to 03 | about 04:05 on D-1 |
| `isolf` load forecast named D-1, second day | 24 hours | 07:05 to 07:30 on D-2 |

**Deadline: bids in by 05:00 on D-1.** Download at 04:10. Run at 04:15. Orders fixed and time-stamped by 04:45.

## Missing files
- `rtlbmp` missing or short: rebuild the hours from the 5-minute file `realtime`, weighting each price by its duration. Do this for past days too. July 2026 lost 19 days in the hourly archive.
- `isolf`, D-1 day-ahead prices or D-1 hours 00 to 03 missing at 04:30: **no orders for D**. Count the day as zero and log it.
- Never fill a gap with zero.
- More than 5 days without orders in a quarter: report it, as the record is no longer the rule.

## Scoring
Daily net = MW x (day-ahead less real-time price), less fees, less own impact.
- Fees: $0.30/MWh supply and $0.17/MWh load, until a settlement statement replaces them.
- Impact: middle case from `code/impact2.py`. NYISO publishes the bids about three to four months late. Until then charge $0.56/MWh, then replace it.
- Report both the middle case and 0.6 of it. Judge on the middle case.
- Save prices as downloaded each morning, to measure later corrections.

## Verdict
| Assumed rate, after middle impact | Net a year | Sharpe ratio | Months until t is expected to be 2 | Months for an 80% chance of passing at 5% |
|---|---|---|---|---|
| V2, 2022-26 average | $402k | 2.0 | 14 | 22 |
| V2, 2025-26 only | $213k | 1.2 | 41 | 64 |
| First-phase rule, 2025-26, **no impact charged** (corrected) | $861k | 2.3 | 10 | 15 |

**Pass:** t of 2.0 or more on daily net at 14 months or later, checked once at 14 and once at 24 months. A pass at the first check needs t of 2.3, because there are two looks.
**If still open at 24 months:** close it. At the 2025-26 rate the test would take over three years, which is not worth the seat.

## Stop rule
Stop at the first of:
1. drawdown of **$230k** from the highest cumulative net (5% chance in a year at the 2022-26 rate);
2. net below **zero** over the first 365 days or any later 365 days (4% chance at the 2022-26 rate, 17% at the 2025-26 rate);
3. net below **-$52k** after six months (5% chance at the 2022-26 rate);
4. impact worked out from published bids above **$1.00/MWh** over a quarter;
5. fees above **$0.50/MWh** over a quarter;
6. a NYISO change to virtual trading, day-ahead limits or shortage prices: pause and review.

These limits come from redrawing 30-day blocks of daily net, 2022-26 (`results/forward_power_and_stops.csv`).

## What paper trading cannot show
It cannot show own impact or the true guarantee charge. If the paper record passes, the next step is live orders at a quarter of this size for three months, to get real settlement statements.
