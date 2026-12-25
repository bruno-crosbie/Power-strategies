# MISO desk: balanced node virtuals

Two strategies from one code file, frozen 25 December 2026. The analyst was cut off before writing notes. These were written afterwards by the risk review from the code, the logs and the research scripts. Reasons marked (reviewer) are the reviewer's reading.

- **A `miso_ridge_ens`**: nine sparse minimum-variance books, averaged. About 159 MW gross.
- **B `miso_ridge_ml`**: A blended with a book built from a yearly LightGBM forecast. About 85 MW gross.

B contains A, so they are not independent evidence.

**Main fault, found after the locked test.** The code trades nodes that MISO lists as dead (disconnected). No virtual trade can clear there. They were 11.5% of B's MWh and 35% of its gross profit in the locked period. Without them B has t 2.2, not 3.4. See `../AUDIT.md`.

## Why it should pay
Day-ahead congestion and losses at a node can differ from real time in the same direction for weeks. Causes are outages modelled differently in the two markets, wind forecast at too low a level, and market-to-market constraints with PJM and SPP (reviewer). The book sells day-ahead where the gap has been positive and buys where it has been negative.
Equal supply and demand MW in every hour removes the energy price. What is left is congestion plus losses.
The market monitor describes the same trade as common: matched, price-insensitive virtual supply and demand used to arbitrage congestion (2024 and 2025 State of the Market reports).

## Rule
1. Target: day-ahead minus real-time congestion plus loss price, averaged over four blocks: hours ending 1-6 and 24, 7-11, 12-17, 18-23.
2. A: ridge regression of a constant profit on trailing node spreads (45 to 180 days), pruned to 120-300 node-blocks, supply equal to demand. Nine versions averaged. Refitted every second day.
3. B: a forecast from 22 trailing inputs, trained once a year on the previous three years. An optimiser turns it into a book with a 40-factor risk model and a $0.20 cost hurdle. Added to A at half weight.
4. Orders under 4 MW per 1,000 MW of base book are dropped. The base is 1,000 MW; the book is 30% of that before pruning and netting.
5. Orders are fixed quantities: supply offered at -$500, demand bid at the cap. In the locked period B averaged 1.8 MW an order, 8 MW at most, at about 103 nodes a day.

## Timing (deadline 10:30 Eastern on D-1)
| Input | Posted |
|---|---|
| Real-time final prices, used to D-7 | 06:19 EST, 3 to 5 days after the day (file times for six dates, November 2025 to December 2026) |
| Day-ahead ex-post prices, used to D-1 | 13:49 EST on D-2 (file times, December 2026) |

The deadline follows the wall clock, so it is 09:30 EST in summer. No input is close to it.

## Costs
- Code: **$0.20 on every cleared MWh**.
- Schedule 17: $0.075 to $0.096 in 2026. Schedule 24: $0.017. Both apply to supply and demand.
- Day-ahead guarantee charge on net virtual demand by location, and congestion management charge by constraint: no public rate. The review puts them at $0.03 to $0.22 together.
- Real-time deviation charge: zero while supply equals demand. It returns when supply clears and demand does not.
- Sources and working are in `../AUDIT.md`, section 1.
- Not charged in the code: collateral, price impact, energy exposure when one leg fails to clear.

## Search-period results (frozen code, 2018-2024, before the dead-node correction)
| | A | B |
|---|---|---|
| Net, $m | 5.55 | 3.90 |
| Net per MWh | 0.54 | 0.66 |
| t | 9.8 | 10.1 |
| Worst day | -$96k | -$114k |
| 2018-22 net per MWh, t | 0.54, 8.3 | 0.65, 8.1 |
| 2023-24 net per MWh, t | 0.53, 5.1 | 0.71, 6.2 |

Net by year, $000, with t:

| Year | A | t | B | t |
|---|---|---|---|---|
| 2018 | 451 | 3.5 | 333 | 3.8 |
| 2019 | 506 | 2.9 | 348 | 3.1 |
| 2020 | 510 | 4.7 | 292 | 2.5 |
| 2021 | 1,233 | 4.2 | 835 | 4.1 |
| 2022 | 1,281 | 4.9 | 899 | 5.4 |
| 2023 | 922 | 4.5 | 720 | 5.5 |
| 2024 | 649 | 2.9 | 474 | 3.4 |

These figures include dead nodes. MISO's dead-node files start on 27 February 2024. From then to the end of 2024, dead nodes were 3.8% of B's MWh and 8.6% of its gross; B's t falls from 3.7 to 3.4 without them. Earlier years cannot be corrected from public files.

## How it was chosen
- **166 rows in `trials.csv`**: 162 logged research runs and 4 runs of the frozen code. Net is after $0.20 a MWh.
- 162 is a floor. Tests of copying other traders, of the first optimiser and of forecast cut-offs were printed to screen and not logged.
- Most runs used 2018-2023, so those years are flattered. 2024 appears in 46 of the logged runs, and the blend weight was picked on 2021-2024. No search year is untouched.
- The forecast alone was weak: net $0.14 a MWh, t 2.6 at the setting used. The blend at half weight had the highest t (8.6).
- `trials_raw.csv` was tidied: stray suffixes removed, single-lookback runs labelled `flat L`. No number was changed.

## Attempts to break it
- Analyst's leak test: `src/leak.py`, 16 March 2024. The output was not kept.
- Reviewer's leak test on two locked dates, rebuild from raw files, cost and impact: `../AUDIT.md`.
- **B depends on the list of nodes in the download.** Its training sample is drawn at random from a grid whose width is the number of nodes. Adding later data adds nodes and changes past orders. Locked t is 3.45 in one run to 2026 and 3.33 in two yearly runs.

## What would break it
- A node goes dead, or a new unit is listed before it is energised. The rule is drawn to such nodes because their gap is never traded away.
- A new outage reverses a gap. The rule sees it a week late.
- Congestion guarantee charges rise, as in autumn 2025 and winter 2026.
- MISO adopts the virtual spread product its monitor recommends, which would bring in more competition.

## Running it
`fetch(start, end, dir)` reaches back 1,560 days. One year took about 150 seconds and 0.9 GB with one thread. Any future version must drop nodes in MISO's Dead Node Report (`Dead_Node_Report_YYYYMMDD.xls`, posted about 10:19 EST the day after) and must fix the sampling grid. That would be a new strategy, tested on new data.
