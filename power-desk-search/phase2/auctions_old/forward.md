# Forward record: transmission rights auctions, early 2027

Rules are frozen. Orders are written before each auction closes. No money is committed by this plan; it is a paper record.

## New England
**Track two things separately:** the later-month orders (`ne_ftr_forward`, the main one) and the full book (`ne_ftr_book`).

Dates from the [2027 calendar](https://www.iso-ne.com/static-assets/documents/100036/2027_ftr_auc_cal.pdf), version 1, 25 June 2026. Auctions open at 00:00 and close at 11:00.

| Auction | Opens | Closes | Results | Later months sold | Last month settled |
|---|---|---|---|---|---|
| January 2027 | 8 Dec 2026 | 10 Dec 2026 | 31 Dec 2026 | already closed: not recorded | |
| **February 2027 (first)** | 5 Jan | **7 Jan** | 29 Jan | March to December | end of February |
| March 2027 | 9 Feb | **11 Feb** | 26 Feb | April to December | end of March |
| April 2027 | 16 Mar | **18 Mar** | 31 Mar | May to December | end of April |
| May 2027 | 13 Apr | **15 Apr** | 30 Apr | June to December | end of May |
| June 2027 | 11 May | **13 May** | 28 May | July to December | end of June |

**Files needed before each close**
1. Clearing prices and awards of the previous month's auction (names, paths, MW, prices), coming month and later months. Post date is in the table. For 7 January this is the file due on 31 December.
2. Daily node prices to the 5th of the month in which the auction closes. The file for the 5th must be loaded on the 6th.
3. History already on disk: awards for six months, payouts for twelve months, daily payouts for one year.

**Check first:** that the 31 December file shows customer names on the day it is posted. The copy rule depends on this and it was assumed.

**February is tight.** Results arrive on 31 December and the auction closes on 7 January.

## California
Dates from the [2027 calendar](https://www.caiso.com/documents/2027-monthly-and-2028-annual-allocation-and-auction-calendar.pdf), updated 4 November 2026. Auctions open at 01:00 and close at 17:00 Pacific time.

| Auction | Opens | Closes | Results |
|---|---|---|---|
| January 2027 | 18 Dec 2026 | 21 Dec 2026 | 23 Dec 2026 (already closed: not recorded) |
| **February 2027 (first)** | 21 Jan | **22 Jan** | 26 Jan |
| March 2027 | 19 Feb | **22 Feb** | 24 Feb |
| April 2027 | 19 Mar | **22 Mar** | 24 Mar |
| May 2027 | 21 Apr | **22 Apr** | 26 Apr |
| June 2027 | 20 May | **21 May** | 25 May |

**Files needed before each close** (example: February)
1. January auction awards with owner names, and January clearing prices.
2. Day-ahead congestion by node and shadow prices up to the end of December. January is not used.
3. Twelve past months of the same: January to December 2026. All but December 2026 are on disk.

**To settle:** February prices in early March, then the monthly performance report, one to four months later. Record a first result with a 31% cut and a final result with the report. Do not count a month towards the verdict until its report exists.

## Orders to record
One file for each auction, saved before the close, with the time written and a checksum (SHA-256) kept in a separate place.
- Strategy, auction, delivery month, on-peak or off-peak.
- Source, sink, MW, limit price, last price used.
- Rule that chose the order (New England), or both halves of the book (California).
- List of input files with their download times.
- After results: clearing price, filled or not, MW awarded by others on the same path.
- After settlement: payout, cut, fees, net.

**Own impact.** New England: $1/MW plus 10% of price, as frozen. California: the frozen score, and beside it a second score with $0.10/MWh taken off. The verdict uses the second.

## Stop rule
| | New England, later months | New England, full book | California |
|---|---|---|---|
| Loss from the highest point | $60k | $90k | $250k |
| Loss on one position | $50k | $50k | none |
| Net over 12 settled months | below zero | below zero | below zero after impact |
| Market fact | funding of positive payouts below 95% | same | published cut above 45% for three months; or owner names withdrawn |

If a stop is hit, the record ends and the result is reported. The rule is not repaired and restarted under the same name.

## Months to a verdict
A true annual Sharpe ratio S gives an average t-statistic of S times the square root of the years. "Even chance" is the months needed for t = 2 on average. "Four in five" is the months for an 80% chance of t above 2.

| Strategy | Sharpe ratio used | S | Even chance of t 2 | Four in five for t 2 | Even chance of t 3.3 |
|---|---|---|---|---|---|
| New England, later months | measured 2021-26 | 1.68 | 17 months | 34 months | 46 months |
| New England, later months | half of it | 0.84 | 68 months | 137 months | 185 months |
| New England, full book | measured 2021-26 | 2.11 | 11 months | 22 months | 29 months |
| New England, full book | all years since 2014 | 1.03 | 45 months | 91 months | 123 months |
| California | measured 2022-26, no impact | 2.37 | 9 months | 17 months | 23 months |
| California | after $0.10/MWh impact | 1.60 | 19 months | 38 months | 51 months |
| California | half of that | 0.80 | 75 months | 151 months | 204 months |

- The second line for each strategy is the honest one to plan on. Measured ratios come partly from data used to choose the rule.
- Twelve months can stop a bad strategy. They cannot pass a good one unless it is as strong as the first line.
- New England months are not alike. Later-month orders settle from March, and most of their profit has come from October to December. **Do not judge before January 2028.**
- Past months must not be added to the forward t-statistic.
