# US power tests

Code behind the [US power and gas page](https://bruno-crosbie.github.io/Power-strategies/us/).

Three trades were tested on seven US power markets. None passed.

| Trade | Net, $/MWh | t-statistic | Without best 5 days |
|---|---|---|---|
| Forecast errors, day-ahead against real-time | 0.40 | 0.7 | -0.11 |
| Congestion between two locations | -0.84 | -1.3 | -1.38 |
| Winter stress, long scarcity | -2.91 | -0.4 | -11.69 |

The first two rows cover January 2024 to 23 June 2025. The winter row covers 177 cold days from 2021 to 2025.
The rules in `rules.md` were written before results were seen, and later amendments are recorded there. `rules-first-round.md` holds three earlier price-only rules, which also failed.

## Run order

1. `pull_gfs.py` downloads NOAA GFS forecasts from the public `noaa-gfs-bdp-pds` bucket.
2. `panel.py` builds hourly prices, demand and generation.
3. `features.py` turns the weather grids into inputs for each market.
4. `models.py` runs the forecast-error and winter tests.
5. `paths.py` runs the congestion and battery tests.
6. `extra.py` splits load errors into predicted and unpredicted parts.
7. `map.py` and `export.py docs/us/data` write the page data.

The scripts read and write under `/tmp/us/`. Raw files are not stored here. Download them first:

- prices to `/tmp/us/lmp/` from `https://www.eia.gov/electricity/wholesalemarkets/csv/`
- grid monitor files to `/tmp/us/eia930/` from `https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/`
- Henry Hub daily spot to `/tmp/us/hh.xls` from EIA (model input only, not republished here)
- state outlines (`us-atlas` npm package) to `/tmp/us/map/`

## Known limits

- Missing inputs in 2020 and 2021 training rows are filled with the median of the whole sample. No test row needs this fill.
- Operator day-ahead demand forecasts come from EIA grid monitor filings. Their publication time is not confirmed.
- Prices to 23 June 2025 have now been seen. A new test needs later prices.
