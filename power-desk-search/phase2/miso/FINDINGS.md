# MISO node spreads, second phase

26 December 2026. Rule: sell virtual supply and buy virtual demand in equal MW at nodes whose day-ahead minus real-time gap is forecast to persist. Live nodes only.

## Summary
1. **The edge was real for years and is not there now.** Do not trade it.
2. **Unseen older years, 2012-17, one run: net $4.23m, $0.72 a MWh, t 10.2.** Every year pays. After own impact t is 8.3.
3. **2025-26, shown once and used: net $159k, $0.09 a MWh, t 0.5.** After own impact, about zero. The fall from earlier years is itself significant (t -3.4 or stronger).
4. Dead nodes are fixed. The mask agrees with MISO's reports on 98.9% of node-days, and voids fall from 11.5% of MWh to 0.4%.
5. The new half of the rule forecasts each constraint's shadow-price gap. It was the best new idea on 2018-21, held on 2022-24, paid in 2012-17, and lost $1.3m on its own in 2025-26.
6. No leak found. A second repeatability fault was found and fixed before any unseen year was scored.
7. Size on old margins: about 230 MW gross, $1.0m a year. On 2025-26 margins: zero.
8. Weakest point: why it faded is not known. Costs rest on estimates for guarantee charges.

## Which nodes can be traded
MISO lists disconnected ("dead") nodes in a daily report. No virtual trade can clear there. The files online start on 27 February 2024. Before that, a substitute was built from the public virtual bids, matched to nodes by their hourly day-ahead price.
- A node-day counts as **dead** when other traders' in-the-money offers failed there in at least as many blocks as cleared. It counts as **live** when they cleared. With no bids that day, the nearest day with evidence within 30 days is used. With none at all, it counts as dead.
- Checked on 308 days of 2024 against MISO's reports (750,407 node-days, 2.0% dead):

| Same-day evidence from bids, by node and block | MISO says live | MISO says dead |
|---|---|---|
| Something cleared | 99.6% | 0.3% |
| In-the-money offers, nothing cleared | 1.5% | 98.0% |
| No evidence | 87.8% | 12.1% |

(The missing fractions are blocks that were dead for part of the time.)
- When the substitute says dead, MISO agrees 97% of the time. It finds 73% of MISO's dead node-days. Of those it misses, 70% share their price in every hour with another node where trades cleared. An order can go to that twin instead, so these misses cost little. Counting them as found, it catches about 92%.
- It is weaker in the first days: 52% found on a node's first dead day, 79% after ten days.

**Mask used by every test here.** A node is removed before fitting if it was flagged on any of the 30 days ending three days before delivery. The three-day delay suits MISO's reports, which appear the morning after. The mask from bids agrees with the mask from reports on 98.9% of node-days in 2024. It loses about 3% of live nodes.

**Two limits.** Public bids appear about three months late, so before 2024 the mask is a stand-in for a report that a trader would have seen, not something built from files public at the time. It is not known when MISO first issued the report. A version that uses only bids at least 95 days old is tested below.
Whatever the mask says, an order at a node that was dead on the day is scored as not filled, and the energy left open is charged at the energy price gap.

## Baseline and search
The first-phase logic was re-run with the mask applied before every fit and with the sampling fault fixed. (The forecast's training sample is now drawn from the node name and the date. Later files can no longer change it.) Cost $0.25 a MWh, charged on filled MWh. First-phase figures used $0.20.

| Version | 2018-21 net $k, $/MWh, t | t at $0.35 | 2022-24 net $k, $/MWh, t |
|---|---|---|---|
| A, sparse node-price books, no mask | 2,371, 0.40, 5.9 | 4.4 | not run |
| A, masked | 2,332, 0.39, 5.9 | 4.4 | 2,405, 0.52, 5.9 |
| B, A plus half the yearly forecast, masked: **baseline** | 1,722, 0.49, 6.2 | 4.9 | 1,749, 0.68, 6.9 |
| **Chosen: A plus half the constraint forecast** | 2,574, 0.62, 7.4 | 6.2 | 2,243, 0.71, 6.1 |
| The same on block averages, first freeze | 2,460, 0.61, 7.3 | 6.2 | 1,965, 0.66, 6.1 |
| **Frozen**, after the repeatability fix | 2,391, 0.59, 7.3 | 6.0 | 2,116, 0.70, 6.9 |

- **Dead nodes did not make the search-period profit.** With or without the mask, 2018-21 is the same. Less than 1% of unmasked MWh was void. In 2025-26 it was 11.5%. The problem grew with new plants listed before they were connected.
- The mask does not depend on hindsight. A version using only bids at least 95 days old gives t 5.5 and the same profit.

Other versions, compared on 2018-21. `trials.csv` holds 38 rows on those years: 26 new versions, three baselines and controls, and nine parts of book A scored alone. The rest are confirmation, unseen and used scores.

| Idea | t | Net per MWh | Reading |
|---|---|---|---|
| Hubs, zones and interfaces only, node-price books | 2.2 | $0.14 | weak: persistent gaps are local |
| Nodes where others cleared 5 MW or more | 4.2 | $0.25 | weaker |
| Nodes where others cleared 20 MW or more | 2.6 | $0.13 | weaker still |
| Windows of 20-30 days | 2.8 | $0.32 | noisier |
| Windows of 270-365 days | 1.6 | $0.13 | too slow |
| Prices of the missing five days rebuilt from constraints | 5.1 | $0.40 | accurate (correlation 0.7 to 0.8 with the true gap) but no gain |
| Five days rebuilt from the wind miss | 6.1 | $0.38 | small gain, not enough to choose |
| Wind-miss forecast as its own book | -5.0 | -$0.36 | loses, and its reverse would lose after cost |
| Constraint forecast alone | 5.1 | $0.60 | most profit per MWh of any single idea |
| Constraint forecast, nodes with 5 MW of others | 4.7 | $0.60 | works at busy nodes too |
| Constraint forecast, hubs and zones only | 3.5 | $0.50 | works there too |

**Why this one was picked.** It had the highest t on 2018-21 at $0.25, at $0.35 and after own impact (6.4 against 5.5 for B). Its two halves use different files: node prices, and the lists of binding constraints. The choice was written in `CHOICE.txt` before 2022-24 was scored.
On 2022-24 the chosen version earned more than B but its t was lower (6.1 against 6.9). A sister version limited to nodes with 5 MW of other trades did best there (t 7.3). It was not adopted, because that would be choosing on the confirmation years.
2018-24 is not clean evidence. The first phase chose A's settings on these years, 2022-24 included. Only the constraint half was new to 2022-24.

**Two freezes.** The first frozen file passed the leak test but not the repeatability test: with later files removed, 2.8% of MW changed. An average in the risk model divided by all nodes in the download, and a node with only days of history could be picked. Both were fixed before any older-year or 2025-26 result was seen. Both scores are shown. The fix raised 2024 from $319k to $508k, mostly because it no longer trades `GRE.BEPM.CWT`, first listed on 1 December 2024, which lost about $100k on 12 December.
- **Leak test, 14 May 2024** (`leak.py`): everything not yet public at the deadline was scrambled. No order changed on or before that day.
- **Repeatability test:** later files removed, 43 fewer nodes in the list. No order changed.

**How the constraint half works.** MISO publishes each binding constraint and its shadow price: day-ahead the afternoon before, real-time at 05:49 EST the next morning ([file dates](https://docs.misoenergy.org/marketreports/20241218_rt_bc.xls)). A model refitted each January forecasts, by constraint and block, the day-ahead minus real-time shadow price. Shift factors (how much each node loads each constraint) are learned from past prices. They explain about 75% to 83% of hourly congestion on a median day (hourly version). The product is a gap forecast for every node.

## Why it pays and who loses
- **Cause.** Day-ahead and real-time markets use different line limits, outage lists and wind levels. A constraint can bind in one and not the other for weeks. The day-ahead market clears about 1,200 MW less wind than blows in real time (yearly means 2018-2024: 800 to 1,600 MW, [MISO fuel-mix files](https://docs.misoenergy.org/marketreports/20241201_sr_gfm.xlsx)). That fits the profit's location: 57% of net comes from the Dakotas, Minnesota and Iowa.
- **Who pays (reasoned, not measured).** The other side is anyone settling at the day-ahead price where it is too high or too low: load, generators, and holders of transmission rights whose payout follows day-ahead congestion.
- **Other virtual traders do not pay for it on average; they share it.** 57% of the book's MWh is on the side other virtual traders lean at that node and block. Those MWh earn $1.34 before cost. The 24% that go against them earn $0.29, about the cost. This cannot be traded directly, as bids are published about three months late.
- **It has shrunk.** Net per MWh: $1.00 in 2021, $0.99 in 2022, $0.64 in 2023, $0.51 in 2024, -$0.16 in 2025, $0.32 in 2026. Cleared virtual MW in the public bids rose from 15,300 an hour in 2018 to 17,400 in 2021 and 23,000 to 24,000 in 2022-24. More competition is a possible reason. It is not proven: 2022 had the higher volume and still paid well.

## Older-year test (unseen)
Plan in `PLAN.md`, written first. Frozen version, 2012 to 2017, run once. No one in the project had scored any MISO rule on these years.

| | Frozen version | Node-price books alone | Constraint book alone |
|---|---|---|---|
| Net, six years | $4.23m | $4.26m | $6.09m |
| Gross MW | 112 | 169 | 172 |
| Net per MWh | $0.72 | $0.48 | $0.67 |
| t | **10.2** | 7.8 | 7.4 |
| t at $0.35 | 8.7 | 6.2 | 6.3 |
| Worst day | -$52k | -$100k | -$183k |

| Year | Net $k | $/MWh | t | Net after own impact, $k |
|---|---|---|---|---|
| 2012 | 519 | 0.52 | 2.7 | 363 |
| 2013 | 856 | 0.88 | 5.3 | 674 |
| 2014 | 1,073 | 1.07 | 4.3 | 923 |
| 2015 | 649 | 0.67 | 5.0 | 510 |
| 2016 | 547 | 0.58 | 5.0 | 492 |
| 2017 | 589 | 0.59 | 4.5 | 509 |

- **It clears the family mark of 2.5 by a wide margin.** Every year pays. Both halves pay ($2.4m, $1.8m). Without the best five days it still makes $3.97m. At double cost, $2.76m.
- **After own impact** t is 8.3 and profit $578k a year. Impact was larger then, $0.13 a MWh on average, because fewer other orders stood near the price. At $0.50 a MWh plus impact, t is 4.8.
- 44% of MWh sat where others cleared 5 MW or less, against 27% in 2018-24. 0.2% was void.
- **What it proves:** the effect was real and lasted. The rule was not tuned on these years. **What it does not prove:** that it still pays. Fewer traders competed, and results since 2021 are falling.
- **Not known:** guarantee charges on virtual trades in 2012-17, and the posting times of price and constraint files in those years. The rule assumes today's times. Today's archive may also hold corrected files rather than the first issue.
- A first run was stopped before it printed anything, to fix a repeatability fault. `PLAN.md` gives the details.

## 2025-26, live nodes (shown once, used)
These prices were already used by the sister rule in the first phase. This result cannot count as a pass.

| | Net $k | Net per MWh | t |
|---|---|---|---|
| **Frozen version, 715 days** | **159** | **$0.09** | **0.5** |
| 2025 | -135 | -$0.16 | -0.6 |
| 2026 to 16 December | 294 | $0.32 | 1.5 |
| Frozen, at $0.35 | -19 | -$0.01 | -0.1 |
| Frozen, after own impact of $0.08 | 23 | $0.01 | 0.1 |
| Node-price books alone | 533 | $0.19 | 1.4 |
| Constraint book alone | -1,289 | -$0.45 | -1.0 |

- It fails: no profit without the best five days, and a loss in the first half. The range for a year's net, at 95%, is -$214k to $376k.
- **This is a real fall, not bad luck.** Daily profit is lower than in 2012-17 (t of the difference -3.8) and than in 2022-24 (-3.4). Against 2024 alone the fall is not clear (-1.9).
- The **constraint half**, the best idea on 13 earlier years, lost money in both years. One day cost it $722k on its own.
- The place that made the money lost it. The Dakotas, Minnesota and Iowa: -$237k in 2025, +$180k in 2026. All other regions together made about $102k and $114k. (Region tables do not count days with no price file.)
- The data were checked for faults. Constraint files have the same number of rows, days and constraints as in 2023-24. 0.4% of MWh was void. The worst days are real grid events: 24 May 2025 in south Louisiana (-$101k) and 27 July 2026 in Iowa and Illinois (-$89k).
- Energy left open by unfilled orders (0.4 MW an hour) is not priced here, because hourly energy prices for 2025-26 are not held.

## Where the profit comes from
Frozen version, 2018-2024: net $4.51m, $0.64 a MWh, t 10.0, 115 MW gross on average. One losing quarter in 28, eight losing months in 84. These years are flattered by selection. The full run from 2012 is in `results/all_years.csv`.

| Year | Net $k | $/MWh | t | Net at $0.35, $k |
|---|---|---|---|---|
| 2018 | 622 | 0.65 | 4.4 | 526 |
| 2019 | 394 | 0.38 | 3.1 | 291 |
| 2020 | 340 | 0.34 | 3.4 | 239 |
| 2021 | 1,035 | 1.00 | 4.3 | 932 |
| 2022 | 880 | 0.99 | 4.4 | 791 |
| 2023 | 728 | 0.64 | 4.6 | 615 |
| 2024 | 508 | 0.51 | 3.1 | 409 |

- **Hour.** Even: $0.60 to $0.68 in all four blocks.
- **Month.** Best in January ($1.02), May ($0.90) and November ($0.86). Every month is positive.
- **Place.** West 57% of net on 48% of MWh, Central 22%, South 10%, East 5%, Wisconsin 3%. Regions are read from node names.
- **Node type.** Generators 67% of net, hubs 19%, load zones 12%, interfaces 2%.
- **Spread.** 2,440 nodes used, about 235 orders a day, median 1.8 MW. The best ten nodes are 16% of net; without them t is 8.5. In the first phase's locked years ten nodes were 67%.
- **Sides.** Supply made $2.8m and demand $3.5m before cost.
- **Correlation, monthly.** 0.80 with first-phase MISO B, 0.07 with New York spreads, 0.31 with California rights, -0.23 with New England rights. Only 24 months overlap, so these are rough.

## What each input is worth
Frozen version, 2018-24, one change at a time. None of these was used to choose. All rows are in `results/ablation_and_settings.csv`.

| Change | Net $k | $/MWh | t |
|---|---|---|---|
| **None** | 4,507 | 0.64 | **10.0** |
| Constraint forecast removed | 4,729 | 0.45 | 8.2 |
| Node-price books removed | 5,649 | 0.56 | 6.7 |
| Forecast without real-time constraints | 4,355 | 0.60 | 9.1 |
| Forecast without day-ahead constraints | 3,425 | 0.46 | 6.7 |
| Constraint model replaced by a 30-day mean | 2,500 | 0.40 | 6.7 |
| Dead-node mask removed from the node-price books | 4,436 | 0.64 | 9.6 |
| Constraint files 1, 3, 7 days late | 4,298, 3,718, 3,414 | 0.61, 0.52, 0.48 | 9.4, 7.8, 7.3 |
| Node prices 8 or 14 days old, not 7 | 4,415, 4,349 | 0.63, 0.62 | 9.8, 10.2 |
| Constraint weight 0.25, 1, 2 (0.5 used) | 4,449, 4,489, 4,567 | 0.55, 0.72, 0.71 | 9.3, 9.3, 8.0 |
| Smallest order 2, 6, 10 per 1,000 MW (4 used) | 5,658, 3,088, 1,064 | 0.48, 0.75, 0.94 | 10.0, 9.3, 5.9 |
| Refit every sixth day | 4,446 | 0.63 | 9.6 |
| Shift factors: three times the shrinkage; 30 days, not 60 | 4,722, 4,618 | 0.66, 0.65 | 10.2, 10.1 |

- Two inputs matter most: day-ahead constraints and the trained model. The latest day-ahead constraint list is the freshest thing the rule sees.
- **Node prices can be two weeks old without harm**, so late or corrected settlement prices are not a worry. Constraint files should arrive on time: three days late costs a sixth of the profit.
- No setting sits on a cliff. The result does not hang on one choice.
- All of this describes the years when the edge worked. In 2025-26 the constraint half did harm.

## Costs and price impact
- **Charged:** $0.25 a filled MWh, against a published and estimated range of $0.12 to $0.34 (`../../AUDIT.md`, section 1). Stress $0.35.
- **Break-even:** $0.89 a MWh in 2018-24, $0.76 in 2024, $0.34 in 2025-26. At $0.50, t is 6.1 in 2018-24.
- **Own impact**, from public bids on every tenth day, 2018-24: **$0.078 a MWh** at 115 MW ($0.068 to $0.087 for price windows of $2 to $10). By year, $0.06 to $0.11. Only other traders' virtual bids are allowed to respond, so it leans high. It is not in the $0.25.
- Own orders average 27% of cleared virtual MW at their nodes. 28% of MWh sits where others cleared 5 MW or less. In a nodal market the price moves with the constraint, not with the number of bids at one node, so this matters less than it looks. It does mean fills there have few public precedents.
- Orders are price-insensitive, as in the first phase. With the mask, 0.3% of MWh was void and the open energy made almost nothing.

## Size
2018-24, own impact growing in line with size:

| Gross MW | Impact $/MWh | Net $k a year | t | Net $k a year at $0.35 |
|---|---|---|---|---|
| 29 | 0.02 | 156 | 9.7 | 131 |
| 57 | 0.04 | 302 | 9.4 | 252 |
| 115 | 0.08 | 565 | 8.8 | 464 |
| 229 | 0.16 | 972 | 7.6 | 771 |
| 344 | 0.24 | 1,221 | 6.4 | 920 |
| 573 | 0.39 | 1,247 | 3.9 | 745 |
| 917 | 0.63 | 105 | 0.2 | -698 |

On those margins profit stops growing near 450 MW, and a desk would stop near 230 MW. **On 2025-26 margins the right size is zero:** before impact the book makes $81k a year at 104 MW, and impact takes nearly all of it.

## Bad days
| Day | Net $k | Cause |
|---|---|---|
| 23 December 2022 | -130 | Winter storm. Day-ahead and real-time limits differed most on 345 kV lines in Minnesota, Indiana and Missouri. Losses in all blocks, spread over many nodes |
| 24 May 2025 (used) | -101 | South Louisiana, midday. Real-time prices there rose hundreds of dollars above day-ahead |
| 27 July 2026 (used) | -89 | Iowa and Illinois, midday and evening |
| 8 August 2025 (used) | -84 | Dakotas, morning. Three nodes with the same price each lost $12k: the rule stacked them |
| 16 February 2021 | -81 | Winter storm in the south. Losses at southern interfaces and hubs |
| 27 August 2020 | -68 | Louisiana and east Texas, evening, the day Hurricane Laura landed. One load zone lost $75k gross |

- Worst drawdown: $140k in 2018-24, $363k in 2025-26. Worst 90 days in 2018-24: -$41k.
- Twin nodes with the same price can each hold a position. A cap on MW per price twin would have cut 8 August 2025. This is an observation, not a tested change.

## What would stop it
Set from 2012-24, at 115 MW. Any one stops trading:
1. Net loss of more than **$100k over 90 days**. This did not happen once in 2012-24.
2. Drawdown of more than **$200k**. This did not happen either.
3. Trailing 365-day net under **$0.15 a MWh**.
4. More than 1% of MWh void in a week.

On the used years, rule 1 would have stopped it on 17 June 2025, rule 2 on 21 June and rule 3 on 8 August. The book then went on to make about $240k by December 2026, so the stop would have cost money, but on a result that is not distinguishable from zero.
What would break the rule: more traders using the same public constraint files, new outages that reverse a gap inside a week, a rise in guarantee charges, or a virtual spread product in MISO.

## Open questions
- **Why it faded.** Competition is the first suspect. 2025-26 bids were not aggregated, so trader counts and crowding there are not known.
- **Why the constraint forecast failed in 2025-26.** It is trained on three past years. If the relation between recent and next-day gaps reversed, it would be late. Not tested, because these years may be shown only once.
- **Charges.** No bill or rate file for guarantee and congestion charges on virtual trades. Rates for 2012-17 were not looked up.
- **Posting times before 2024.** File dates were checked for December 2024 only.
- **Mask before February 2024.** It is a stand-in for MISO's report. When the report began is not known.
- **Collateral** is not modelled.
- The own-impact model lets only virtual bids respond.

## Next test
The evidence does not justify a forward trial with money, so no `forward.md` was written.
If the lead wants to keep it alive at no cost, run the frozen file on 1 January to 31 December 2027 and look once. At the 2024 margin a year should show about $500k and a t near 3. A net under $150k, or a t under 1.5, would close the idea. A better use of time is the crowding question on 2025-26 bids, because it decides whether any version of this trade can come back.
