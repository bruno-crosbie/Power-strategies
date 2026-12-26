# New York congestion-neutral virtuals: second-phase findings
Written 26 December 2026. Rule: `ny_congestion_neutral` in `../../newyork/strategy.py`. Unless stated, results use fees of $0.30/MWh supply and $0.17/MWh load, and prices with the July 2026 gap filled.

## Summary
1. **The first-phase pass does not stand.** With 19 missing days filled, 2025-26 gives $1.70m and t 3.12, under the 3.2 mark.
2. **Own price impact was undercharged.** Public bids give $0.74 to $1.00/MWh at the 50 MW cap. After it, 2025-26 falls to $0.58m, t 1.1. The range is $1.03m, t 1.9 (low) to -$0.22m, t -0.4 (high).
3. **2025 made all of it.** After middle impact 2025 made $0.67m and 2026 lost $0.09m.
4. A version that sizes for its own impact (V2) was chosen on 2007-21 and confirmed on 2022-24, with t 3.9 against 3.0. It trades about a third of the MWh.
5. V2 on 2025-26, already used: $0.42m, t 1.5 after middle impact. It made $0.53m in 2025 and lost $0.11m in 2026.
6. Adding constraint and outage inputs (V1) gave nothing. Limit-price bids made results worse.
7. **Grade: not settled.** The effect was real for 20 years before impact. Nothing here shows it pays now at a useful size.
8. Next step is a paper test of V2 (`forward.md`), about 14 months to a verdict at its 2022-26 rate and about 41 at its 2025-26 rate.

## Data fault in the first-phase score (found 25 December 2026)
NYISO's hourly real-time archive for July 2026 lacks 19 days (1-18 and 20 July). The first phase scored them as zero gap. The 5-minute archive holds all 31 days. Hourly prices rebuilt from it match the hourly file to $0.0025/MWh on the 12 days present in both.

| 1 Jan 2025 to 23 Dec 2026 | Net | t | Passes 3.2 |
|---|---|---|---|
| As scored | $1,745k | 3.53 | yes |
| Frozen orders, prices filled | $1,824k | 3.199 | no, by 0.001 |
| Orders recomputed with filled prices | $1,703k | 3.12 | no |

All figures below use the third row. Data: `results/july_2026_correction.csv`.

## Why it pays and who loses
**Measured.**
- The profit is congestion. Losses gave $0.02m to $0.11m a year before 2026 and -$0.18m in 2026. The energy part is zero by construction (`cause_splits.csv`).
- Net profit by place moved. Figures are gross, $000 a year:

| Boundary | 2004-09 | 2010-15 | 2016-21 | 2022-24 | 2025 | 2026 |
|---|---|---|---|---|---|---|
| Central East (Mohawk Valley to Capital) | 553 | 703 | 431 | 539 | 64 | 7 |
| Capital to Hudson Valley | -15 | -146 | -41 | 116 | 561 | 147 |
| Long Island | 818 | 403 | 315 | 265 | 308 | -66 |
| New York City | 546 | 30 | 48 | 73 | 160 | 12 |
| West | 46 | 88 | 171 | 142 | 135 | 238 |

- Central East was the main source for 20 years. On that boundary, hours when the day-ahead limit was at least 5 MW below the later real-time limit made $7.0m of $8.6m in 2015-26, counting each MW at full effect (`central_east_limits.csv`). So the usual cause there is a day-ahead limit set tighter than the limit used in real time.
- Central East hardly bound in 2026: the mean day-ahead price step across it was $0.47/MWh, against $14.67 in 2022-24. The rule had to earn elsewhere and did not.
- The bias part and the timing part both matter. A 28-day average of the rule's own orders would have earned 69% of gross in 2016-21, 39% in 2022-24, 82% in 2025 and 40% in 2026 (`slow_vs_timing.csv`).

**Who is on the other side.** Other virtual traders do not lose to it as a group. Measured against the load-weighted mean gap, they earned $2m to $26m a year in 2020-26 (`other_side.csv`). From 2022 the rule is on the same side as other virtuals in 58% to 73% of its orders, up from about 40% in 2015-19. By elimination the payer is physical load and generation settled at day-ahead prices. That is an inference, not a measurement.

**Crowding.** Orders that lean the same way as more than 150 MW of other virtuals earned the most in every period ($1.89, $2.76, $4.46 and $2.65/MWh gross). Orders against the crowd earned $1.36/MWh in 2015-21 and $0.55 in 2022-24, lost $2.15 in 2025 and made $1.10 in 2026 (`crowding.csv`). There is no sign that crowding removed the profit.

## Older-year or new-market test
None is possible. The first phase searched 2005-2024 and scored 2025-26, and the files start in 2002. The only new test is forward.

## Where the profit comes from
| | 2004-09 | 2010-15 | 2016-21 | 2022-24 | 2025 | 2026 |
|---|---|---|---|---|---|---|
| Gross, $000 a year | 2,268 | 1,154 | 1,086 | 1,300 | 1,571 | 449 |
| Net per MWh, $ | 2.05 | 1.43 | 1.13 | 1.68 | 1.84 | 0.57 |
| Net, Dec-Feb, $/MWh | 1.86 | 2.58 | 1.31 | 2.66 | 2.80 | -0.37 |
| Net, Jun-Aug, $/MWh | 2.55 | 1.08 | 1.41 | 1.27 | 2.49 | 1.95 |
| Net, Sep-Nov, $/MWh | 1.53 | 0.41 | 0.84 | 1.13 | -0.12 | -0.50 |

- Days in the top quarter of load pay best in most periods. Autumn pays least.
- Afternoon hours 14-18 made 38% of 2025 gross and 70% of 2026 gross. Morning hours 06-10 lost money in 2026.
- Splits by single zone or by side are not meaningful in 2026. Each leg carries the statewide price move, which cancels only in the whole book. Use the boundary table.
- 2025-26 profit is concentrated. The five best days are 44% of net and the 20 best are 87%. One day, 1 July 2026, made $277k. It was missing from the first-phase score.

**Why 2026 was poor.** Gross was 29% of 2025. Lower capture (profit as a share of the gap on offer) explains 69% of that fall, smaller orders 25% and smaller gaps 6% (`why_2026.csv`).

**Could 2026 be chance?** Net was $311k in 357 days. Redrawing 30-day blocks from earlier years gives a year this poor 0.9% of the time from 2016-25, 1.3% from 2022-25, and 4.3% to 4.6% from 2023-25 or 2024-25. **The base years do not include 2026.** No redrawn year lost money. The test is harsher than it should be, because 2026 was picked out after seeing it was the worst, and one base year in ten would be the worst by chance. A plain count agrees with the general size: 3.8% of all 357-day windows ending between December 2016 and December 2025 did as badly. So 2026 is unlikely to be chance alone, but this is not proof of decay. The intervals in `bootstrap_annual.csv` labelled 2022-26 and 2016-26 do include 2026.

## What each input is worth
Before own price impact. `robustness.csv` and `robustness_2.csv` hold all runs.

| Version | 2016-21 $/MWh, t | 2022-24 $/MWh, t | 2025-26 $/MWh, t |
|---|---|---|---|
| Frozen rule | 1.13, 9.0 | 1.68, 5.4 | 1.31, 3.1 |
| Slow averages only | 0.99, 8.1 | 0.86, 2.2 | 0.97, 2.1 |
| Conditional inputs only | 1.13, 5.6 | 2.04, 4.3 | 1.08, 2.0 |
| No overnight real-time price | 1.12, 8.4 | 1.23, 4.4 | 1.41, 3.1 |
| No price-spread inputs | 1.09, 8.8 | 1.75, 5.2 | 1.17, 2.7 |
| Every input one day older | 1.02, 7.6 | 1.10, 3.5 | 1.27, 2.6 |
| Every input two days older | 1.01, 8.4 | 0.90, 2.8 | 0.97, 1.8 |
| Without Capital zone | 1.14, 9.0 | 1.45, 4.6 | 0.78, 2.0 |
| Without Long Island | 0.96, 7.4 | 1.70, 4.6 | 1.64, 3.5 |

- No single input carries the rule. Removing any one leaves t between 2.9 and 3.3 in 2025-26. The slow averages and the conditional inputs are both needed.
- Settings are flat. Fit half-lives from 500 to 3,000 days give t 3.1 to 3.2 in 2025-26. Trade hurdles from 0 to 4 times cost give 2.7 to 3.2.
- Delay hurts, as it should.
## Costs and price impact
### Fees
| Item | Figure | Status |
|---|---|---|
| NYISO budget charge on virtuals | $0.1066 in 2023, $0.1333 in 2024 per cleared MWh | published [1][2] |
| Same, 2025 and 2026 | $0.1666, $0.1919 | carried in the earlier script `fees.py`; **its source was not recorded and was not found again** |
| FERC fee | $0.02 allowance | assumed |
| Guarantee charge, virtual load | none | published [1] |
| Guarantee charge, virtual supply | see below | range |

**Does virtual supply really pay the guarantee charge? Yes, but only part of it.** NYISO's settlement document [1] says:
- the charge falls on virtual supply only; virtual load is "not subject to the uplift charges";
- it applies only on days when guarantee payments arose because day-ahead load was under-forecast;
- the pool is shared by group of zones (for example A to E) and then by each supplier's share of that group's shortfall;
- the charge is the statewide under-forecast pool times three ratios: forecast accuracy, zone group, and own share.

A second NYISO document [3] says payments for local reliability commitments are kept out of the general pool. Payments to units in New York City and Long Island ($18.5m of $25.3m in 2025) are mostly of that kind; the split was not found.
So the "every unit" case in `fees.csv` is wrong as an estimate. It is a ceiling that cannot be reached. The accuracy ratio is not published in a file, so no point estimate can be proved.

| Charge on supply, $/MWh | 2025 | 2026 | View |
|---|---|---|---|
| None | 0 | 0 | floor |
| Upstate units except North, all of it passed on | 0.05 | 0.17 | **working case** |
| Upstate units, all of it passed on | 0.55 | 0.74 | high case |
| Every unit | 1.88 | 1.39 | not credible |

North is left out of the working case because its payments ($5.8m in 2025) look like local commitments. That is a judgement. Total fees in the working case are $0.21/MWh in 2025 and $0.30 in 2026, against $0.235 in the first phase. **The first-phase fee is a fair middle figure and is kept.** The high case would cut $0.27/MWh from net.

### Own price impact: the earlier figures are withdrawn
The first attempt in this phase (`impact_full_size_first_try_replaced.csv`) gave $1.5 to $11.9/MWh. Three faults were found:
1. **Local constraints were treated as if whole zones had to solve them.** Greenwood to Vernon in Brooklyn moves the New York City zone price by 6 cents per $1 of constraint price, but moves nearby generators by up to 54 cents. Those generators clear it cheaply. The old method let only zone-wide bids respond, so the slope was overstated by a large factor. This also applies to many 115 kV and 138 kV lines.
2. **A constraint could be relieved without limit.** Once its price reaches zero the effect stops.
3. **Missing bids were read as no bids.** Bid files are stamped in UTC, so the last hours of each month sat in the next month's file. Some whole days are also absent. One such day, 31 January 2022, gave absurd costs.

**New method** (`code/curves.py`, `impact2.py`, `solver.c`). For each hour:
- take every public day-ahead bid block within $60/MWh of its own price: generators at their price node, virtuals and price-capped load by zone, imports by border;
- take the constraints that NYISO reports as binding, with the effect of each on every node and zone fitted from that year's prices;
- add the rule's net MW by zone, then find the new prices at which all blocks balance and each binding constraint still holds its limit;
- a constraint's price may fall to zero, not beyond. It may be broken at about $67 per MW, close to NYISO's shortage price steps [4];
- blocks are whole steps, not a slope. On 2024-25 the cost is $0.85/MWh with $0.25 smoothing and $0.77 with $2; $1 is used ($0.82). Making constraints three times harder or easier to break gives $0.88 or $0.71.

If no constraint between two zones binds, the move between them is zero. Net MW is zero in each hour, so the statewide move cancels.
Bids exist from January 2022 to August 2026 here. Earlier years use the bids of the same weekday and season in 2022-24 with that year's constraints. September to December 2026 uses bids a year older. Generators are masked; units were placed by matching bid prices with node prices.

**Impact at the full 50 MW cap, $/MWh of orders:**

| Case | What responds | 2016-21 | 2022-24 | 2025 | 2026 |
|---|---|---|---|---|---|
| **Low** | 0.6 of the middle case, from the load check below | 0.60 | 0.52 | 0.57 | 0.44 |
| **Middle** | all bids, imports at half | 1.00 | 0.87 | 0.96 | 0.74 |
| **High** | no imports, no units of doubtful location | 1.67 | 1.69 | 1.74 | 1.12 |

The largest sources are Central East and the two cables into Long Island. The cost is not driven by a few hours: the 50 worst hours of 2022-26 are 6% of it.
The audit's $0.50 per 50 MW comes to about $0.35/MWh on this book, and its bad case ($1.00) to $0.70. **The audit's middle case was too low; its bad case is near the middle case here.**

### Cross-check
How far does the day-ahead spread move when load on one side changes from one day to the next? Weather moves load, so this is close to an outside shock. It includes plant that starts up in response, which the bid method leaves out. $/MWh for each 50 MW moved across the boundary, average of all hours:

| Boundary | Load check 2016-21 / 2022-24 / 2025-26 | Bids, middle | Bids, high |
|---|---|---|---|
| Central East | 0.10 / 0.47 / -0.05 | 0.56 / 0.51 / 0.30 | 1.81 / 1.96 / 1.12 |
| Long Island | 1.25 / 1.67 / 1.48 | 3.12 / 2.45 / 2.15 | 3.82 / 3.12 / 2.76 |
| New York City | 0.07 / 0.05 / 0.06 | 0.68 / 0.30 / 0.68 | 0.80 / 0.40 / 0.82 |
| North | 0.69 / 0.94 / 0.07 | 1.46 / 0.69 / 0.40 | 2.75 / 1.26 / 0.58 |
| West | 0.96 / 0.10 / 0.37 | 0.76 / 0.19 / 0.24 | 1.55 / 0.39 / 0.62 |

- Weighted by the rule's own positions, the load check gives 42%, 81% and 53% of the middle case. The low case uses 60%.
- The high case fails this check on Central East by a factor of four or more. It is a stress, not an estimate.
- The middle case probably leans high. Scheduled cables into Long Island and New York City are not placed there in the bid method, so response there is understated.
- Weakness of the check: cold days raise both load and eastern gas prices, which would push the load figure up. Standard errors are $0.01 to $0.31 (`impact_crosscheck.csv`).
- Second check, other traders' virtual MW: 50 MW more virtual supply goes with a gap $0.09 to $0.14 lower on Central East and $0.37 to $0.84 lower on Long Island. Traders sell where they expect a high price, so this understates impact. It is a floor.

## Size
First-phase rule, after middle impact and first-phase fees. "Scaled" shrinks every order by the same factor. Net in $000 for the whole period, t beside it.

| Largest order, MW | Method | 2016-21 | 2022-24 | 2025 | 2026 |
|---|---|---|---|---|---|
| 5 | scaled | 433, 7.3 | 310, 5.0 | 127, 3.3 | 23, 0.6 |
| 10 | scaled | 745, 6.3 | 584, 4.8 | 231, 3.1 | 38, 0.5 |
| 15 | scaled | 964, 5.4 | 814, 4.6 | 327, 3.0 | 42, 0.4 |
| 20 | scaled | 1,101, 4.7 | 1,025, 4.3 | 407, 2.8 | 37, 0.2 |
| 25 | scaled | 1,181, 4.0 | 1,191, 4.1 | 476, 2.7 | 34, 0.2 |
| 30 | scaled | 1,193, 3.4 | 1,318, 3.8 | 534, 2.5 | 26, 0.1 |
| 40 | scaled | 1,009, 2.2 | 1,535, 3.4 | 619, 2.2 | -23, -0.1 |
| 50 | as frozen | 607, 1.0 | 1,653, 3.0 | 666, 1.9 | -89, -0.2 |

- Money is nearly flat above 25 to 30 MW, while risk keeps rising. Above that size the rule mostly pays for its own impact.
- Lowering only the cap is worse than scaling at the same cap, because the rule then spreads into weak zone-hours. All caps, cases and methods are in `size_after_impact.csv`.
- With the low impact case, 2025-26 gives t 2.7 at 10 MW, 2.5 at 20 MW and 1.9 at 50 MW. With the high case it gives 2.0, 1.3 and -0.4.
- Fee cases at every size are in `size_fees.csv`. At 20 MW scaled, middle impact, 2025-26 net is $463k with no guarantee charge, $437k in the working case (t 2.0), $299k in the high case (t 1.3) and $27k at the ceiling.
- No size gives a useful profit in 2026.
- Collateral for the frozen rule peaked at $1.21m in January 2026 and at $0.66m in 2025, for two days of orders plus unpaid losses (`credit.csv`). It follows the published form of NYISO's rule, with NERC holidays not separated.

## Improved versions
Fixed in `PLAN.md` before any split of 2025-26. Chosen on 2007-21 by t after middle impact, confirmed on 2022-24. 13 versions were tried (`versions.csv`).

| Version | 2007-21 net, t | 2022-24 net, t | MWh a day, 2022-24 |
|---|---|---|---|
| Frozen rule | $5.0m, 4.0 | $1.65m, 3.0 | 1,854 |
| V2, slope x0.5, hurdle 1x / 2x | 5.1 / 6.3 (t) | 3.6 / 3.8 (t) | 2,010 / 1,254 |
| V2, slope x1, hurdle 1x / 2x | 6.1 / 6.9 (t) | 3.9 / 3.9 (t) | 1,579 / 1,005 |
| V2, slope x2, hurdle 1x | $6.0m, 7.0 | $1.69m, 3.9 | 1,154 |
| **V2, slope x2, hurdle 2x (chosen)** | **$5.7m, 7.3** | **$1.58m, 3.9** | **751** |
| V1 a, interface shadow prices | $4.8m, 3.9 | $1.55m, 2.8 | 1,878 |
| V1 b, similar outages, best width | $5.0m, 4.0 | $1.66m, 3.0 | 1,863 |
| V1 a+b, best width | $4.8m, 3.9 | $1.56m, 2.8 | 1,882 |

- **V2 works for a plain reason.** Every V2 setting beats the frozen rule in both periods. The gain is lower cost, not a better forecast.
- V2 uses mean slopes from 2022-24 bids for all years. For 2007-21 that is later information about depth, not about direction. For 2022-24 the slopes and the charge come from the same bids, so the gain there is flattered.
- **V1 fails.** The frozen inputs already hold what the listed outages and shadow prices add.

**V2 shown once on 2025-26. This period is used and cannot pass.**

| Impact case | 2025 | 2026 | 2025-26 | $/MWh |
|---|---|---|---|---|
| None | $690k, t 3.6 | -$11k | $680k, t 2.5 | 1.48 |
| Low | $592k, t 3.3 | -$68k | $525k, t 1.9 | 1.15 |
| Middle | $527k, t 3.0 | -$106k | $421k, t 1.5 | 0.92 |
| High | $333k, t 2.1 | -$166k | $167k, t 0.6 | 0.37 |

- Before impact V2 did worse than the frozen rule on 2025-26 (t 2.5 against 3.1). After middle impact it did better on t (1.5 against 1.1) and worse on dollars ($421k against $577k).
- Five days make 70% of V2's 2025-26 net.
- The high guarantee case takes the middle result to $240k, t 0.8.

**Limit-price bids** (`limit_price_bids.csv`, before impact). Supply offered at yesterday's price less $15, and load bid at yesterday's price plus $15, filled 85% of MW in 2022-24 and lost $32k, against $3.42m for price-taking bids. With a $40 margin it made $1.77m, t 1.9. Legs drop out on the days prices jump, so the book stops being balanced: the worst day went from -$120k to over -$1.0m at $15. The bids must stay price-taking.

## Bad days
| Day | Frozen rule, net | Cause |
|---|---|---|
| 1 Jun 2011 | -$208k | hour 15 alone lost $197k; Pleasant Valley to Leeds 345 kV and New York City 138 kV lines in real time |
| 27 Jan 2026 | -$151k | Newbridge to Stewart Avenue 138 kV, Long Island: day-ahead price $1,299 a MWh on average, $476 in real time |
| 2 Jun 2018 | -$134k | Edic to Marcy 345 kV in real time, two hours |
| 24 Dec 2022 | -$120k | winter storm Elliott |
| 24 Jun 2025 | -$104k | heat; Long Island and Lowville 115 kV lines in real time |
| 28 Jan 2026 | -$89k | same Long Island line as the day before |

- The bad days have one form: a local line binds at a very high price in one market and not the other.
- No day in 2025-26 was worse than the worst day of 2004-24.
- V2 after middle impact: worst day -$117k (27 January 2026), deepest drawdown $203k (30 January 2026).
- Profit is correlated 0.59 with the first-phase zone book in 2023-24. The two should not be run together.

## What would stop it
Numbers are for V2 at its frozen size, net of fees and middle impact. They come from redrawing 30-day blocks of 2022-26 (`forward_power_and_stops.csv`).
1. **Drawdown of $230k: stop.** A rule still earning its 2022-26 average would hit this in one year out of 20.
2. **Net below zero over any 365 days: stop.** Chance 4% if the 2022-26 rate holds, 17% if the 2025-26 rate does.
3. **Impact worked out from published bids above $1.00/MWh over a quarter: stop.** That is about twice the middle estimate for V2 ($0.56 in 2025-26).
4. Fees above $0.50/MWh on average over three months: stop and re-run the sizes.

**Rule 2 is already broken.** V2's 2026 net is -$106k after middle impact. On this evidence no money should be put on it now. A paper test starts its count from zero.

## Open questions
- The 2025 and 2026 fee rates have no recorded source. One settlement statement would answer this and the guarantee charge.
- The impact figures rest on masked bids. Unit places are inferred for 207 of 336 units with confidence. Scheduled cables into Long Island and New York City are not placed.
- A constraint that did not bind but would have bound with our MW is not counted. This understates impact a little.
- Real-time prices are assumed not to change with our orders.
- Whether 2026 is a poor year or the end of the Central East effect is open. The line work that changed Central East was not studied.
- Archives hold corrected prices. What was on screen at 05:00 is not known.

## Next test
See `forward.md`. No other test on past data can settle this rule.

## Runs counted
`trials.csv` holds every scored run. This phase added 50 diagnostic variants of the frozen rule with 6 more in the second sitting, 14 version runs and 4 limit-price runs. None was used to pick anything except V1 and V2 as planned.

## Files
`code/` holds the scripts. They read downloaded data in `/home/user/desk/phase2/newyork/`. The first impact attempt is kept, named "replaced".

## Sources
1. NYISO, Virtual Trading Settlements: https://www.nyiso.com/documents/20142/3035389/Virtual-Trading-Settlements.pdf/2e4e8a27-b4b1-a0e1-b376-0cab32b93180
2. NYISO 2024 rate posting: https://www.nyiso.com/documents/20142/39240890/2024-Sched-One-Posting-non-Physical-for-posting.pdf/e0e5b9a6-04b4-e0c3-bb08-ebf489192f83 (read in the first-phase audit)
3. NYISO, Transaction Customers Uplift and Other Allocations: https://www.nyiso.com/documents/20142/3035389/Transaction-Customers-Uplift-and-Other-Allocations.pdf/5e822dc5-e483-459e-b8c4-1aebd106a6d6
4. NYISO, Constraint Specific Transmission Shortage Pricing: https://www.nyiso.com/documents/20142/25598577/06%20CSTSP.pdf/ac1cf6e0-5dbc-32f9-902a-3f88dbdbdae6 (steps from $200 to $4,000; the page does not say whether they apply day-ahead)
5. Prices, constraints, bids, zonal bid load and uplift: https://mis.nyiso.com/public/

Documents 1, 3 and 4 were read through a page-reading tool that extracts and summarises text.
