# Transmission rights in new markets: SPP and MISO

## Summary
- No first-phase rule transfers on the planned score. New England book: SPP -$5.90m (t -5.8), MISO -$2.14m (t -6.2). California rule: -$1.39m (t -1.6) and -$0.33m (t -1.7).
- The New England later-month rule is the exception in sign: SPP +$0.13m (t 0.8), MISO -$0.01m (t -0.2).
- The planned funding cut in SPP was too harsh. It would have collected 27% to 47% more than SPP took. With a cut that adds up, the later-month rule scores t 2.1 (cut by path) or t 3.7 (cut on the holder's net). Which one SPP uses is not confirmed.
- On all three versions of the cut, the later-month rule made between -$39k and +$69k in 2022-24 (t -0.8 to 1.3). It is not a business now.
- Traders do win: holders without load made $2.28bn in SPP (2014-24) and $0.48bn in MISO (2023-24), before funding cuts and costs. Copying them a month late does not pay after costs since October 2021.
- 24 SPP versions were chosen on data to 2021. The two frozen ones lost $1.08m and $1.06m in 2022-24, and $1.7m and $1.5m in MISO.
- **Nothing is handed in. The locked period should stay closed.**

## Feasibility by market
| Market | Named awards and prices | Settlement prices | Used |
|---|---|---|---|
| SPP | 2014-2024, on portal.spp.org | node day-ahead congestion 2014-2024, daily funding | 115 months |
| MISO | 2023-2024 (monthly with later months), on docs.misoenergy.org; bids also public | 2021-12 to 2024-12 | 23 months |
| New York, Texas, PJM | recorded by the first analyst as not reachable or too short | not tried | none |

The files left behind hold no log for New York, Texas or PJM rights auctions, so that line rests on `PLAN.md` alone. It was not checked again.

Data faults mended before the SPP score: early 2014 files have no GMT column; May 2016 had its two rounds merged and 2,720 awards repeated. Details are in `PLAN.md`.

## Why it pays and who loses
Profit before funding cuts, impact and fees, $m (`results/who_spp.csv`, `results/who_miso.csv`):

| Market, product | Holders without load | Holders with load |
|---|---|---|
| SPP annual, purchases, 2014-24 | +1,262 on 1,918 TWh | +404 on 1,472 TWh |
| SPP monthly, purchases, 2014-24 | +1,033 on 2,840 TWh | +9 on 521 TWh |
| MISO annual, purchases, 2023-24 | +60 | -87 |
| MISO monthly auction, next month, purchases | +80 | -3 |
| MISO monthly auction, later months and seasons, purchases | +239 | +5 |

- The auction sells below what congestion pays. The shortfall falls on those who receive auction revenue, mainly load. This is the same cause as in New England and California.
- In SPP, 176 of 204 holders without load gained. Five took 35% of the total and twenty took 70%. In MISO, 119 of 178 gained and five took 43%.
- "With load" is inferred from allocated paths (`PLAN.md`, change 9). It is not a published label.

### What a copier keeps
Margin per MWh on traders' monthly purchases in SPP, no funding cut (`results/decay_of_trader_knowledge_no_funding_cut.csv`):

| | June 2015 to Sept 2021 | Oct 2021 to Dec 2024 |
|---|---|---|
| Own purchase, round 1 | 0.25 | 0.53 |
| Own purchase, round 2 | 0.25 | 0.50 |
| Round 1 awards bought in round 2 | 0.20 | 0.42 |
| Same paths one month later | 0.18 | 0.19 |
| Same, less impact and administration | 0.06 | -0.04 |

The underpricing is real, but a growing share belongs to knowledge of that month. The last row is before any funding cut.

### A timing trap
Round 1 awards look usable in round 2 of the same month. They are not. File dates on SPP's portal show named round 1 awards before round 2 in 57 of 83 months, but in only 1 of 27 since October 2021. In the rest they appeared minutes after the round 2 results. Round 1 prices and binding constraints were early in all 83 months.

### Reconciliation with published figures
- **SPP funding.** The daily payment rebuilt from awards and long-term rights equals the base implied by SPP's published uplift and funding percentage, within 0.5% in every month from January 2019 to November 2024 (`results/spp_funding_check.csv`). December 2024 does not match because rights running into 2025 were left closed.
- **SPP yearly funding.** SPP's own daily file gives 91.8% for 2016 and 93.7% for 2017, counting surplus paid back. The market monitor reports 92% and 94% ([State of the Market 2017](https://www.efis.psc.mo.gov/Document/Display/283143)).
- **Not done.** Class profits against either monitor's figures, for either market. The sites of SPP (www.spp.org) and of MISO's monitor (potomaceconomics.com) are closed to this machine. The class totals above are therefore unconfirmed.

## New-market test
Scored once per market, `PLAN.md` unchanged. Net after impact and fees (`results/transfer_scores.csv`):

| Rule | Market | Months | Net $k | t | Halves $k | Net at double cost $k |
|---|---|---|---|---|---|---|
| New England book | SPP | 115 | -5,899 | -5.8 | -1,156 / -4,743 | -9,214 |
| New England later months | SPP | 115 | +129 | 0.8 | +189 / -60 | -312 |
| California | SPP | 115 | -1,388 | -1.6 | +307 / -1,694 | -2,210 |
| California, no own impact | SPP | 115 | +1,445 | 1.8 | +1,384 / +61 | +623 |
| New England book | MISO | 23 | -2,143 | -6.2 | -832 / -1,312 | -3,432 |
| New England later months | MISO | 23 | -8 | -0.2 | +5 / -13 | -212 |
| California | MISO | 17 | -331 | -1.7 | -96 / -234 | -494 |
| California, no own impact | MISO | 17 | +117 | 0.6 | +153 / -36 | -46 |

### Correction to the funding cut
The plan cut every path's positive days. The cuts of all holders must add up to the published uplift. By path, they come to 1.27 to 1.47 times the uplift. On each holder's daily net, they come to 1.01 to 1.05 times (`results/funding_rule_check.csv`). Both scores are reported, as the brief requires (`results/funding_sensitivity.csv`). SPP, net $k and t:

| Rule | By path, as planned | By path, scaled to published total | On holder's net |
|---|---|---|---|
| New England book | -5,899 (-5.8) | -4,530 (-4.7) | -1,739 (-2.1) |
| New England later months | +129 (0.8) | +341 (2.1) | +613 (3.7) |
| California | -1,388 (-1.6) | -268 (-0.3) | +1,302 (1.7) |
| Later months, 2022-24 only | -39 (-0.8) | +7 (0.1) | +69 (1.3) |
| California, 2022-24 only | -1,225 (-2.7) | -826 (-1.8) | -38 (-0.1) |

The correction was made after the planned score was seen, so it is weaker evidence than a planned test. The holder's-net column treats each rule as the holder's whole book.

### What this says about the cause
- Supported: later months are sold cheaply where few compete. Payout less price was positive in both markets for an unchanged rule.
- Weaker: "any path that paid last year is cheap". The next-month history rule lost in both markets at every version of the funding cut.
- Weaker: "last month's trader awards keep paying". They do before costs, not after.

## Where the profit comes from
Payout less price against costs, $k, funding cut as planned (`results/transfer_decomposition_*.csv`):

| | Payout | Price paid | Margin | Own impact | Bid fees | Admin | Net |
|---|---|---|---|---|---|---|---|
| SPP history | 258 | -452 | 710 | -3,063 | -1,109 | -729 | -4,190 |
| SPP copy of specialists | -1,040 | -2,085 | 1,045 | -1,847 | -530 | -506 | -1,838 |
| SPP later months | 1,152 | 158 | 994 | -424 | -181 | -260 | +129 |
| SPP California | 5,076 | 2,809 | 2,267 | -2,833 | -230 | -592 | -1,388 |
| MISO history | 508 | 377 | 131 | -921 | -499 | -381 | -1,670 |
| MISO copy of specialists | -430 | -384 | -46 | -214 | -75 | -130 | -465 |
| MISO later months | 193 | -103 | 297 | -102 | -110 | -93 | -8 |
| MISO California | -1,226 | -1,506 | 280 | -448 | -71 | -92 | -331 |

SPP later months, planned cut (`results/spp_forward_by_bucket.csv`): on-peak +$327k, off-peak -$198k. December to March +$135k, all other products together -$6k. Positive-price paths +$292k, counterflow -$163k. Counterflow is not where the edge is. These splits were seen after the fact and are not a rule.

## What each input is worth
From 24 versions on June 2015 to December 2021 (`trials.csv`). No single-input ablation was run on a kept strategy, because none was kept.
- Paths bought by five or more traders: +$1.66m, t 2.0.
- Adding "last 30 days above the round 1 price": t 2.1. Fewer, larger positions (20 paths, up to 50 MW): t 2.0.
- Counting only traders with a good record: t 0.3 to 0.7. Counting electrically equivalent paths: t 1.1 to 1.5.
- Counterflow only: t 0.6. Bidding 15% under round 1: t 0.2 to 1.5.
- Linear and tree value models: t 0.3 to 1.7.
- Every refinement of the best rule made it worse. That is a sign of luck, and 2022-24 bore it out.

| Frozen rule | 2015-21 net $k (t) | 2022-24 net $k (t) | 2022-24, holder's-net cut | MISO 2023-24 net $k (t) |
|---|---|---|---|---|
| `spp_crowd` | +1,659 (2.0) | -1,079 (-2.0) | -319 (-0.6) | -1,719 (-2.9) |
| `spp_crowd_recent` | +1,600 (2.1) | -1,055 (-1.6) | -382 (-0.6) | -1,533 (-3.4) |

- The freeze was written while three versions (P22 to P24) were still running. None had a higher t than the better frozen rule. P22 was then run on 2022-24 and lost $1.45m. It is marked as seen.
- The choice was made under the harsh funding cut. It was not repeated under the corrected one, because 2022-24 had been seen by then.
- The annual auction was looked at in tables only: paths bought the year before did not cover costs in any main group.

## Costs and price impact
- Own impact ($1/MW plus 10% of the price) is an assumption from New England. SPP publishes no bids. It is the largest cost and decides the sign for the California rule.
- Bid fees are New England's. SPP's and MISO's were not found on a reachable host. The $0.02/MWh administration charge is assumed.
- MISO's 5% funding cut is assumed.
- Collateral is not charged.

## Size
The later-month rule in SPP held 343 MW on average. At its best reading it earned about $64k a year, and $23k a year in 2022-24. Size against profit was not measured, because there is no profit to scale.

## Bad days
Worst months: New England book in SPP -$289k, California rule in SPP -$297k, later months in SPP -$50k, `spp_crowd` -$259k. The causes were not traced to single constraints. The largest single-path loss in the later-month rule was -$99k.

## Correlation with the first phase
Monthly, 24 months of 2023-24, so the standard error is about 0.2 (`results/correlation_with_first_phase.csv`). SPP later months: 0.04 with the New England book, 0.06 with its later-month rule, 0.27 with California. MISO later months: 0.27, 0.30 and -0.14 (23 months).

## What would stop it
Nothing is traded, so there is no live stop. For a later trial of the later-month rule, proposed in advance: stop if one auction year (June to May) nets below -$50k, or if two years in a row are negative.

## Open questions
1. How SPP shares the daily shortfall between holders. The answer is in SPP's market protocols and charge summary on www.spp.org. It moves the later-month rule between t 0.8 and t 3.7.
2. SPP and MISO bid and administration fees.
3. Class profits against the market monitors' tables.
4. Own impact in MISO, where bids are public and could be replayed.

## Next test
- Settle question 1 from the protocol text first.
- Then replay MISO's public bids to replace the assumed impact on later months. Traders' purchases there made $239m in two years before costs.
- A locked score of the later-month rule in SPP is not advised. 2025-26 holds only two annual auctions. At the 2022-24 rate it would not reach t 3.3; the estimate of passing is under 5%, which is a judgement.

## Not done
Leak test (no strategy handed in; the transfer engine's timing was checked by reading, not by rebuilding orders from cut files), settings moved around a chosen point, delay and revision tests, profit by place.
