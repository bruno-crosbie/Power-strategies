# Linked European power model

Hourly power prices in Great Britain, France, Germany (with Luxembourg), Belgium and the Netherlands. Each country has its own power stations. The five
markets are solved together through eight cables and borders, with 15 more links to other countries.

Page: [docs/europe-model](../docs/europe-model/), where the same model is solved in the browser.

## Results, January 2025 to November 2026 (16,751 hours)

| Average error, €/MWh | GB | France | Germany | Belgium | Netherlands | Average |
|---|---|---|---|---|---|---|
| **Linked model** | 13.0 | 19.5 | 18.5 | 16.2 | 19.0 | **17.2** |
| Linear regression, same inputs | 17.8 | 25.4 | 20.0 | 16.5 | 18.0 | 19.5 |
| Boosted trees, same inputs | 17.4 | 26.4 | 19.9 | 20.2 | 20.1 | 20.8 |
| Cables fixed at average flow | 17.6 | 26.2 | 24.3 | 27.8 | 29.7 | 25.1 |
| One gas plant | 26.0 | 45.8 | 41.0 | 37.8 | 38.4 | 37.8 |
| R², linked model | 0.84 | 0.84 | 0.80 | 0.82 | 0.75 | |
| Bias, linked model | -5.2 | -4.8 | -12.3 | -8.4 | -13.2 | |

- All five marks in [RULES.md](RULES.md) are met. The regression is better in the Netherlands.
- Hourly flow, correlation and share of hours in the right direction: France to GB 0.77 and 94%, Belgium to GB 0.76 and 83%, Netherlands to GB 0.81 and 82%.
- 1 GW less French nuclear raises the French price by €3.1/MWh in the model and €3.7 in reality (95% range 2.0 to 5.3). In the other four countries the real
  effect cannot be told apart from zero. The real GB estimate is negative (-0.4, range -1.4 to 0.7) and the model is positive (+0.5).

**Correction:** the first scoring run reported mark 5 as failed. The model response was negated twice in `study.py`. The check was corrected. The model, its
parameters and the other marks did not change.

Average price change over January to November 2026, €/MWh:

| Change | GB | France | Germany | Belgium | Netherlands |
|---|---|---|---|---|---|
| French nuclear 10 GW lower | +6.7 | +31.6 | +5.3 | +14.8 | +5.5 |
| One 1.3 GW French reactor trips | +0.8 | +4.7 | +0.7 | +1.5 | +0.7 |
| Both Belgian reactors closed | +1.5 | +2.3 | +2.0 | +15.7 | +3.7 |
| Wind 50% lower everywhere | +23.8 | +25.3 | +25.9 | +25.1 | +24.7 |
| Gas price 50% higher | +44.2 | +38.5 | +31.4 | +37.2 | +32.1 |
| GB cables to France, Belgium and the Netherlands closed | +11.7 | -11.9 | -1.8 | -3.8 | -3.2 |
| All German lignite closed | +2.0 | +3.7 | +26.5 | +10.4 | +12.4 |
| Demand 5% higher everywhere | +7.2 | +12.0 | +8.6 | +12.1 | +8.7 |

### Station output against official records

Added after the test with `official.py`. The gas, coal and lignite output was not used in the fit. Belgian nuclear is an input built from outage dates.

| Average GW (hourly correlation) | Model 2025 | Real 2025 | Model 2026 | Real 2026 |
|---|---|---|---|---|
| Belgium, gas | 1.81 | 1.7 (0.83) | 2.18 | 2.19 (0.74) |
| Belgium, nuclear | 2.5 | 2.58 (0.94) | 0.74 | 0.81 (0.99) |
| Germany, gas | 7.87 | 6.91 (0.94) | 6.94 | 6.91 (0.89) |
| Germany, hard coal | 2.36 | 3.21 (0.84) | 3.49 | 3.54 (0.65) |
| Germany, lignite | 7.49 | 7.67 (0.89) | 9.19 | 7.85 (0.8) |

## Method

1. Wind, solar, nuclear, run-of-river hydro and heat-led gas plant are taken off demand.
2. Gas, coal, lignite and oil stations are grouped by efficiency. Cost is fuel plus carbon, divided by efficiency.
3. Offers rise with the shape of the day and when spare capacity is low.
4. Pumped storage, reservoirs and batteries buy and sell around one balance price per day.
5. Flows follow the price gap up to the capacity of each link. GB cables use the availability declared by their operators.
6. The five prices are found together by Newton's method. Two years take about 0.25 s.

The parameters are pulled towards engineering values and fitted on 2023-24 for the 2025 test, and on 2024-25 for the 2026 test.

## Limits

- Real demand, weather and availability are used. This is a description of the market and not a forecast.
- Prices are too low on average, mainly after gas prices rose in 2026. Prices above €250 are understated and negative prices are not low enough.
- Fixed border capacities replace the hourly grid calculation (flow-based coupling).
- Prices in surrounding countries come from regressions and do not react to an outage in the five.
- Flows from France to Italy and Switzerland and from GB to Ireland are poorly described (daily correlation 0.20 to 0.28).
- Belgian and Dutch reactor availability is built from published outage dates. Official Belgian output differs by 0.19 GW on average in 2025, 0.07 in 2026 and
  about 0.45 in the fit years. Two return dates of Borssele are approximate and Dutch output has not been checked.
- Dutch solar is estimated from Belgian and German output. EU carbon is a quarterly average.
- Prices for 2025 and 2026 were already used in other studies in this repository.

## Files

| File | Use |
|---|---|
| `inputs/stations.csv`, `stations.py` | station list and the script that made it, with splits and corrections |
| `inputs/coal_carbon.csv` | monthly coal and quarterly carbon price |
| `build.py` | joins all inputs into one hourly table |
| `model.py` | stacks, links, solver and fit |
| `study.py` | `fit`, `score` and `again` |
| `checks.py` | station output, price levels and the 2026 Belgian closure |
| `official.py` | downloads Elia and SMARD output and compares it with the model |
| `export.py` | files for the page |
| `results/` | parameters, scores and checks |

Run: `pip install -r requirements.txt`, `python ../gb-model/fetch.py`, then `build.py`, `study.py fit`, `study.py score`, `checks.py`, `export.py`.

## Raw data

There is no download script. ENTSO-E, SMARD, Elia and NED could not be reached when the model was built, so public copies were used. Files go in `data/raw/`,
which is not in the repository because the price data and some copies have no licence to republish.

| File | Source |
|---|---|
| `fr_*.csv`, `fr_tr.csv` | RTE éCO2mix from ODRÉ (`eco2mix-national-cons-def`, one file per year, and `eco2mix-national-tr`), Licence Ouverte |
| `prices.parquet`, `production.parquet` | ENTSO-E prices, demand, wind and solar, from GitHub `josepaulonunes/european-electricity-tracker` |
| `de_flows.parquet` | German border flows (SMARD), from GitHub `Soph/energy-import-export` |
| `de_gen_2025.parquet`, `de_monthly.parquet` | German output by fuel (SMARD), from GitHub `LittleBigPluton/germany-electricity-analysis` and `DataWithSyed/clean-spreads-fuel-switching-de` |
| `benl_2024h1.parquet` | Belgian and Dutch output, first half of 2024, from GitHub `zecyeung/Data_g` |
| `weather.parquet` | Open-Meteo archive temperature, CC BY 4.0 |
| `ttf.parquet`, `fx.parquet` | daily Dutch gas price and sterling rate |

Station list: powerplantmatching (PyPSA), CC BY 4.0. Outage dates: World Nuclear Association, Engie, EPZ, ANVS. German data: Bundesnetzagentur, SMARD.de, CC BY 4.0.
