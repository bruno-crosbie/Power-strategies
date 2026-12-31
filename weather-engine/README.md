# GB weather engine

Corrected forecasts of GB wind, embedded solar, national demand and residual demand, each with a range, a confidence score and the chance
that the system operator's published forecast is wrong. Everything is refitted daily on past data. Results and the live forecast:
https://bruno-crosbie.github.io/Power-strategies/weather/

## Use from another model

```python
from engine import history, latest

past = history("noon")      # "auction" (09:00 the day before), "noon" (12:00 the day before) or "2h" (2 hours ahead)
now = latest()              # live, indexed by (target, t); pass engine.URL to read the published file

now.xs("residual")[["op", "p", "q10", "q90", "miss", "conf", "op_high", "op_big"]]
```

| Column | Meaning |
|---|---|
| `op`, `p` | operator forecast and engine forecast, MW |
| `q05` to `q95` | range, MW |
| `miss` | expected absolute error of the engine, MW |
| `conf` | 0 to 100, share of the last year's hours with a larger expected miss |
| `op_high` | chance that the outturn is below the operator's number |
| `op_big` | chance that the operator misses by more than `big` MW |

`history("noon")` returns version 2, `history("noon", version=1)` the first version. `history` holds forecasts as they would have been made, so it can be joined to a backtest by hour (UTC) without look-ahead,
provided the model decides after the issue time. Wind is output before curtailment.

## Files

| File | Content |
|---|---|
| `RULES.md` | data timing, periods and pass marks, committed before the test |
| `sites.py`, `weather.py` | sites, power curve, download of forecasts as issued |
| `market.py` | operator forecasts with publish times, outturn, curtailment, prices |
| `model.py` | site weights, blend, tree correction, expected miss, ranges, confidence |
| `nowcast.py` | 2 to 12 hours ahead |
| `study.py`, `integrate.py`, `export.py` | backtest, price checks, files for the page and for `history` |
| `live.py` | scheduled run: refit, forecast, append to `results/live/` |
| `engine.py` | the two calls above |
| `quick.py` | the 2-hour forecast remade in seconds from the last full run, for the imbalance paper trade |
| `RULES2.md` | version 2: rules, settings and result |
| `farms.py`, `detail.py`, `farmwind.py` | version 2: 99 farms, 32 sunshine points, download and reading of the finer data |
| `ukv.py`, `units.py` | version 2: Met Office 2 km model, output declared by each farm |
| `study2.py` | version 2 against version 1 on the same hours |

## Two versions

Version 2 uses the same chain with more data. On 2025 and 2026 it missed wind at noon by 788 MW against 821, and residual demand two hours ahead
by 623 MW against 665. It did not improve noon demand. Both years had been scored once for version 1, so the live record decides:
both versions are saved there under their own number, and the page shows version 2.

## Run

```
pip install -r requirements.txt
python weather.py 2020-10-15     # forecasts as issued, about 1 GB, one to two hours
python market.py 2021-01-01
python study.py 2024-12-31       # tuning period
python study.py 2026-12-24       # test, about 9 minutes
python detail.py gefs 2020-12-28 # and ens, gfs, aifs, aifsens: several hours in all
python ukv.py 2024-12-25
python units.py 2021-01-01
python study2.py 2026-12-24      # version 2, about 8 minutes
python study2.py 2026-12-24 ukv,aifsens
python export.py
python live.py 1                 # one live step of each version
python live.py 2
```

Weather data: NOAA and ECMWF through dynamical.org (CC BY 4.0). Power data: Elexon, NESO and Sheffield Solar PV_Live. Met Office data under CC BY-SA 4.0.
