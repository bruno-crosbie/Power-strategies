# Rules, fixed before 2026 was scored

Written 31 December 2026. Yearly and monthly totals for 2026 had already been read when the data were checked. No forecast error for 2026 had been calculated.

## Periods
- Settings were chosen on January to December 2025, with models fitted on data from June 2023 onward.
- Test: 1 January to 22 December 2026 (the last day with a published NESO cost), scored once. Every model is refitted each month on earlier data only.

## What is known when
| Item | Taken as known |
|---|---|
| NESO day-ahead flow and limit by boundary | the afternoon before delivery (the file for the next day was seen at 16:12). NESO keeps only the last version, so earlier publication cannot be proved |
| NESO wind, demand and solar forecasts | noon the day before |
| Accepted volumes and payments (Elexon) | two days after delivery |
| NESO daily constraint cost | ten days after delivery |
| Wind forecasts for the outlook | runs at least lead + 1 days old |

## Models
1. Network model: six boundaries in a chain, slope, five margins and four error widths fitted on the last 12 months. Needs are met by the cheapest units.
2. Network model plus boosted trees on its error (main forecast). Squared-error objective.
3. Comparison: published flow minus limit with no fitting; straight-line fit on national wind, solar and demand; the last known day; the average of the last seven known days.
4. Outlook 1 to 6 days ahead: boosted trees on wind by zone and the latest limits, one fit per lead.
5. Cost: MWh times the average cost per MWh of the last 14 known days (payments to the units switched off plus replacement gas), scaled to NESO's published cost over the last 180 days.

## Marks
| No | Test on 2026 | Pass |
|---|---|---|
| 1 | Main forecast, MWh a day | lower average error than the seven-day average, the straight-line fit and the unfitted flow minus limit, each with t of 2 or more |
| 2 | Main forecast, pounds a day | average error at least 30% below the seven-day average, and the year's total within 15% |
| 3 | Rebuilt cost (known volumes and payments) | explains at least 90% of the daily variation in NESO's cost |
| 4 | Choice of unit, cheapest first | fewer MWh given to the wrong unit than sharing by output, and at least 85% of the variation in unit totals explained |
| 5 | Outlook | beats the seven-day average with t of 2 or more, 1 to 4 days ahead |

t values use daily differences with a seven-day Newey-West correction.

## Trade
In 2025 neither the market index minus the auction price nor the imbalance price minus the market index moved steadily with the forecast amount switched off. No trade is defined, and none is scored on 2026.
