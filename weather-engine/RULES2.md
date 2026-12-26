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
