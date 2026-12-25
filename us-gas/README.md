# US gas storage forecast log

Forecasts the weekly change in US gas storage before each EIA report and scores it afterwards.
Page: https://bruno-crosbie.github.io/Power-strategies/us-gas.html

## Rules
- One forecast per week, recorded when the Friday-to-Thursday weather week is complete. It is never changed.
- Cut-off: noon Eastern on the Wednesday after the week ends. A week without a forecast by then is logged as missed.
- Score: the net change first published by EIA, minus the forecast. Benchmark: five-year average change for the same calendar week.
- Model settings and the GFS correction are frozen. Any change starts a new log.

## Files
- `model.py` - weather inputs, features, Kalman filter, 80% range and five-year average
- `live.py` - one run: score, update weather, record the next forecast, rebuild the page
- `page.py` - builds `docs/us-gas.html`
- `calibrate_gfs.py` - run once to fit the GFS correction in `data/gfs_calibration.json`
- `data/storage.csv`, `data/daily.csv` - weekly storage (Bcf) and national degree days (C)
- `results/live_forecasts.csv` - the log
- `.github/workflows/us-gas.yml` - runs `live.py` daily, and again on Wednesday and Thursday after the report

## Sources
EIA Weekly Natural Gas Storage Report, NOAA GHCN-Daily, NOAA GFS. No price data is used or stored here.
If reports are missed for more than one week, `live.py` stops and names the weeks to add to `data/storage.csv` from
https://ir.eia.gov/ngs/ngshistory.xls.
