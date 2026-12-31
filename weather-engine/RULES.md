# Rules, fixed before any 2025 or 2026 result was seen

**Aim.** Forecast GB transmission-metered wind before curtailment, embedded solar, national demand and residual demand
(demand minus wind) with calibrated uncertainty, and state when the published operator forecasts are likely to be wrong.

**Forecasts as issued only.** Each input is used only if it was public at the decision time.

| Input | Run | Public at (measured) | Used from |
|---|---|---|---|
| NOAA GEFS, 31 members | 00Z D-1 | about 06:40 UTC | 09:00 UK D-1 |
| NOAA GFS | 00Z D-1 | about 05:15 UTC | 09:00 UK D-1 |
| ECMWF AIFS | 00Z D-1 | about 05:30 UTC | 09:00 UK D-1 |
| ECMWF ensemble, 51 members | 00Z D-1 | about 08:45 UTC | 12:00 UK D-1 (the 09:00 product uses the D-2 run) |
| Elexon WINDFOR, NDF | latest published | publish time in the data | publish time |

**Periods.** Fit and choose settings on delivery days to 31 Dec 2024 (scored walk-forward from 1 Jan 2022).
Locked test: 1 Jan 2025 to 24 Dec 2026, scored once with the settings chosen before.
Every fitted quantity is refitted on past days only, in both periods. Outturn is assumed known two days after delivery.

**Forecast pass marks (test).**
1. Mean absolute error of wind below the operator's forecast, with a t statistic of daily differences above 3 (Newey-West, 7 lags).
2. Better in both 2025 and 2026.
3. The 50%, 80% and 90% ranges each contain the outturn within 3 points of the stated share.
4. Errors rise from the most to the least confident fifth of hours.

**Price pass marks (test).** A trading use is only claimed if profit after 1 GBP/MWh cost has t above 2 on the test and both years are positive.
Price rules are chosen on data to 31 Dec 2024. 2025 and 2026 prices have been seen by other studies in this repository, so a pass is
weaker evidence than for the forecast itself. The live models are not changed by this study.

## Settings fixed after tuning on 2022-2024, before the test

- Weather engine: settings in `model.SET`, power curve in `weather.py`, within-day half-life 120 days, leads 2, 3, 4, 6, 8 and 12 hours.
  AIFS has no 100 m wind before 2025, so it was never tuned. It joins the blend by the same rule as any other model.
- Price check A (day-ahead price forecast, engine inputs against operator inputs): no gain in tuning (17.45 against 17.41 GBP/MWh), so none is expected.
- Price check B (imbalance, decided 90 minutes ahead): the version with the engine's expected wind and demand misses, threshold 0.15.
  Tuning gain t 1.7. Three versions and three thresholds were tried.
- Price check C (day-ahead against market index when engine and operator differ by more than 1 GW): lost money in tuning (-1.1 GBP/MWh). Scored for the record only.
- Price check D (range of market index minus day-ahead price, 12:00 inputs): engine inputs cut the range loss by 0.7% in tuning, t 2.8.
- Ablation: the same engine with all learning stopped at 31 Dec 2024 is scored next to the updating one.

## Correction after the test was first scored

The first scoring left out the first and last hour of most days for wind and residual demand, because one warning sign (the hourly change) had no
neighbour there. Those hours had a forecast but no range. The sign is now one-sided in those hours. No setting was changed.
The test was scored again to cover all hours. Both versions are in the history of `results/backtest.json`.
