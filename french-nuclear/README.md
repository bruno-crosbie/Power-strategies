# French nuclear and river heat

Research only. No live job and no dashboard.

## Summary
The test was whether hot weather and low river flow predict cuts at French river-cooled reactors a few days ahead, and
whether GB power prices are slow to react. The forecast failed on the validation years, so the idea was cut. The 2025
and 2026 hold-out summers were not scored.

## Method
- **Output:** evening (19:00 to 23:30) nuclear output in Auvergne-Rhone-Alpes and Occitanie, the regions with the Rhone
  and Garonne plants. Evening is used because reactors also turn down at midday when solar output is high.
- **Heat:** average regional air temperature over the last 7 days, above 22 C, plus recent warming.
- **Flow:** the Garonne at Lamagistere. River temperature records were too patchy to use.
- **Timing:** a decision on day D uses data up to D-1.
- **Split:** June to September only. 2016 to 2022 fits, 2023 to 2024 validates, 2025 to 2026 is held back.

## Findings
Average error of the output forecast on 2023 and 2024, MW:

| Days ahead | No change | Recent output | Recent output + heat and flow |
|---|---|---|---|
| 1 | 596 | 681 | 720 |
| 2 | 659 | 756 | 821 |
| 3 | 748 | 838 | 896 |
| 5 | 866 | 1001 | 1047 |

- Adding heat made the forecast worse at every horizon. Assuming no change was best.
- Using the actual temperatures for the next days did not repair it, so better weather forecasts would not have helped.
- Six simpler versions, including one river at a time, gave no measurable gain (`results/alternatives_validate.json`).
- The predicted change had no measurable link to the next day's GB within-day price relative to day-ahead
  (-£0.96/MWh per GW, t = -0.8). Buying day-ahead before predicted cuts lost £0.48/MWh after a £1/MWh cost.

## Limitations
- Regional output mixes heat cuts with refuelling and repairs, which are larger. Reactor-level outage notices with a stated
  cause would separate them. They are the main route to a better test.
- Air temperature stands in for river temperature.
- Hot spells are few: 50 validation days counted as hot.

## Files
`data.py` downloads · `study.py` main test · `alternatives.py` simpler versions

## Sources
RTE eCO2mix and regional temperatures through ODRE. Hub'Eau river flow. N2EX day-ahead prices from NESO. Elexon market index.
