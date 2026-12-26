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
