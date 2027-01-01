# sizing: the reference forecasts with volumes set by risk

**Idea.** Forecasts untouched. Only the volume rule changes, in four parts:
1. Lower and upper semi-deviation of sip-da (auction) and sip-mid (revision) per hour. Ridge on log size, refitted monthly on up to three years, labels to D-3.
   Inputs: four-hour block or three-hour block, season, residual load, wind, solar, price level, and mean absolute size over 1, 7, 14, 28 and 90 days.
   Predicted and realised spread agree by eighth on Oct 2022 to Dec 2023, except the top two upper groups of sip-da, where spikes exceed it.
2. Volume = (gain - threshold) / (5 * spread / 40), lower spread for a buy, upper for a sale. Auction threshold GBP 2 instead of 1.
3. Auction day budget: day risk at yesterday's prices with correlation 0.25 between hours, all hours cut by one factor above 4 x GBP 40.
4. Revision goes hour by hour: volume in the three hours either side adds to this hour's risk, 0.35 per hour of distance (measured lag-1 correlation 0.37).

**Results (net in GBP k).**
| | net | t | Sharpe | halves | 2x cost | fill -1 | gain (t) | corr | mixed Sharpe | drawdown |
|---|---|---|---|---|---|---|---|---|---|---|
| design | 291 | 5.21 | 3.66 (ref 3.37) | 225/66 | 205 | 222 | -62 (-1.9) | 0.91 | 3.60 | -15.9 (Oct 22 to Dec 23 ref -26.2) |
| 2017-20 | 257 | 8.85 | 6.02 (ref 6.07) | 190/67 | 156 | 177 | -15 (-1.7) | 0.95 | 6.18 | -11.8 (ref -11.5) |

Mixed Sharpe by design half: 4.38 against 4.11, 2.71 against 2.50. The keep rule is met, before the later-data check on 2025-26.
Tuning months (Oct 22 to Dec 23): 4.34 against 3.82. **Confirmation 2024: 2.71 against 2.99, mixed 2.95 against 2.99, net 52k against 76k.** 2017-20 level.
Sharpe difference on design +0.29, bootstrap 90% range -0.16 to +0.76. Not distinguishable from zero.

**Variants.** About 62 settings on Oct 2022 to Dec 2023, then about 12 (parts, ablations, controls) also seen on 2024 and 2017-20. Two logged score runs, both of the final setting.

**What failed or added nothing**
- Second model of whether the reference trade pays (ridge, 1 to 3 years of reference trades): auction Sharpe 3.99 to 4.01-4.03, revision 3.86 to 3.83-3.85. Removed.
- Separate spreads for buys and sales: 3.92 against 3.93 with one spread. No gain, kept as specified.
- Variance (square of spread) instead of spread: same or worse.
- Spread relative to the price level: tuning 4.17, 2024 2.69, 2017-20 6.14. Seen after the confirmation results, so not adopted.
- Tight day budget (0.5 to 1.5): loses a third of profit, Sharpe falls.
- Control: only a higher auction threshold, no risk model: design 3.35, 2024 2.57, 2017-20 5.98. So the risk parts do add to plain trading less, a little.

**Doubts**
- The 2024 result is the closest to present conditions, and it fails there. Second-half gains come from Nov and Dec 2023, which were tuning months.
- More hours are traded in calm years (fixed GBP 40 scale), so fill costs bite: fill -1 takes 2024 to 28k, reference 49k.

**Timing.** No new inputs. Only table columns A and B; auction spreads use outcomes to D-2, revision spreads hours that started at least 11 h earlier. Leak test passed.

**Side finding, not in this entry.** Dropping the reference's ban on sales on the tightest 3% of days gives design 420k, Sharpe 3.81, 2024 93k (3.48), 2017-20 281k (6.18).
About 12 days in the tuning period, and 28 Nov, 8 Dec and 12 Dec 2022 make most of that gain. It removes a guard against a price spike on a short position. Seen on all design periods, so only the later data can test it.
