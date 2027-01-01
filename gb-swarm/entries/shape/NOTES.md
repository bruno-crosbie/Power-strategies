# shape: trade the shape of the day, not its level

**Idea.** Buy the hours expected to be cheap against the day's own average (system price minus auction price), sell the dear ones, net volume near zero.

**Method.** Target: (sip - da) / price level, clipped at 1, less its mean over the day. Inputs: reference auction inputs centred on the day, six four-hour
blocks times season, weekend, residual load, wind and recent imbalance, place inside the block, 60-day shape error. Half ridge, half small LightGBM,
refitted monthly on all data since 2016 up to D-3. No volume below GBP 3 expected gain, full at 8, times the reference's price-level size.
Held to settlement: no revision.
**Neutrality.** The same MW is ordered at every price on the grid, so net volume is fixed at 09:15 and does not depend on where the day clears. Cost: the own-price
signal is given up. Net is not exactly zero (limits, threshold): average |net| / gross per day, in full-size hours, is 1.2 / 4.6 in 2022-23 and 0.6 / 1.4 in 2024.

| | net | per MWh | t | Sharpe | halves | double cost | fill 1 worse | gain | t gain | corr | mixed Sharpe |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Design | 197k | 7.56 | 2.41 | 2.17 | 174k / 23k | 184k | 197k | -156k | -1.46 | 0.03 | 4.12 (ref 3.37) |
| 2017-20 | 67k | 4.31 | 4.97 | 3.07 | 68k / -1k | 59k | 67k | -206k | -7.61 | 0.31 | 6.30 (ref 6.07) |

By year: 2022 151k, 2023 36k, 2024 10k; 2017 16k, 2018 45k, 2019 11k, 2020 -5k. Leak test passed.
Keep rule: mixed Sharpe 5.16 against 4.12 in the first half, 2.94 against 2.50 in the second. Passes.

**How much of that pass is real.** The reference at half size with nothing added scores 3.58 (4.34 / 2.74), because own impact falls with size. So shape itself adds
0.54 overall, 0.82 in the first half and 0.20 in the second. On 2017-20 it adds nothing (6.30 against 6.36), and takes away in the later half (2.89 against 3.43).

**Variants.** About 42 position rules in work/shape, 2 logged runs. Settings chosen on Oct 2022 to Dec 2023 by mixed Sharpe, but 2024 and 2017-20 were printed in
the same tables, so they are not clean checks. Price-level size raised 2022-23 (mixed 4.80 to 4.95) and 2017-20, and cut 2024 from 25k to 10k; kept by the rule.

**Failed**
- Reference curve less its day mean: net drifts (|net| / gross 5.4 / 9.3 in 2022-23) as the day clears high or low; 2024 mixed 2.38.
- Rebalancing at MID: trimming to zero net cut 2022-23 (mixed 4.80 to 4.63), though it helped 2024 (3.21) and 2017-20 (6.31). Spreading the net over the day: worse in 2022-23.
- Revision on a shape forecast of sip - MID (24 h and 48 h centring, half level, with and without the stage 1 view): 2024 mixed 2.3 to 2.7.
- Target with half MID, two-year or four-year window, linear only, lower thresholds: lower or the same in 2022-23.
- No sales on tight days: 2024 falls to 2k (before price-level sizing). The 2024 profit is mostly evening sales on tight days.

**The aim of low volatility was missed.** Daily sd per daily MWh is GBP 66 against 12 for the reference. Offsetting hours do not hedge each other: about
80% of the variance of sip - da is already within the day. Low correlation was reached.

**Doubts**
1. 2022 (three months) gives 77% of design profit; three days in Nov-Dec 2022 give 72k. 2024 without its best three days is zero.
2. Last halves of both periods are weak. Calm markets seem to leave no shape edge.

**Warning for the lead: MID pattern inside four-hour blocks.** MID minus the auction price has a fixed pattern in every year (UK hours 15 and 22 high, 6, 18 and 19 low): MID
is flatter than the auction inside each block (slope -0.28 to -0.34 in 2022-24, -0.34 to -0.49 in 2017-20; system price -0.13 to -0.22 and -0.11 to -0.33).
This is what an index that includes block trades would show; I did not verify its make-up. If so, a single hour cannot be filled at MID.
With MID replaced by auction price + block mean of (MID - auction price), the reference falls from 353k to 291k (Sharpe 2.76), 2024 from 76k to 51k, 2017-20 from 273k to
150k, and the reference auction closed at MID earns about zero in 2024 and 2017-20 (-15k in 2022-23). Any entry that exits at MID needs this check. Shape does not trade at MID.
On that basis shape adds 0.79 on design and 0.50 on 2017-20 to the half-size reference, still not in Apr 2019 to Sep 2020 (1.33 against 1.59).

**Inputs.** Only the hourly tables; A columns and outcomes to D-2 (or to 08:00 on D-1), as in the reference. No extra timing assumption.
