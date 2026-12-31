# European gas storage and LNG
Forecasts EU gas storage on 31 March and the LNG needed to reach a given level, then the LNG needed to refill in summer 2027.
Page: https://bruno-crosbie.github.io/Power-strategies/eu-gas/

## Method
Storage draw = call less LNG send-out. The call is demand and exports less pipelines and EU production. It is regressed on temperature,
wind, day type and month, with a level taken from the last 60 days and the last two winters. The rest of the winter is replayed with the
weather of every winter since 1991, moved to today's climate. Rules and pass marks were fixed first: [RULES.md](RULES.md).

## Results
| Check | Result |
|---|---|
| Average error, winters 2022-23 to 2025-26 | 37.6 TWh, against 61.3 for the best simple rule |
| 80% range | Held 20 of 20 outcomes. Failed: too wide |
| Bias | +1.7 points of capacity |
| Trading TTF on forecast changes | Failed, t 0.1 |
| US cargo share from the Asia price gap | Failed, worse than last month's share |

RULES.md names nine countries for the country check. Ten had data and all ten were scored.

## Files
- `build_inputs.py`: joined the first copies of the data into `data/daily.csv`. `gfs.py`: temperature from NOAA GFS.
- `model.py`, `score.py`, `checks.py`: the model, the replay and the secondary checks.
- `forecast.py`: current forecast and page data. `update.py`: daily run, used by `.github/workflows/eu-gas.yml`.
- `data/forecast_log.csv`: one row a day while winter lasts. Rows are not edited.

## Data
GIE AGSI+ and ALSI (storage, LNG), ENTSOG (pipelines), Eurostat (consumption), Open-Meteo (CC BY 4.0) and NOAA (weather), EIA (US LNG exports).
The first four are read from public GitHub copies: jphme/energy-germany, yieldchaser/Supply-Demand-Flows, nathanielbryann/gasfill and
jacksonfraser-aero/eu-gas-balance. The daily run stops with an error if a copy is missing or implausible. TTF and Asian prices were used in
checks only and are not stored here.
