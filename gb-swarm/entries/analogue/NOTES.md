# analogue: most similar past hours

**Method.** Each hour is compared with every past hour of about the same clock hour since 2016 on scale-free inputs: wind and demand profile, residual demand, solar,
recent imbalance path, price shape, season. Distance is a weighted sum over groups; weights fall with distance and age (half-life 900 days). Library redrawn monthly, labels to m - 3 days.
- Auction: mean of sip-da (blended with the MID label) over the analogues plus a falling line in their own auction price. Average of K=400 (hour +-1) and K=800 (+-3); the second is
  cut back where the mean is under 0.2 of the analogues' spread. Reference curve, risk and tight-day rules are kept.
- Revision: average of two analogue means of sip-mid (all years K=400, recent table K=150) and a small state model (filtered imbalance and spread paths 11 h ahead, operator imbalance,
  wind revision, Bayesian regression updated daily, used 3 days later). Times 1.5, because kernel means are shrunk. Reference join rule.

| Period | model | net | t | Sharpe | halves | double cost | fill1worse | gain (t) | corr | mixed Sharpe |
|---|---|---|---|---|---|---|---|---|---|---|
| Design | this | 391k | 5.52 | 4.48 | 336k/55k | 262k | 296k | +37k (0.51) | 0.49 | 4.70 |
| Design | reference | 353k | 4.74 | 3.37 | 274k/80k | 227k | | | | |
| 2017-20 | this | 222k | 8.14 | 5.16 | 166k/56k | 135k | 162k | -51k (-2.83) | 0.79 | 6.09 |
| 2017-20 | reference | 273k | 8.83 | 6.07 | 202k/71k | 179k | | | | |

| Part of design | this: net, Sharpe | reference | average of the two |
|---|---|---|---|
| Choice months Oct 22 - Dec 23 | 355k, 5.96 | 277k, 3.82 | 5.84 |
| First half (to 15 Nov 23) | 336k, 6.09 | 274k, 4.11 | 6.13 |
| Second half | 55k, 2.14 | 80k, 2.50 | 2.78 |
| **2024 (not used for choosing)** | 36k, 1.68, **-14k at double cost** | 76k, 2.99 | **2.84, below the reference** |

**Variants.** About 100 settings and combinations scored on the choice months in work/analogue (b1, b2, b3, a1, c1), so the choice-month figures are flattered. Three logged score runs, of which
one stopped on an index bug; model unchanged between them. 2024 was first looked at after the settings were fixed, and nothing was changed afterwards.
**Checks after that (mixed Sharpe, choice months / 2024).** Random neighbours 4.27 / 2.26 and own Sharpe 3.04 / 0.17, so the matching does carry information. Random neighbours in the revision
only 5.19 / 2.28. Scale 1.0: 5.75 / 2.89. No state model: 5.49 / 2.85. Equal group weights: 5.64 / 3.12, better in 2024 but worse on the choice months, so not adopted:
taking it would be choosing on 2024. It also shows that the tuned weights did not carry over.
**What failed (choice months).** Cutting the revision where analogues disagree (profit fell 7 to 33%). Random-feature kernel ridge: Sharpe 2.5 to 3.3, correlation 0.9 with the reference.
State model with 16 inputs: a copy of the reference (0.9). Forgetting in the state model. Short or very long half-life. Flat-before-settlement version: 7k in 2024.

**Timing.** Only columns A and B of the two tables are used, with the lags of features_a/features_b. Year scales use days to D-2 (first 60 days of each table are back-filled; they serve only as
library). The state model's coefficients stop at D-3. No extra inputs. Leak test passed on 2023-03-26 and 2024-01-17, and on the older table on 2018-03-25 and 2019-11-13.
**Doubts.** Most of the gain is in 2022-23, the months used for choosing. In 2024 and in 2017-20 it is weaker than the reference alone.
