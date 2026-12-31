# Rules, fixed before the test was scored

Written 31 December 2026, before any 2025 or 2026 price or flow was compared with the model.

## Question

Can GB, France, Germany (with Luxembourg), Belgium and the Netherlands be described by five supply stacks that trade through their cables, so that
a change in one country gives the right change in the others?

## Periods

| Period | Use |
|---|---|
| Jan 2023 to Dec 2024 | fit, and all choices of form and settings |
| Jan to Dec 2025 | test, parameters fitted on 2023 and 2024 |
| Jan to Nov 2026 | test, parameters refitted on 2024 and 2025, form and settings unchanged |

2022 is left out because Dutch demand was reported on a different basis. Other studies in this repository have used 2025 and 2026 prices, so the
period is new to this model but not to the project.

## Inputs

Outturn demand, wind, solar, river flow and nuclear output, fuel and carbon prices. No power price of the hour, the day or the week is an input,
in any country. The markets around the five (Spain, Italy, Switzerland, Austria, Czechia, Poland, Denmark, Norway, Sweden, Ireland) are represented by
a regression of their price on their own demand, wind, solar and fuel cost (Switzerland and Ireland, which have no such data here: those of
their neighbours), or, where hydro sets the price (Norway, Sweden), by their average
price 8 to 21 days earlier. This is a description of the market. It is not a forecast, because outturn weather and demand are not known in advance.

## Pass marks

1. **Prices:** in each of the five countries, hourly R squared of at least 0.60 in the test, and a mean absolute error at least 20% below a plain gas
   plant cost (one efficiency and one markup, fitted on the same years).
2. **Better than a regression:** mean absolute error, averaged over the five countries, below a linear regression per country on the same inputs of all countries.
3. **Flows:** French net exports to all neighbours, and each of the GB cables to France, Belgium and the Netherlands: correlation with the real hourly flow of
   at least 0.5, and the right direction in at least 70% of the hours in which the real flow is above 10% of capacity.
4. **The links matter:** mean absolute error, averaged over the five countries, at least 5% below the same model with each cable fixed at its average flow of
   the fit years for that month and hour.
5. **What-if:** for week-to-week changes in French nuclear output, the response of the GB, French, German, Belgian and Dutch price in reality
   (regression with demand, wind, solar and fuel cost held constant) and in the model have the same sign and the model lies within the 95% range of the real one in at
   least four of five countries.

Failures are reported with the passes.
