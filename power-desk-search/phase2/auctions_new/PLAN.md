# Transfer test: New England and California rules in SPP and MISO

Written 25 December 2026, before any profit was computed in these markets. What had been looked at: file formats, row counts, MW, number of holders, SPP's own funding report, and the share of each holder's annual awards that sits on allocated paths.

## Markets
SPP (TCR) and MISO (FTR). New York, Texas and PJM are left out: files not reachable or too short (see FINDINGS.md).

## What is run
| Rule | Source | SPP months | MISO months |
|---|---|---|---|
| `ne_book` (shadow + history + forward) | ../../newengland/strategy.py | June 2015 to December 2024 (115) | February 2023 to December 2024 (23) |
| `ne_forward` (later months only, part of the book) | same | same | same |
| `ca_follow` (`crr_follow`) | ../../caiso_crr/strategy.py | same | same |

One score each, `desk.score`, monthly, 1 lag. Six scores in all. Mark: t of 2.5 or more (RULES.md section 2). Also reported: double cost, best month out, both halves, by year. All numeric settings are those in the two source files. Whatever comes out is reported.

## Forced changes, all fixed now
1. **Auction for month M (SPP).** October to May have two monthly rounds. Bids go in the last round. "Last price" is the last round's price for M-1. Awards of M-1 are those of both rounds. The first round of M is not used.
2. **June (SPP).** There is no monthly auction for June. The annual auction held in May is June's auction, and its June product is the prompt product.
3. **Later months (SPP).** Only the annual auction sells them: July, August, September, October-November, December-March, April-May. No earlier auction sold the same product in that year, so the reference price is the May prompt price times the number of months. The limit stays 75% of the past year's average monthly payout, times the number of months. The 5 MW cap stays.
4. **Later months (MISO).** Any product also sold in the auction before, as the New England code requires. Seasons count by their number of months.
5. **Payout.** Day-ahead congestion at sink less source over the class hours. SPP: hours ending 7-22 Central, weekdays, not NERC holidays. MISO: hours ending 7-22 EST, same days.
6. **Multi-month cost** is spread over the months by equal parts.
7. **Funding.** SPP: each day's positive path payout is multiplied by that day's published TCR funding percentage, capped at 100%. MISO: no published daily figure was found on a reachable host, so 5% is taken off each positive monthly payout (assumption).
8. **California's cut for oversold constraints** does not exist here. When judging past months, the California rule uses the average SPP funding percentage of the same past months, and 5% in MISO, in place of its fixed 25%. Mean and variance are then as in the source.
9. **Holders with load (California rule).** Neither market marks them. A holder counts as load if at least half of its MW in the latest annual auction is on paths allocated that year (self-conversion), or, from 2021 in SPP, if it is named in the long-term allocation file. In MISO, January to May 2023 use the 2023 annual file, a small look-ahead on who is a utility and not on prices.
10. **Only BUY awards** are copied. Load holders are kept in the New England rule, as in its source.
11. **Roseton exclusion** has no counterpart.

## Costs
- Own price impact on every fill, both rules: $1/MW plus 10% of the price per product, as in New England. California's source had none; its score without impact is reported beside it.
- New England rule: $3.87 per bid and $6.18 per cleared bid, as in its source. California rule: $1 per bid.
- Both: $0.02 per MWh for transmission-right administration. The published rates were not found on a reachable host. This is an assumption.
- Collateral is not charged.

## Timing
Bids for M close after the 9th of M-1 in SPP (calendars) and about a week before results on the 21st-28th in MISO. Awards of M-1 were posted by the end of M-2 in both. Prices are used to the 5th of M-1, as in New England; the California rule uses full months to M-2.

## How it is read
- t of 2.5 or more and positive in both halves: the rule transfers.
- positive but below: consistent, not proven.
- zero or negative: does not transfer, and the cause given in the first phase is weaker for it.
MISO has 23 months. A true annual Sharpe of 1 would give t of about 1.4 there, so a low t in MISO says little.

After this score, market-specific versions may be tuned on SPP to 2022 and confirmed on 2023-24. The transfer score will have shown 2023-24 totals for related rules, so that confirmation is not fully clean.

## Added 26 December 2026, before the SPP score (no SPP profit had been computed)
Data faults found and mended. No rule or cost was changed.
- Day-ahead files before August 2014 have no GMT column. Local time is used as the hour key. It is unique until the autumn clock change.
- May 2016: the first-round and second-round price files were both read as round 1, and the round 2 award file repeats 2,720 round 1 awards. The rounds are now separate and the repeats are dropped.
- Checks passed: no missing day from 2014 to 2024, no duplicate node-day, class hours equal SPP's own table in 48 of 48 month-classes, and award price equals the node price difference on 99.9% of awards.
- Funding percentages are missing on some days of 2014 and 2015 and after 17 December 2024. Those days take the average.

## Market-specific versions (written 26 December 2026, after the transfer score, before any version was computed)
- Choice period: SPP June 2015 to December 2021. Confirmation: January 2022 to December 2024, opened once, for at most two frozen rules. The transfer score has already shown 2022-24 totals for related rules. MISO is a check only. At most 40 versions, all in `trials.csv`.
- Publication, from the file stamps on SPP's portal (`src/stamps.py` in scratch): round 1 prices and binding constraints were up before round 2 in 83 of 83 months. Named round 1 awards were up before round 2 in 57 of 83 months, and in only 1 of 27 from October 2021. Named round 1 awards of month M are therefore not used. Round 1 prices are.
- Inputs allowed for the last round of month M: awards and prices of M-1, round 1 prices of M, day-ahead congestion to the 12th of M-1 (round 2 opens on about the 16th to 23rd).
- Family P (last monthly round): value each path traders bought last month from public inputs, bid only on the largest expected margin after costs, fewer paths and up to 25 MW.
- Family Y (annual auction, May): value each product from the same months of earlier years, same filter.
- Costs as in the transfer test: $1/MW plus 10% of the price per product, $3.87 per bid and $6.18 per fill, $0.02/MWh, and the daily funding cut on positive days.
- Selection figure: t of monthly net profit at the stated cost, with profit at double impact also positive.

## Freeze (26 December 2026, before any 2022-24 figure of these versions)
Publication note added: the crowd is counted on named awards of M-1, both rounds, posted by the end of M-2. That is allowed in every month.
- `spp_crowd` (P1 in `trials.csv`): paths bought by five or more holders without load in the auction for M-1. Up to 60 per class, one per group of paths with correlation above 0.7, ranked by (half the last 30 days' payout + half the past year's, less round 1 price and costs) / (past deviation + 0.3 $/MWh). Size $5,000 / monthly deviation, at most 25 MW. Limit: round 1 price (last price in June to September) + 25% + 0.10 $/MWh.
- `spp_crowd_recent` (P2): the same, only where the last 30 days' payout is above the round 1 price plus costs, and ranked on that.
- These two have the highest t of 24 versions on June 2015 to December 2021 (2.0 and 2.1). They overlap almost fully.
- Confirmation: January 2022 to December 2024, one run each, same costs. A rule is handed in only if it is positive in 2022-24, positive at double impact, and its pooled t for 2015-24 is 2.5 or more.
- MISO check: same two rules, February 2023 to December 2024, reference price = the same month's price in the auction before. It cannot promote a rule.
