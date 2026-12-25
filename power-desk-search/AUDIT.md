# Risk audit of the two locked passes

25 December 2026. Strategies: `miso_ridge_ml` (MISO B) and `ny_congestion_neutral` (New York B). No strategy file was changed.

## Findings
1. **MISO does not stand.** 11.5% of its MWh sit on nodes MISO lists as dead, where no virtual trade can clear. They made 35% of gross profit. Without them net falls from $756k to $421k over 715 days and **t falls from 3.33 to 2.16**. It fails the 3.2 mark.
2. **New York is legal and the profit is real on paper, but size is the problem.** t is 3.5 before impact, about 2.7 at a middle impact estimate and full size. Trade it at half size or less. Profit fell from $1.39m in 2025 to $0.35m in 2026.
3. Neither is ready for full-size money. MISO becomes a lead to be rebuilt and tested on new data. New York merits a small live trial.

| | MISO B, as scored | MISO B, live nodes | New York B |
|---|---|---|---|
| Net, locked period | $783k | $421k | $1,745k |
| t | 3.45 | 2.16 | 3.53 |
| t with middle impact, full size | 3.09 | 1.79 | 2.65 |
| 2025 / 2026 net | $90k / $694k | $53k / $368k | $1,392k / $353k |

The live-node column starts from my rerun ($756k, t 3.33), not the locked file. Section 3 explains the gap.

## 1. MISO charges

| Charge | Who pays | Rate | Source quality |
|---|---|---|---|
| Schedule 17 | supply and demand | $0.0746 to $0.096 in 2026 (May 0.0852, June 0.0817, October 0.0746, November 0.096) | MISO monthly notices, read second-hand [1] |
| Schedule 24 | supply and demand | $0.0172, November 2026 | same [1]; unit assumed $/MWh |
| Per-transaction fee | unknown | MISO's settlement manual lists "virtual transaction counts" as an input [2]. I found no rate | **open** |
| Real-time deviation charge (DDC) | net virtual supply across the book, floored at zero | $0 when balanced. Market average $0.16 in 2025 [1] | settlement guide, draft [1][3] |
| Day-ahead guarantee charge | net virtual demand at each location [4] | my estimate $0.07 (spring 2026) to $0.17 (winter 2026) on demand, so $0.03 to $0.09 on the whole book | estimate |
| Congestion management charge (CMC) | trades that worsen a constraint, netted by node, not across the book [1][3] | my estimate $0 to $0.14 | estimate |

- MISO's own notice pages would not load. The rates come from a public research file that quotes them [1]. 2025 rates were not found.
- The day-ahead estimate divides the monitor's day-ahead guarantee totals ($31.3m winter 2026, $12.3m spring 2026) [5][6] by about 150 TWh of quarterly load (my assumption, from a 70 GW mean) plus virtual demand. Part of that cost goes to local load only, so it is on the high side.
- The CMC range divides real-time congestion guarantee cost ($7.9m winter 2026, $0.71m spring 2026) [5][6] by all cleared virtuals. This book leans on constraints, so its share could be higher.
- **Total: $0.12 to $0.34 a MWh. The $0.20 in the code is a fair average with no margin.** It is too low for a winter like 2026.

| MISO B, cost per MWh | As scored | Live nodes only |
|---|---|---|
| $0.10 | t 4.1 | t 2.8 |
| $0.20 | t 3.45 | t 2.16 |
| $0.30 | t 2.8 | t 1.5 |
| $0.40 | t 2.2 | t 0.8 |

As scored, t drops below 3.2 at **$0.24**, below 2 at **$0.43**, and net reaches zero at **$0.74**. The first half of the period is at zero by $0.30. On live nodes, net reaches zero at $0.53.

## 2. MISO fill, dead nodes and impact

**Dead nodes.** MISO says that when a node is disconnected "no transactions, physical or virtual, can clear at that location", but it still gets a price [7]. It publishes the list daily. I took all 715 daily files for the locked period (54 dead nodes a day in 2025, 65 in 2026) and matched them to the orders.

| | Dead | Live |
|---|---|---|
| Share of MWh | 11.5% | 88.5% |
| Share of gross profit | 35% | 65% |
| Gross per MWh | $2.20 | $0.53 |

- Cross-check on public bids, 138 days. Where other traders had bids in the money at our node-blocks and the report said dead, nothing cleared 98% of the time. Where it said live, something cleared every time (23,857 cases).
- The largest winner, `MDU.GRE.ELBESS`, first appears in the price files on 1 December 2025. It was dead for 99% of our MWh there. It accounts for $169k, 22% of net profit in the rerun. On 8 July 2026 another trader offered supply there at -$48 against a price of $37 and got nothing.
- The rule is drawn to dead nodes. Their gap lasts because nobody can trade it.
- A filter was possible at the time. Dropping nodes listed in the 30 days to D-3 gives t 2.16 and $426k. This is a check, not a new strategy. The dead nodes were still in the fit.
- Voided legs leave the book unbalanced by 4 MW on average and up to 16 MW. That brings back energy risk and the DDC. I did not charge for it.
- A (`miso_ridge_ens`) has the same fault: t 3.06 to 2.00.
- The search years are affected less where I can check. From 27 February to 30 December 2024 dead nodes were 8.6% of gross and t moves from 3.7 to 3.4. Earlier files are not online.

**Eligibility and limits.** Any commercial pricing node is allowed: generator, load zone, hub or interface. The minimum is 0.1 MW. Offers run from -$500 to $1,000 and bids from -$500 to $2,000, so a price-insensitive order is accepted. I found no daily bid count limit. The limits are a daily virtual MWh cap and credit [4]. By MW the book was 69% generator nodes, 19% hubs, 11% load zones and 1% interfaces.

**Price files.** Real-time final files appeared 3 to 5 days after the day, at 06:19 EST. A 7-day lag is safe. Day-ahead ex-post files appear at 13:49 EST the day before delivery. I did not confirm in the tariff that ex-post is the settlement price. Using ex-ante prices changed three test days by $9 to $577.

**Size against the market** (30 days, January 2025 to September 2026):
- All virtuals cleared 25,300 MW an hour. The book is 85 MW, or 0.3%.
- Median other cleared MW at our node-blocks: 18 MW. Our order is 9% of that at the median and 68% at the 90th percentile.
- 77% of our MWh is where others cleared more than 5 MW. 11% is where nobody cleared, mostly dead nodes.

**Own impact.** I solved for the price move that rebalances each day's main congestion patterns, letting only other traders' virtual bids respond. This was done for 23 days on live legs. The result is **$0.05 to $0.06 a MWh** at full size, with a range by day of $0.01 to $0.19. Generators would also respond, so this leans high. Node identity is inferred by matching prices, so it is an estimate. Impact per MWh grows in line with size: about $0.5 at ten times this size.

**Market monitor.** The monitor counts a virtual as price-insensitive when it is more than $20 from the expected price [8]. All of this book qualifies. That is common: 57% to 60% of cleared virtuals from summer 2025 to spring 2026 [5][6][9]. It screens the ones that help cause a congestion gap, 2% to 3% of volume, and reported no manipulation concern in 2025 [10]. This book sells where day-ahead is high and buys where it is low, so when it makes money it narrows gaps. At 85 MW it moves little. Two cautions:
- A position that keeps losing at one node with fixed bids would be widening a gap, which is what the screen targets (my reading). Keep the forecast file for every order.
- Do not hold financial transmission rights that gain from the same constraints.

## 3. MISO leak test and rebuild

- **No leak.** I scrambled everything after the deadline for delivery on 20 August 2025 and 25 September 2026. No order changed on or before either date, for A or B.
- **B still fails the wording of rule 5.** Orders change when later files are present, because the list of nodes changes the training sample. Up to the test dates 1.4% to 1.7% of MW differed. This is a repeatability fault, not foresight. It moves the locked t from 3.45 (one run) to 3.33 (yearly runs). A does not have it.
- **Prices rebuild.** I re-read the raw files with a separate parser and used full prices, not congestion plus losses:

| Day | Raw files | Strategy panel | Locked file |
|---|---|---|---|
| 24 June 2025 | $22,312 | $22,313 | $21,064 |
| 26 January 2026 | $20,548 | $20,548 | $21,906 |
| 12 November 2026 | -$6,335 | -$6,335 | -$6,661 |

The first two columns use my rerun's orders. The last differs because of the sampling fault above.

## 4. New York costs, volume and impact

**Fees.**
- The virtual rate was $0.1333 a MWh in 2024 [11]. **The 2025 and 2026 rates were not found.** NYISO's cost of operations charged to load was flat: $0.81 to $0.87 through 2025 and $0.81 in January 2026 [12][13]. A large jump is unlikely. The $0.17 allows for a 28% rise.
- Virtual supply pays day-ahead guarantee cost only when load is under-forecast, in proportion to that error. Virtual load does not [14]. NYISO gives no rate. All guarantee payments of every kind were $17.2m in the second quarter of 2026 [15]. The extra $0.13 on supply looks fair on average. It will be higher on tight days.
- Supply at $0.60 gives t 3.15. Supply at $1.00 gives t 2.6.

**Volume.** Mean cleared MW an hour by zone, January to August 2025 [12], against the 50 MW cap:

| Zone | Load | Supply | Cap / load | Cap / supply |
|---|---|---|---|---|
| West | 42 | 261 | 119% | 19% |
| Genesee | 49 | 77 | 101% | 65% |
| Central | 145 | 71 | 35% | 71% |
| North | 37 | 85 | 134% | 59% |
| Mohawk Valley | 55 | 65 | 91% | 77% |
| Capital | 62 | 127 | 81% | 39% |
| Hudson Valley | 31 | 310 | 161% | 16% |
| Millwood | 74 | 52 | 67% | 96% |
| Dunwoodie | 101 | 58 | 49% | 86% |
| New York City | 265 | 84 | 19% | 59% |
| Long Island | 156 | 72 | 32% | 70% |

- The strategy clears 1,802 MWh a day, about 3% of all zonal virtuals. That is modest.
- The 7 MW average misleads. It counts empty zone-hours. When on, the mean order is 22 MW, and 48% of MWh is in orders of 40 MW or more. The strategy is 12% of all virtual supply on Long Island and 20% of all virtual load in North.

**Slope.** From public bid curves, 50 MW moves the statewide price by a median of $0.18 (July 2026) and $0.41 (January 2026). In the thinnest tenth of hours it is over $1.3 and $10. Imports are left out, so these lean high. Bid data hide the zone. Net MW is zero here, so the statewide move cancels. What remains is the move across a constrained interface, where fewer units respond and the slope is steeper.
**So $0.25 per 50 MW is at the low end. I use $0.50 as the middle case and $1.00 as the bad case.**

| New York B, profit per year, t | $0.25 | $0.50 | $1.00 |
|---|---|---|---|
| Full size (cap 50 MW) | $768k, 3.1 | $653k, 2.65 | $424k, 1.7 |
| Half size (cap 25 MW) | $413k, 3.3 | $384k, 3.1 | $327k, 2.65 |
| Quarter size | $213k, 3.4 | $206k, 3.3 | $192k, 3.1 |

New York A (`ny_zone_hour_book`) already failed at 3.15. It adds to the same orders and should not run beside B.

**Concentration, New York B.** Top 5 days are 31% of net and top 20 are 73%. Net by quarter, $000: 784, 96, 404, 108, then -13, 144, 245, -22. The first quarter of 2025 made 45% of the total. t over the last 365 days is 1.2.

## 5. MISO concentration

Net by quarter, $000. "As scored" is the locked file; "live" removes dead nodes from my rerun.

| | 25Q1 | 25Q2 | 25Q3 | 25Q4 | 26Q1 | 26Q2 | 26Q3 | 26Q4 |
|---|---|---|---|---|---|---|---|---|
| As scored | 15 | 53 | -31 | 53 | 121 | 267 | 241 | 65 |
| Live | 51 | 19 | -48 | 31 | 78 | 127 | 149 | 15 |

Live net by region, $000. Regions are grouped by node name, not by constraint, so the two legs of one trade can fall in different rows:

| | 2025 | 2026 | Dead-node profit, both years |
|---|---|---|---|
| Dakotas, Minnesota, Iowa | -100 | 197 | 203 |
| Central | 89 | 68 | 74 |
| Michigan, north Indiana | 54 | 50 | 26 |
| Wisconsin | -2 | 44 | 51 |
| South | 12 | 10 | -19 |

- **Days.** As scored, the top 5 days are 17% of net and the top 20 are 54%. On live nodes they are 31% and 92%.
- **Nodes.** The rerun's top 10 nodes are 67% of net. Without them t is 1.2. On live nodes the top 10 are 70%.
- **Why 2025 was poor.** The rule lost $141k in the Dakotas, Minnesota and Iowa in 2025 before voids, and that area holds half its MWh. Gross was $0.32 a MWh against $1.17 in 2026. Other regions made money in both years.
- **Why 2026 was better.** That same area swung to +$440k. More than half of the 2026 gain there came from dead nodes, led by one Dakota node near Ellendale. The rest is spread over April to September. Real-time congestion was also higher in winter ($928m, up 62%) [5]. It is not one event, but it is mainly one grid area.
- Best month is September 2026 ($168k). Without it, as scored, t is 2.8.

## 6. Verdict

**MISO B: not a pass. Do not trade it as written.**
- Size tested: 85 MW gross. The market could take it. Two to three times that is plausible once the rule works.
- Expected yearly profit on live nodes: $215k at $0.20 a MWh, about $180k after impact. If guarantee charges take another $0.10, about $113k. 2025 alone made $53k before impact.
- Head of trading: "A third of your profit was in places you cannot trade. What is left is one good year out of two, with twenty days making nearly all of it. Take the dead nodes out, start a new clock, and come back in a year."

**New York B: a pass on the rules, weak on size and trend.**
- Size: cap 25 MW per zone-hour, about 900 MWh a day. Start at 10 MW to measure fills and price moves.
- Expected yearly profit at half size: $384k on the full two years at middle impact. The 2026 rate, about $135k a year after middle impact, is the safer plan. Worst locked day at half size was about -$76k. Collateral is not modelled.
- Head of trading: "At the cap you are as big as everyone else on your side in some zones. Most of the money came in early 2025. Show me six months of real fills at 10 MW and the actual fee bill before I give you more."

## Not settled
- MISO per-transaction fee, day-ahead guarantee rate and CMC rate. A settlement statement or MISO's rates file would answer all three.
- NYISO 2025 and 2026 virtual rates and the guarantee charge on supply.
- Whether day-ahead ex-post is MISO's settlement price for virtuals.
- Energy exposure from voided MISO legs.
- Collateral for either book.

## Sources
1. Public research file quoting MISO rate notices, the settlement guide MS-OP-029-r53 and monitor reports: https://github.com/joeschaak1/miso-price-forecasting (docs/backtest_rules.md). Second-hand; not checked against the notices.
2. MISO BPM-005 draft, February 2025: https://cdn.misoenergy.org/20250220%20MSC%20Item%2004b%20BPM-005%20Redlines%20(MSC-2022-2)678434.pdf
3. RSG redesign training slides (netting of virtuals): https://silo.tips/download/rsg-re-design-training
4. MISO, Virtual Trading in MISO: https://cdn.misoenergy.org/Virtual%20Trading%20In%20MISO624133.pdf
5. Potomac Economics, Winter 2026 quarterly: https://www.potomaceconomics.com/wp-content/uploads/2026/03/IMM-Quarterly-Report_Winter-2026-MSC.pdf
6. Potomac Economics, Spring 2026 quarterly: https://cdn.misoenergy.org/20260616%20Markets%20Committee%20of%20the%20BOD%20Item%2007%20IMM%20Quarterly%20Report763264.pdf
7. MISO help centre, Dead Node, KA-01026: https://help.misoenergy.org/knowledgebase/article/KA-01026/en-us. Files: https://docs.misoenergy.org/marketreports/Dead_Node_Report_YYYYMMDD.xls
8. Potomac Economics, 2024 State of the Market appendix: https://www.potomaceconomics.com/wp-content/uploads/2025/07/2024-MISO-SOM_Appendix_Final.pdf
9. Potomac Economics, Fall 2025 quarterly: https://potomaceconomics.com/wp-content/uploads/2025/12/IMM-Quarterly-Report_Fall-2025_MSC.pdf
10. Potomac Economics, 2025 State of the Market: https://cdn.misoenergy.org/20260701%20Markets%20Committee%20of%20the%20BOD%20Item%2004%20State%20of%20the%20Market%20Report765607.pdf
11. NYISO 2024 rate posting: https://www.nyiso.com/documents/20142/39240890/2024-Sched-One-Posting-non-Physical-for-posting.pdf/e0e5b9a6-04b4-e0c3-bb08-ebf489192f83
12. NYISO operations report, September 2025: https://www.nyiso.com/documents/20142/53962361/3%20NYISO%20CEO%20COO%20MC%20Report%20September.pdf/b397b56a-899f-e0d3-3f56-13d7d6e856b1
13. NYISO operations report, February 2026: https://www.nyiso.com/documents/20142/56928619/Market%20Operations%20Report.BIC_02.11.26.pdf/3a003d5f-69e7-a213-b35d-7dbfe71a0d12
14. NYISO, Virtual Trading Settlements: https://www.nyiso.com/documents/20142/3035389/Virtual-Trading-Settlements.pdf/2e4e8a27-b4b1-a0e1-b376-0cab32b93180
15. Potomac Economics, New York 2026 second quarter: https://www.potomaceconomics.com/wp-content/uploads/2026/09/NYISO-Quarterly-Report-2026-Quarter-2.pdf

Documents 2 to 6 and 8 to 15 were read through a page-reading tool that extracts text; figures printed only in charts were not available. Bid data: MISO `YYYYMMDD_bids_cb.zip`, New York `YYYYMM01biddata_*_csv.zip`. Scripts and working files: `/home/user/desk/audit/src` and `/home/user/desk/audit`.
