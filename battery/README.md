# GB battery optimiser

Schedules a battery across the day-ahead, intraday, response, reserve and balancing markets, on public data. Page:
https://bruno-crosbie.github.io/Power-strategies/battery/

## Results, 1 January to 23 December 2026 (1 MW / 2 MWh, £ per MW per year)
| | Income | Share of perfect foresight |
|---|---|---|
| Optimiser, all markets | 91,907 | 91% |
| Optimiser, no reserve | 77,198 | 76% |
| Day-ahead only | 43,372 | 43% |
| Dynamic Containment all day | 39,338 | 39% |
| Fixed charge and discharge times | 20,321 | 20% |
| Average of 79 real batteries of 1.5 to 3 h, rebuilt from public records | 69,007 | |

The result without reserve is the one to compare with real batteries. It beats 71% of them and is below the best tenth (86,700).
Reserve volumes are too small for the whole fleet to earn what one small battery can.

## Files
- `fetch.py` downloads prices, forecasts, auctions, frequency and the public record of every battery unit
- `sites.py` places the units in the 27 transmission charging zones and reads the network charges
- `forecast.py` day-ahead, intraday and ancillary price models, fitted again each month on earlier data
- `core.py` dynamic programme over charge, time and ancillary basket
- `backtest.py` the three decision stages of a delivery day, and the benchmark rules
- `tune.py` chooses two settings on October 2024 to December 2025
- `fleet_stats.py` income of real batteries and balancing acceptance rates per region
- `results_run.py`, `export.py` run every case and write the page data
- `live.py` daily run: settles finished days and plans tomorrow (`.github/workflows/battery.yml`)
- `test_engine.py` compares the browser engine (`docs/battery/js/engine.js`) with the Python engine

## Rebuild
```
pip install -r requirements.txt
python fetch.py market frequency units fleet     # the fleet download takes about 25 minutes
python fleet_stats.py && python forecast.py
python results_run.py && python export.py        # about 7 minutes on 4 cores
python test_engine.py
```
`sites.py` needs two extra downloads and its output is committed. Method and limitations are on the Method tab of the page.
