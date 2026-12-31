# Rules for the second version, fixed before any new result was seen (26 December 2026)

**Aim.** Lower the forecast miss of version 1 with more data, without spoiling the evidence.

**New data.** Wind at 99 farms with their own metering (27 sites before), sunshine at 32 points (8 before), 10 m wind and direction,
metered output and accepted reductions of each farm, runs from 06, 12 and 18Z for the hours of the same day, the ECMWF AI ensemble
(from July 2025) and the Met Office 2 km UK model (archive from 24 December 2024).

**Timing.** As in `RULES.md`. Farm meter data is used 10 days after delivery. The 03Z Met Office run is public at about 06:45 UTC
and is used from 09:00 UK the day before. The 00Z ECMWF AI ensemble is used from 12:00 only.

**Selection.** Every choice is made on 2022 to 2024, walk-forward. An addition is kept only if it lowers the mean absolute miss there
with t above 2 (daily differences, Newey-West, 7 lags). The number of variants tried is reported.

**Evidence.** 2025 and 2026 were already scored for version 1, so they are not unseen. They are scored once for version 2, as a
comparison with version 1 on the same hours, and version 1 stays the reference. Models whose archive starts in 2025 cannot be
tuned. They join by the rule already in use for any other model, and the result is reported with and without them.
The unseen test is the live record: both versions run side by side from the day this is merged.

**Pass mark.** Version 2 replaces version 1 as the default if its miss on wind and on residual demand is lower in both 2025 and 2026
with t above 2, and the 80% range still holds within 3 points.

## Settings fixed after tuning on 2022 to 2024, before 2025 and 2026 were scored

- Kept: wind read at 99 farms with site weights of half-life 30 days (single model misses 3 to 6% lower), sunshine at 32 points, eighteen more
  inputs to the wind correction, and no cap at the published capacity, which was behind the real one in 2022 and 2023.
  Day-ahead wind miss 778 to 739 MW (t 6), residual demand 1,003 to 976 MW (t 5).
- Kept within the day: declared output of each farm, recent solar misses for demand, small trees. Two hours ahead, wind 491 to 436 MW, residual demand 632 to 575 MW.
- Dropped, gain with t below 2 or a loss: a power curve fitted to each farm's meter, the ECMWF run of the day before as another member of the blend,
  other blend half-lives, more inputs for solar and demand, bank holidays. This morning's misses with older runs and wind shear gained 0.5%
  in one of four forms (t 2.3 to 2.8) and nothing in the others, so they were dropped as well.
- About 30 variants were tried.

## Correction, written after scoring

The settings above left out one departure from the selection rule. Sunshine and temperature at 32 points cut the solar miss of each weather model on its
own, but in the finished noon forecast of 2022 to 2024 the solar gain had t 1.5 and demand was slightly worse (t -1.1). By the rule both should have kept
the 8 points. The version was scored as it stood and has not been changed since.

## Result, 2025 to 24 December 2026, scored once

- Pass mark met. Wind at noon: 807 against 841 MW in 2025 (t 3.0), 769 against 801 in 2026 (t 3.5). Residual demand at noon: 1,050 against 1,074 (t 2.28)
  and 1,082 against 1,100 (t 2.03, so only just). 80% ranges hold 79.5% and 79.6%.
- Demand at noon did not improve: 645 against 642 MW (t -1.4). At 09:00 it was worse, 702 against 697 (t -2.0).
- Price check B with version 2 inputs, same rule and threshold: GBP 89.5k against 67.6k with version 1 and 54.1k without weather, 2025 and 2026.
  The entry price is the market index, and the prices had been used before.

## Freshness of the inputs to the imbalance trade, checked 31 December 2026 before going live

The model of price check B was trained on gaps known 2 hours ahead and then given older ones, 2025 and 2026, 50 MW. No setting was chosen from this.

| Age of the gap, hours ahead | none | 2 | 3 | 4 | 6 | 8 | 12 |
|---|---|---|---|---|---|---|---|
| Profit, GBP thousand | 54 | 90 | 81 | 59 | 60 | 66 | 63 |
| t of the gain | | 2.9 | 1.9 | 0.3 | 0.3 | 0.6 | 0.4 |

The gain needs inputs no older than about 3 hours. A full run several times a day is not enough, so `quick.py` remakes the 2-hour forecast before every
decision. `imbalance/weather_live.py` keeps the paper record in `imbalance/results/live_trades_weather.csv`.
