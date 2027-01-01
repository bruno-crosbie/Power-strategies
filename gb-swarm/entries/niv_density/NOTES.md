# niv_density: structural system price in the auction

**Idea.** Forecast the distribution of the net imbalance volume (niv) at 09:15 D-1, learn separately how the price departs from the auction price
given niv, average over the distribution at every possible auction price.

**Method** (monthly refit, labels before D-2, all years since 2016)
1. niv centre: ridge on the reference auction inputs incl. own price. Width: ridge on the absolute error. Shape: 10 training quantiles.
2. Response of ((sip+mid)/2 - da)/level, clipped at 1: linear each side of zero, step at zero, bend above 300 MWh short, each also times
   own price, price level, residual demand, evening, recent spread, and the niv forecast.
3. Average of 2 over 1 gives the expected gain P on the grid. Curve, tight-day rule and risk scale: bench. Revision: reference, unchanged
   (`revise` only aligns the index: the bench's default fails on `older`, where H is shorter than B).

| | net | t | Sharpe | halves | double cost | fill1worse | gain (t) | corr | mixed Sharpe |
|---|---|---|---|---|---|---|---|---|---|
| design | 402k | 5.34 | 3.83 | 310k / 92k | 250k | 300k | +49k (0.94) | 0.76 | 3.94 (ref 3.37) |
| 2017-20 | 209k | 8.18 | 5.12 | 136k / 72k | 123k | 150k | -64k (-4.28) | 0.86 | 5.87 (ref 6.07) |

Mixed against reference Sharpe: first half 4.76 / 4.11, second 3.04 / 2.50, to Dec 2023 4.62 / 3.82, 2024 3.10 / 2.99. By year alone: 2024 net 68k, reference 76k.
Leak test passes.

**Variants: about 52 scored in my own scripts, 2 full logged runs plus one that crashed after design.** 2024 and 2017-20 were printed beside every
variant, so they are not a clean confirmation.
- Revision, 24 variants (windows 365/730/1500, ridge strength, niv forecast as a state, all inputs direct, averaged with the reference, risk sizing): none worth having.
  Design Sharpe 2.75 to 3.36, 2017-20 at most 6.07. Without the niv forecast as a state the forecasts are twice too wide: the index
  already prices the imbalance that can be foreseen.
- Size by gain over predicted variance: no better than flat in the auction (3.73 against 3.83) or the revision (3.05 against 3.02).
  Predicted spread and actual error have a rank correlation of only 0.15.
- Target sip alone in place of the sip/mid blend: Sharpe 3.11, 2024 poor. Kept the blend, as the reference does.
- 1,500 days instead of all years: 3.34, mixed 3.60, 2024 44k. So much of the result comes from the longer history.
- All inputs acting directly as well: 3.35 to 3.82, worse on 2017-20. Ridge strength 5 to 100 and a 2,600-day window: 3.81 to 3.87 (stable).
- More niv inputs (history, revisions, weather, hours): niv R2 0.150 to 0.156. Not taken further.

**Controls on all years:** plain ridge 3.70 (mixed 3.70), reference auction model 3.65 (mixed 3.67), this 3.83 (mixed 3.94). Structure adds a
little beyond the longer history, mainly through lower correlation. Forecasts averaged with the all-years reference: 3.96.

**Doubts**
- The gain over the reference is not significant (t 0.94); 5 days make 42k of the 49k. The mixed gain is 34k (t 1.33), 13k without its best 5 days.
- It loses to the reference on 2017-20 with t -4.28. Training there is only 1 to 4 years; the mixed result improves by year (-0.26, -0.27, -0.11,
  +0.28), which fits a need for long history but does not prove it.
- It sells on balance: mean auction position -0.35 in 2023 and -0.26 in 2024, reference +0.13 and 0.00. Part of the gain may be falling prices.

**Timing.** No extra inputs: only tables new and old. Embedded solar and wind in 2016-20 are output estimates, not forecasts. Lagging them two days
changes nothing (design 3.83 and 3.94, 2017-20 5.12 and 5.87).
