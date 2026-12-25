# US power tests

Code behind the [US power and gas page](https://bruno-crosbie.github.io/Power-strategies/us/).

Selling California power day-ahead, chosen by a weather model, made $1.38/MWh on unseen prices (third test below). The first three trades tested on seven US markets all failed.

| Trade | Net, $/MWh | t-statistic | Without best 5 days |
|---|---|---|---|
| Forecast errors, day-ahead against real-time | 0.40 | 0.7 | -0.11 |
| Congestion between two locations | -0.84 | -1.3 | -1.38 |
| Winter stress, long scarcity | -2.91 | -0.4 | -11.69 |

Results of the first test. The first two rows cover January 2024 to 23 June 2025. The winter row covers 177 cold days from 2021 to 2025.
The rules in `rules.md` were written before results were seen, and later amendments are recorded there. `rules-first-round.md` holds three earlier price-only rules, which also failed.

## Third test: selective day-ahead selling

About 250 versions were compared on prices to June 2025. One was fixed in `rules-third-test.md` and scored once on 24 June 2025 to 19 December 2026.

| Market | Search period, $/MWh | t | Unseen, $/MWh | t |
|---|---|---|---|---|
| CAISO | 1.53 | 4.2 | 1.38 | 3.3 |
| SPP | 2.12 | 4.4 | -0.37 | -0.4 |
| NYISO | 0.42 | 0.7 | 0.97 | 1.1 |
| ISO-NE | 0.70 | 1.1 | 0.27 | 0.2 |
| ERCOT | 1.54 | 2.6 | -0.08 | -0.1 |
| MISO | 0.56 | 1.5 | 0.00 | 0.0 |

The four-market test (CAISO, ERCOT, ISO-NE, MISO) made $0.81/MWh, t 1.8: failed its pass marks. The SPP test (`rules-spp-test.md`) also failed. California is the only market that held up, and it was singled out after scoring. California costs here are $0.75/MWh, higher than the $0.50 fixed in the rules, after checking the operator's published charges.

Order: `pull_*.py`, `ercot_hubs.py`, `mk_new.py`, `mk_spp.py` build prices. `dfull.py` builds weather inputs. `search1.py` to `search4.py` are the search. `third.py` and `third_score.py` run the main test, `third_spp.py` the SPP test, `caiso.py` the California checks and `export_strategy.py` the page data.

## Second test

The load-error rule was rewritten for ERCOT and New England, fixed in `rules-second-test.md`, and scored once on 24 June 2025 to 19 December 2026.
It made $1.13/MWh, t 1.1, and -$0.07 without the best five days: failed.
`ercot_spp.py` and `isone_hub.py` build the later prices, `second_score.py` scores the rule and `premium.py` measures the New England day-ahead premium.
Later prices come from `www.ercot.com` (report types 13060 and 13061, saved to `/tmp/us/ercot/`) and `www.iso-ne.com`.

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
- Prices to 23 June 2025 have now been seen. The second test used ERCOT and New England prices to 19 December 2026, so a further test there needs prices after that date.
