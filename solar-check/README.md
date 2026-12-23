# Live solar check

Research only. No live job and no dashboard.

## Summary
The test was whether satellite sunlight seen by 11:00 predicts afternoon solar output better than NESO's own forecast,
and so predicts the afternoon power price. It does not. On 2025 the satellite made the forecast slightly worse
(696 MW average error against 691 MW). The idea was cut at that point, so the 2026 hold-out was not used.

![Average error of the afternoon solar forecast in 2025](results/forecast_error_2025.png)

## Method
- **Decision:** 11:00 London, for the 12:00 to 16:00 delivery window. A satellite hour is used only if it ended at least
  30 minutes earlier.
- **Satellite:** hourly sunlight at 18 places in Great Britain, converted to MW with non-negative weights.
- **Surprise:** satellite MW less NESO's forecast from 09:00 the day before, over the morning.
- **Benchmark:** NESO's latest forecast at 11:00, corrected for its own revision and its recent average error.
- **Split:** 2024 fits all coefficients, 2025 is the validation year, 2026 is held back.
- **Output basis:** NESO revises solar output later using capacity not known on the day. Output is scaled back to the
  capacity in the forecast, so the result does not depend on hindsight.

## Findings
| Afternoon forecast | 2025 average error, MW |
|---|---|
| NESO, day before | 745 |
| NESO, latest at 11:00 | 696 |
| NESO, corrected | 691 |
| NESO, corrected + satellite | 696 |
| NESO, corrected + true morning output | 637 |

- **Later decisions help only a little.** 24 satellite versions were scored on 2025 (`results/variants_2025.json`). The
  best, at 13:00 for the next two hours, cut the error from 732 to 693 MW (t = 2.1). With 24 attempts that is
  within the range of luck. April to September versions ranged from 38 MW worse to 14 MW better, and none of the gains
  could be distinguished from zero.
- **The satellite surprise did not predict prices.** The effect on the afternoon price was not distinguishable from zero
  against either the day-ahead or the imbalance price. A simple trade on 2025 lost £1.12/MWh after a £1/MWh cost.
- **True morning output did carry some information.** Each extra 1 GW went with an imbalance price £5.47/MWh lower
  relative to the within-day price (t = -2.9, 2024 and 2025 together). The matching 2025 trade made £0.80/MWh, which is
  not distinguishable from zero (t = 0.6). It also uses revised output, which was not available on the day.

## Limitations
- The satellite history (SARAH-3) is a reprocessed record. A live feed would be no better and possibly worse.
- The within-day price is an average for each half-hour, so the price available at 11:00 is not observed.
- 18 places is a coarse sample of GB solar.

## Files
`data.py` downloads (about 1 GB, git-ignored) · `signal_model.py` signal and scores · `variants.py` later decisions and other
forms · `price_check.py` price tests · `chart.py` chart and `results/scores.json`

## Sources
EUMETSAT CM SAF SARAH-3 through the Open-Meteo satellite API. NESO embedded solar forecast archive and historic demand
data, supported by National Energy SO Open Data. Elexon market index and system prices. N2EX day-ahead prices from NESO.
