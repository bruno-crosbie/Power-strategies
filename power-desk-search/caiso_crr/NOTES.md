# California monthly CRR auction: one frozen strategy, `crr_follow`

**Verdict:** worth one locked test, with about a 15% chance of passing. Search result t 3.41 over 28 months, but it is the best of 119 logged versions and July to December 2024 lost a little.

## Why it should pay, and who pays
- The auction sells transmission rights that California load must back. The market monitor puts the loss to ratepayers at $66m in 2024 and $59m in 2023 (69 and 76 cents received per dollar paid out), and says financial traders took $38m of it in 2024 (2024 annual report, section 5, pp. 187-189).
- Since 2019 payouts are cut when a constraint is oversold. After that cut, **most paths lose money**: average gen-to-load paths on-peak lost 1 to 3 $/MWh in my data. Buying at random does not work.
- CAISO publishes every award with the owner's name before the next auction closes. Traders without load bought paths that went on paying the next month. Owners who also hold allocated rights (load-serving hedgers) earned nothing when copied (t 0.0 to 0.3), and awards two or more months old were worth less (t 2.7 falls to 1.1-2.0). That fits short-lived knowledge of outages and network changes, not a standing premium.

## Exact rule, for the auction of month q
1. Take all monthly auction awards of month q-1 (type AUC), leaving out owners who hold any allocated right (types LSE*, LMT*) in the same file. Add up MW by path and time of use.
2. For each path, work out profit per MWh in months q-13 to q-2: day-ahead congestion payout, less 25% of positive constraint value (assumed cut), less that month's auction price. At least 6 months of data are needed.
3. Half the book: awards on paths with positive past profit, in proportion to MW. Other half: a mean-variance mix of all those awards. Each half is scaled to about $100k of past monthly swing.
4. Bid each path of 0.1 MW or more at last month's clearing price + 25% of its size + 0.075 $/MWh. The MW and the limit are both fixed before the auction. Nothing is sized on the auction's own result.
5. Hold to settlement.

## Timing
| Input | Public | Needed by |
|---|---|---|
| Awards, owners and prices of month q-1 | about the 22nd-29th of month q-2 (tariff 36.13.7: within 5 business days of close) | close of auction q |
| Day-ahead congestion and shadow prices to the end of month q-2 | day after each trade date | same |
| Auction q closes 5 pm | about the 20th-25th of month q-1 | |

Source: CAISO 2024 and 2025 allocation and auction calendars (January 2025: closes 24 December; December results posted 22 November). Monthly performance reports come out 1 to 4 months late, so they are used **only to settle**, never to choose.

Leak test: books for 2023-02, 2024-07 and 2024-12 rebuilt from folders holding only earlier files were identical.

## Payout cut
- Each month's node congestion is split by constraint by regressing it on published shadow prices. The published monthly shortfall for the ten largest constraints, over all holders' modelled positive flow, gives the share cut. Our flows are netted by constraint as one holder, as the 2019 rule does.
- Check against the market monitor, holders without load: model $89m in 2023 and $99m in 2024; published $97m and $102m. I raise every cut by 10% to cover the gap.
- If a monthly report is missing, a flat 31% is used (average published shortfall over notional value, 2022-24).
- One gap I could not close: my auction cost for 2024 ($206m) is above the $150m the monitor's figures imply. If that is an error, it makes these results too low.

## Costs
- $1 per bid (2025 grid management charge book, charge 4516), charged on every bid sent, filled or not.
- CRR services charge $0.0069/MWh in 2024 and $0.0079 in 2025 (charge 4562); I use 0.01.
- Collateral is not charged. Summing each path's average minus worst month gives roughly $0.5m to $1.0m, without netting. This is my proxy, not CAISO's credit formula.

## Search results (September 2022 to December 2024, desk.score, monthly, 1 lag)
| | Months | Net $k | t |
|---|---|---|---|
| All | 28 | 1,612 | 3.41 |
| 2022 (4 months) | 4 | 489 | |
| 2023 | 12 | 608 | |
| 2024 | 12 | 516 | 1.52 |
| July-December 2024 | 6 | -47 | |

Net 0.29 $/MWh; at double costs 1,525k; without the best month 1,385k; halves 1,097k and 515k; worst month -66k; largest drawdown 171k. About 1,120 bids and 740 awards a month, 810 MW.

## What hurts it
- **Payout cut.** It takes 35% of payout. At 1.25 times the model t is 2.80; at 1.4 times, 2.10; a flat 31% gives 2.97.
- **Paying more.** In the research version (t 3.66), clearing 2%, 5% and 10% worse gave t 3.44, 3.12 and 2.28. Our MW is about 2.5% of the auction, so some impact is likely. I would not go above this size.
- **Choice of limit.** Limits of 0, 25%, 50% and 100% gave t 3.35, 3.66, 3.13 and 2.85. 25% was chosen after seeing that.
- **No true holdout.** 2024 was seen in every comparison, so all of the above is in-sample.
- **Fading.** Traders as a group earned less in 2024 in my model, and the second half of 2024 was slightly negative.
- **Rules.** New auction software from June 2025, the new day-ahead market design from May 2026, and a proposed loop-flow change (FERC ER26-3305) could change award patterns.

## Versions compared
119 rows in `trials.csv` (repeats on a longer history counted). Some bucket tables and stress runs were looked at and not logged. Tried and dropped: copying the best past owners (t 1.0-1.7), path persistence alone (t 0.5-1.7), a scenario optimiser over all paths (t 0.8-1.9), paths without interties (negative), older awards, annual-auction holders.

## Running the locked test
- Use `data_dir=/home/user/desk/caiso_crr/data`: it already holds 2022-24, so `fetch("2025-01-01", "2026-11-30", data_dir)` pulls only new months. About 815 requests at 5.1 s: 70 to 80 minutes. All nodes come in one request per day, which is cheaper than a node list.
- Call `run(data_dir, "2025-01-01", "2026-11-30")["crr_follow"]`: 23 months. Score with `lags=1, best=1, freq="MS"`.
- Auction names are read from the price file, in case the 2025 software changed them. I could not check 2025 file formats. Look for "no awards", "no auction prices" or "flat cut" lines in the output before trusting the score.
