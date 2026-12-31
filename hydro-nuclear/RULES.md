# Rules fixed before any test score was calculated

Written 31 December 2026. Development data ends 31 December 2024. The test runs from 1 January 2025 to the end of the data (November to December 2026).
Prices of 2025 and 2026 have been used by other studies in this repository, so the price and trade tests are weaker evidence than the nuclear and hydro tests.

## Timing
- Decisions are made each Thursday evening. Outage notices published by that day are known. Reservoir levels are those of the previous Sunday or Monday. Weather is known to the Tuesday.
- Targets are weekly averages 1, 2, 4, 8, 13 and 26 weeks ahead.
- Every model is refitted walking forward on outcomes that were complete at the decision date.

## French nuclear availability (GW)
| Code | Forecast |
|---|---|
| N0 | Availability declared in the outage notices (benchmark) |
| N1 | N0 less its average error at that horizon over the last three years |
| N2 | Reactor simulation: each declared outage is moved, extended or cancelled as similar past outages were, and outages not yet announced are added |
| N3 | Average of N1 and N2 |

Selection: lowest mean absolute error over 4, 8 and 13 weeks, decisions of 2019 to 2024.
Pass mark: on the test, at least 5% below N0 over 4, 8 and 13 weeks, with t above 2.

## Reservoirs (share of capacity): Norway, Sweden, Finland, Switzerland, Austria, France, Italy
| Code | Forecast |
|---|---|
| H0 | Level now plus the average change over the same weeks of past years (benchmark) |
| H1 | H0 plus a return towards normal, fitted by season |
| H2 | H1 plus snow, recent rain, temperature and recent change |
| H3 | Snow and water balance run forward with the weather of each past year |

Selection: one model for all countries, lowest mean absolute error over 4, 8 and 13 weeks, decisions of 2019 to 2024.
Pass mark: on the test, at least 5% below H0 over 4, 8 and 13 weeks averaged over countries, with t above 2.

## Prices
- Weekly average day-ahead price divided by the running cost of a 50% efficient gas plant.
- P0 uses gas cost, season and the last four weeks of prices. P1 adds nuclear, P2 adds reservoirs, P3 adds both.
- Horizons 1, 2, 4, 8 and 13 weeks. Gas cost is held at its latest value.
- Pass mark: on the test, P3 has a lower mean absolute error than P0 over 4, 8 and 13 weeks in France and in southern Norway, each with t above 2.

## Trades
No free French, German or Nordic forward prices were found, so only contracts with a free forward price are tested.
| Code | Position, held one week | Signal |
|---|---|---|
| T1 | GB quarter-ahead power against gas (Ofgem weekly averages) | Weekly change in expected French nuclear availability over the next 13 weeks: buy when it falls |
| T2 | As T1 | Weekly change in the Nordic and Alpine reservoir deficit: buy when it grows |
| T3 | Dutch gas front month, next close to the close five trading days later | Both signals together in energy: buy when supply falls |

Position is the signal divided by its past standard deviation, limited to plus or minus 2. Costs: £0.50/MWh on T1 and T2 and €0.10/MWh on T3 for each unit of position change.
Pass mark: positive after costs on the test with t above 2.

t-statistics allow for overlapping weeks (Newey-West). No rule is changed after the test is read. Later checks are labelled as such.
