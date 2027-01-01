# long_memory

**Idea.** The reference auction forecaster uses at most 1500 days. Here it learns from every year since September 2016, with recent days weighted more, and averages three learner types.

**Method**
- table_old and table_new get their lags separately and are then joined. Oct 2020 to Aug 2021 is a gap.
- Auction: mean of ridge (two targets), LightGBM and extra trees. Half-life 1460 days. Target (system price - auction price) / price level, clipped to 1.
- Revision: same three learners, half-life 730 days, target also divided by its normal size over 60 days to D-2. Averaged half and half with the reference e2.
- Embedded solar/wind and the imbalance forecast are zero in the old table. They are centred on their new-table training mean, so zero means "average" in the old years.
- Refitted each month on delivery days before m - 2 days. Joining rule, risk scale and tight-day rule are the reference's.

**Inputs.** Only the two tables, columns A and B. No new timing assumption. Leak test passed (it runs on the new table only).

| | net | t | Sharpe | halves | double cost | fill 1 worse | gain (t) | corr | mixed Sharpe |
|---|---|---|---|---|---|---|---|---|---|
| Design | 391k | 5.37 | 3.96 | 300k / 92k | 272k | 309k | +38k (0.84) | 0.83 | 3.86 |
| 2017-20 | 246k | 9.01 | 6.17 | 181k / 65k | 166k | 195k | -27k (-4.41) | 0.98 | 6.16 |

Mixed with the reference, Sharpe by design half: 4.64 and 3.06, reference 4.11 and 2.50. Flat before settlement, design: Sharpe 2.07, reference 1.33.

**Variants.** 44 settings compared offline, chosen on Oct 2022 to Dec 2023; 2024 and 2017-20 were printed in the same tables, so they are not blind. Two logged design runs (same result; the first stopped on an index length error in the old table).
Sharpe, chosen period / 2024 (reference 3.82 / 2.99):
- Auction half-life 365, 730, 1460, none (ridge + extra trees): 3.96/2.83, 4.06/3.20, 4.17/3.32, 4.14/3.33. Fading old data quickly does not help.
- Similarity weights on price level: 3.52/2.61. Worse.
- Auction target scaled by recent gap size: 3.95/3.35. No clear gain, left out.
- Single learners (730): ridge 4.32/2.77, LightGBM 3.52/2.30, extra trees 2.90/2.65. Three together (1460): 4.23/3.35.
- Revision alone: 4.09/2.94, half with reference 4.12/3.05. Little gain by itself.
- Without the old table, same learners: auction 3.76/3.01, both stages 3.74/3.14. So the old years carry the gain, not the learner mix.

**Doubts**
- The gain over the reference has t 0.84. 2024 profit is slightly lower than the reference (74k against 76k); its Sharpe is better only because it trades less and swings less.
- On 2017-20 it earned less than the reference, significantly. There is little older data there to learn from, and averaging three learners shrinks positions.
- ridge + LightGBM scored higher than the three together on the chosen period (4.41) but lower in 2024 (3.16). I kept all three because that was the assigned idea.
- The gain from older years was already known before this work, so this is a refinement and not a new source of profit.
