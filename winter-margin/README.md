# Winter tightness

The chance that GB power supply runs tight on each of the next 14 days, and over a whole winter. Page: `docs/winter/`. Definitions and marks were fixed in [RULES.md](RULES.md) before scoring.

**Spare supply** = declared station limits + pumped storage + hydro + wind + half of battery power + net imports - demand - 600 MW - generation the network cannot carry south.
A day is tight below 5 GW and very tight below 2.5 GW at its lowest half-hour, 06:00 to 21:30.

## Results
Test: 624 winter days, October 2023 to 24 December 2026, 1 to 14 days ahead, scored once.

| Mark | Result |
|---|---|
| 1. Tight day chance | Met. Brier 0.119 against 0.170 (usual rate for the month) and 0.152 (NESO surplus) |
| 2. Very tight day chance | Not met. 0.055 against 0.054 and 0.049. Chances too high |
| 3. Mean miss | Met. 2.17 GW a day ahead against 3.64 GW from NESO's figures, 3.71 against 4.24 GW a week ahead |
| 4. Reliability | Met. The 80% range holds 78.5% |
| 5. Margin notices | Met. ROC area 0.86 against 0.53 on nine days. 24 November 2026 missed |
| 6. Winter simulation against past winters | Not met. Two winters in range of five. Corrected afterwards with that result in view, so the present version is untested |
| 7. Winter margin within 1.5 GW of NESO's 5.9 GW | Not met. 0.5 GW, or about 4.0 GW with NESO's 6.6 GW of imports |
| 8. Trade | Not met. £6.8/MWh loss on 109 days. The auction already charges for the risk |

This winter: 42 tight days expected (80% range 29 to 55). Hours of shortage are 1.4 if cables follow the market and 0.03 if they bring 6.6 GW. No shortage has happened, so this part cannot be tested.

## Files
| File | Use |
|---|---|
| `fetch.py`, `weather.py` | Downloads: Elexon, NESO, ECMWF ensemble, ERA5 |
| `truth.py` | Past spare supply and margin notices |
| `model.py`, `forecast.py` | Component models and the 14-day forecast |
| `score.py`, `trade.py` | Marks 1 to 5 and 8 |
| `climate.py` | `fit`, `replay`, `now`: the winter simulation, marks 6 and 7 |
| `live.py` | `fit` once, then `run` each day (`.github/workflows/winter.yml`, October to March) |
| `export.py` | Study results for the page |

Order for the study: `fetch.py`, `weather.py`, `truth.py`, `forecast.py`, `score.py`, `trade.py`, `climate.py fit|replay|now`, `live.py fit`, `export.py`. It needs the half-hourly unit table from `plant-profiles/build.py` (`PLANT_PANEL`). The daily job does not.

## For other models
- `results/live/forecasts.csv`: one row for each forecast and day. `published` is the time it became available. Chances of a tight, very tight and short day, and the range of spare supply.
- `results/live/hourly-YYYY-MM.csv`: the same by hour. `results/live/outturn.csv`: spare supply seen, by half-hour.
- `inputs/gas_shortage.csv` (optional, columns `date,mw`): station output lost to a gas shortage. It is taken off spare supply.

## Data notes
- Warning texts (Elexon SYSWARN) start in October 2023 and state the generation excluded for network reasons.
- NESO's derated margin has moved from 3 GW below this measure (2021/22) to 4 GW above it (2026/27), so a fixed limit on it changes meaning.
- The fit ends on 24 December 2026. Run `live.py fit` again before each winter.
