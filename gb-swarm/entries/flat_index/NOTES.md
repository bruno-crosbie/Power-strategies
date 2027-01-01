# flat_index: auction against the market index, nothing left for settlement

**Idea.** Buy or sell in the auction, close everything at MID. P&L = qa * (mid - da), less 1.50 GBP/MWh round trip and auction impact.
**Method.** Monthly walk-forward ridge on price history only (own clearing price, yesterday, 7-day mean, level, weekend, EFA block), all years since 2016,
label mean(mid - da) over the EFA block. Volume 0 to full between 3 and 8 GBP/MWh expected gain, cut when mid - da has been volatile. revise = 0.
No extra inputs. table_old is used for training only.

**Main finding: part of the "close at the index" profit is made by the index.** MID mixes 4-hour block trades into each hour, so it is flatter inside
an EFA block than hourly prices. Slope of the within-block shape on the auction's shape (MID / system price): 0.55 / 0.84 in 2017-20,
0.52 / 0.50 in 2022-23, 0.69 / 0.79 in 2024. The reference's shape profit in 2022-23 is 77k against MID (t 8.8), 24k against the system price (t 0.9).
"Block mid" below replaces mid - da by its block mean: the cautious fill. The truth lies between the two.

Net in GBP k, stand-alone, Oct 2022 to Dec 2024 (fill +1/2/3 = closing price worse by that much):
| Rule | net | t | Sharpe | fill +1 | +2 | +3 | block-mid net (Sharpe) | 2024 net (Sharpe) | 2017-20 net (Sharpe) |
|---|---|---|---|---|---|---|---|---|---|
| **submitted: block label, 3-8** | 97 | 2.62 | 1.66 | 82 | 67 | 53 | 71 (1.26) | 14 (1.19) | -4 (-0.22) |
| block label, 2-6 | 109 | 2.71 | 1.66 | 77 | 46 | 15 | 66 (1.03) | 24 (1.78) | -4 (-0.13) |
| hour label, 3-8 | 195 | 4.11 | 2.93 | 157 | 119 | 81 | 91 (1.46) | 40 (2.89) | 16 (0.61) |
| hour label, 2-6 | 219 | 4.40 | 3.05 | 157 | 95 | 34 | 76 (1.13) | 55 (3.40) | 40 (1.08) |
| reference auction closed at MID | 94 | 1.92 | 1.33 | 9 | -75 | -160 | -15 (-0.23) | 33 (1.68) | 140 (4.83) |

Hour label on block mid in 2017-20: -18k (3-8), -27k (2-6). Reference on block mid in 2017-20: 1k.

**Mixed with the reference.** Design 3.99 against 3.37; halves 4.91 / 2.89 against 4.11 / 2.50. But the reference at half size, with nothing added, already scores
3.58 (4.33 / 2.74) because own impact grows with the square of size, so the fair gain is about 0.4, and 0.15 in the second half.
In 2024 the mix (3.06) is below the half-size reference (3.22). In 2017-20 the mix is worse (5.51 against 6.07).

**Variants.** 39 looks on Oct 2022 to Dec 2023 only (label, window 1, 2, 4 years or all, clip, penalty, boosting, input sets, thresholds), then 4 versions in 5 logged runs.
Settings were fixed before 2024 and 2017-20 were seen; the other three rows were run after that and were not used to choose.
**Failed.** Buying: no profit on the design period, all of it is selling. Boosting, weather and residual-demand inputs, windows of a year: no better.
Always selling 15-19 without a model: 56k in 2022-23, t 1.5.

**Doubts.**
- 2022 gives 67k of 97k, and the five best days 58k. 2024 alone has t 0.96, and is negative without its five best days.
- Thresholds are in pounds, so the rule hardly trades in calm years (about 1,300 MWh in 2024, on 60% of days).
- The hour-label version is the better product only if single hours can really be closed at MID. That needs hourly trade or quote data. Not claimed here.
- The bench has no own impact for closing at MID. Where MID is missing (28 MWh on design) the bench leaves the position to settlement; live it must be closed anyway.
- The reference's 1,500-day auction fit and its revision P&L are also measured at MID, so the lead may want the block-mid check on the final mix.

Timing: only table columns of set A, with outcomes to D-2 in the inputs, risk and labels. Auction prices of D-1 (public the day before the auction). Leak test passed.
