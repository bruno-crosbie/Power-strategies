# GB network constraints

Forecasts how much generation NESO switches off in Scotland because the lines south are full, which units are chosen, and what it costs. Page: `docs/network/`. Rules fixed before the test: [RULES.md](RULES.md).

## Method
1. Units are placed in seven zones between six boundaries (B2, B4, B5, B6, B7, B7a), north to south.
2. The need at each boundary is the expected value of flow minus limit plus a fitted margin, allowing for a normal error. The largest need sets the total, because the boundaries lie in a chain.
3. Units are taken cheapest first, starting from the northernmost zone.
4. Boosted trees correct the remaining error. All models are refitted monthly on the last 12 months.
5. Cost is energy times the average cost per MWh of the last 14 known days, scaled to NESO's published cost.

## Results, 1 January to 22 December 2026, scored once
| Next-day forecast | GWh a day, mean error | £m a day, mean error |
|---|---|---|
| Network model with correction (main) | 11.2 | 3.12 |
| Flow minus limit, no fitting | 15.8 | 3.57 |
| Network model alone | 16.5 | 3.86 |
| Straight line on wind, solar, demand | 20.1 | 4.82 |
| Average of last 7 known days | 33.5 | 7.10 |

All five marks in RULES.md were met. The network model alone was no better than unfitted flow minus limit. The outlook error rises from 13.2 GWh one day ahead to 25.8 GWh six days ahead.

## Files
| File | Purpose |
|---|---|
| `zones.py` | zone of each unit |
| `fetch.py`, `winds.py` | downloads from NESO, Elexon and the ECMWF ensemble |
| `build.py` | half-hourly table |
| `model.py`, `test_model.py` | network model, and its check against a linear programme |
| `study.py START END NAME` | next-day forecast scores |
| `outlook.py`, `who.py`, `values.py`, `declared.py` | six-day outlook, choice of unit, value of capacity, metered against declared output |
| `geo.py`, `export.py` | data for the page |
| `live.py` | daily run (`.github/workflows/network.yml`) |

Downloads go to `network/data`, or to the folder named in `NETWORK_DATA`. `study.py` also reads the weather engine's saved forecasts.

## Limits
- NESO keeps only the last version of its day-ahead file, so the publication time of older values cannot be checked.
- Limits inside a zone, voltage limits and single outages are not modelled.
- The tree correction reacts to rounding differences in its inputs. Two runs on the same data gave 28.2 and 29.6 GWh for 1 January 2027.
- Values for extra capacity assume the full rating is usable at every boundary crossed.

## Sources
NESO Data Portal (Supported by National Energy SO Open Data). Elexon Insights (Contains BMRS data © Elexon Limited copyright and database right). ECMWF ensemble through dynamical.org, CC BY 4.0.
